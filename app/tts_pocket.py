"""Pocket TTS (Kyutai architecture) running on ONNX Runtime, used for Turkish.

The generation loop follows the reference runtime of KevinAHM/pocket-tts-onnx (CC-BY-4.0):
a text conditioner, a stateful FlowLM transformer ("main"), a flow-matching head ("flow")
and the streaming Mimi decoder. Text preparation uses the Turkish frontend of
witetech/pocket-tts-turkish (Apache-2.0, vendored in app/vendor).

Voices are stored as precomputed voice embeddings (``voices/<name>.npy``), so the Mimi
encoder is not needed at run time.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

import numpy as np
import onnxruntime as ort

from .vendor.pocket_tts_turkish import TextFrontend

SENTENCE_GAP_MS = 150
FADE_MS = 8.0
EOS_THRESHOLD = -4.0
TOKENS_PER_SECOND_ESTIMATE = 3.0
GEN_SECONDS_PADDING = 2.0
# respellings for words the Turkish model would read letter by letter or oddly
PRONUNCIATIONS = {"GubiAI Open": "Gubi Ey Ay Opın", "GubiAI": "Gubi Ey Ay", "AI": "Ey Ay", "llama.cpp": "lama si pi pi", "ChatGPT": "Çet Ci Pi Ti"}


def _np_dtype(name: str):
    return {"float32": np.float32, "float16": np.float16, "int64": np.int64, "bool": np.bool_}[name]


class PocketTTS:
    """One Pocket TTS bundle (one language) with its voices."""

    def __init__(self, bundle_dir: str | Path, temperature: float = 0.3, lsd_steps: int = 1, threads: int | None = None):
        self.dir = Path(bundle_dir)
        meta = json.loads((self.dir / "bundle.json").read_text(encoding="utf-8"))
        self.meta = meta
        self.sample_rate = int(meta["sample_rate"])
        self.latent_dim = int(meta["latent_dim"])
        self.conditioning_dim = int(meta["conditioning_dim"])
        self.frame_rate = float(meta["frame_rate"])
        self.pad_short = bool(meta.get("pad_with_spaces_for_short_inputs", False))
        self.remove_semicolons = bool(meta.get("remove_semicolons", False))
        self.frames_after_eos_meta = meta.get("model_recommended_frames_after_eos")
        self.insert_bos = bool(meta.get("insert_bos_before_voice", False))
        self.flow_manifest = meta["flow_lm_state_manifest"]
        self.mimi_manifest = meta["mimi_state_manifest"]
        self.temperature = temperature
        dt = 1.0 / lsd_steps
        self._st = [
            (np.array([[j * dt]], dtype=np.float32), np.array([[j * dt + dt]], dtype=np.float32)) for j in range(lsd_steps)
        ]
        self._dt = dt

        tok = self.dir / meta.get("tokenizer_file", "tokenizer.model")
        self.frontend = TextFrontend(tok, PRONUNCIATIONS)
        self.tokenizer = self.frontend._sp

        bos_file = meta.get("bos_before_voice_file")
        self.bos = np.load(self.dir / bos_file).astype(np.float32) if bos_file and (self.dir / bos_file).exists() else None

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = threads or min(os.cpu_count() or 4, 4)
        opts.inter_op_num_threads = 1
        opts.log_severity_level = 3
        prov = ["CPUExecutionProvider"]
        self.text_conditioner = ort.InferenceSession(str(self._file("text_conditioner")), opts, providers=prov)
        self.flow_main = ort.InferenceSession(str(self._file("flow_lm_main")), opts, providers=prov)
        self.flow_head = ort.InferenceSession(str(self._file("flow_lm_flow")), opts, providers=prov)
        self.decoder = ort.InferenceSession(str(self._file("mimi_decoder")), opts, providers=prov)

        self.voices = {p.stem: p for p in sorted((self.dir / "voices").glob("*.npy"))}
        self._voice_states: dict[str, dict[str, np.ndarray]] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ files / state
    def _file(self, stem: str) -> Path:
        for name in (f"{stem}_int8.onnx", f"{stem}.onnx"):
            if (self.dir / name).exists():
                return self.dir / name
        raise FileNotFoundError(f"{stem}.onnx missing in {self.dir}")

    def _init_state(self, manifest: list[dict]) -> dict[str, np.ndarray]:
        state = {}
        for e in manifest:
            dt = _np_dtype(e["dtype"])
            if e["fill"] == "nan":
                state[e["input_name"]] = np.full(e["shape"], np.nan, dtype=dt)
            elif e["fill"] == "ones":
                state[e["input_name"]] = np.ones(e["shape"], dtype=dt)
            else:
                state[e["input_name"]] = np.zeros(e["shape"], dtype=dt)
        return state

    @staticmethod
    def _update(state: dict, result: list, manifest: list[dict], offset: int) -> None:
        for e in manifest:
            state[e["input_name"]] = result[offset + e["index"]]

    def voice_state(self, voice: str) -> dict[str, np.ndarray]:
        if voice not in self._voice_states:
            if voice not in self.voices:
                raise ValueError(f"unknown voice {voice!r}; available: {', '.join(self.voices)}")
            emb = np.load(self.voices[voice]).astype(np.float32)
            while emb.ndim > 3:
                emb = emb.squeeze(0)
            if emb.ndim < 3:
                emb = emb.reshape(1, -1, emb.shape[-1])
            if self.insert_bos and self.bos is not None:
                emb = np.concatenate([self.bos.reshape(1, -1, emb.shape[-1]), emb], axis=1)
            state = self._init_state(self.flow_manifest)
            empty = np.zeros((1, 0, self.latent_dim), dtype=np.float32)
            res = self.flow_main.run(None, {"sequence": empty, "text_embeddings": emb, **state})
            self._update(state, res, self.flow_manifest, 2)
            self._voice_states[voice] = state
        return {k: v.copy() for k, v in self._voice_states[voice].items()}

    # ------------------------------------------------------------------ text
    def _prompt(self, text: str) -> tuple[str, int]:
        """Same preparation as pocket_tts.prepare_text_prompt."""
        text = text.strip().replace("\n", " ").replace("\r", " ").replace("  ", " ")
        if self.remove_semicolons:
            text = text.replace(";", ",")
        words = len(text.split())
        guess = 3 if words <= 4 else 1
        if not text[0].isupper():
            text = text[0].upper() + text[1:]
        if text[-1].isalnum():
            text += "."
        if self.pad_short and len(text.split()) < 5:
            text = " " * 8 + text
        return text, guess

    def prepare(self, text: str, emotion: str | None = None) -> list[str]:
        return self.frontend.prepare(text, emotion)

    # ------------------------------------------------------------------ synthesis
    def _sentence_latents(self, base: dict, sentence: str, rng: np.random.Generator) -> np.ndarray:
        prompt, guess = self._prompt(sentence)
        ids = np.array(self.tokenizer.Encode(prompt), dtype=np.int64).reshape(1, -1)
        frames_after_eos = self.frames_after_eos_meta or (guess + 2)
        state = {k: v.copy() for k, v in base.items()}
        emb = self.text_conditioner.run(None, {"token_ids": ids})[0]
        if emb.ndim == 2:
            emb = emb[None]
        empty_seq = np.zeros((1, 0, self.latent_dim), dtype=np.float32)
        empty_txt = np.zeros((1, 0, self.conditioning_dim), dtype=np.float32)
        res = self.flow_main.run(None, {"sequence": empty_seq, "text_embeddings": emb, **state})
        self._update(state, res, self.flow_manifest, 2)

        limit = int(np.ceil((ids.shape[1] / TOKENS_PER_SECOND_ESTIMATE + GEN_SECONDS_PADDING) * self.frame_rate))
        curr = np.full((1, 1, self.latent_dim), np.nan, dtype=np.float32)
        out, eos_step = [], None
        std = float(np.sqrt(self.temperature)) if self.temperature > 0 else 0.0
        for step in range(limit):
            res = self.flow_main.run(None, {"sequence": curr, "text_embeddings": empty_txt, **state})
            cond, eos = res[0], res[1]
            self._update(state, res, self.flow_manifest, 2)
            if eos_step is None and float(eos.reshape(-1)[0]) > EOS_THRESHOLD:
                eos_step = step
            if eos_step is not None and step >= eos_step + frames_after_eos:
                break
            x = (rng.normal(0.0, std, (1, self.latent_dim)) if std else np.zeros((1, self.latent_dim))).astype(np.float32)
            for s, t in self._st:
                x = x + self.flow_head.run(None, {"c": cond, "s": s, "t": t, "x": x})[0] * self._dt
            curr = x.reshape(1, 1, self.latent_dim)
            out.append(curr)
        if not out:
            return np.zeros((1, 0, self.latent_dim), dtype=np.float32)
        return np.concatenate(out, axis=1)

    def _decode(self, latents: np.ndarray, chunk: int = 15) -> np.ndarray:
        state = self._init_state(self.mimi_manifest)
        pieces = []
        for i in range(0, latents.shape[1], chunk):
            res = self.decoder.run(None, {"latent": latents[:, i : i + chunk, :], **state})
            pieces.append(res[0].reshape(-1))
            self._update(state, res, self.mimi_manifest, 1)
        return np.concatenate(pieces).astype(np.float32) if pieces else np.zeros(0, dtype=np.float32)

    def synthesize(self, text: str, voice: str, emotion: str | None = None, seed: int | None = None) -> np.ndarray:
        """Mono float32 audio at ``sample_rate`` (empty array if there is nothing to say)."""
        sentences = self.prepare(text, emotion)
        if not sentences:
            return np.zeros(0, dtype=np.float32)
        rng = np.random.default_rng(seed)
        with self._lock:
            base = self.voice_state(voice)
            parts = [self._decode(self._sentence_latents(base, s, rng)) for s in sentences]
        parts = [p for p in parts if p.size]
        return join_parts(parts, self.sample_rate)


def join_parts(parts: list[np.ndarray], sample_rate: int, gap_ms: float = SENTENCE_GAP_MS) -> np.ndarray:
    """Concatenate clips with short fades and a pause between them."""
    if not parts:
        return np.zeros(0, dtype=np.float32)
    fade = int(sample_rate * FADE_MS / 1000)
    gap = np.zeros(int(sample_rate * gap_ms / 1000), dtype=np.float32)
    out = []
    for i, part in enumerate(parts):
        part = part.astype(np.float32, copy=True)
        n = min(len(part), fade)
        if i > 0:
            part[:n] *= np.linspace(0.0, 1.0, n, dtype=np.float32)
            out.append(gap)
        if i < len(parts) - 1:
            part[len(part) - n :] *= np.linspace(1.0, 0.0, n, dtype=np.float32)
        out.append(part)
    return np.concatenate(out)
