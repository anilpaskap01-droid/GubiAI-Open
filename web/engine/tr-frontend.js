// Text preparation between user text and the Turkish model: normalization, alphabet, sentences, emotion tag.
// JavaScript port of app/vendor/pocket_tts_turkish/frontend.py (witetech/pocket-tts-turkish, Apache-2.0).

import { normalize } from "./tr-normalizer.js";

export const EMOTIONS = ["mutlu", "üzgün", "kızgın", "şaşkın", "sakin"];
const ALIASES = { happy: "mutlu", sad: "üzgün", angry: "kızgın", surprised: "şaşkın", calm: "sakin" };
const NEUTRAL = new Set(["", "neutral", "nötr", "none"]);

const TRANSLITERATE = { w: "v", W: "V", x: "ks", X: "Ks", q: "k", Q: "K", "/": " ", "@": " et " };
const DIGIT_WORDS = { 0: "sıfır", 1: "bir", 2: "iki", 3: "üç", 4: "dört", 5: "beş", 6: "altı", 7: "yedi", 8: "sekiz", 9: "dokuz" };
const LEADING_TAG = /^\s*\[([^\]]*)\]\s*/u;
const SENTENCE_END = /(?<=[.!?…])\s+/u;
const FIRST_WORD = /^(["'(«]*)([A-ZÇĞİÖŞÜ][a-zçğıöşüâîû]+)([\s\S]*)$/u;
const trLower = (s) => s.replaceAll("I", "ı").replaceAll("İ", "i");
const has = (obj, k) => Object.prototype.hasOwnProperty.call(obj, k);

export function resolveEmotion(emotion) {
  if (emotion === null || emotion === undefined) return null;
  const key = trLower(emotion.trim().replace(/^\[+|\]+$/g, "").trim()).toLowerCase();
  if (NEUTRAL.has(key)) return null;
  const tag = has(ALIASES, key) ? ALIASES[key] : key;
  return EMOTIONS.includes(tag) ? tag : null;
}

export function splitSentences(text) {
  return text.split(SENTENCE_END).map((s) => s.trim()).filter(Boolean);
}

function lowerFirst(word) {
  const a = Array.from(word);
  const first = { "İ": "i", I: "ı" }[a[0]] ?? a[0].toLowerCase();
  return first + a.slice(1).join("");
}

export class TextFrontend {
  // tokenizer: object with knows(ch); pronunciations: array of [word, respelling]
  constructor(tokenizer, pronunciations = []) {
    this.tok = tokenizer;
    this.pronunciations = pronunciations;
  }

  fitAlphabet(text) {
    let out = "";
    for (const ch of text) {
      if (has(TRANSLITERATE, ch)) out += TRANSLITERATE[ch];
      else if (has(DIGIT_WORDS, ch)) out += ` ${DIGIT_WORDS[ch]} `;
      else out += this.tok.knows(ch) ? ch : " ";
    }
    const fitted = out.replace(/\s+/gu, " ").trim();
    return fitted.replace(/\s+([.,;:!?])/gu, "$1");
  }

  guardFirstWord(sentence, tagged) {
    const m = FIRST_WORD.exec(sentence);
    if (!m) return sentence;
    const [, lead, word, rest] = m;
    return `${lead}${tagged ? "" : ", "}${lowerFirst(word)}${rest}`;
  }

  prepare(text, emotion = null) {
    const m = LEADING_TAG.exec(text);
    if (m) {
      text = text.slice(m[0].length);
      if (emotion === null && EMOTIONS.includes(trLower(m[1].trim()).toLowerCase())) emotion = m[1];
    }
    const tag = resolveEmotion(emotion);
    text = this.fitAlphabet(normalize(text, this.pronunciations));
    const sentences = [];
    for (let s of splitSentences(text)) {
      if (!/[\p{L}\p{N}_]/u.test(s)) continue;
      s = this.guardFirstWord(s, tag !== null);
      sentences.push(tag ? `[${tag}] ${s}` : s);
    }
    return sentences;
  }
}
