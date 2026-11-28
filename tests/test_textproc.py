import unittest

from app.textproc import speakable, split_sentences, strip_emoji


class SpeakableTests(unittest.TestCase):
    def test_plain_text_unchanged(self):
        self.assertEqual(speakable("Merhaba dünya."), "Merhaba dünya.")

    def test_markdown_removed(self):
        src = "# Başlık\n\n**Kalın** ve *eğik* yazı. [bağlantı](https://example.com) `kod`"
        out = speakable(src)
        self.assertNotIn("*", out)
        self.assertNotIn("#", out)
        self.assertNotIn("http", out)
        self.assertIn("Kalın ve eğik yazı.", out)
        self.assertIn("bağlantı", out)
        self.assertIn("kod", out)

    def test_code_blocks_skipped(self):
        out = speakable("Şöyle yaz:\n```python\nprint('x')\n```\nBitti.")
        self.assertNotIn("print", out)
        self.assertIn("Bitti.", out)

    def test_unclosed_code_block_skipped(self):
        self.assertEqual(speakable("Örnek:\n```js\nconsole.log(1)"), "Örnek:")

    def test_lists_become_sentences(self):
        out = speakable("Malzemeler:\n- un\n- şeker\n1. karıştır")
        self.assertEqual(out, "Malzemeler: un. şeker. karıştır.")

    def test_emoji_removed(self):
        self.assertEqual(strip_emoji("Harika 🎉👍 iş"), "Harika  iş")
        self.assertEqual(speakable("Harika 🎉 iş!"), "Harika iş!")

    def test_think_block_removed(self):
        self.assertEqual(speakable("<think>gizli</think>Cevap burada."), "Cevap burada.")

    def test_table(self):
        out = speakable("| a | b |\n|---|---|\n| 1 | 2 |")
        self.assertNotIn("|", out)
        self.assertNotIn("---", out)

    def test_empty(self):
        self.assertEqual(speakable(""), "")
        self.assertEqual(speakable("```\nonly code\n```"), "")


class SplitTests(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(split_sentences("Bir. İki! Üç? Dört"), ["Bir.", "İki!", "Üç?", "Dört"])

    def test_decimal_not_split(self):
        self.assertEqual(split_sentences("Pi 3.14 civarı. Tamam."), ["Pi 3.14 civarı.", "Tamam."])

    def test_long_sentence_cut(self):
        s = ("kelime " * 80).strip() + "."
        parts = split_sentences(s, max_chars=100)
        self.assertTrue(all(len(p) <= 101 for p in parts))
        self.assertEqual(" ".join(parts).split(), s.split())

    def test_cjk_and_ellipsis(self):
        self.assertEqual(split_sentences("Hmm… Tamam."), ["Hmm…", "Tamam."])

    def test_punctuation_only_dropped(self):
        self.assertEqual(split_sentences("... !!"), [])


if __name__ == "__main__":
    unittest.main()
