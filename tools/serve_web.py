"""Serve the built site locally with the MIME types GitHub Pages uses.

    python tools/serve_web.py [--port 8790] [--dir dist/site]

(Windows' registry can map .mjs to text/plain, which browsers refuse for module scripts.)
"""

import argparse
import functools
import http.server
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm", ".json": "application/json",
        ".svg": "image/svg+xml", ".onnx": "application/octet-stream", ".npy": "application/octet-stream",
        ".data": "application/octet-stream", ".md": "text/markdown; charset=utf-8",
    }

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, *a):  # keep the console quiet
        pass


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8790)
    p.add_argument("--dir", default=str(ROOT / "dist" / "site"))
    a = p.parse_args()
    handler = functools.partial(Handler, directory=a.dir)
    with http.server.ThreadingHTTPServer(("127.0.0.1", a.port), handler) as srv:
        print(f"serving {a.dir} on http://127.0.0.1:{a.port}", flush=True)
        srv.serve_forever()


if __name__ == "__main__":
    main()
