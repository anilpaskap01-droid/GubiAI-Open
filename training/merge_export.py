"""Merge the LoRA adapter into the base model and export GGUF files for llama.cpp.

    python training/merge_export.py --base <hf-base> --adapter runs/gubiai-lora/final --out runs/merged \
        --llama-src <llama.cpp source dir> --llama-bin <dir with llama-quantize.exe> --quants Q3_K_M IQ4_XS

Steps: bf16 merge on CPU -> save HF safetensors -> convert_hf_to_gguf.py (bf16 GGUF) ->
llama-quantize to each requested type (optionally with an importance matrix).
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str], env=None) -> None:
    print(">>", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], check=True, env=env)


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--base", required=True)
    p.add_argument("--adapter", required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--llama-src", type=Path, required=True)
    p.add_argument("--llama-bin", type=Path, required=True)
    p.add_argument("--name", default="gubiai-open-4b")
    p.add_argument("--quants", nargs="+", default=["Q3_K_M"])
    p.add_argument("--imatrix-text", type=Path, default=None, help="calibration text for an importance matrix")
    p.add_argument("--skip-merge", action="store_true")
    a = p.parse_args(argv)

    merged = a.out / "hf"
    if not a.skip_merge:
        import torch
        from peft import PeftModel
        from transformers import AutoModelForCausalLM, AutoTokenizer

        print("loading base (bf16, CPU)...", flush=True)
        model = AutoModelForCausalLM.from_pretrained(a.base, dtype=torch.bfloat16, device_map={"": "cpu"},
                                                     low_cpu_mem_usage=True)
        model = PeftModel.from_pretrained(model, a.adapter)
        model = model.merge_and_unload()
        merged.mkdir(parents=True, exist_ok=True)
        model.save_pretrained(str(merged), safe_serialization=True, max_shard_size="2GB")
        AutoTokenizer.from_pretrained(a.base).save_pretrained(str(merged))
        for extra in ("generation_config.json", "LICENSE"):
            src = Path(a.base) / extra
            if src.exists():
                shutil.copy(src, merged / extra)
        del model

    env = dict(os.environ)
    env["PYTHONPATH"] = str(a.llama_src / "gguf-py") + os.pathsep + env.get("PYTHONPATH", "")
    f16 = a.out / f"{a.name}-BF16.gguf"
    if not f16.exists():
        run([sys.executable, a.llama_src / "convert_hf_to_gguf.py", merged, "--outtype", "bf16", "--outfile", f16,
             "--model-name", "GubiAI Open 4B"], env)

    exe = ".exe" if os.name == "nt" else ""
    imatrix = None
    if a.imatrix_text:
        imatrix = a.out / "imatrix.gguf"
        if not imatrix.exists():
            run([a.llama_bin / f"llama-imatrix{exe}", "-m", f16, "-f", a.imatrix_text, "-o", imatrix, "-c", "512",
                 "-ngl", "99", "--chunks", "200"])
    for q in a.quants:
        out = a.out / f"{a.name}-{q}.gguf"
        cmd = [a.llama_bin / f"llama-quantize{exe}"]
        if imatrix:
            cmd += ["--imatrix", imatrix]
        cmd += [f16, out, q]
        run(cmd)
        print(f"{out.name}: {out.stat().st_size / 1e9:.2f} GB", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
