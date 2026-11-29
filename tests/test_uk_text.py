import json
import unittest
from pathlib import Path

from app.uk_text import number_to_words, prepare_uk, transliterate

ROOT = Path(__file__).resolve().parents[1]


class NumberTests(unittest.TestCase):
    def test_small(self):
        self.assertEqual(number_to_words(0), "нуль")
        self.assertEqual(number_to_words(7), "сім")
        self.assertEqual(number_to_words(15), "п'ятнадцять")
        self.assertEqual(number_to_words(42), "сорок два")
        self.assertEqual(number_to_words(100), "сто")
        self.assertEqual(number_to_words(219), "двісті дев'ятнадцять")

    def test_thousands_agree(self):
        self.assertEqual(number_to_words(1000), "одна тисяча")
        self.assertEqual(number_to_words(2000), "дві тисячі")
        self.assertEqual(number_to_words(5000), "п'ять тисяч")
        self.assertEqual(number_to_words(11000), "одинадцять тисяч")
        self.assertEqual(number_to_words(2026), "дві тисячі двадцять шість")
        self.assertEqual(number_to_words(1_250_000), "один мільйон двісті п'ятдесят тисяч")

    def test_negative(self):
        self.assertEqual(number_to_words(-3), "мінус три")


class PrepareTests(unittest.TestCase):
    def test_brand_and_latin(self):
        self.assertEqual(transliterate("GubiAI"), "ґубі ей ай")
        self.assertEqual(transliterate("Shevchenko"), "шевченко")

    def test_prepare(self):
        out = prepare_uk("У 2026 році GubiAI Open має 10 мов і 3,5 голосу — 100%!")
        self.assertNotRegex(out, r"[0-9A-Za-z]")
        self.assertIn("дві тисячі двадцять шість", out)
        self.assertIn("три кома п'ять", out)
        self.assertIn("ґубі ей ай оупен", out.lower())

    def test_output_fits_voice_alphabet(self):
        cfg = ROOT / "models" / "tts" / "piper" / "uk_UA-ukrainian_tts-medium.onnx.json"
        if not cfg.exists():
            self.skipTest("Ukrainian voice not installed")
        alphabet = set(json.loads(cfg.read_text(encoding="utf-8"))["phoneme_id_map"])
        text = prepare_uk("Привіт! Я GubiAI Open, версія 1.0, працюю з 2026 року; email: test@example.com").lower()
        missing = {ch for ch in text if ch not in alphabet}
        self.assertLessEqual(missing, {"@"}, missing)


if __name__ == "__main__":
    unittest.main()
