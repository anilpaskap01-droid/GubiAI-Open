"""Write docs/RESULTS.md (+ docs/loss.svg) from the training log and the test outputs in runs/.

    python tools/make_report.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"
DOCS = ROOT / "docs"


def load(name: str):
    p = RUNS / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def loss_svg(train: list[tuple[int, float]], evals: list[tuple[int, float]], path: Path) -> None:
    w, h, pad = 760, 300, 46
    steps = [s for s, _ in train] + [s for s, _ in evals]
    vals = [v for _, v in train] + [v for _, v in evals]
    if not steps:
        return
    x0, x1 = 0, max(steps)
    y0, y1 = min(vals) * 0.95, max(vals) * 1.02

    def xy(s, v):
        return pad + (s - x0) / max(x1 - x0, 1) * (w - 2 * pad), h - pad - (v - y0) / max(y1 - y0, 1e-9) * (h - 2 * pad)

    # smooth the noisy per-50-step training loss with a moving average
    sm, k = [], 8
    for i in range(len(train)):
        win = [v for _, v in train[max(0, i - k + 1) : i + 1]]
        sm.append((train[i][0], sum(win) / len(win)))
    tr_pts = " ".join(f"{xy(s, v)[0]:.1f},{xy(s, v)[1]:.1f}" for s, v in sm)
    ev_pts = " ".join(f"{xy(s, v)[0]:.1f},{xy(s, v)[1]:.1f}" for s, v in evals)
    grid = []
    for i in range(5):
        v = y0 + (y1 - y0) * i / 4
        _, y = xy(0, v)
        grid.append(f'<line x1="{pad}" x2="{w - pad}" y1="{y:.1f}" y2="{y:.1f}" class="g"/>'
                    f'<text x="{pad - 6}" y="{y + 4:.1f}" text-anchor="end">{v:.2f}</text>')
    for i in range(6):
        s = x1 * i / 5
        x, _ = xy(s, y0)
        grid.append(f'<text x="{x:.1f}" y="{h - pad + 18}" text-anchor="middle">{int(s)}</text>')
    dots = "".join(f'<circle cx="{xy(s, v)[0]:.1f}" cy="{xy(s, v)[1]:.1f}" r="3.5" class="e"/>' for s, v in evals)
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" font-family="system-ui,sans-serif" font-size="12">
<style>.g{{stroke:#8884;stroke-width:1}} text{{fill:#888}} .t{{fill:none;stroke:#7c5cff;stroke-width:2}} .v{{fill:none;stroke:#22d3ee;stroke-width:2;stroke-dasharray:5 4}} .e{{fill:#22d3ee}}</style>
{"".join(grid)}
<polyline points="{tr_pts}" class="t"/><polyline points="{ev_pts}" class="v"/>{dots}
<text x="{w - pad}" y="18" text-anchor="end"><tspan fill="#7c5cff">— train loss (smoothed)</tspan>   <tspan fill="#22d3ee">- - held-out loss</tspan></text>
<text x="{w / 2}" y="{h - 6}" text-anchor="middle">optimizer step</text>
</svg>'''
    path.write_text(svg, encoding="utf-8")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    DOCS.mkdir(exist_ok=True)
    out = ["# Results", ""]
    log = RUNS / "gubiai-lora-v2" / "log.jsonl"
    if not log.exists():
        log = RUNS / "gubiai-lora" / "log.jsonl"
    if log.exists():
        rows = [json.loads(l) for l in log.read_text(encoding="utf-8").splitlines() if l.strip()]
        train = [(r["step"], r["loss"]) for r in rows if r.get("event") == "train"]
        evals = [(r["step"], r["eval_loss"]) for r in rows if r.get("event") == "eval"]
        data = next((r for r in rows if r.get("event") == "data"), {})
        fin = next((r for r in reversed(rows) if r.get("event") in ("finished", "stopped")), {})
        loss_svg(train, evals, DOCS / "loss.svg")
        out += ["## Fine-tuning (QLoRA)", "",
                f"* Steps: **{train[-1][0] if train else 0:,}** (batch 1, LoRA r=16 on all linear layers, 4-bit NF4 base, lr 8e-5 cosine)",
                f"* Training examples available: {data.get('train_examples', '?'):,} ({data.get('train_tokens', 0):,} tokens)",
                (f"* Held-out loss (distilled answers the model never trained on): {evals[0][1]:.3f} at step 0, "
                 f"**{min(v for _, v in evals):.3f} at step {min(evals, key=lambda e: e[1])[0]:,}** (shipped), "
                 f"{evals[-1][1]:.3f} at step {evals[-1][0]:,} (later epochs over-fit)") if len(evals) > 1 else "* Held-out loss: n/a",
                f"* Wall time: {fin.get('hours', '?')} h on an RTX 5050 Laptop GPU (8 GB)", "",
                "![loss](loss.svg)", ""]
    base, tuned = load("eval_base.json"), load("eval_tuned.json")
    if base and tuned:
        import re

        emoji = re.compile("[\U0001F300-\U0001FAFF☀-➿⭐✅❌]")

        def emoji_share(d):
            s = d.get("samples", [])
            return sum(bool(emoji.search(x["answer"])) for x in s) / max(len(s), 1)

        n = len(tuned.get("samples", []))
        out += [f"## Base vs. fine-tuned ({n} held-out prompts, 10 languages, temperature 0, both Q3_K_M)", "",
                "| | language correct | uses Markdown | uses emoji | mean length (chars) | says its name (identity probes) |",
                "|---|---|---|---|---|---|"]
        for name, d in (("Qwen3-4B-Instruct-2507 (base)", base), ("GubiAI Open 4B (fine-tuned)", tuned)):
            o = d["overall"]
            out.append(f"| {name} | {o['lang_ok']:.0%} | {o['markdown']:.0%} | {emoji_share(d):.0%} | {o['chars']:.0f} | "
                       f"{o['identity_ok']:.0%} |")
        for tag, label in (("lora_best", "step 3000 (lowest held-out loss, shipped)"), ("lora_final", "step 10000")):
            d = load(f"eval_{tag}.json")
            if d:
                o = d["overall"]
                out.append(f"| adapter {label}, on base Q3 | {o['lang_ok']:.0%} | {o['markdown']:.0%} | {emoji_share(d):.0%} | "
                           f"{o['chars']:.0f} | {o['identity_ok']:.0%} |")
        out += ["", "| language | base: lang / md / id | fine-tuned: lang / md / id |", "|---|---|---|"]
        for code in tuned["per_language"]:
            b, t = base["per_language"][code], tuned["per_language"][code]
            out.append(f"| {code} | {b['lang_ok']:.0%} / {b['markdown']:.0%} / {b['identity_ok']:.0%} | "
                       f"{t['lang_ok']:.0%} / {t['markdown']:.0%} / {t['identity_ok']:.0%} |")
        out.append("")
    asr = load("asr.json")
    if asr:
        s = asr["summary"]
        out += ["## Voices: intelligibility (Whisper " + s["whisper"] + " transcription of synthesized speech)", "",
                f"Mean character error rate over {s['voices']} voices: **{s['mean_cer']:.1%}** (max {s['max_cer']:.1%}).", "",
                "| voice | CER | real-time factor (CPU) |", "|---|---|---|"]
        for vid, r in asr["voices"].items():
            if "cer" in r:
                out.append(f"| {vid} {r['label']} | {r['cer']:.1%} | {r['rtf']:.2f} |")
        out.append("")
    e2e = load("e2e.json")
    if e2e:
        out += ["## End-to-end (HTTP API, all 10 languages × 3 voices)", "",
                f"Failures: **{e2e['failures']}**", "", "| language | answer in right language | first token | voices (audio s) |",
                "|---|---|---|---|"]
        for code, r in e2e["languages"].items():
            out.append(f"| {code} | {'yes' if r['lang_ok'] else 'no'} | {r['first_token_s']} s | "
                       f"{', '.join(str(v['audio_s']) for v in r['tts'].values())} |")
        out.append("")
    stress = load("stress.json")
    if stress:
        out += ["## Robustness", "", "| check | result | detail |", "|---|---|---|"]
        for k, v in stress.items():
            out.append(f"| {k} | {'pass' if v['ok'] else 'FAIL'} | {str(v['detail'])[:90].replace('|', '/')} |")
        out.append("")
    size = load("size.json")
    if size:
        out += ["## Size on disk", "", "| part | MB |", "|---|---|"]
        for k, v in size["bytes"].items():
            out.append(f"| {k} | {v / 1e6:,.0f} |")
        out += [f"| **total** | **{size['total_bytes'] / 1e6:,.0f}** ({size['total_bytes'] / 1e9:.2f} GB) |", ""]
    (DOCS / "RESULTS.md").write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
