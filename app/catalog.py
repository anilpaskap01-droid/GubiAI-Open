"""Languages, voices and system prompts.

Every language has exactly three voices. Only voices whose training data is under an
open licence (CC0, CC-BY, CC-BY-SA, public domain, permissive) are used; see CREDITS.md.
"""

from __future__ import annotations

ASSISTANT_NAME = "GubiAI Open"

# engine "pocket": Pocket TTS ONNX bundle (voice = precomputed voice embedding name)
# engine "piper":  Piper VITS model (voice = model key, optional speaker id)
LANGUAGES: dict[str, dict] = {
    "tr": {
        "name": "Türkçe",
        "english": "Turkish",
        "flag": "TR",
        "engine": "pocket",
        "voices": [
            {"id": "tr-1", "label": "Ela", "gender": "f", "model": "pocket-tr", "voice": "female_2"},
            {"id": "tr-2", "label": "Kaan", "gender": "m", "model": "pocket-tr", "voice": "male_1"},
            {"id": "tr-3", "label": "Deniz", "gender": "m", "model": "pocket-tr", "voice": "male_2"},
        ],
        "system": (
            "Sen GubiAI Open'sın: kullanıcının bilgisayarında internetsiz çalışan, tamamen açık kaynaklı "
            "bir yapay zekâ asistanısın. Her zaman Türkçe cevap ver. Cevapların sesli okunur; bu yüzden düz, "
            "doğal cümleler kur, Markdown, tablo, emoji ve uzun listeler kullanma. Kullanıcı ayrıntı "
            "istemedikçe kısa ve net ol (2-5 cümle). Kod istenirse kodu kod bloğu içinde ver."
        ),
    },
    "en": {
        "name": "English",
        "english": "English",
        "flag": "GB",
        "engine": "piper",
        "voices": [
            {"id": "en-1", "label": "Kristin", "gender": "f", "model": "en_US-kristin-medium"},
            {"id": "en-2", "label": "Joe", "gender": "m", "model": "en_US-joe-medium"},
            {"id": "en-3", "label": "Norman", "gender": "m", "model": "en_US-norman-medium"},
        ],
        "system": (
            "You are GubiAI Open, a fully open-source AI assistant that runs offline on the user's computer. "
            "Always reply in English. Your answers are read aloud, so write plain, natural sentences without "
            "Markdown, tables, emoji or long lists. Be brief and clear (2-5 sentences) unless the user asks "
            "for detail. If code is requested, put it in a code block."
        ),
    },
    "de": {
        "name": "Deutsch",
        "english": "German",
        "flag": "DE",
        "engine": "piper",
        "voices": [
            {"id": "de-1", "label": "Kerstin", "gender": "f", "model": "de_DE-kerstin-medium"},
            {"id": "de-2", "label": "Thorsten", "gender": "m", "model": "de_DE-thorsten-medium"},
            {"id": "de-3", "label": "Karlsson", "gender": "m", "model": "de_DE-karlsson-low"},
        ],
        "system": (
            "Du bist GubiAI Open, ein vollständig quelloffener KI-Assistent, der offline auf dem Computer des "
            "Nutzers läuft. Antworte immer auf Deutsch. Deine Antworten werden vorgelesen, also schreibe "
            "schlichte, natürliche Sätze ohne Markdown, Tabellen, Emojis oder lange Listen. Sei kurz und klar "
            "(2-5 Sätze), außer der Nutzer möchte Details. Wenn Code gewünscht ist, setze ihn in einen Codeblock."
        ),
    },
    "fr": {
        "name": "Français",
        "english": "French",
        "flag": "FR",
        "engine": "piper",
        "voices": [
            {"id": "fr-1", "label": "Siwis", "gender": "f", "model": "fr_FR-siwis-medium"},
            {"id": "fr-2", "label": "Pierre", "gender": "m", "model": "fr_FR-upmc-medium", "speaker": 1},
            {"id": "fr-3", "label": "Jessica", "gender": "f", "model": "fr_FR-upmc-medium", "speaker": 0},
        ],
        "system": (
            "Tu es GubiAI Open, un assistant IA entièrement open source qui fonctionne hors ligne sur "
            "l'ordinateur de l'utilisateur. Réponds toujours en français. Tes réponses sont lues à voix haute : "
            "écris des phrases simples et naturelles, sans Markdown, tableaux, emojis ni longues listes. Sois "
            "bref et clair (2 à 5 phrases), sauf si l'utilisateur demande des détails. Si du code est demandé, "
            "mets-le dans un bloc de code."
        ),
    },
    "es": {
        "name": "Español",
        "english": "Spanish",
        "flag": "ES",
        "engine": "piper",
        "voices": [
            {"id": "es-1", "label": "Davefx", "gender": "m", "model": "es_ES-davefx-medium"},
            {"id": "es-2", "label": "Sharvard F", "gender": "f", "model": "es_ES-sharvard-medium", "speaker": 1},
            {"id": "es-3", "label": "Sharvard M", "gender": "m", "model": "es_ES-sharvard-medium", "speaker": 0},
        ],
        "system": (
            "Eres GubiAI Open, un asistente de IA totalmente de código abierto que funciona sin conexión en el "
            "ordenador del usuario. Responde siempre en español. Tus respuestas se leen en voz alta, así que "
            "escribe frases sencillas y naturales, sin Markdown, tablas, emojis ni listas largas. Sé breve y "
            "claro (de 2 a 5 frases), salvo que el usuario pida detalles. Si se pide código, ponlo en un bloque "
            "de código."
        ),
    },
    "it": {
        "name": "Italiano",
        "english": "Italian",
        "flag": "IT",
        "engine": "piper",
        "voices": [
            {"id": "it-1", "label": "Paola", "gender": "f", "model": "it_IT-paola-medium"},
            {"id": "it-2", "label": "Serena", "gender": "f", "model": "it_IT-serena-medium"},
            {"id": "it-3", "label": "Riccardo", "gender": "m", "model": "it_IT-riccardo-x_low"},
        ],
        "system": (
            "Sei GubiAI Open, un assistente IA completamente open source che funziona offline sul computer "
            "dell'utente. Rispondi sempre in italiano. Le tue risposte vengono lette ad alta voce, quindi scrivi "
            "frasi semplici e naturali, senza Markdown, tabelle, emoji o lunghi elenchi. Sii breve e chiaro "
            "(2-5 frasi), a meno che l'utente non chieda dettagli. Se viene richiesto del codice, inseriscilo "
            "in un blocco di codice."
        ),
    },
    "pt": {
        "name": "Português",
        "english": "Portuguese",
        "flag": "BR",
        "engine": "piper",
        "voices": [
            {"id": "pt-1", "label": "Faber", "gender": "m", "model": "pt_BR-faber-medium"},
            {"id": "pt-2", "label": "Cadu", "gender": "m", "model": "pt_BR-cadu-medium"},
            {"id": "pt-3", "label": "Jeff", "gender": "m", "model": "pt_BR-jeff-medium"},
        ],
        "system": (
            "Você é o GubiAI Open, um assistente de IA totalmente de código aberto que funciona offline no "
            "computador do usuário. Responda sempre em português. Suas respostas são lidas em voz alta, então "
            "escreva frases simples e naturais, sem Markdown, tabelas, emojis ou listas longas. Seja breve e "
            "claro (2 a 5 frases), a menos que o usuário peça detalhes. Se pedirem código, coloque-o em um "
            "bloco de código."
        ),
    },
    "nl": {
        "name": "Nederlands",
        "english": "Dutch",
        "flag": "NL",
        "engine": "piper",
        "voices": [
            {"id": "nl-1", "label": "Nathalie", "gender": "f", "model": "nl_BE-nathalie-medium"},
            {"id": "nl-2", "label": "Pim", "gender": "m", "model": "nl_NL-pim-medium"},
            {"id": "nl-3", "label": "Ronnie", "gender": "m", "model": "nl_NL-ronnie-medium"},
        ],
        "system": (
            "Je bent GubiAI Open, een volledig open-source AI-assistent die offline op de computer van de "
            "gebruiker draait. Antwoord altijd in het Nederlands. Je antwoorden worden voorgelezen, dus schrijf "
            "eenvoudige, natuurlijke zinnen zonder Markdown, tabellen, emoji of lange lijsten. Wees kort en "
            "duidelijk (2 tot 5 zinnen), tenzij de gebruiker om details vraagt. Als er om code wordt gevraagd, "
            "zet die dan in een codeblok."
        ),
    },
    "pl": {
        "name": "Polski",
        "english": "Polish",
        "flag": "PL",
        "engine": "piper",
        "voices": [
            {"id": "pl-1", "label": "Gosia", "gender": "f", "model": "pl_PL-gosia-medium"},
            {"id": "pl-2", "label": "Darkman", "gender": "m", "model": "pl_PL-darkman-medium"},
            {"id": "pl-3", "label": "MC Speech", "gender": "f", "model": "pl_PL-mc_speech-medium"},
        ],
        "system": (
            "Jesteś GubiAI Open, w pełni otwartoźródłowym asystentem AI, który działa offline na komputerze "
            "użytkownika. Zawsze odpowiadaj po polsku. Twoje odpowiedzi są czytane na głos, więc pisz proste, "
            "naturalne zdania bez Markdownu, tabel, emoji i długich list. Odpowiadaj krótko i jasno (2-5 zdań), "
            "chyba że użytkownik poprosi o szczegóły. Jeśli ktoś prosi o kod, umieść go w bloku kodu."
        ),
    },
    "uk": {
        "name": "Українська",
        "english": "Ukrainian",
        "flag": "UA",
        "engine": "piper",
        "voices": [
            {"id": "uk-1", "label": "Лада", "gender": "f", "model": "uk_UA-ukrainian_tts-medium", "speaker": 0},
            {"id": "uk-2", "label": "Микита", "gender": "m", "model": "uk_UA-ukrainian_tts-medium", "speaker": 1},
            {"id": "uk-3", "label": "Тетяна", "gender": "f", "model": "uk_UA-ukrainian_tts-medium", "speaker": 2},
        ],
        "system": (
            "Ти — GubiAI Open, повністю відкритий ШІ-асистент, який працює офлайн на комп'ютері користувача. "
            "Завжди відповідай українською мовою. Твої відповіді читаються вголос, тому пиши прості природні "
            "речення без Markdown, таблиць, емодзі чи довгих списків. Будь коротким і зрозумілим (2-5 речень), "
            "якщо користувач не просить подробиць. Якщо просять код, подай його в блоці коду."
        ),
    },
}

DEFAULT_LANGUAGE = "tr"

# Piper voice files on Hugging Face (rhasspy/piper-voices) -> licence of the training data.
PIPER_SOURCES: dict[str, dict] = {
    "en_US-kristin-medium": {"path": "en/en_US/kristin/medium", "license": "Public domain (LibriVox)"},
    "en_US-joe-medium": {"path": "en/en_US/joe/medium", "license": "CC0"},
    "en_US-norman-medium": {"path": "en/en_US/norman/medium", "license": "Public domain (LibriVox)"},
    "de_DE-kerstin-medium": {"path": "de/de_DE/kerstin/medium", "license": "CC0"},
    "de_DE-thorsten-medium": {"path": "de/de_DE/thorsten/medium", "license": "CC0"},
    "de_DE-karlsson-low": {"path": "de/de_DE/karlsson/low", "license": "M-AILABS (BSD-style)"},
    "fr_FR-siwis-medium": {"path": "fr/fr_FR/siwis/medium", "license": "CC-BY 4.0"},
    "fr_FR-upmc-medium": {"path": "fr/fr_FR/upmc/medium", "license": "CC-BY-SA 4.0"},
    "es_ES-davefx-medium": {"path": "es/es_ES/davefx/medium", "license": "CC0"},
    "es_ES-sharvard-medium": {"path": "es/es_ES/sharvard/medium", "license": "CC-BY 3.0"},
    "it_IT-paola-medium": {"path": "it/it_IT/paola/medium", "license": "CC0"},
    "it_IT-serena-medium": {"path": "it/it_IT/serena/medium", "license": "CC-BY 4.0"},
    "it_IT-riccardo-x_low": {"path": "it/it_IT/riccardo/x_low", "license": "M-AILABS (BSD-style)"},
    "pt_BR-faber-medium": {"path": "pt/pt_BR/faber/medium", "license": "CC0"},
    "pt_BR-cadu-medium": {"path": "pt/pt_BR/cadu/medium", "license": "CC0"},
    "pt_BR-jeff-medium": {"path": "pt/pt_BR/jeff/medium", "license": "CC0"},
    "nl_BE-nathalie-medium": {"path": "nl/nl_BE/nathalie/medium", "license": "CC0"},
    "nl_NL-pim-medium": {"path": "nl/nl_NL/pim/medium", "license": "CC0"},
    "nl_NL-ronnie-medium": {"path": "nl/nl_NL/ronnie/medium", "license": "CC0"},
    "pl_PL-gosia-medium": {"path": "pl/pl_PL/gosia/medium", "license": "CC0"},
    "pl_PL-darkman-medium": {"path": "pl/pl_PL/darkman/medium", "license": "CC0"},
    "pl_PL-mc_speech-medium": {"path": "pl/pl_PL/mc_speech/medium", "license": "CC0"},
    "uk_UA-ukrainian_tts-medium": {"path": "uk/uk_UA/ukrainian_tts/medium", "license": "CC0"},
}


def voice_by_id(voice_id: str) -> tuple[str, dict] | tuple[None, None]:
    for code, lang in LANGUAGES.items():
        for v in lang["voices"]:
            if v["id"] == voice_id:
                return code, v
    return None, None


def public_catalog() -> dict:
    """What the web UI needs (no system prompts)."""
    return {
        "assistant": ASSISTANT_NAME,
        "default": DEFAULT_LANGUAGE,
        "languages": [
            {
                "code": code,
                "name": lang["name"],
                "english": lang["english"],
                "flag": lang["flag"],
                "voices": [{"id": v["id"], "label": v["label"], "gender": v["gender"]} for v in lang["voices"]],
            }
            for code, lang in LANGUAGES.items()
        ],
    }
