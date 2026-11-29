"""Self-distillation data: the base model answers real user prompts the way GubiAI should.

Prompts come from Aya and OpenAssistant (both Apache-2.0). The teacher is the base model
itself (served by llama-server) with the app's system prompt plus extra style rules; the
fine-tune is later trained with the plain app system prompt only, so the behaviour (always
the selected language, short plain spoken prose, no Markdown/emoji) moves into the weights
without teaching the model new, possibly wrong facts.

    python training/distill.py --url http://127.0.0.1:8282 --aya aya.parquet --oasst oasst2.parquet \
        --per-lang 650 --out data/distill.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.catalog import LANGUAGES  # noqa: E402
from training.prepare_data import AYA_LANG, OASST_LANG  # noqa: E402

STYLE = ("\n\nImportant: write only in {lang}, even if the question uses another language. Answer in two to "
         "four natural sentences of plain prose, as if speaking. Do not use lists, headings, bold text, tables, "
         "code or emoji. Be accurate; if you are unsure or the question needs current information, say so briefly.")

# prompts that are not real questions for an assistant (text continuation, exam items, ...)
BAD_PROMPT = re.compile(
    r"(tamamla|devam ett|continuation|continue (this|the)|ciąg dalszy|dokończ|fortsetz|vervolg|maak (de|dit) "
    r"af|completa (la|il|el|a )|continúa|continua (il|a|o )|termine (la|ce)|продовж|допиши|"
    r"^\s*\w\)|\n\s*[a-dA-D][).]\s|şık|cevap [a-e]|answer choices|options:)", re.I)
MD = re.compile(r"(\*\*|^#{1,6}\s|^\s*[-*•]\s|^\s*\d+[.)]\s|\|.*\||```)", re.M)
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")


def load_prompts(aya: Path, oasst: Path | None, per_lang: int, seed: int) -> list[tuple[str, str]]:
    import pandas as pd

    rng = random.Random(seed)
    by: dict[str, list[str]] = {c: [] for c in LANGUAGES}
    df = pd.read_parquet(aya, columns=["inputs", "language"])
    for text, lang in zip(df["inputs"], df["language"]):
        code = AYA_LANG.get(lang)
        if code:
            by[code].append(str(text).strip())
    if oasst:
        o = pd.read_parquet(oasst, columns=["parent_id", "role", "lang", "text", "deleted"])
        o = o[o["parent_id"].isna() & (o["role"] == "prompter") & (~o["deleted"].fillna(False))]
        for text, lang in zip(o["text"], o["lang"]):
            code = OASST_LANG.get(lang)
            if code:
                by[code].append(str(text).strip())
    out = []
    for code, items in by.items():
        seen, good = set(), []
        for t in items:
            if not (10 <= len(t) <= 500) or BAD_PROMPT.search(t) or t.lower() in seen:
                continue
            seen.add(t.lower())
            good.append(t)
        rng.shuffle(good)
        out += [(code, t) for t in good[:per_lang]]
    rng.shuffle(out)
    return out


def ask(url: str, lang: str, prompt: str, max_tokens: int) -> str:
    system = LANGUAGES[lang]["system"] + STYLE.format(lang=LANGUAGES[lang]["english"])
    body = json.dumps({"messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                       "temperature": 0.7, "top_p": 0.8, "top_k": 20, "repeat_penalty": 1.05,
                       "max_tokens": max_tokens}).encode()
    req = urllib.request.Request(url.rstrip("/") + "/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        d = json.loads(r.read())
    ch = d["choices"][0]
    if ch.get("finish_reason") == "length":
        return ""  # cut off: drop
    return (ch["message"]["content"] or "").strip()


def acceptable(lang: str, text: str, detector, iso) -> bool:
    if not (30 <= len(text) <= 900) or MD.search(text) or EMOJI.search(text):
        return False
    sents = [s.strip().lower() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    if len(sents) != len(set(sents)):  # repeated sentence
        return False
    det = detector.detect_language_of(text)
    return det is not None and det.iso_code_639_1 == iso[lang]


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--url", required=True)
    p.add_argument("--aya", type=Path, required=True)
    p.add_argument("--oasst", type=Path, default=None)
    p.add_argument("--per-lang", type=int, default=650)
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--max-tokens", type=int, default=240)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seed", type=int, default=7)
    a = p.parse_args(argv)

    from lingua import IsoCode639_1, LanguageDetectorBuilder

    iso = {c: getattr(IsoCode639_1, c.upper()) for c in LANGUAGES}
    detector = LanguageDetectorBuilder.from_iso_codes_639_1(*iso.values()).build()

    prompts = load_prompts(a.aya, a.oasst, a.per_lang, a.seed)
    done = set()
    if a.out.exists():
        for line in a.out.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                done.add((r["lang"], r["prompt"]))
    todo = [(l, t) for l, t in prompts if (l, t) not in done]
    print(f"prompts: {len(prompts)}, already done: {len(done)}, to do: {len(todo)}", flush=True)

    lock = threading.Lock()
    stats = {"ok": 0, "rejected": 0, "error": 0}
    t0 = time.time()
    f = a.out.open("a", encoding="utf-8")

    def work(item):
        lang, prompt = item
        try:
            ans = ask(a.url, lang, prompt, a.max_tokens)
        except Exception:
            with lock:
                stats["error"] += 1
            return
        ok = acceptable(lang, ans, detector, iso)
        with lock:
            stats["ok" if ok else "rejected"] += 1
            f.write(json.dumps({"lang": lang, "prompt": prompt, "answer": ans, "ok": ok}, ensure_ascii=False) + "\n")
            f.flush()
            n = sum(stats.values())
            if n % 100 == 0:
                rate = n / (time.time() - t0)
                print(f"{n}/{len(todo)} {stats} {rate:.2f}/s eta {(len(todo) - n) / max(rate, 1e-6) / 60:.0f} min",
                      flush=True)

    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(work, todo))
    f.close()
    print("done", stats, f"{(time.time() - t0) / 60:.1f} min", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
