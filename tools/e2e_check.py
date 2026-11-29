"""End-to-end check through the real HTTP API of a running GubiAI Open server.

For every language: ask a question over /api/chat (streamed), check the answer arrives and
is in the right language, then synthesize the answer's first sentences with each of the
three voices over /api/tts and check the WAV. Nothing is played.

    python tools/e2e_check.py --url http://127.0.0.1:8760 --out runs/e2e.json
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import time
import urllib.request
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.textproc import speakable, split_sentences  # noqa: E402

QUESTIONS = {
    "tr": "Bana çayın faydalarını kısaca anlatır mısın?",
    "en": "Can you briefly explain why the sky is blue?",
    "de": "Kannst du mir kurz erklären, warum Bienen wichtig sind?",
    "fr": "Peux-tu m'expliquer brièvement ce qu'est la photosynthèse ?",
    "es": "¿Puedes explicarme brevemente qué es un volcán?",
    "it": "Puoi spiegarmi in breve perché dormire è importante?",
    "pt": "Você pode explicar rapidamente o que é energia solar?",
    "nl": "Kun je kort uitleggen waarom we moeten recyclen?",
    "pl": "Czy możesz krótko wyjaśnić, czym jest grawitacja?",
    "uk": "Можеш коротко пояснити, що таке веселка?",
}


def post(url: str, body: dict, timeout: float = 600):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout)


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://127.0.0.1:8760")
    p.add_argument("--out", type=Path, default=ROOT / "runs" / "e2e.json")
    p.add_argument("--langs", nargs="*", default=None)
    a = p.parse_args(argv)
    base = a.url.rstrip("/")

    from lingua import IsoCode639_1, LanguageDetectorBuilder

    det = LanguageDetectorBuilder.from_iso_codes_639_1(*[getattr(IsoCode639_1, c.upper()) for c in QUESTIONS]).build()
    cat = json.loads(urllib.request.urlopen(base + "/api/catalog").read())
    voices = {l["code"]: [v["id"] for v in l["voices"]] for l in cat["languages"]}
    report, failures = {}, 0
    for code, q in QUESTIONS.items():
        if a.langs and code not in a.langs:
            continue
        t0 = time.time()
        first_token = None
        text, done = "", None
        with post(base + "/api/chat", {"lang": code, "messages": [{"role": "user", "content": q}]}) as r:
            buf = b""
            for chunk in iter(lambda: r.read(1), b""):
                buf += chunk
                while b"\n\n" in buf:
                    line, buf = buf.split(b"\n\n", 1)
                    if not line.startswith(b"data:"):
                        continue
                    ev = json.loads(line[5:])
                    if "error" in ev:
                        raise SystemExit(f"{code}: chat error {ev['error']}")
                    if "t" in ev:
                        first_token = first_token or time.time() - t0
                        text += ev["t"]
                    if ev.get("done"):
                        done = ev
        detected = det.detect_language_of(text)
        lang_ok = detected is not None and detected.iso_code_639_1.name.lower() == code
        speech = " ".join(split_sentences(speakable(text))[:2])
        tts = {}
        for vid in voices[code]:
            t1 = time.time()
            with post(base + "/api/tts", {"text": speech, "voice": vid}) as r:
                wav_bytes = r.read()
                synth_ms = int(r.headers.get("X-Synth-Ms", 0))
            with wave.open(io.BytesIO(wav_bytes)) as w:
                secs = w.getnframes() / w.getframerate()
            ok = secs > 1.0
            tts[vid] = {"ok": ok, "audio_s": round(secs, 2), "synth_ms": synth_ms,
                        "roundtrip_ms": int((time.time() - t1) * 1000)}
            failures += int(not ok)
        failures += int(not lang_ok or not text)
        report[code] = {"question": q, "answer": text, "lang_ok": lang_ok,
                        "detected": detected.iso_code_639_1.name.lower() if detected else None,
                        "first_token_s": round(first_token or -1, 2), "total_s": round(time.time() - t0, 2),
                        "tokens": done.get("tokens") if done else None, "tts": tts}
        print(f"{code}: lang_ok={lang_ok} first_token={report[code]['first_token_s']}s "
              f"tts={[v['audio_s'] for v in tts.values()]} | {text[:90]!r}", flush=True)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps({"failures": failures, "languages": report}, ensure_ascii=False, indent=1),
                     encoding="utf-8")
    print("failures:", failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
