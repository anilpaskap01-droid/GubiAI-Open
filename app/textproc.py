"""Text helpers shared by the server and the TTS engines.

* ``speakable`` turns a chat answer (which may contain Markdown, code, links or emoji)
  into plain text that sounds right when read aloud.
* ``split_sentences`` cuts text into short pieces so speech can start before the whole
  answer is synthesized.
"""

from __future__ import annotations

import re
import unicodedata

__all__ = ["speakable", "split_sentences", "strip_emoji"]

_CODE_BLOCK = re.compile(r"```.*?(```|$)", re.S)
_INLINE_CODE = re.compile(r"`([^`\n]*)`")
_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_URL = re.compile(r"https?://\S+|www\.\S+")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s*", re.M)
_QUOTE = re.compile(r"^\s{0,3}>\s?", re.M)
_BULLET = re.compile(r"^\s*(?:[-*+•]|\d{1,3}[.)])\s+", re.M)
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$", re.M)
_HRULE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$", re.M)
_EMPHASIS = re.compile(r"(\*\*|__|\*|_|~~)(?=\S)(.+?)(?<=\S)\1")
_HTML_TAG = re.compile(r"</?[a-zA-Z][^>]*>")
_THINK = re.compile(r"<think>.*?(</think>|$)", re.S)
_SPACES = re.compile(r"[ \t ]+")

# Sentence end: punctuation (incl. CJK and ellipsis) followed by space or end of text.
_SENT_END = re.compile(r"(?<=[.!?…。！？])[\"'”»)\]]*\s+")


def strip_emoji(text: str) -> str:
    """Remove emoji and pictographs (they are read as nothing useful)."""
    out = []
    for ch in text:
        cp = ord(ch)
        if (
            0x1F000 <= cp <= 0x1FAFF
            or 0x2600 <= cp <= 0x27BF
            or 0x1F900 <= cp <= 0x1F9FF
            or cp in (0x200D, 0xFE0F, 0xFE0E, 0x20E3)
        ):
            continue
        if unicodedata.category(ch) == "So" and cp > 0x2000:
            continue
        out.append(ch)
    return "".join(out)


def speakable(text: str) -> str:
    """Plain, speech-friendly version of a (Markdown) chat message."""
    if not text:
        return ""
    t = _THINK.sub(" ", text)
    t = _CODE_BLOCK.sub(" ", t)
    t = _IMAGE.sub(lambda m: m.group(1), t)
    t = _LINK.sub(lambda m: m.group(1), t)
    t = _URL.sub(" ", t)
    t = _INLINE_CODE.sub(lambda m: m.group(1), t)
    t = _HTML_TAG.sub(" ", t)
    t = _TABLE_RULE.sub(" ", t)
    t = _HRULE.sub(" ", t)
    t = _HEADING.sub("", t)
    t = _QUOTE.sub("", t)
    t = _BULLET.sub("", t)
    for _ in range(2):
        t = _EMPHASIS.sub(lambda m: m.group(2), t)
    t = t.replace("|", ", ")
    t = strip_emoji(t)
    lines = []
    for line in t.splitlines():
        line = _SPACES.sub(" ", line).strip()
        if not line:
            continue
        # A heading or bullet without end punctuation should still be its own sentence.
        if line[-1].isalnum():
            line += "."
        lines.append(line)
    t = " ".join(lines)
    t = re.sub(r"\s+([,.;:!?])", r"\1", t)
    t = re.sub(r"([,.;:!?])\1+", r"\1", t)
    return t.strip()


def split_sentences(text: str, max_chars: int = 220) -> list[str]:
    """Split text into sentences; very long sentences are cut at commas or spaces."""
    text = (text or "").strip()
    if not text:
        return []
    parts = [p.strip() for p in _SENT_END.split(text) if p and p.strip()]
    out: list[str] = []
    for part in parts:
        while len(part) > max_chars:
            cut = max(part.rfind(", ", 0, max_chars), part.rfind("; ", 0, max_chars))
            if cut < max_chars // 3:
                cut = part.rfind(" ", 0, max_chars)
            if cut <= 0:
                cut = max_chars
            out.append(part[: cut + 1].strip())
            part = part[cut + 1 :].strip()
        if part:
            out.append(part)
    return [p for p in out if re.search(r"\w", p)]
