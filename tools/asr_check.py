"""Intelligibility check for all 30 voices: synthesize test sentences, transcribe them with
Whisper (faster-whisper), report the character error rate (CER) per voice.

Runs silently (nothing is played). Needs the dev extra ``faster-whisper``.

    python tools/asr_check.py --models models --out runs/asr.json [--whisper small] [--voices tr-1 tr-2]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import catalog  # noqa: E402
from app.tts import TTSManager  # noqa: E402

SENTENCES = {
    "tr": ["Bugün hava çok güzel, parkta yürüyüş yapmak istiyorum.",
           "Yapay zekâ bilgisayarında internet olmadan çalışabilir."],
    "en": ["The weather is lovely today, so I want to take a walk in the park.",
           "This assistant runs on your own computer without the internet."],
    "de": ["Das Wetter ist heute schön, deshalb möchte ich im Park spazieren gehen.",
           "Dieser Assistent läuft ohne Internet auf deinem eigenen Computer."],
    "fr": ["Il fait très beau aujourd'hui, alors je veux me promener dans le parc.",
           "Cet assistant fonctionne sur ton ordinateur sans connexion Internet."],
    "es": ["Hoy hace muy buen tiempo, así que quiero dar un paseo por el parque.",
           "Este asistente funciona en tu propio ordenador sin conexión a internet."],
    "it": ["Oggi il tempo è bellissimo, quindi voglio fare una passeggiata nel parco.",
           "Questo assistente funziona sul tuo computer senza connessione a internet."],
    "pt": ["Hoje o tempo está ótimo, então quero dar uma caminhada no parque.",
           "Este assistente funciona no seu próprio computador sem internet."],
    "nl": ["Het is vandaag prachtig weer, dus ik wil een wandeling maken in het park.",
           "Deze assistent werkt op je eigen computer zonder internet."],
    "pl": ["Dzisiaj jest piękna pogoda, więc chcę pójść na spacer do parku.",
           "Ten asystent działa na twoim komputerze bez dostępu do internetu."],
    "uk": ["Сьогодні дуже гарна погода, тому я хочу прогулятися в парку.",
           "Цей асистент працює на твоєму комп'ютері без інтернету."],
}


def norm(text: str) -> str:
    text = unicodedata.normalize("NFC", text).casefold()
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def cer(ref: str, hyp: str) -> float:
    r, h = norm(ref), norm(hyp)
    if not r:
        return 0.0
    prev = list(range(len(h) + 1))
    for i, rc in enumerate(r, 1):
        cur = [i] + [0] * len(h)
        for j, hc in enumerate(h, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (rc != hc))
        prev = cur
    return prev[-1] / len(r)


def resample(audio: np.ndarray, sr: int, target: int = 16000) -> np.ndarray:
    if sr == target:
        return audio.astype(np.float32)
    n = int(round(len(audio) * target / sr))
    return np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio).astype(np.float32)


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--models", type=Path, default=ROOT / "models")
    p.add_argument("--out", type=Path, default=ROOT / "runs" / "asr.json")
    p.add_argument("--whisper", default="small")
    p.add_argument("--voices", nargs="*", default=None)
    p.add_argument("--save-wavs", type=Path, default=None)
    p.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    a = p.parse_args(argv)

    from faster_whisper import WhisperModel

    asr = None
    if a.device in ("auto", "cuda"):
        try:
            asr = WhisperModel(a.whisper, device="cuda", compute_type="float16")
        except Exception:
            asr = None
    if asr is None:
        asr = WhisperModel(a.whisper, device="cpu", compute_type="int8", cpu_threads=6)
    tts = TTSManager(a.models)
    results = {}
    for code, lang in catalog.LANGUAGES.items():
        for v in lang["voices"]:
            if a.voices and v["id"] not in a.voices:
                continue
            if not tts.voice_available(v["id"]):
                results[v["id"]] = {"error": "not installed"}
                print(v["id"], "not installed", flush=True)
                continue
            errs, rtf, outs = [], [], []
            for k, sent in enumerate(SENTENCES[code]):
                t0 = time.time()
                audio, sr = tts.synthesize(sent, v["id"], seed=1234)
                synth = time.time() - t0
                rtf.append(synth / max(len(audio) / sr, 1e-3))
                if a.save_wavs:
                    from app.tts import to_wav

                    a.save_wavs.mkdir(parents=True, exist_ok=True)
                    (a.save_wavs / f"{v['id']}_{k}.wav").write_bytes(to_wav(audio, sr))
                segs, _ = asr.transcribe(resample(audio, sr), language=code, beam_size=5, vad_filter=False)
                hyp = " ".join(s.text for s in segs).strip()
                errs.append(cer(sent, hyp))
                outs.append(hyp)
            results[v["id"]] = {"label": v["label"], "cer": round(float(np.mean(errs)), 3),
                                "rtf": round(float(np.mean(rtf)), 3), "heard": outs}
            print(f"{v['id']:5s} {v['label']:12s} CER={results[v['id']]['cer']:.3f} RTF={results[v['id']]['rtf']:.3f} | {outs[0]}",
                  flush=True)
    ok = [r["cer"] for r in results.values() if "cer" in r]
    summary = {"voices": len(ok), "mean_cer": round(float(np.mean(ok)), 3) if ok else None,
               "max_cer": round(float(np.max(ok)), 3) if ok else None, "whisper": a.whisper}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps({"summary": summary, "voices": results}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("summary", summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
