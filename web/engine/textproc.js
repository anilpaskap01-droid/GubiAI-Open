// Plain, speech-friendly text from (Markdown) input. Port of app/textproc.py `speakable`.

const CODE_BLOCK = /```[\s\S]*?(```|$)/g;
const INLINE_CODE = /`([^`\n]*)`/g;
const IMAGE = /!\[([^\]]*)\]\([^)]*\)/g;
const LINK = /\[([^\]]+)\]\([^)]*\)/g;
const URL_RE = /https?:\/\/\S+|www\.\S+/g;
const HEADING = /^\s{0,3}#{1,6}\s*/gm;
const QUOTE = /^\s{0,3}>\s?/gm;
const BULLET = /^\s*(?:[-*+•]|\d{1,3}[.)])\s+/gm;
const TABLE_RULE = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/gm;
const HRULE = /^\s*([-*_])(\s*\1){2,}\s*$/gm;
const EMPHASIS = /(\*\*|__|\*|_|~~)(?=\S)(.+?)(?<=\S)\1/g;
const HTML_TAG = /<\/?[a-zA-Z][^>]*>/g;
const THINK = /<think>[\s\S]*?(<\/think>|$)/g;
const SPACES = /[ \t\xa0]+/g;
// Python's str.splitlines() boundaries; U+2028/U+2029 come from code points (raw ones end a regex literal)
const LINES = new RegExp("\\r\\n|[\\n\\r\\v\\f\\x1c-\\x1e\\x85" + String.fromCharCode(0x2028, 0x2029) + "]");

export function stripEmoji(text) {
  let out = "";
  for (const ch of text) {
    const cp = ch.codePointAt(0);
    if ((cp >= 0x1f000 && cp <= 0x1faff) || (cp >= 0x2600 && cp <= 0x27bf) ||
        cp === 0x200d || cp === 0xfe0f || cp === 0xfe0e || cp === 0x20e3) continue;
    if (cp > 0x2000 && /\p{So}/u.test(ch)) continue;
    out += ch;
  }
  return out;
}

const lastChar = (s) => { const a = Array.from(s); return a[a.length - 1] || ""; };

export function speakable(text) {
  if (!text) return "";
  let t = text.replace(THINK, " ").replace(CODE_BLOCK, " ").replace(IMAGE, "$1").replace(LINK, "$1")
    .replace(URL_RE, " ").replace(INLINE_CODE, "$1").replace(HTML_TAG, " ").replace(TABLE_RULE, " ")
    .replace(HRULE, " ").replace(HEADING, "").replace(QUOTE, "").replace(BULLET, "");
  for (let i = 0; i < 2; i++) t = t.replace(EMPHASIS, (_, _m, inner) => inner);
  t = stripEmoji(t.replaceAll("|", ", "));
  const lines = [];
  for (let line of t.split(LINES)) {
    line = line.replace(SPACES, " ").trim();
    if (!line) continue;
    if (/[\p{L}\p{N}]/u.test(lastChar(line))) line += ".";
    lines.push(line);
  }
  return lines.join(" ").replace(/\s+([,.;:!?])/g, "$1").replace(/([,.;:!?])\1+/g, "$1").trim();
}
