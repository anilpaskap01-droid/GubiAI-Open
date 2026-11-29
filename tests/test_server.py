"""HTTP API tests against a fake llama-server (no model needed)."""

import http.client
import json
import os
import socket
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class FakeLlama(BaseHTTPRequestHandler):
    last_request: dict = {}

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/health":
            body = b'{"status":"ok"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    def do_POST(self):
        n = int(self.headers["Content-Length"])
        FakeLlama.last_request = json.loads(self.rfile.read(n))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for piece in ["Merhaba", "! Ben ", "GubiAI Open."]:
            chunk = {"choices": [{"delta": {"content": piece}}]}
            self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.flush()
        self.wfile.write(b"data: [DONE]\n\n")


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fake = ThreadingHTTPServer(("127.0.0.1", free_port()), FakeLlama)
        threading.Thread(target=cls.fake.serve_forever, daemon=True).start()
        os.environ["GUBIAI_LLM_URL"] = f"http://127.0.0.1:{cls.fake.server_address[1]}"
        from app import server

        cls.port = free_port()
        app = server.App(ROOT / "models", ROOT / "runtime", llm_port=free_port(), ctx=2048)
        server.Handler.app = app
        server.Handler.allowed_hosts = {f"127.0.0.1:{cls.port}", f"localhost:{cls.port}"}
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", cls.port), server.Handler)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.fake.shutdown()
        os.environ.pop("GUBIAI_LLM_URL", None)

    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        data = json.dumps(body).encode() if body is not None else None
        h = {"Content-Type": "application/json"}
        h.update(headers or {})
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        out = r.status, dict(r.getheaders()), r.read()
        c.close()
        return out

    def test_index_and_static(self):
        code, headers, body = self.req("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn(b"GubiAI", body)
        for f in ("app.js", "style.css", "i18n.js", "icon.svg"):
            self.assertEqual(self.req("GET", f"/static/{f}")[0], 200, f)

    def test_path_traversal_blocked(self):
        self.assertEqual(self.req("GET", "/static/../server.py")[0], 404)
        self.assertEqual(self.req("GET", "/static/..%2Fserver.py")[0], 404)

    def test_catalog(self):
        code, _, body = self.req("GET", "/api/catalog")
        data = json.loads(body)
        self.assertEqual(code, 200)
        self.assertEqual(len(data["languages"]), 10)

    def test_status(self):
        code, _, body = self.req("GET", "/api/status")
        data = json.loads(body)
        self.assertEqual(data["llm"], "ok")
        self.assertEqual(len(data["voices"]), 30)

    def test_chat_stream_injects_system_prompt(self):
        code, headers, body = self.req("POST", "/api/chat", {
            "lang": "de", "messages": [{"role": "assistant", "content": "stray"}, {"role": "user", "content": "Hallo"}]})
        self.assertEqual(code, 200)
        self.assertTrue(headers["Content-Type"].startswith("text/event-stream"))
        events = [json.loads(line[5:]) for line in body.decode().split("\n\n") if line.startswith("data:")]
        text = "".join(e.get("t", "") for e in events)
        self.assertEqual(text, "Merhaba! Ben GubiAI Open.")
        self.assertTrue(events[-1].get("done"))
        msgs = FakeLlama.last_request["messages"]
        self.assertEqual(msgs[0]["role"], "system")
        self.assertIn("Deutsch", msgs[0]["content"])
        self.assertEqual(msgs[1], {"role": "user", "content": "Hallo"})  # leading assistant turn dropped
        self.assertTrue(FakeLlama.last_request["stream"])

    def test_chat_validation(self):
        self.assertEqual(self.req("POST", "/api/chat", {"lang": "xx", "messages": [{"role": "user", "content": "a"}]})[0], 400)
        self.assertEqual(self.req("POST", "/api/chat", {"lang": "tr", "messages": []})[0], 400)
        self.assertEqual(self.req("POST", "/api/chat", {"lang": "tr", "messages": [{"role": "system", "content": "x"}]})[0], 400)

    def test_bad_json(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/api/chat", body=b"{not json", headers={"Content-Type": "application/json"})
        r = c.getresponse()
        r.read()
        c.close()
        self.assertEqual(r.status, 400)

    def test_foreign_host_and_origin_rejected(self):
        self.assertEqual(self.req("GET", "/api/status", headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.req("POST", "/api/chat", {"lang": "tr", "messages": [{"role": "user", "content": "a"}]},
                                  headers={"Origin": "http://evil.example"})[0], 403)

    def test_cjk_stripped(self):
        from app.server import strip_cjk

        self.assertEqual(strip_cjk("Özellikle 绿茶 ve çay"), "Özellikle  ve çay")
        self.assertEqual(strip_cjk("Привіт, こんにちは! 안녕"), "Привіт, ! ")
        self.assertEqual(strip_cjk("Ελληνικά and Türkçe ğüşıöç"), "Ελληνικά and Türkçe ğüşıöç")

    def test_tts_unknown_voice(self):
        code, _, body = self.req("POST", "/api/tts", {"text": "hi", "voice": "zz-9"})
        self.assertEqual(code, 400)
        self.assertIn("unknown voice", json.loads(body)["error"])


if __name__ == "__main__":
    unittest.main()
