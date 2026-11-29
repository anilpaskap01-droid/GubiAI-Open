"""Disk usage of an installed GubiAI Open (what the user downloads/keeps), per part.

    python tools/size_report.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def du(path: Path, pattern: str = "*") -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(f.stat().st_size for f in path.rglob(pattern) if f.is_file()) if path.exists() else 0


def main() -> int:
    llm_dir = ROOT / "models" / "llm"
    active = (llm_dir / "active.txt").read_text().strip() if (llm_dir / "active.txt").exists() else None
    model = llm_dir / active if active else next(iter(sorted(llm_dir.glob("*.gguf"))), None)
    parts = {
        "language model": du(model) if model else 0,
        "llama.cpp runtime": du(ROOT / "runtime"),
        "Turkish voices (Pocket TTS)": du(ROOT / "models" / "tts" / "pocket-tr"),
        "other voices (Piper x23)": du(ROOT / "models" / "tts" / "piper"),
        "Python environment (.venv)": du(ROOT / ".venv"),
        "app code": du(ROOT / "app") + du(ROOT / "tools") + du(ROOT / "training") + du(ROOT / "tests"),
    }
    total = sum(parts.values())
    for k, v in parts.items():
        print(f"{k:32s} {v / 1e6:9.1f} MB")
    print(f"{'TOTAL':32s} {total / 1e6:9.1f} MB  ({total / 2**30:.2f} GiB)")
    print(json.dumps({"model": model.name if model else None, "bytes": parts, "total_bytes": total}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
