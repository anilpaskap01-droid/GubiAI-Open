import unittest

from app import catalog
from training.identity import IDENTITY, identity_examples


class CatalogTests(unittest.TestCase):
    def test_ten_languages_turkish_default(self):
        self.assertEqual(len(catalog.LANGUAGES), 10)
        self.assertIn("tr", catalog.LANGUAGES)
        self.assertEqual(catalog.DEFAULT_LANGUAGE, "tr")

    def test_three_unique_voices_per_language(self):
        ids = []
        for code, lang in catalog.LANGUAGES.items():
            self.assertEqual(len(lang["voices"]), 3, code)
            keys = {(v["model"], v.get("speaker"), v.get("voice")) for v in lang["voices"]}
            self.assertEqual(len(keys), 3, f"{code}: voices must be distinct")
            ids += [v["id"] for v in lang["voices"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_piper_voices_have_licensed_source(self):
        for lang in catalog.LANGUAGES.values():
            for v in lang["voices"]:
                if lang["engine"] == "piper":
                    self.assertIn(v["model"], catalog.PIPER_SOURCES)
                    lic = catalog.PIPER_SOURCES[v["model"]]["license"].lower()
                    self.assertNotIn("nc", lic.replace("non", "").split())  # no non-commercial voices

    def test_system_prompts_mention_name(self):
        for code, lang in catalog.LANGUAGES.items():
            self.assertIn("GubiAI Open", lang["system"], code)

    def test_public_catalog_has_no_prompts(self):
        pub = catalog.public_catalog()
        self.assertEqual(len(pub["languages"]), 10)
        self.assertNotIn("system", str(pub))

    def test_voice_lookup(self):
        self.assertEqual(catalog.voice_by_id("tr-2")[0], "tr")
        self.assertEqual(catalog.voice_by_id("nope"), (None, None))


class IdentityTests(unittest.TestCase):
    def test_same_intents_everywhere(self):
        self.assertEqual(set(IDENTITY), set(catalog.LANGUAGES))
        intents = set(IDENTITY["tr"])
        for code, data in IDENTITY.items():
            self.assertEqual(set(data), intents, code)

    def test_examples(self):
        ex = identity_examples()
        self.assertGreater(len(ex), 200)
        self.assertTrue(all("GubiAI" in e["response"] or e["intent"] not in ("who", "notgpt", "hello") for e in ex))


if __name__ == "__main__":
    unittest.main()
