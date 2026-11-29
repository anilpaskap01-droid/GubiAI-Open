"""Pack the release assets and write assets.json (checksums used by setup.ps1).

    python tools/build_release.py --model models/llm/gubiai-open-4b-Q3_K_M.gguf \
        --base-model <path to upstream gguf> --base-url <its download url> --llama-zip <llama zip> --out dist
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import catalog  # noqa: E402

VOICES_VERSION = "1"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest().upper()


def pack_voices(models: Path, out: Path) -> Path:
    tts = models / "tts"
    needed = set()
    for lang in catalog.LANGUAGES.values():
        for v in lang["voices"]:
            if v["model"].startswith("pocket-"):
                needed.update(p for p in (tts / v["model"]).rglob("*") if p.is_file())
            else:
                onnx = tts / "piper" / f"{v['model']}.onnx"
                needed.update({onnx, onnx.with_name(onnx.name + ".json")})
    missing = [p for p in needed if not p.exists()]
    if missing:
        raise SystemExit(f"missing voice files: {missing}")
    dst = out / f"gubiai-voices-v{VOICES_VERSION}.zip"
    with zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in sorted(needed):
            # int8 weights barely compress: store them, deflate only the small text files
            kind = zipfile.ZIP_STORED if p.suffix in (".onnx", ".npy") else zipfile.ZIP_DEFLATED
            z.write(p, p.relative_to(tts).as_posix(), compress_type=kind)
        z.write(ROOT / "CREDITS.md", "CREDITS.md")
    return dst


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--models", type=Path, default=ROOT / "models")
    p.add_argument("--model", type=Path)
    p.add_argument("--base-model", type=Path)
    p.add_argument("--base-url")
    p.add_argument("--base-name", help="upstream base GGUF file name (when --base-model is not local)")
    p.add_argument("--base-sha", help="its SHA-256")
    p.add_argument("--base-size", type=int, default=0)
    p.add_argument("--llama-zip", type=Path)
    p.add_argument("--out", type=Path, default=ROOT / "dist")
    p.add_argument("--voices-only", action="store_true")
    a = p.parse_args(argv)
    if a.voices_only:
        a.out.mkdir(parents=True, exist_ok=True)
        v = pack_voices(a.models, a.out)
        print(v, v.stat().st_size, sha256(v))
        return 0

    a.out.mkdir(parents=True, exist_ok=True)
    voices = pack_voices(a.models, a.out)
    model_dst = a.out / a.model.name
    if not model_dst.exists():
        shutil.copy(a.model, model_dst)
    assets = {
        "llama_sha256": sha256(a.llama_zip),
        "model": {"file": a.model.name, "sha256": sha256(model_dst), "size": model_dst.stat().st_size},
        "base_model": ({"file": a.base_model.name, "url": a.base_url, "sha256": sha256(a.base_model),
                        "size": a.base_model.stat().st_size} if a.base_model else
                       {"file": a.base_name, "url": a.base_url, "sha256": a.base_sha.upper(), "size": a.base_size}),
        "voices": {"file": voices.name, "version": VOICES_VERSION, "sha256": sha256(voices),
                   "size": voices.stat().st_size},
    }
    (ROOT / "assets.json").write_text(json.dumps(assets, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(assets, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
