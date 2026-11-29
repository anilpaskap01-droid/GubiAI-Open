"""GubiAI Open local web server (Python standard library only).

Serves the web UI, proxies chat to llama-server with the language's system prompt and
streams tokens back as Server-Sent Events, and synthesizes speech on /api/tts.
Binds to 127.0.0.1 only.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import sys
import threading
import time
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from . import __version__, catalog
from .llm import LLMError, LlamaServer
from .tts import TTSError, TTSManager

ROOT = Path(__file__).resolve().parents[1]
STATIC = Path(__file__).resolve().parent / "static"
MAX_BODY = 2 * 1024 * 1024
# Qwen-family models occasionally slip a Chinese word into other languages; none of the 10
# app languages uses these scripts, so they are removed from the streamed answer.
CJK = re.compile(r"[぀-ヿ㐀-䶿一-鿿가-힯豈-﫿　-〿＀-｠]+")


def strip_cjk(text: str) -> str:
    return CJK.sub("", text)


class App:
    def __init__(self, models_dir: Path, runtime_dir: Path, llm_port: int, ctx: int, start_llm: bool = True,
                 llm_args: list[str] | None = None):
        self.models_dir = models_dir
        logs = ROOT / "logs"
        logs.mkdir(exist_ok=True)
        self.llm = LlamaServer(runtime_dir, models_dir, port=llm_port, ctx=ctx, extra_args=llm_args,
                               log_path=logs / "llama-server.log")
        self.tts = TTSManager(models_dir)
        self.llm_error = ""
        if start_llm:
            try:
                self.llm.start()
            except LLMError as e:
                self.llm_error = str(e)

    def status(self) -> dict:
        health = self.llm.health()
        return {
            "version": __version__,
            "llm": health,
            "llm_error": self.llm_error or (self.llm.last_error if health in ("error", "down") else ""),
            "model": self.llm.model_path.name if self.llm.model_path else None,
            "voices": self.tts.status(),
        }


class Handler(BaseHTTPRequestHandler):
    server_version = "GubiAI-Open"
    protocol_version = "HTTP/1.1"
    app: App = None  # type: ignore[assignment]
    allowed_hosts: set[str] = set()

    # ------------------------------------------------------------ helpers
    def log_message(self, fmt, *args):  # quieter console
        if os.environ.get("GUBIAI_VERBOSE"):
            super().log_message(fmt, *args)

    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").lower()
        if host not in self.allowed_hosts:
            return False
        origin = self.headers.get("Origin")
        if origin and urlparse(origin).netloc.lower() not in self.allowed_hosts:
            return False
        return True

    def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > MAX_BODY:
            raise ValueError("bad body size")
        data = json.loads(self.rfile.read(n).decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("body must be a JSON object")
        return data

    # ------------------------------------------------------------ routing
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self._host_ok():
            return self._json({"error": "forbidden host"}, 403)
        path = urlparse(self.path).path
        if path == "/api/status":
            return self._json(self.app.status())
        if path == "/api/catalog":
            return self._json(catalog.public_catalog())
        if path in ("/", "/index.html"):
            path = "/static/index.html"
        if path.startswith("/static/"):
            return self._static(path[len("/static/"):])
        self._json({"error": "not found"}, 404)

    def do_POST(self):
        if not self._host_ok():
            return self._json({"error": "forbidden host"}, 403)
        path = urlparse(self.path).path
        try:
            body = self._body()
        except Exception as e:
            return self._json({"error": f"invalid request: {e}"}, 400)
        if path == "/api/chat":
            return self._chat(body)
        if path == "/api/tts":
            return self._tts(body)
        if path == "/api/warmup":
            voice = str(body.get("voice", ""))
            threading.Thread(target=self.app.tts.warmup, args=(voice,), daemon=True).start()
            return self._json({"ok": True})
        self._json({"error": "not found"}, 404)

    # ------------------------------------------------------------ handlers
    def _static(self, rel: str) -> None:
        target = (STATIC / rel).resolve()
        if STATIC.resolve() not in target.parents or not target.is_file():
            return self._json({"error": "not found"}, 404)
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",):
            ctype += "; charset=utf-8"
        self._send(200, target.read_bytes(), ctype)

    def _tts(self, body: dict) -> None:
        text = str(body.get("text", ""))
        voice = str(body.get("voice", ""))
        try:
            speed = float(body.get("speed", 1.0))
        except (TypeError, ValueError):
            speed = 1.0
        t0 = time.time()
        try:
            wav = self.app.tts.wav(text, voice, speed=speed, emotion=body.get("emotion") or None)
        except TTSError as e:
            return self._json({"error": str(e)}, 400)
        except Exception as e:  # engine failure
            return self._json({"error": f"tts failed: {e}"}, 500)
        self._send(200, wav, "audio/wav", {"X-Synth-Ms": str(int((time.time() - t0) * 1000))})

    def _chat(self, body: dict) -> None:
        lang = str(body.get("lang", catalog.DEFAULT_LANGUAGE))
        if lang not in catalog.LANGUAGES:
            return self._json({"error": "unknown language"}, 400)
        history = body.get("messages")
        if not isinstance(history, list) or not history:
            return self._json({"error": "messages required"}, 400)
        try:
            temperature = min(max(float(body.get("temperature", 0.7)), 0.0), 1.5)
        except (TypeError, ValueError):
            temperature = 0.7
        messages = self.app.llm.build_messages(lang, history)
        if len(messages) < 2:
            return self._json({"error": "no user message"}, 400)

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        stop = threading.Event()

        def emit(obj) -> bool:
            try:
                self.wfile.write(("data: " + json.dumps(obj, ensure_ascii=False) + "\n\n").encode("utf-8"))
                self.wfile.flush()
                return True
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                stop.set()
                return False

        t0 = time.time()
        n = 0
        try:
            if self.app.llm.health() != "ok" and not self.app.llm.wait_ready(120):
                emit({"error": self.app.status().get("llm_error") or "model is not ready"})
                return
            for tok in self.app.llm.stream_chat(messages, temperature=temperature, stop_event=stop):
                n += 1
                tok = strip_cjk(tok)
                if tok and not emit({"t": tok}):
                    return
            emit({"done": True, "tokens": n, "seconds": round(time.time() - t0, 2)})
        except LLMError as e:
            emit({"error": str(e)})


def serve(args) -> None:
    app = App(Path(args.models), Path(args.runtime), args.llm_port, args.ctx, start_llm=not args.no_llm,
              llm_args=args.llm_arg)
    Handler.app = app
    Handler.allowed_hosts = {f"127.0.0.1:{args.port}", f"localhost:{args.port}"}
    httpd = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    httpd.daemon_threads = True
    url = f"http://127.0.0.1:{args.port}/"
    print(f"GubiAI Open {__version__} -> {url}", flush=True)
    if app.llm_error:
        print("LLM:", app.llm_error, flush=True)
    if args.open:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        app.llm.stop()


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="GubiAI Open local server")
    p.add_argument("--port", type=int, default=int(os.environ.get("GUBIAI_PORT", 8760)))
    p.add_argument("--llm-port", type=int, default=8181)
    p.add_argument("--ctx", type=int, default=8192)
    p.add_argument("--models", default=str(ROOT / "models"))
    p.add_argument("--runtime", default=str(ROOT / "runtime"))
    p.add_argument("--open", action="store_true", help="open the browser")
    p.add_argument("--no-llm", action="store_true", help="do not start llama-server (UI/TTS only)")
    p.add_argument("--llm-arg", action="append", default=[], help="extra argument for llama-server")
    serve(p.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
