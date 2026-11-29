"""Assemble the GubiAI website (GitHub Pages) into one folder.

    python tools/build_web.py [--out dist/site] [--voices-zip path]

Copies web/ plus everything it needs at run time:
  vendor/ort        onnxruntime-web (wasm build for the voices, WebGPU build for images)
  vendor/piper      espeak-ng phonemizer (piper_phonemize wasm)
  vendor/web-llm    WebLLM + the prebuilt WebGPU model libraries for the chat models
  models/tts        the 30 voices (Turkish Pocket TTS ONNX + 23 Piper voices), from models/ or the release zip
  catalog.json      languages, voices and system prompts (from app/catalog.py)
Run `npm install` in web/ first (pinned versions in web/package.json).
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import catalog  # noqa: E402

LIBS_URL = "https://raw.githubusercontent.com/mlc-ai/binary-mlc-llm-libs/main/web-llm-models/v0_2_87/base/"
LIBS = ["Qwen3-4B-Instruct-2507-q4f16_1_cs1k-webgpu.wasm", "Qwen2-7B-Instruct-q4f16_1_cs1k-webgpu.wasm"]
VOICES_RELEASE = "https://github.com/anilpaskap01-droid/GubiAI-Open/releases/download/v1.0.0/gubiai-voices-v1.zip"
ORT_FILES = ["ort.wasm.min.mjs", "ort-wasm-simd-threaded.mjs", "ort-wasm-simd-threaded.wasm",
             "ort.webgpu.min.mjs", "ort-wasm-simd-threaded.asyncify.mjs", "ort-wasm-simd-threaded.asyncify.wasm"]
SKIP = {"package.json", "package-lock.json", "node_modules"}


def copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def tokenizer_json(model_file: Path) -> dict:
    from sentencepiece import sentencepiece_model_pb2 as pb

    m = pb.ModelProto()
    m.ParseFromString(model_file.read_bytes())
    return {"pieces": [[p.piece, p.score, p.type] for p in m.pieces], "unk_id": m.trainer_spec.unk_id}


def dynamic_cache_model(src: Path, dst: Path) -> None:
    """Same FlowLM graph, but with a symbolic KV-cache length, so the browser can pass a cache sized for the
    sentence instead of 1000 positions (identical audio, much less copying per step)."""
    try:
        import onnx
    except ImportError as e:  # build-time only
        raise SystemExit("pip install onnx  (needed to build the site)") from e
    model = onnx.load(str(src))
    for vi in list(model.graph.input) + list(model.graph.output):
        dims = vi.type.tensor_type.shape.dim
        if len(dims) == 5 and dims[2].dim_value == 1000:
            dims[2].ClearField("dim_value")
            dims[2].dim_param = "cache_len"
    keep = [vi for vi in model.graph.value_info
            if not any(d.dim_value == 1000 for d in vi.type.tensor_type.shape.dim)]
    del model.graph.value_info[:]
    model.graph.value_info.extend(keep)
    dst.parent.mkdir(parents=True, exist_ok=True)
    onnx.save(model, str(dst))


def voices_dir(args) -> Path:
    local = ROOT / "models" / "tts"
    if (local / "pocket-tr" / "bundle.json").exists():
        return local
    cache = ROOT / "dist" / "voices"
    if not (cache / "pocket-tr" / "bundle.json").exists():
        z = Path(args.voices_zip) if args.voices_zip else ROOT / "dist" / "gubiai-voices-v1.zip"
        if not z.exists():
            print("downloading", VOICES_RELEASE)
            urllib.request.urlretrieve(VOICES_RELEASE, z)
        with zipfile.ZipFile(z) as zf:
            zf.extractall(cache)
    return cache


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--out", default=str(ROOT / "dist" / "site"))
    p.add_argument("--voices-zip", default=None)
    a = p.parse_args(argv)
    out = Path(a.out)
    web = ROOT / "web"
    nm = web / "node_modules"
    if not nm.exists():
        raise SystemExit("run `npm install` in web/ first")
    if out.exists():
        keep = out / ".git"
        for child in out.iterdir():
            if child == keep:
                continue
            shutil.rmtree(child) if child.is_dir() else child.unlink()
    out.mkdir(parents=True, exist_ok=True)

    for f in web.rglob("*"):
        rel = f.relative_to(web)
        if f.is_file() and not (set(rel.parts) & SKIP):
            copy(f, out / rel)

    for f in ORT_FILES:
        copy(nm / "onnxruntime-web" / "dist" / f, out / "vendor" / "ort" / f)
    for f in ("piper_phonemize.js", "piper_phonemize.wasm", "piper_phonemize.data"):
        copy(nm / "@diffusionstudio" / "piper-wasm" / "build" / f, out / "vendor" / "piper" / f)
    copy(nm / "@mlc-ai" / "web-llm" / "lib" / "index.js", out / "vendor" / "web-llm" / "index.js")
    copy(nm / "coi-serviceworker" / "coi-serviceworker.min.js", out / "coi-serviceworker.js")
    libs = out / "vendor" / "web-llm" / "libs"
    libs.mkdir(parents=True, exist_ok=True)
    cache = ROOT / "dist" / "webllm-libs"
    cache.mkdir(parents=True, exist_ok=True)
    for name in LIBS:
        if not (cache / name).exists():
            print("downloading", name)
            urllib.request.urlretrieve(LIBS_URL + name, cache / name)
        copy(cache / name, libs / name)

    vdir = voices_dir(a)
    tts = out / "models" / "tts"
    pocket = vdir / "pocket-tr"
    for f in ["bundle.json", "bos_before_voice.npy", "text_conditioner.onnx",
              "flow_lm_flow_int8.onnx", "mimi_decoder_int8.onnx"]:
        copy(pocket / f, tts / "pocket-tr" / f)
    dynamic_cache_model(pocket / "flow_lm_main_int8.onnx", tts / "pocket-tr" / "flow_lm_main_int8_dyn.onnx")
    for f in (pocket / "voices").glob("*.npy"):
        copy(f, tts / "pocket-tr" / "voices" / f.name)
    (tts / "pocket-tr" / "tokenizer.json").write_text(
        json.dumps(tokenizer_json(pocket / "tokenizer.model"), ensure_ascii=False), encoding="utf-8")
    models = sorted({v["model"] for lang in catalog.LANGUAGES.values() for v in lang["voices"] if v["model"] != "pocket-tr"})
    for m in models:
        copy(vdir / "piper" / f"{m}.onnx", tts / "piper" / f"{m}.onnx")
        copy(vdir / "piper" / f"{m}.onnx.json", tts / "piper" / f"{m}.onnx.json")

    cat = {"default": catalog.DEFAULT_LANGUAGE, "languages": [
        {"code": code, "name": lang["name"], "engine": lang["engine"], "system": lang["system"],
         "voices": [{k: v[k] for k in ("id", "label", "gender", "model", "voice", "speaker") if k in v} for v in lang["voices"]]}
        for code, lang in catalog.LANGUAGES.items()]}
    (out / "catalog.json").write_text(json.dumps(cat, ensure_ascii=False, indent=1), encoding="utf-8")
    copy(ROOT / "CREDITS.md", out / "CREDITS.md")
    copy(ROOT / "LICENSE", out / "LICENSE")
    (out / ".nojekyll").write_text("", encoding="utf-8")

    total = sum(f.stat().st_size for f in out.rglob("*") if f.is_file() and ".git" not in f.parts)
    biggest = max((f for f in out.rglob("*") if f.is_file() and ".git" not in f.parts), key=lambda f: f.stat().st_size)
    print(f"site: {out}  {total / 1e6:.0f} MB, largest file {biggest.name} {biggest.stat().st_size / 1e6:.0f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
