"""Text preparation for the character-based Ukrainian Piper voice.

That voice only knows lower-case Cyrillic letters and a little punctuation: digits and
Latin letters would simply be skipped. This module spells numbers out in Ukrainian and
transliterates Latin words into Cyrillic.
"""

from __future__ import annotations

import re

_ONES = ["нуль", "один", "два", "три", "чотири", "п'ять", "шість", "сім", "вісім", "дев'ять",
         "десять", "одинадцять", "дванадцять", "тринадцять", "чотирнадцять", "п'ятнадцять",
         "шістнадцять", "сімнадцять", "вісімнадцять", "дев'ятнадцять"]
_TENS = ["", "", "двадцять", "тридцять", "сорок", "п'ятдесят", "шістдесят", "сімдесят", "вісімдесят", "дев'яносто"]
_HUNDREDS = ["", "сто", "двісті", "триста", "чотириста", "п'ятсот", "шістсот", "сімсот", "вісімсот", "дев'ятсот"]
# (one, few, many, feminine?)
_SCALES = [("", "", "", False), ("тисяча", "тисячі", "тисяч", True), ("мільйон", "мільйони", "мільйонів", False),
           ("мільярд", "мільярди", "мільярдів", False)]


def _triple(n: int, feminine: bool) -> list[str]:
    words = []
    if n >= 100:
        words.append(_HUNDREDS[n // 100])
        n %= 100
    if n >= 20:
        words.append(_TENS[n // 10])
        n %= 10
    if n or not words:
        if n == 0:
            return words
        w = _ONES[n]
        if feminine and n == 1:
            w = "одна"
        elif feminine and n == 2:
            w = "дві"
        words.append(w)
    return words


def _plural(n: int, forms: tuple[str, str, str]) -> str:
    if 11 <= n % 100 <= 14:
        return forms[2]
    return forms[0] if n % 10 == 1 else forms[1] if 2 <= n % 10 <= 4 else forms[2]


def number_to_words(n: int) -> str:
    if n == 0:
        return _ONES[0]
    if n < 0:
        return "мінус " + number_to_words(-n)
    if n >= 10**12:
        return " ".join(_ONES[int(d)] for d in str(n))
    parts, scale = [], 0
    while n:
        n, chunk = divmod(n, 1000)
        if chunk:
            one, few, many, fem = _SCALES[scale]
            words = _triple(chunk, fem)
            if scale:
                words.append(_plural(chunk, (one, few, many)))
            parts.insert(0, " ".join(words))
        scale += 1
    return " ".join(parts)


_LATIN_MULTI = [("shch", "щ"), ("sch", "ш"), ("sh", "ш"), ("ch", "ч"), ("zh", "ж"), ("kh", "х"), ("ts", "ц"),
                ("th", "т"), ("ph", "ф"), ("ck", "к"), ("oo", "у"), ("ee", "і"), ("ya", "я"), ("yu", "ю"),
                ("yo", "йо"), ("ye", "є"), ("qu", "кв")]
_LATIN = {"a": "а", "b": "б", "c": "к", "d": "д", "e": "е", "f": "ф", "g": "ґ", "h": "х", "i": "і", "j": "дж",
          "k": "к", "l": "л", "m": "м", "n": "н", "o": "о", "p": "п", "q": "к", "r": "р", "s": "с", "t": "т",
          "u": "у", "v": "в", "w": "в", "x": "кс", "y": "і", "z": "з"}
_SPECIAL = {"gubiai": "ґубі ей ай", "open": "оупен", "ai": "ей ай", "ok": "окей", "ios": "ай о ес",
            "wi-fi": "вай фай", "wifi": "вай фай", "email": "імейл", "google": "ґуґл"}


def transliterate(word: str) -> str:
    w = word.lower()
    if w in _SPECIAL:
        return _SPECIAL[w]
    out, i = [], 0
    while i < len(w):
        for lat, cyr in _LATIN_MULTI:
            if w.startswith(lat, i):
                out.append(cyr)
                i += len(lat)
                break
        else:
            out.append(_LATIN.get(w[i], w[i]))
            i += 1
    return "".join(out)


_NUM = re.compile(r"(?<![\w])(\d+)(?:[.,](\d+))?(?![\w])")
_LATIN_WORD = re.compile(r"[A-Za-z][A-Za-z\-]*")


def prepare_uk(text: str) -> str:
    """Speakable Ukrainian text for a Cyrillic-only voice."""
    t = text.replace("’", "'").replace("ʼ", "'").replace("`", "'")
    t = t.replace("%", " відсотків").replace("№", "номер ").replace("&", " і ").replace("+", " плюс ")

    def num(m: re.Match) -> str:
        whole = number_to_words(int(m.group(1)))
        if m.group(2):
            return f"{whole} кома {number_to_words(int(m.group(2)))}"
        return whole

    t = _NUM.sub(num, t)
    t = re.sub(r"\d", lambda m: " " + _ONES[int(m.group())] + " ", t)  # leftover digits (e.g. in codes)
    t = _LATIN_WORD.sub(lambda m: transliterate(m.group()), t)
    return re.sub(r"\s+", " ", t).strip()
