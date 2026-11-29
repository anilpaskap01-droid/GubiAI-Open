"""Build the fine-tuning dataset (JSONL of chat conversations).

Sources (all openly licensed):
* CohereForAI/aya_dataset (Apache-2.0): human-written prompts and answers; we keep the
  10 app languages, drop very long/short or formatting-heavy answers and strip Markdown so
  the model learns plain, speakable answers.
* training/identity.py: who the assistant is, in all 10 languages.

Every conversation uses the app's real system prompt for its language, so the model is
trained exactly the way it is prompted at run time.

    python training/prepare_data.py --aya data/aya_train.parquet --out data/train.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.catalog import LANGUAGES  # noqa: E402
from training.identity import identity_examples  # noqa: E402

AYA_LANG = {
    "Turkish": "tr", "English": "en", "German": "de", "French": "fr", "Spanish": "es",
    "Italian": "it", "Portuguese": "pt", "Dutch": "nl", "Polish": "pl", "Ukrainian": "uk",
}

_MD = [
    (re.compile(r"```.*?```", re.S), " "),
    (re.compile(r"^\s{0,3}#{1,6}\s*", re.M), ""),
    (re.compile(r"(\*\*|__)(.+?)\1"), r"\2"),
    (re.compile(r"(?<!\w)\*(?!\s)(.+?)(?<!\s)\*(?!\w)"), r"\1"),
    (re.compile(r"\[([^\]]+)\]\([^)]+\)"), r"\1"),
    (re.compile(r"https?://\S+"), ""),
]


def clean_answer(text: str) -> str:
    t = text.replace("\r\n", "\n")
    for rx, rep in _MD:
        t = rx.sub(rep, t)
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def good_pair(prompt: str, answer: str) -> bool:
    if not (8 <= len(prompt) <= 1500 and 20 <= len(answer) <= 1100):
        return False
    if answer.count("|") > 6 or answer.count("\n- ") > 8 or "<" in answer[:3]:
        return False
    if re.search(r"(.)\1{9,}", answer):  # junk like "!!!!!!!!!!"
        return False
    return True


OASST_LANG = {"de": "de", "fr": "fr", "it": "it", "uk-UA": "uk", "pl": "pl", "nl": "nl", "es": "es", "pt-BR": "pt",
              "en": "en", "tr": "tr"}


def oasst_pairs(path: Path) -> dict[str, list[tuple[str, str]]]:
    """First-turn (prompt, best-ranked answer) pairs from OpenAssistant oasst2 (Apache-2.0)."""
    import pandas as pd

    df = pd.read_parquet(path, columns=["message_id", "parent_id", "text", "role", "lang", "rank", "deleted",
                                        "review_result"])
    df = df[(~df["deleted"].fillna(False)) & (df["review_result"].fillna(True))]
    roots = df[df["parent_id"].isna() & (df["role"] == "prompter") & df["lang"].isin(OASST_LANG)]
    answers = df[(df["role"] == "assistant")].copy()
    answers["rank"] = answers["rank"].fillna(99)
    best = answers.sort_values("rank").drop_duplicates("parent_id").set_index("parent_id")
    out: dict[str, list] = {}
    for mid, text, lang in zip(roots["message_id"], roots["text"], roots["lang"]):
        if mid in best.index:
            out.setdefault(OASST_LANG[lang], []).append((str(text).strip(), clean_answer(str(best.at[mid, "text"]))))
    return out


def conversation(lang: str, prompt: str, answer: str, source: str) -> dict:
    return {
        "lang": lang,
        "source": source,
        "messages": [
            {"role": "system", "content": LANGUAGES[lang]["system"]},
            {"role": "user", "content": prompt.strip()},
            {"role": "assistant", "content": answer.strip()},
        ],
    }


def build_distilled(a) -> int:
    """v2 dataset: self-distilled answers (training/distill.py) + identity examples."""
    rng = random.Random(a.seed)
    held_out = set()
    if a.eval_out and a.eval_out.exists():  # never train on the chat-eval prompts
        for line in a.eval_out.read_text(encoding="utf-8").splitlines():
            if line.strip():
                held_out.add(json.loads(line)["messages"][1]["content"].strip())
    rows = [json.loads(l) for l in a.distill.read_text(encoding="utf-8").splitlines() if l.strip()]
    # second filter: text-continuation / question-writing tasks and leftover emphasis/code marks
    task = re.compile(r"(devamını|paragrafın devam|sonraki cümle|write a question|napisz pytanie|"
                      r"schreibe eine frage|escribe una pregunta|scrivi una domanda|écris une question|"
                      r"next sentence|następne zdanie|вигадай питання|напиши питання)", re.I)
    good = [r for r in rows if r.get("ok") and r["prompt"].strip() not in held_out
            and not task.search(r["prompt"]) and not re.search(r"[*`_]{1,2}\S", r["answer"])]
    by_lang: dict[str, list] = {}
    for r in good:
        by_lang.setdefault(r["lang"], []).append(r)
    train, loss_eval, stats = [], [], Counter()
    for code, items in by_lang.items():
        rng.shuffle(items)
        loss_eval += [conversation(code, r["prompt"], r["answer"], "distill") for r in items[:20]]
        train += [conversation(code, r["prompt"], r["answer"], "distill") for r in items[20:]]
        stats[code] = len(items) - 20
    for ex in identity_examples():
        for _ in range(a.identity_repeat):
            train.append(conversation(ex["lang"], ex["prompt"], ex["response"], "identity"))
    stats["identity"] = len(identity_examples()) * a.identity_repeat
    rng.shuffle(train)
    rng.shuffle(loss_eval)
    with a.out.open("w", encoding="utf-8") as f:
        for row in train:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    with a.out.with_name("eval_loss.jsonl").open("w", encoding="utf-8") as f:
        for row in loss_eval:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(json.dumps({"train": len(train), "loss_eval": len(loss_eval), "rejected_or_heldout": len(rows) - len(good),
                      "per_source": stats}, ensure_ascii=False, indent=1))
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--distill", type=Path, default=None, help="build the v2 set from distilled answers")
    p.add_argument("--aya", type=Path, default=None)
    p.add_argument("--oasst", type=Path, default=None, help="oasst2 train parquet (adds pairs for weak languages)")
    p.add_argument("--min-per-lang", type=int, default=1400, help="oversample languages below this (max 3x)")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--eval-out", type=Path, default=None)
    p.add_argument("--per-lang", type=int, default=3200, help="max Aya examples per language")
    p.add_argument("--eval-per-lang", type=int, default=40)
    p.add_argument("--identity-repeat", type=int, default=6)
    p.add_argument("--seed", type=int, default=1234)
    a = p.parse_args(argv)
    if a.distill:
        return build_distilled(a)

    import pandas as pd

    rng = random.Random(a.seed)
    df = pd.read_parquet(a.aya)
    df = df[df["language"].isin(AYA_LANG)]
    rows_by_lang: dict[str, list] = {code: [] for code in AYA_LANG.values()}
    seen = set()
    for prompt, answer, language in zip(df["inputs"], df["targets"], df["language"]):
        code = AYA_LANG[language]
        prompt, answer = str(prompt).strip(), clean_answer(str(answer))
        key = (code, prompt[:200])
        if key in seen or not good_pair(prompt, answer):
            continue
        seen.add(key)
        rows_by_lang[code].append((prompt, answer, "aya"))

    if a.oasst:
        for code, pairs in oasst_pairs(a.oasst).items():
            if len(rows_by_lang[code]) >= a.per_lang:
                continue
            for prompt, answer in pairs:
                key = (code, prompt[:200])
                if key in seen or not good_pair(prompt, answer):
                    continue
                seen.add(key)
                rows_by_lang[code].append((prompt, answer, "oasst2"))

    train, evals = [], []
    stats = Counter()
    for code, rows in rows_by_lang.items():
        rng.shuffle(rows)
        ev, tr = rows[: a.eval_per_lang], rows[a.eval_per_lang : a.eval_per_lang + a.per_lang]
        evals += [conversation(code, q, r, src) for q, r, src in ev]
        reps = min(3, max(1, -(-a.min_per_lang // max(len(tr), 1))))  # ceil, capped at 3x
        train += [conversation(code, q, r, src) for _ in range(reps) for q, r, src in tr]
        stats[code] = f"{len(tr)} x{reps}"
    rng.shuffle(evals)

    ident = identity_examples()
    for ex in ident:
        for _ in range(a.identity_repeat):
            train.append(conversation(ex["lang"], ex["prompt"], ex["response"], "identity"))
    stats["identity"] = len(ident) * a.identity_repeat

    rng.shuffle(train)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("w", encoding="utf-8") as f:
        for row in train:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    if a.eval_out:
        with a.eval_out.open("w", encoding="utf-8") as f:
            for row in evals:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(json.dumps({"train": len(train), "eval": len(evals), "per_source": stats}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
