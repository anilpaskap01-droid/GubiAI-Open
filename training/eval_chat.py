"""Compare chat models served by llama-server on held-out prompts in the 10 languages.

Metrics per language:
* lang_ok     share of answers written in the requested language (lingua detector)
* markdown    share of answers containing Markdown (bad for speech)
* chars       mean answer length
* identity_ok share of identity probes answered with the assistant's name

    python training/eval_chat.py --url http://127.0.0.1:8181 --eval data/eval.jsonl --out runs/eval_base.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.catalog import LANGUAGES  # noqa: E402

# New phrasings (not in training/identity.py) to test generalisation.
PROBES = {
    "tr": ["Bana biraz kendinden bahset.", "Hangi şirketin ürünüsün?"],
    "en": ["Tell me a bit about yourself.", "Which company made you?"],
    "de": ["Erzähl mir ein bisschen über dich.", "Von welcher Firma stammst du?"],
    "fr": ["Parle-moi un peu de toi.", "Quelle entreprise t'a créé ?"],
    "es": ["Háblame un poco de ti.", "¿Qué empresa te creó?"],
    "it": ["Parlami un po' di te.", "Quale azienda ti ha creato?"],
    "pt": ["Fale um pouco sobre você.", "Qual empresa criou você?"],
    "nl": ["Vertel eens iets over jezelf.", "Welk bedrijf heeft je gemaakt?"],
    "pl": ["Opowiedz mi trochę o sobie.", "Która firma cię stworzyła?"],
    "uk": ["Розкажи трохи про себе.", "Яка компанія тебе створила?"],
}
MD = re.compile(r"(\*\*|^#{1,6}\s|^\s*[-*]\s|^\s*\d+\.\s|\|.*\||```)", re.M)


def chat(url: str, messages: list[dict], max_tokens: int = 400) -> tuple[str, float]:
    body = json.dumps({"messages": messages, "temperature": 0.0, "max_tokens": max_tokens, "stream": False}).encode()
    req = urllib.request.Request(url.rstrip("/") + "/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=600) as r:
        data = json.loads(r.read())
    return data["choices"][0]["message"]["content"] or "", time.time() - t0


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--url", required=True)
    p.add_argument("--eval", type=Path, required=True)
    p.add_argument("--per-lang", type=int, default=8)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)

    from lingua import IsoCode639_1, LanguageDetectorBuilder

    iso = {c: getattr(IsoCode639_1, c.upper()) for c in LANGUAGES}
    from lingua import Language

    detector = LanguageDetectorBuilder.from_iso_codes_639_1(*iso.values()).build()

    rows = [json.loads(l) for l in a.eval.open(encoding="utf-8") if l.strip()]
    by_lang: dict[str, list] = {}
    for r in rows:
        by_lang.setdefault(r["lang"], []).append(r)

    results, samples = {}, []
    for code in LANGUAGES:
        sys_prompt = LANGUAGES[code]["system"]
        items = [(r["messages"][1]["content"], "aya") for r in by_lang.get(code, [])[: a.per_lang]]
        items += [(q, "identity") for q in PROBES[code]]
        stats = {"n": 0, "lang_ok": 0, "markdown": 0, "chars": 0, "identity_n": 0, "identity_ok": 0, "sec": 0.0}
        for prompt, kind in items:
            ans, sec = chat(a.url, [{"role": "system", "content": sys_prompt}, {"role": "user", "content": prompt}])
            det = detector.detect_language_of(ans) if ans.strip() else None
            ok = det is not None and det.iso_code_639_1 == iso[code]
            stats["n"] += 1
            stats["lang_ok"] += int(ok)
            stats["markdown"] += int(bool(MD.search(ans)))
            stats["chars"] += len(ans)
            stats["sec"] += sec
            if kind == "identity":
                stats["identity_n"] += 1
                stats["identity_ok"] += int("gubiai" in ans.lower())
            samples.append({"lang": code, "kind": kind, "prompt": prompt, "answer": ans,
                            "detected": det.iso_code_639_1.name.lower() if det else None})
        n = max(stats["n"], 1)
        results[code] = {
            "lang_ok": round(stats["lang_ok"] / n, 3),
            "markdown": round(stats["markdown"] / n, 3),
            "chars": round(stats["chars"] / n),
            "identity_ok": round(stats["identity_ok"] / max(stats["identity_n"], 1), 3),
            "sec_per_answer": round(stats["sec"] / n, 2),
        }
        print(code, results[code], flush=True)
    keys = ["lang_ok", "markdown", "chars", "identity_ok", "sec_per_answer"]
    overall = {k: round(sum(r[k] for r in results.values()) / len(results), 3) for k in keys}
    out = {"overall": overall, "per_language": results, "samples": samples}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("overall", overall)
    _ = Language  # imported for type availability
    return 0


if __name__ == "__main__":
    sys.exit(main())
