"""Speech tests for every installed voice (skipped for voices that are not installed)."""

import io
import unittest
import wave
from pathlib import Path

import numpy as np

from app import catalog
from app.tts import TTSError, TTSManager, _time_stretch, to_wav

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = {
    "tr": "Merhaba, ben GubiAI Open. Saat 14:30'da 1.250 TL ödedim.",
    "en": "Hello, I am GubiAI Open.", "de": "Hallo, ich bin GubiAI Open.", "fr": "Bonjour, je suis GubiAI Open.",
    "es": "Hola, soy GubiAI Open.", "it": "Ciao, sono GubiAI Open.", "pt": "Olá, eu sou o GubiAI Open.",
    "nl": "Hallo, ik ben GubiAI Open.", "pl": "Cześć, jestem GubiAI Open.", "uk": "Привіт, я GubiAI Open.",
}


class HelperTests(unittest.TestCase):
    def test_to_wav_header(self):
        data = to_wav(np.zeros(2205, dtype=np.float32), 22050)
        with wave.open(io.BytesIO(data)) as w:
            self.assertEqual((w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()), (1, 2, 22050, 2205))

    def test_to_wav_clips(self):
        data = to_wav(np.array([2.0, -2.0], dtype=np.float32), 16000)
        with wave.open(io.BytesIO(data)) as w:
            pcm = np.frombuffer(w.readframes(2), dtype="<i2")
        self.assertEqual(list(pcm), [32767, -32767])

    def test_time_stretch_length(self):
        x = np.sin(np.linspace(0, 2000, 48000)).astype(np.float32)
        y = _time_stretch(x, 1.25)
        self.assertAlmostEqual(len(y) / len(x), 1 / 1.25, delta=0.05)


class VoiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tts = TTSManager(ROOT / "models")

    def test_unknown_voice(self):
        with self.assertRaises(TTSError):
            self.tts.synthesize("x", "zz-1")

    def test_empty_text_gives_silence(self):
        audio, _ = self.tts.synthesize("```\ncode only\n```", "en-1") if self.tts.voice_available("en-1") else (np.zeros(0), 0)
        self.assertEqual(audio.size, 0)

    def test_every_installed_voice(self):
        tested = 0
        for code, lang in catalog.LANGUAGES.items():
            for v in lang["voices"]:
                if not self.tts.voice_available(v["id"]):
                    continue
                with self.subTest(voice=v["id"]):
                    audio, sr = self.tts.synthesize(SAMPLE[code], v["id"], seed=1)
                    secs = len(audio) / sr
                    self.assertGreater(secs, 0.8, "too short")
                    self.assertLess(secs, 15.0, "too long (runaway generation?)")
                    self.assertTrue(np.isfinite(audio).all())
                    self.assertGreater(float(np.abs(audio).max()), 0.05, "silent")
                    tested += 1
        if tested == 0:
            self.skipTest("no voices installed")

    def test_speed_changes_duration(self):
        for vid in ("tr-1", "en-1"):
            if not self.tts.voice_available(vid):
                continue
            slow, sr = self.tts.synthesize("Bu bir hız testidir, lütfen dinleyin." if vid == "tr-1" else "This is a speed test.", vid, speed=0.8, seed=3)
            fast, _ = self.tts.synthesize("Bu bir hız testidir, lütfen dinleyin." if vid == "tr-1" else "This is a speed test.", vid, speed=1.4, seed=3)
            self.assertLess(len(fast), len(slow))


if __name__ == "__main__":
    unittest.main()
