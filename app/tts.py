"""Text-to-speech manager: picks the engine for a voice, caches loaded models, returns WAV."""

from __future__ import annotations

import io
import threading
import wave
from pathlib import Path

import numpy as np

from . import catalog
from .textproc import speakable

MAX_CHARS = 1200  # one request = a few sentences; the UI sends sentence by sentence


class TTSError(Exception):
    pass


def to_wav(audio: np.ndarray, sample_rate: int) -> bytes:
    """Mono float32 [-1, 1] -> 16-bit PCM WAV bytes."""
    pcm = (np.clip(np.asarray(audio, dtype=np.float32).reshape(-1), -1.0, 1.0) * 32767.0).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(sample_rate))
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


class PiperModel:
    """Thin wrapper around piper-tts (onnxruntime + espeak-ng phonemes)."""

    def __init__(self, onnx_path: Path):
        from piper import PiperVoice  # imported lazily: heavy

        cfg = onnx_path.with_name(onnx_path.name + ".json")
        self.voice = PiperVoice.load(str(onnx_path), config_path=str(cfg), use_cuda=False)
        self.sample_rate = int(self.voice.config.sample_rate)
        self._lock = threading.Lock()

    def synthesize(self, text: str, speaker: int | None = None, length_scale: float | None = None) -> np.ndarray:
        from piper import SynthesisConfig

        cfg = SynthesisConfig(speaker_id=speaker, length_scale=length_scale)
        chunks = []
        with self._lock:
            for chunk in self.voice.synthesize(text, syn_config=cfg):
                chunks.append(chunk.audio_float_array.astype(np.float32))
        if not chunks:
            return np.zeros(0, dtype=np.float32)
        # small pause between sentences produced by piper
        gap = np.zeros(int(self.sample_rate * 0.12), dtype=np.float32)
        out = []
        for i, c in enumerate(chunks):
            if i:
                out.append(gap)
            out.append(c)
        return np.concatenate(out)


class TTSManager:
    def __init__(self, models_dir: Path):
        self.models_dir = Path(models_dir)
        self._models: dict[str, object] = {}
        self._lock = threading.Lock()

    # ---------------------------------------------------------------- availability
    def model_path(self, model: str) -> Path:
        if model.startswith("pocket-"):
            return self.models_dir / "tts" / model
        return self.models_dir / "tts" / "piper" / f"{model}.onnx"

    def voice_available(self, voice_id: str) -> bool:
        _, v = catalog.voice_by_id(voice_id)
        if not v:
            return False
        p = self.model_path(v["model"])
        if v["model"].startswith("pocket-"):
            return (p / "bundle.json").exists() and (p / "voices" / f"{v['voice']}.npy").exists()
        return p.exists() and p.with_name(p.name + ".json").exists()

    def status(self) -> dict[str, bool]:
        return {v["id"]: self.voice_available(v["id"]) for lang in catalog.LANGUAGES.values() for v in lang["voices"]}

    # ---------------------------------------------------------------- loading
    def _get(self, model: str):
        with self._lock:
            m = self._models.get(model)
            if m is None:
                path = self.model_path(model)
                if model.startswith("pocket-"):
                    from .tts_pocket import PocketTTS

                    m = PocketTTS(path)
                else:
                    m = PiperModel(path)
                self._models[model] = m
            return m

    # ---------------------------------------------------------------- synthesis
    def synthesize(self, text: str, voice_id: str, speed: float = 1.0, emotion: str | None = None,
                   seed: int | None = None) -> tuple[np.ndarray, int]:
        lang, v = catalog.voice_by_id(voice_id)
        if not v:
            raise TTSError(f"unknown voice: {voice_id}")
        if not self.voice_available(voice_id):
            raise TTSError(f"voice model not installed: {voice_id} (run setup)")
        clean = speakable(text)[:MAX_CHARS].strip()
        if not clean:
            return np.zeros(0, dtype=np.float32), 22050
        model = self._get(v["model"])
        speed = min(max(float(speed or 1.0), 0.5), 2.0)
        if v["model"].startswith("pocket-"):
            audio = model.synthesize(clean, v["voice"], emotion=emotion, seed=seed)
            if abs(speed - 1.0) > 0.02 and audio.size:
                audio = _time_stretch(audio, speed)
            return audio, model.sample_rate
        audio = model.synthesize(clean, speaker=v.get("speaker"), length_scale=1.0 / speed)
        return audio, model.sample_rate

    def wav(self, text: str, voice_id: str, **kw) -> bytes:
        audio, sr = self.synthesize(text, voice_id, **kw)
        return to_wav(audio, sr)

    def warmup(self, voice_id: str) -> None:
        _, v = catalog.voice_by_id(voice_id)
        if v and self.voice_available(voice_id):
            m = self._get(v["model"])
            if v["model"].startswith("pocket-"):
                m.voice_state(v["voice"])


def _time_stretch(audio: np.ndarray, rate: float, frame: int = 1024, hop: int = 256) -> np.ndarray:
    """Simple overlap-add time stretch (keeps pitch) for engines without a speed control."""
    if audio.size < frame * 2:
        return audio
    win = np.hanning(frame).astype(np.float32)
    hop_out = hop
    hop_in = int(round(hop * rate))
    n_frames = (len(audio) - frame) // hop_in + 1
    out = np.zeros(n_frames * hop_out + frame, dtype=np.float32)
    norm = np.zeros_like(out)
    for i in range(n_frames):
        a = audio[i * hop_in : i * hop_in + frame]
        if len(a) < frame:
            break
        out[i * hop_out : i * hop_out + frame] += a * win
        norm[i * hop_out : i * hop_out + frame] += win
    norm[norm < 1e-3] = 1.0
    return out / norm
