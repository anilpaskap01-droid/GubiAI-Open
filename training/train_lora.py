"""QLoRA fine-tuning of the chat model (default: Qwen3-4B-Instruct-2507, Apache-2.0).

* 4-bit NF4 base weights (bitsandbytes), LoRA adapters on every linear layer.
* Loss only on the assistant answer (system and user tokens are masked).
* Fixed number of optimizer steps (default 10,000), cosine schedule with warm-up.
* Logs to <out>/log.jsonl, evaluates held-out loss, saves resumable checkpoints.

    python training/train_lora.py --base <hf-folder> --data data/train.jsonl --eval data/eval.jsonl \
        --out runs/gubiai-lora --steps 10000
"""

from __future__ import annotations

import argparse
import json
import math
import random
import signal
import sys
import time
from pathlib import Path

import torch


def chat_ids(tok, messages, add_generation_prompt: bool) -> list[int]:
    out = tok.apply_chat_template(messages, tokenize=True, add_generation_prompt=add_generation_prompt)
    if hasattr(out, "keys") and "input_ids" in out:
        out = out["input_ids"]
    if out and isinstance(out[0], list):
        out = out[0]
    return list(out)


def encode(tok, messages: list[dict], max_len: int) -> tuple[list[int], list[int]] | None:
    prompt = chat_ids(tok, messages[:-1], add_generation_prompt=True)
    full = chat_ids(tok, messages, add_generation_prompt=False)
    if full[: len(prompt)] != prompt:
        return None
    labels = [-100] * len(prompt) + full[len(prompt):]
    if len(full) > max_len:
        if len(prompt) >= max_len - 16:
            return None
        full, labels = full[:max_len], labels[:max_len]
    return full, labels


def load_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def lr_at(step: int, total: int, warmup: int, peak: float, floor: float = 0.1) -> float:
    if step < warmup:
        return peak * (step + 1) / warmup
    prog = (step - warmup) / max(1, total - warmup)
    return peak * (floor + (1 - floor) * 0.5 * (1 + math.cos(math.pi * min(1.0, prog))))


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--base", required=True)
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--eval", type=Path, default=None)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--steps", type=int, default=10000)
    p.add_argument("--accum", type=int, default=1, help="examples per optimizer step")
    p.add_argument("--lr", type=float, default=1e-4)
    p.add_argument("--warmup", type=int, default=300)
    p.add_argument("--max-len", type=int, default=1024)
    p.add_argument("--rank", type=int, default=16)
    p.add_argument("--alpha", type=int, default=32)
    p.add_argument("--dropout", type=float, default=0.05)
    p.add_argument("--log-every", type=int, default=25)
    p.add_argument("--eval-every", type=int, default=1000)
    p.add_argument("--save-every", type=int, default=1000)
    p.add_argument("--eval-n", type=int, default=200)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--bench", type=int, default=0, help="only run N steps and report speed")
    a = p.parse_args(argv)

    from peft import LoraConfig, PeftModel, get_peft_model, prepare_model_for_kbit_training
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    random.seed(a.seed)
    torch.manual_seed(a.seed)
    a.out.mkdir(parents=True, exist_ok=True)
    log_f = (a.out / "log.jsonl").open("a", encoding="utf-8")

    def log(obj):
        obj["time"] = time.strftime("%Y-%m-%d %H:%M:%S")
        line = json.dumps(obj, ensure_ascii=False)
        print(line, flush=True)
        log_f.write(line + "\n")
        log_f.flush()

    tok = AutoTokenizer.from_pretrained(a.base)
    if tok.pad_token_id is None:
        tok.pad_token = tok.eos_token

    rows = load_jsonl(a.data)
    data = [e for e in (encode(tok, r["messages"], a.max_len) for r in rows) if e]
    eval_data = []
    if a.eval and a.eval.exists():
        ev_rows = load_jsonl(a.eval)[: a.eval_n]
        eval_data = [e for e in (encode(tok, r["messages"], a.max_len) for r in ev_rows) if e]
    n_tok = sum(len(x[0]) for x in data)
    log({"event": "data", "train_examples": len(data), "eval_examples": len(eval_data), "train_tokens": n_tok,
         "examples_needed": a.steps * a.accum})

    bnb = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
                             bnb_4bit_compute_dtype=torch.bfloat16)
    model = AutoModelForCausalLM.from_pretrained(a.base, quantization_config=bnb, dtype=torch.bfloat16,
                                                 device_map={"": 0}, attn_implementation="sdpa")
    model.config.use_cache = False
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True,
                                            gradient_checkpointing_kwargs={"use_reentrant": False})

    ckpt = a.out / "checkpoint"
    start_step = 0
    if (ckpt / "adapter_config.json").exists() and not a.bench:
        model = PeftModel.from_pretrained(model, str(ckpt), is_trainable=True)
        meta = json.loads((ckpt / "trainer_state.json").read_text())
        start_step = int(meta["step"])
        log({"event": "resume", "step": start_step})
    else:
        cfg = LoraConfig(r=a.rank, lora_alpha=a.alpha, lora_dropout=a.dropout, bias="none", task_type="CAUSAL_LM",
                         target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"])
        model = get_peft_model(model, cfg)
    trainable = [p_ for p_ in model.parameters() if p_.requires_grad]
    log({"event": "model", "trainable_params": sum(p_.numel() for p_ in trainable),
         "gpu": torch.cuda.get_device_name(0), "vram_gb": round(torch.cuda.memory_allocated() / 1e9, 2)})

    opt = torch.optim.AdamW(trainable, lr=a.lr, weight_decay=0.0, betas=(0.9, 0.99))
    if start_step and (ckpt / "optimizer.pt").exists():
        opt.load_state_dict(torch.load(ckpt / "optimizer.pt", map_location="cuda"))

    # deterministic epoch order, reproducible after resume
    order: list[int] = []
    epoch = 0
    while len(order) < (a.steps + 1) * a.accum:
        idx = list(range(len(data)))
        random.Random(a.seed + epoch).shuffle(idx)
        order += idx
        epoch += 1

    stop = {"flag": False}

    def on_signal(*_):
        stop["flag"] = True

    signal.signal(signal.SIGINT, on_signal)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, on_signal)

    def save(step: int, tag: str = "checkpoint"):
        d = a.out / tag
        model.save_pretrained(str(d))
        torch.save(opt.state_dict(), d / "optimizer.pt") if tag == "checkpoint" else None
        (d / "trainer_state.json").write_text(json.dumps({"step": step}))

    @torch.no_grad()
    def evaluate() -> float:
        model.eval()
        tot, cnt = 0.0, 0
        for ids, labels in eval_data:
            x = torch.tensor([ids], device="cuda")
            y = torch.tensor([labels], device="cuda")
            with torch.autocast("cuda", dtype=torch.bfloat16):
                loss = model(input_ids=x, labels=y).loss
            n = sum(1 for v in labels[1:] if v != -100)
            tot += loss.item() * n
            cnt += n
        model.train()
        return tot / max(cnt, 1)

    if eval_data and start_step == 0 and not a.bench:
        log({"event": "eval", "step": 0, "eval_loss": round(evaluate(), 4)})

    best = {"loss": float("inf")}
    model.train()
    total_steps = a.bench or a.steps
    t0 = time.time()
    run_loss, run_n, run_tok = 0.0, 0, 0
    step = start_step
    while step < total_steps and not stop["flag"]:
        lr = lr_at(step, a.steps, a.warmup, a.lr)
        for g in opt.param_groups:
            g["lr"] = lr
        for k in range(a.accum):
            ids, labels = data[order[step * a.accum + k]]
            x = torch.tensor([ids], device="cuda")
            y = torch.tensor([labels], device="cuda")
            with torch.autocast("cuda", dtype=torch.bfloat16):
                loss = model(input_ids=x, labels=y).loss / a.accum
            loss.backward()
            run_loss += loss.item()
            run_tok += len(ids)
        torch.nn.utils.clip_grad_norm_(trainable, 1.0)
        opt.step()
        opt.zero_grad(set_to_none=True)
        step += 1
        run_n += 1
        if step % a.log_every == 0 or step == total_steps:
            el = time.time() - t0
            done = step - start_step
            eta = el / done * (total_steps - step)
            log({"event": "train", "step": step, "loss": round(run_loss / run_n, 4), "lr": round(lr, 7),
                 "tok_per_s": round(run_tok / el, 1), "sec_per_step": round(el / done, 3),
                 "eta_min": round(eta / 60, 1), "vram_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2)})
            run_loss, run_n = 0.0, 0
        if not a.bench:
            if eval_data and step % a.eval_every == 0:
                ev = evaluate()
                log({"event": "eval", "step": step, "eval_loss": round(ev, 4)})
                if ev < best["loss"]:
                    best["loss"] = ev
                    save(step, "best")
                    log({"event": "best", "step": step, "eval_loss": round(ev, 4)})
            if step % a.save_every == 0:
                save(step)
    if not a.bench:
        save(step)
        if step >= a.steps:
            save(step, "final")
            if eval_data:
                log({"event": "eval", "step": step, "eval_loss": round(evaluate(), 4)})
        log({"event": "stopped" if stop["flag"] else "finished", "step": step,
             "hours": round((time.time() - t0) / 3600, 2)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
