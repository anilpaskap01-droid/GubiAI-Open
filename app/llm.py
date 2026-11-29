"""Runs llama.cpp's ``llama-server`` as a child process and streams chat completions from it."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Iterator

from . import catalog


class LLMError(Exception):
    pass


def find_model(models_dir: Path) -> Path | None:
    """The GGUF to use: GUBIAI_MODEL env var, else models/llm/active.txt, else the first *.gguf."""
    env = os.environ.get("GUBIAI_MODEL")
    if env and Path(env).is_file():
        return Path(env)
    llm_dir = Path(models_dir) / "llm"
    active = llm_dir / "active.txt"
    if active.is_file():
        name = active.read_text(encoding="utf-8").strip()
        if name and (llm_dir / name).is_file():
            return llm_dir / name
    ggufs = sorted(llm_dir.glob("*.gguf")) if llm_dir.is_dir() else []
    return ggufs[0] if ggufs else None


def find_server(runtime_dir: Path) -> Path | None:
    exe = "llama-server.exe" if os.name == "nt" else "llama-server"
    for cand in (Path(runtime_dir) / "llama" / exe, Path(runtime_dir) / exe):
        if cand.is_file():
            return cand
    return None


class LlamaServer:
    def __init__(self, runtime_dir: Path, models_dir: Path, port: int = 8181, ctx: int = 8192,
                 extra_args: list[str] | None = None, log_path: Path | None = None):
        self.runtime_dir = Path(runtime_dir)
        self.models_dir = Path(models_dir)
        self.port = port
        self.ctx = ctx
        self.extra_args = extra_args or []
        self.log_path = log_path
        self.proc: subprocess.Popen | None = None
        self.model_path: Path | None = None
        self.external_url = os.environ.get("GUBIAI_LLM_URL")  # use an already running server
        self._lock = threading.Lock()
        self.last_error = ""

    @property
    def base_url(self) -> str:
        return (self.external_url or f"http://127.0.0.1:{self.port}").rstrip("/")

    # ------------------------------------------------------------ lifecycle
    def start(self) -> None:
        if self.external_url:
            return
        with self._lock:
            if self.proc and self.proc.poll() is None:
                return
            server = find_server(self.runtime_dir)
            model = find_model(self.models_dir)
            if not server:
                self.last_error = "llama-server not found in runtime/llama (run setup)"
                raise LLMError(self.last_error)
            if not model:
                self.last_error = "no .gguf model in models/llm (run setup)"
                raise LLMError(self.last_error)
            self.model_path = model
            args = [
                str(server), "-m", str(model), "--host", "127.0.0.1", "--port", str(self.port),
                "-c", str(self.ctx), "--jinja", "--no-webui", "-np", "1",
                *self.extra_args,
            ]
            log = open(self.log_path, "ab") if self.log_path else subprocess.DEVNULL
            flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            self.proc = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT, cwd=str(server.parent),
                                         creationflags=flags)

    def stop(self) -> None:
        with self._lock:
            if self.proc and self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
            self.proc = None

    def health(self) -> str:
        """'ok', 'loading', 'down' or 'error'."""
        if not self.external_url:
            if self.proc is None:
                return "down"
            if self.proc.poll() is not None:
                self.last_error = f"llama-server exited with code {self.proc.returncode}"
                # A GPU driver/memory problem should not leave the user without a model:
                # retry once on the CPU only.
                if "--device" not in self.extra_args:
                    self.extra_args = [*self.extra_args, "--device", "none"]
                    self.proc = None
                    try:
                        self.start()
                        self.last_error += " (retrying on CPU)"
                        return "loading"
                    except LLMError:
                        pass
                return "error"
        try:
            with urllib.request.urlopen(self.base_url + "/health", timeout=2) as r:
                data = json.loads(r.read() or b"{}")
                return "ok" if data.get("status") == "ok" else "loading"
        except urllib.error.HTTPError as e:
            return "loading" if e.code == 503 else "error"
        except Exception:
            return "loading" if self.proc is not None else "down"

    def wait_ready(self, timeout: float = 180.0) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            h = self.health()
            if h == "ok":
                return True
            if h in ("error", "down"):
                return False
            time.sleep(0.5)
        return False

    # ------------------------------------------------------------ chat
    @staticmethod
    def build_messages(lang: str, history: list[dict], max_turns: int = 24) -> list[dict]:
        sys_prompt = catalog.LANGUAGES.get(lang, catalog.LANGUAGES[catalog.DEFAULT_LANGUAGE])["system"]
        msgs = [{"role": "system", "content": sys_prompt}]
        clean = []
        for m in history[-max_turns:]:
            role = m.get("role")
            content = str(m.get("content", ""))[:16000]
            if role in ("user", "assistant") and content.strip():
                clean.append({"role": role, "content": content})
        # the conversation must start with a user turn and end with one (the turn to answer)
        while clean and clean[0]["role"] != "user":
            clean.pop(0)
        while clean and clean[-1]["role"] != "user":
            clean.pop()
        return msgs + clean

    def stream_chat(self, messages: list[dict], temperature: float = 0.7, max_tokens: int = 1024,
                    stop_event: threading.Event | None = None) -> Iterator[str]:
        body = json.dumps({
            "messages": messages,
            "stream": True,
            "temperature": temperature,
            "top_p": 0.8,
            "top_k": 20,
            "repeat_penalty": 1.05,
            "max_tokens": max_tokens,
            "cache_prompt": True,
        }).encode("utf-8")
        req = urllib.request.Request(self.base_url + "/v1/chat/completions", data=body,
                                     headers={"Content-Type": "application/json"})
        try:
            resp = urllib.request.urlopen(req, timeout=600)
        except urllib.error.HTTPError as e:
            raise LLMError(f"llama-server HTTP {e.code}: {e.read()[:300]!r}") from e
        except Exception as e:  # connection refused etc.
            raise LLMError(f"llama-server unreachable: {e}") from e
        with resp:
            for raw in resp:
                if stop_event is not None and stop_event.is_set():
                    break
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    break
                try:
                    data = json.loads(payload)
                except json.JSONDecodeError:
                    continue
                for choice in data.get("choices", []):
                    delta = choice.get("delta", {}).get("content")
                    if delta:
                        yield delta

    def complete(self, messages: list[dict], **kw) -> str:
        return "".join(self.stream_chat(messages, **kw))


if __name__ == "__main__":  # tiny manual check: python -m app.llm "Merhaba"
    root = Path(__file__).resolve().parents[1]
    s = LlamaServer(root / "runtime", root / "models")
    s.start()
    print("ready:", s.wait_ready())
    for tok in s.stream_chat(s.build_messages("tr", [{"role": "user", "content": " ".join(sys.argv[1:]) or "Merhaba!"}])):
        print(tok, end="", flush=True)
    print()
    s.stop()
