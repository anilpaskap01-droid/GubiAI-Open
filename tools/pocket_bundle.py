"""Build the app's Pocket TTS bundle from an ONNX export.

Takes the folder written by lomotron/pocket-tts-onnx-export (fp32 + int8 ONNX files,
bundle.json, tokenizer.model, bos_before_voice.npy), encodes the chosen reference voices
with ``mimi_encoder.onnx`` into ``voices/<name>.npy`` and copies only what the app needs:

    text_conditioner.onnx, flow_lm_main_int8.onnx, flow_lm_flow_int8.onnx,
    mimi_decoder_int8.onnx, tokenizer.model, bundle.json, bos_before_voice.npy, voices/*.npy

    python tools/pocket_bundle.py --export <export dir> --voices <dir with wavs> \
        --pick female_2 male_1 male_2 --out models/tts/pocket-tr
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import wave
from pathlib import Path

import numpy as np
import onnxruntime as ort

KEEP = ["text_conditioner.onnx", "flow_lm_main_int8.onnx", "flow_lm_flow_int8.onnx", "mimi_decoder_int8.onnx",
        "tokenizer.model", "bundle.json", "bos_before_voice.npy"]


def read_wav(path: Path, sample_rate: int) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        if w.getframerate() != sample_rate or w.getsampwidth() != 2:
            raise SystemExit(f"{path.name}: need 16-bit {sample_rate} Hz WAV")
        audio = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768.0
        if w.getnchannels() > 1:
            audio = audio.reshape(-1, w.getnchannels()).mean(axis=1)
    return audio.reshape(1, 1, -1)


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--export", type=Path, required=True)
    p.add_argument("--voices", type=Path, required=True)
    p.add_argument("--pick", nargs="+", required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)

    meta = json.loads((a.export / "bundle.json").read_text(encoding="utf-8"))
    sr = int(meta["sample_rate"])
    enc = ort.InferenceSession(str(a.export / "mimi_encoder.onnx"), providers=["CPUExecutionProvider"])
    (a.out / "voices").mkdir(parents=True, exist_ok=True)
    for name in KEEP:
        src = a.export / name
        if not src.exists():
            alt = a.export / name.replace("_int8", "")
            if not alt.exists():
                raise SystemExit(f"missing {name} in {a.export}")
            src = alt
        shutil.copy(src, a.out / name)
    for name in a.pick:
        audio = read_wav(a.voices / f"{name}.wav", sr)
        emb = enc.run(None, {"audio": audio})[0].astype(np.float32)
        while emb.ndim > 3:
            emb = emb.squeeze(0)
        np.save(a.out / "voices" / f"{name}.npy", emb)
        print(f"{name}: embedding {emb.shape}")
    total = sum(f.stat().st_size for f in a.out.rglob("*") if f.is_file())
    print(f"bundle: {a.out} ({total / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
