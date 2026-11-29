"""Robustness checks against a running GubiAI Open server (real model).

* client aborts a streamed answer -> the server must stay healthy and answer the next request
* parallel chat + TTS requests
* odd inputs: very long message, emoji-only, mixed scripts, empty TTS text, huge TTS text

    python tools/stress_check.py --url http://127.0.0.1:8760
"""

from __future__ import annotations

import argparse
import http.client
import json
import sys
import threading
import time
import urllib.parse
from pathlib import Path


def conn(url):
    u = urllib.parse.urlparse(url)
    return http.client.HTTPConnection(u.hostname, u.port, timeout=600)


def post(url, path, body):
    c = conn(url)
    c.request("POST", path, body=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    r = c.getresponse()
    data = r.read()
    c.close()
    return r.status, data


def chat_text(url, lang, text):
    status, data = post(url, "/api/chat", {"lang": lang, "messages": [{"role": "user", "content": text}]})
    out, err = "", None
    for line in data.decode("utf-8", "replace").split("\n\n"):
        if line.startswith("data:"):
            ev = json.loads(line[5:])
            out += ev.get("t", "")
            err = ev.get("error", err)
    return status, out, err


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://127.0.0.1:8760")
    p.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[1] / "runs" / "stress.json")
    a = p.parse_args(argv)
    results = {}

    def check(name, ok, detail=""):
        results[name] = {"ok": bool(ok), "detail": detail}
        print(f"{'PASS' if ok else 'FAIL'} {name} {detail}", flush=True)

    # 1) abort mid-stream
    c = conn(a.url)
    c.request("POST", "/api/chat", body=json.dumps({"lang": "en", "messages": [
        {"role": "user", "content": "Write a long story about a lighthouse keeper, at least 600 words."}]}).encode(),
        headers={"Content-Type": "application/json"})
    r = c.getresponse()
    got = r.read(300)
    r.close()  # abort: the response holds the socket, close both
    c.close()
    t0 = time.time()
    status, text, err = chat_text(a.url, "tr", "Bir kelimeyle cevap ver: gökyüzü ne renk?")
    check("abort_then_next_request", status == 200 and text and not err, f"{time.time() - t0:.1f}s first={len(got)}B -> {text[:60]!r}")

    # 2) parallel requests
    outs = {}

    def worker(i):
        if i % 2:
            outs[i] = post(a.url, "/api/tts", {"text": "Paralel test cümlesi numara %d." % i, "voice": "tr-%d" % (i % 3 + 1)})[0]
        else:
            outs[i] = chat_text(a.url, ["de", "fr", "es", "pl"][i % 4], "Say hello in one short sentence.")[0]

    th = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    t0 = time.time()
    [t.start() for t in th]
    [t.join() for t in th]
    check("parallel_8_requests", all(v == 200 for v in outs.values()), f"{time.time() - t0:.1f}s {outs}")

    # 3) odd inputs
    status, text, err = chat_text(a.url, "en", "word " * 3000 + "\nHow many times did I write 'word'? Answer briefly.")
    check("very_long_message", status == 200 and (text or err), (text or str(err))[:80])
    status, text, err = chat_text(a.url, "tr", "🙂🙂🙂")
    check("emoji_only_message", status == 200 and text and not err, text[:60])
    status, text, err = chat_text(a.url, "uk", "Привіт! Hello! Merhaba! 你好! Скільки буде 2+2?")
    check("mixed_scripts", status == 200 and text and not err, text[:60])
    s1, d1 = post(a.url, "/api/tts", {"text": "", "voice": "en-1"})
    check("tts_empty_text", s1 == 200 and len(d1) <= 100, f"status={s1} bytes={len(d1)}")
    s2, d2 = post(a.url, "/api/tts", {"text": "Bu çok uzun bir metin. " * 400, "voice": "tr-1"})
    check("tts_huge_text_capped", s2 == 200 and len(d2) > 1000, f"status={s2} bytes={len(d2)}")
    s3, _ = post(a.url, "/api/tts", {"text": "x", "voice": "en-1", "speed": "fast"})
    check("tts_bad_speed_value", s3 == 200, f"status={s3}")
    c = conn(a.url)
    c.request("GET", "/api/status")
    st = json.loads(c.getresponse().read())
    check("server_healthy_after", st.get("llm") == "ok", st.get("llm"))

    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    failed = [k for k, v in results.items() if not v["ok"]]
    print("failed:", failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
