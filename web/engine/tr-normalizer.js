// Turkish text normalization: numbers, dates, times, units and symbols written out as words.
// JavaScript port of app/vendor/pocket_tts_turkish/normalizer.py (witetech/pocket-tts-turkish, Apache-2.0).
// Python's Unicode \w and \b are spelled out explicitly, because JavaScript's are ASCII-only.

const W = "\\p{L}\\p{N}_";
const B = `(?:(?<=[${W}])(?![${W}])|(?<![${W}])(?=[${W}]))`; // Unicode \b
const re = (src, flags = "") => new RegExp(src.replaceAll("\\b", B), "gu" + flags);
const esc = (s) => s.replace(/[.*+?^${}()|[\]\\/]/g, "\\$&"); // no "-": an escaped "-" is invalid with the u flag
const alternation = (keys) => [...keys].sort((a, b) => b.length - a.length).map(esc).join("|");
const isAlpha = (s) => /^\p{L}+$/u.test(s);

export const DEFAULT_PRONUNCIATIONS = [["WhatsApp", "Vatsap"]];

const DIGITS = { 0: "sıfır", 1: "bir", 2: "iki", 3: "üç", 4: "dört", 5: "beş", 6: "altı", 7: "yedi", 8: "sekiz", 9: "dokuz" };

const PHONE_RE = re(
  "\\+\\d[\\d\\s\\-\\.\\(\\)]{6,}\\d" +
  "|\\(0?\\d{2,4}\\)[\\s\\-\\.]?\\d[\\d\\s\\-\\.]{4,}\\d" +
  "|(?<!\\d[.,])\\b0\\d{2,4}[\\s\\-\\.]?\\d{2,4}[\\s\\-\\.]?\\d{2,4}[\\s\\-\\.]?\\d{2,4}\\b" +
  "|\\b\\d{7,}\\b");
const MIN_PHONE_DIGITS = 7;

const TR_ONES = ["", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz"];
const TR_TENS = ["", "on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan"];
const TR_SCALES = ["", " bin", " milyon", " milyar", " trilyon"];

const DECIMAL_RE = re("(?<!\\d)(\\d+),(\\d+)(?!\\d)");
const INT_RE = re("\\d+");
const HHMM = "([01]?\\d|2[0-3]):([0-5]\\d)";
const TIME_RANGE_RE = re(`\\b${HHMM}\\s*[-–]\\s*${HHMM}\\b`);
const TIME_RE = re(`\\b${HHMM}\\b`);

const UNITS = [
  ["kWh", "kilovat saat"], ["MWh", "megavat saat"], ["Wh", "vat saat"],
  ["kW", "kilovat"], ["MW", "megavat"], ["W", "vat"],
  ["kV", "kilovolt"], ["V", "volt"], ["mA", "miliamper"], ["A", "amper"],
  ["kHz", "kilohertz"], ["MHz", "megahertz"], ["Hz", "hertz"],
  ["kg", "kilogram"], ["mg", "miligram"], ["g", "gram"],
  ["km", "kilometre"], ["cm", "santimetre"], ["mm", "milimetre"],
  ["m³", "metreküp"], ["m²", "metrekare"], ["m", "metre"],
  ["mL", "mililitre"], ["L", "litre"],
  ["°C", "santigrat derece"], ["°F", "fahrenhayt derece"],
  ["dk", "dakika"], ["sn", "saniye"], ["ms", "milisaniye"],
  ["KB", "kilobayt"], ["MB", "megabayt"], ["GB", "gigabayt"], ["TB", "terabayt"],
  ["byte", "bayt"], ["bit", "bit"],
  ["kişi", "kişi"], ["SMS", "kısa mesaj"],
];
const RATE_UNITS = [["Gbps", "saniyede gigabit"], ["Mbps", "saniyede megabit"], ["Kbps", "saniyede kilobit"]];
const LOCATIVE = {
  saat: "saatte", saniye: "saniyede", dakika: "dakikada", kilometre: "kilometrede",
  metrekare: "metrekarede", mililitre: "mililitrede", litre: "litrede",
};
const TIME_DENOMS = { sa: "saat", saat: "saat", s: "saniye", sn: "saniye", dk: "dakika", h: "saat" };
const CURRENCIES = [
  ["TL", "Türk lirası"], ["₺", "Türk lirası"],
  ["USD", "Amerikan doları"], ["$", "Amerikan doları"],
  ["EUR", "avro"], ["€", "avro"],
  ["GBP", "İngiliz sterlini"], ["£", "İngiliz sterlini"],
];
const keys = (pairs) => pairs.map((p) => p[0]);
const get = (pairs, k) => { const p = pairs.find((x) => x[0] === k); return p ? p[1] : undefined; };

const NUM = "\\d+(?:[.,]\\d+)?";
const PER_UNIT_RE = re(`(${NUM})\\s*(${alternation(keys(CURRENCIES))})\\s*/\\s*(${alternation(keys(UNITS))})\\b`, "i");
const UNIT_AFTER_NUM_RE = re(`(${NUM})\\s*(${alternation(keys(UNITS))})\\b`, "i");
const BARE_UNIT_EXCLUDE = new Set(["kişi", "bit", "byte", "m", "g", "s", "L", "B"]);
const BARE_UNIT_KEYS = keys(UNITS).filter((k) => Array.from(k).length >= 2 && /^[\p{L}\p{N}]/u.test(k) && !BARE_UNIT_EXCLUDE.has(k));
const BARE_UNIT_RE = re(`\\b(${alternation(BARE_UNIT_KEYS)})\\b`);
const RATE_UNIT_RE = re(`(${NUM})\\s*(${alternation(keys(RATE_UNITS))})\\b`);
const PER_QTY_RE = re(`(${NUM})\\s*(${alternation(keys(UNITS))})\\s*/\\s*(${NUM})\\s*(${alternation(keys(UNITS))})\\b`, "i");
const PER_UNIT_RATE_RE = re(
  `(${NUM})\\s*(${alternation(keys(UNITS))})\\s*/\\s*(${alternation([...keys(UNITS), ...Object.keys(TIME_DENOMS)])})\\b`, "i");

const ABBREV = [
  ["T.C.", "Türkiye Cumhuriyeti"], ["Dr.", "Doktor"], ["Prof.", "Profesör"], ["Doç.", "Doçent"],
  ["Av.", "Avukat"], ["vb.", "ve benzeri"], ["vd.", "ve diğerleri"], ["vs.", "vesaire"],
  ["örn.", "örneğin"], ["yakl.", "yaklaşık"], ["Cad.", "Caddesi"], ["Sok.", "Sokağı"],
  ["Mah.", "Mahallesi"], ["Apt.", "Apartmanı"], ["No.", "numara"], ["No:", "numara"],
  ["A.Ş.", "Anonim Şirketi"], ["Ltd.", "Limited"], ["Şti.", "Şirketi"], ["Tel:", "telefon"],
  ["bkz.", "bakınız"],
];
const INSTITUTIONS = [
  ["EPDK", "Enerji Piyasası Düzenleme Kurumu"],
  ["TEDAŞ", "Türkiye Elektrik Dağıtım Anonim Şirketi"],
  ["TEİAŞ", "Türkiye Elektrik İletim Anonim Şirketi"],
  ["EPİAŞ", "Enerji Piyasaları İşletme Anonim Şirketi"],
  ["TBMM", "Türkiye Büyük Millet Meclisi"],
  ["YÖK", "Yükseköğretim Kurulu"],
  ["TÜİK", "Türkiye İstatistik Kurumu"],
  ["PTT", "Posta ve Telgraf Teşkilatı"],
];
const TECH_ACRONYMS = [
  ["API", "uygulama programlama arayüzü"], ["AI", "yapay zekâ"], ["TTS", "metinden konuşmaya dönüştürme"],
  ["SMS", "kısa mesaj"], ["GPS", "küresel konumlandırma sistemi"],
  ["IBAN", "uluslararası banka hesap numarası"], ["ATM", "bankamatik"], ["TC", "Türkiye Cumhuriyeti"],
];
const ABBREV_RE = re(alternation(keys(ABBREV)));
const INSTITUTION_RE = re(`\\b(${alternation(keys(INSTITUTIONS))})\\b`);
const TECH_RE = re(`\\b(${alternation(keys(TECH_ACRONYMS))})\\b`);

const MATH_OPS = [
  ["+", "artı"], ["×", "çarpı"], ["*", "çarpı"], ["÷", "bölü"], ["/", "bölü"],
  ["=", "eşittir"], [">", "büyüktür"], ["<", "küçüktür"],
  ["≥", "büyük veya eşittir"], ["≤", "küçük veya eşittir"], ["≠", "eşit değildir"], ["±", "artı eksi"],
];
const MATH_BETWEEN_RE = re(`(?<=[\\d${W}])\\s*(${alternation(keys(MATH_OPS).filter((k) => k !== "/"))})\\s*(?=[\\d${W}])`);
const INFINITY_RE = re("∞");
const PERMILLE_RE = re("‰\\s*(\\d+(?:,\\d+)?)");
const AMPERSAND_RE = re("\\s*&\\s*");
const HASH_NUM_RE = re("#\\s*(?=\\d)");
const DROP_SYMBOLS_RE = re("[©®™\\\\|`~^{}\\[\\]<>]");
const HTML_TAG_RE = re("<[^<>]{1,40}>");
const UNDERSCORE_RE = re("_+");
const STRAY_STAR_RE = re("\\*+");
const QUOTES_RE = re('["“”„«»]');
const PARENS_RE = re("[()]");
const ELLIPSIS_RE = re("…|\\.{3,}");
const CURRENCY_SYMBOL_RE = re(`(${alternation(keys(CURRENCIES).filter((k) => !isAlpha(k)))})\\s*(${NUM})`);
const CURRENCY_WORD_RE = re(`\\b(${alternation(keys(CURRENCIES).filter((k) => isAlpha(k)))})\\b`);

function lookupCi(pairs, key) {
  const exact = get(pairs, key);
  if (exact !== undefined) return exact;
  const low = key.toLowerCase();
  const p = pairs.find((x) => x[0].toLowerCase() === low);
  return p ? p[1] : key;
}
const lookupObjCi = (obj, key) => lookupCi(Object.entries(obj), key);

const TR_ORDINAL_LAST = {
  bir: "birinci", iki: "ikinci", "üç": "üçüncü", "dört": "dördüncü", "beş": "beşinci",
  "altı": "altıncı", yedi: "yedinci", sekiz: "sekizinci", dokuz: "dokuzuncu",
  on: "onuncu", yirmi: "yirminci", otuz: "otuzuncu", "kırk": "kırkıncı", elli: "ellinci",
  "altmış": "altmışıncı", "yetmiş": "yetmişinci", seksen: "sekseninci", doksan: "doksanıncı",
  "yüz": "yüzüncü", bin: "bininci", milyon: "milyonuncu", milyar: "milyarıncı",
  trilyon: "trilyonuncu", "sıfır": "sıfırıncı",
};
const ORDINAL_NOUNS = ["sokak", "sok", "cadde", "cad", "bulvar", "blok", "kat", "daire", "yüzyıl", "yy", "bölüm",
  "madde", "sayfa", "sınıf", "kısım", "bölge", "fıkra", "derece"];
const ORDINAL_CTX_RE = re(`\\b(\\d+)\\.\\s+(?=(?:${ORDINAL_NOUNS.join("|")})\\b)`, "i");
const LIST_MARKER_RE = re("^([ \\t]*)(\\d+)[.)]\\s+", "m");

const VOWELS = "aeıioöuü";
const VOICELESS = new Set("fstkçşhp");

const ORDINAL_APOS_RE = re("\\b(\\d+)'(?:inci|ıncı|uncu|üncü|nci|ncı|ncu|ncü)\\b", "i");
const DISTRIB_APOS_RE = re("\\b(\\d+)'(?:ş?er|ş?ar)\\b", "i");
const RANGE_RE = re(`(?<![${W}-])([1-9]\\d{0,3})\\s*[-–]\\s*([1-9]\\d{0,3})(?![\\d-])`);
const DOT_TIME_RANGE_RE = re("\\b([01]?\\d|2[0-3])\\.([0-5]\\d)\\s*[-–]\\s*([01]?\\d|2[0-3])\\.([0-5]\\d)\\b");
const MINUS_RE = re("(?<=^|[\\s(])-(?=\\d)");
const PLUS_RE = re("(?<=^|[\\s(])\\+(?=\\d)");
const APPROX_RE = re("(?<=^|[\\s(])~\\s*(?=\\d)");
const FRACTION_WORDS = { "1/2": "yarım", "1/4": "çeyrek" };
const FRACTION_RE = re("(?<![\\d,./])([1-9]\\d?)\\s*/\\s*([1-9]\\d?)(?![\\d,./])");
const HALF_RE = re("(\\d+)\\s*½");
const RATIO_RE = re("\\b([1-9]\\d?):([1-9]\\d?)\\b(?=[^.!?]{0,24}oran)", "i");
const SUPERSCRIPTS = { "²": 2, "³": 3, "⁴": 4, "⁵": 5, "⁶": 6, "⁷": 7, "⁸": 8, "⁹": 9 };
const POWER_RE = re(`(\\d+)\\s*([${Object.keys(SUPERSCRIPTS).join("")}])`);
const ROOT_RE = re("√\\s*(\\d+)");
const ROMAN_VALUES = [["X", 10], ["IX", 9], ["V", 5], ["IV", 4], ["I", 1]];
const ROMAN = "(?:X{0,3})(?:IX|IV|V?I{0,3})";
const ROMAN_AFTER_NOUN_RE = re(`\\b(Bölüm|Kısım|Cilt|Madde|Ek)\\s+(${ROMAN})\\b`);
const ROMAN_ORDINAL_RE = re(`\\b(${ROMAN})\\.\\s+(?=[A-ZÇĞİÖŞÜ])`);
const ROMAN_CENTURY_RE = re(`\\b(${ROMAN})\\.\\s*(?=yüzyıl)`, "i");
const APOS_GENITIVE_RE = re(`([${W}]+)['’](?:n[ıiuü]n|[ıiuü]n)\\b`);
const APOSTROPHE_RE = re(`([${W}])['’]([${W}])`);
const STRAY_APOSTROPHE_RE = re("['’]");

const EMOJI_RE = re("[\\u{1F000}-\\u{1FAFF}\\u{2190}-\\u{21FF}\\u{2600}-\\u{27BF}\\u{2B00}-\\u{2BFF}" +
  "\\u{FE00}-\\u{FE0F}\\u{1F1E6}-\\u{1F1FF}\\u{24C2}\\u{203C}\\u{2049}\\u{20E3}]+");
const MULTISPACE_RE = re("[ \\t]{2,}");

const KEEP_UPPER = new Set(["EPDK", "TEDAŞ", "TEİAŞ", "EPİAŞ", "TBMM", "YÖK", "TÜİK", "TTS", "SMS", "API", "GPS", "IBAN",
  "TC", "PTT", "ATM"]);
const UPPER_WORD_RE = re("\\b[A-ZÇĞİÖŞÜ]{3,}\\b");
const ROMAN_ONLY = /^[IVXLCDM]{1,6}$/u;

const MONTHS_TR = ["", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];
const DATE_RE = re("\\b(0?[1-9]|[12]\\d|3[01])\\.(0?[1-9]|1[0-2])\\.((?:19|20)\\d{2})\\b");
const PERCENT_RE = re("%\\s*(\\d+(?:,\\d+)?)");
const THOUSANDS_RE = re("\\b(\\d{1,3})((?:\\.\\d{3})+)\\b");

const spellDigits = (digits) => Array.from(digits, (d) => DIGITS[d]).join(" ");

function groupDigits(digits) {
  const n = digits.length;
  if (n <= 4) return [digits];
  let sizes;
  if (n === 11 && digits[0] === "0") sizes = [4, 3, 2, 2];
  else if (n === 10) sizes = [3, 3, 2, 2];
  else if (n === 12 && digits.startsWith("90")) sizes = [2, 3, 3, 2, 2];
  else {
    const first = n % 2 ? 3 : 2;
    sizes = [first, ...Array((n - first) >> 1).fill(2)];
  }
  const groups = [];
  let i = 0;
  for (const size of sizes) { groups.push(digits.slice(i, i + size)); i += size; }
  return groups;
}

function readGroup(group) {
  const rest = group.replace(/^0+/, "");
  const words = Array(group.length - rest.length).fill("sıfır");
  if (rest) words.push(intToTurkish(rest));
  return words.join(" ");
}

function mergeRepeats(groups) {
  const merged = [];
  for (const g of groups) {
    const last = merged[merged.length - 1];
    if (merged.length && g === last && g[0] !== "0" && 2 * g.length <= 4) merged[merged.length - 1] += g;
    else merged.push(g);
  }
  return merged;
}

function spellPhone(text) {
  if (Array.from(text).filter((c) => /\d/.test(c)).length < MIN_PHONE_DIGITS) return text;
  const groups = text.split(/\D+/).filter(Boolean).flatMap(groupDigits);
  return mergeRepeats(groups).map(readGroup).join(", ");
}

function trThree(n) {
  const h = Math.floor(n / 100), t = Math.floor((n % 100) / 10), o = n % 10;
  const parts = [];
  if (h) parts.push(h === 1 ? "yüz" : TR_ONES[h] + " yüz");
  if (t) parts.push(TR_TENS[t]);
  if (o) parts.push(TR_ONES[o]);
  return parts.join(" ");
}

// Integer (number, bigint or digit string) to Turkish cardinal words.
export function intToTurkish(value) {
  let n = typeof value === "bigint" ? value : BigInt(typeof value === "string" ? value : Math.trunc(value));
  if (n === 0n) return "sıfır";
  const sign = n < 0n ? "eksi " : "";
  if (n < 0n) n = -n;
  if (n >= 1000n ** BigInt(TR_SCALES.length)) return sign + spellDigits(n.toString());
  const words = [];
  let scale = 0;
  while (n > 0n) {
    const val = Number(n % 1000n);
    n /= 1000n;
    if (val) words.push(scale === 1 && val === 1 ? "bin" : (trThree(val) + TR_SCALES[scale]).trim());
    scale++;
  }
  return sign + words.reverse().join(" ");
}

function toOrdinalTr(n) {
  const words = intToTurkish(n).split(" ");
  const last = words[words.length - 1];
  words[words.length - 1] = TR_ORDINAL_LAST[last] ?? last + "inci";
  return words.join(" ");
}

function lastVowel(word) {
  const a = Array.from(word);
  for (let i = a.length - 1; i >= 0; i--) if (VOWELS.includes(a[i])) return a[i];
  return "a";
}
const harmony = (word, back, front) => ("aıou".includes(lastVowel(word)) ? back : front);
const lastCh = (w) => { const a = Array.from(w); return a[a.length - 1]; };

function genitive(word) {
  const suffix = { a: "ın", "ı": "ın", e: "in", i: "in", o: "un", u: "un", "ö": "ün", "ü": "ün" };
  const tail = suffix[lastVowel(word)];
  return word + (VOWELS.includes(lastCh(word)) ? "n" + tail : tail);
}
function dative(word) {
  const s = harmony(word, "a", "e");
  return word + (VOWELS.includes(lastCh(word)) ? "y" + s : s);
}
function locative(word) {
  if (VOWELS.includes(lastCh(word))) return word + harmony(word, "da", "de");
  return word + (VOICELESS.has(lastCh(word)) ? harmony(word, "ta", "te") : harmony(word, "da", "de"));
}
function distributive(word) {
  if (VOWELS.includes(lastCh(word))) return word + harmony(word, "şar", "şer");
  return word + harmony(word, "ar", "er");
}

function romanToInt(roman) {
  let total = 0, i = 0;
  const upper = roman.toUpperCase();
  while (i < upper.length) {
    const hit = ROMAN_VALUES.find(([sym]) => upper.startsWith(sym, i));
    if (!hit) return 0;
    total += hit[1];
    i += hit[0].length;
  }
  return total;
}

function stripEmoji(text) {
  text = text.replace(EMOJI_RE, " ").replace(MULTISPACE_RE, " ");
  return text.replace(/\s+([.,!?;:])/gu, "$1").trim();
}

const trLowerMap = (s) => s.replaceAll("I", "ı").replaceAll("İ", "i");
function trTitle(word) {
  const a = Array.from(word);
  return a[0] + trLowerMap(a.slice(1).join("")).toLowerCase();
}
function trCapitalize(word) {
  if (!word) return word;
  const a = Array.from(word);
  return (a[0] === "i" ? "İ" : a[0].toUpperCase()) + a.slice(1).join("");
}

function normalizeCaps(text) {
  return text.replace(UPPER_WORD_RE, (w) => (KEEP_UPPER.has(w) || ROMAN_ONLY.test(w) ? w : trTitle(w)));
}

function timeToTurkish(hour, minute) {
  const h = parseInt(hour, 10), m = parseInt(minute, 10);
  if (h === 0 && m === 0) return "gece yarısı";
  return intToTurkish(h) + (m ? " " + intToTurkish(m) : "");
}

function respell(text, pronunciations) {
  for (const [word, spoken] of pronunciations) {
    if (word.trim() && spoken.trim()) {
      text = text.replace(re(`\\b${esc(word.trim())}\\b`, "i"), () => spoken.trim());
    }
  }
  return text;
}

function rateUnit(_, num, unit) {
  const [loc, ...rest] = get(RATE_UNITS, unit).split(" ");
  return `${loc} ${num} ${rest.join(" ")}`;
}
function perQuantity(_, n1, u1, n2, u2) {
  const denom = lookupCi(UNITS, u2);
  return `${n2} ${LOCATIVE[denom] ?? denom + " başına"} ${n1} ${lookupCi(UNITS, u1)}`;
}
function perUnitRate(_, num, unit, den) {
  const denom = TIME_DENOMS[den.toLowerCase()] || lookupCi(UNITS, den);
  return `${LOCATIVE[denom] ?? denom + " başına"} ${num} ${lookupCi(UNITS, unit)}`;
}
function romanAfterNoun(m, noun, roman) {
  const v = romanToInt(roman);
  return v ? `${toOrdinalTr(v)} ${noun.toLowerCase()}` : m;
}
function romanCentury(m, roman) {
  const v = romanToInt(roman);
  return v ? `${toOrdinalTr(v)} ` : m;
}
function romanOrdinal(m, roman) {
  const v = romanToInt(roman);
  return v ? `${trCapitalize(toOrdinalTr(v))} ` : m;
}
function fraction(_, a, b) {
  const num = parseInt(a, 10), den = parseInt(b, 10);
  return FRACTION_WORDS[`${num}/${den}`] || `${locative(intToTurkish(den))} ${intToTurkish(num)}`;
}
function decimal(_, whole, frac) {
  const tail = frac.length >= 3 || frac[0] === "0" ? spellDigits(frac) : intToTurkish(frac);
  return `${intToTurkish(whole)} virgül ${tail}`;
}
const intWords = (s) => (s.length > 1 && s[0] === "0" ? spellDigits(s) : intToTurkish(s));

function expand(text) {
  text = stripEmoji(text);
  text = text.replace(HTML_TAG_RE, " ");
  text = normalizeCaps(text);
  text = text.replace(ABBREV_RE, (m) => get(ABBREV, m));
  text = text.replace(INSTITUTION_RE, (_, k) => get(INSTITUTIONS, k));
  text = text.replace(TECH_RE, (_, k) => get(TECH_ACRONYMS, k));
  text = text.replace(DATE_RE, (_, d, mo, y) => `${intToTurkish(d)} ${MONTHS_TR[parseInt(mo, 10)]} ${intToTurkish(y)}`);
  text = text.replace(PER_UNIT_RE, (_, n, cur, unit) => `${lookupCi(UNITS, unit)} başına ${n} ${lookupCi(CURRENCIES, cur)}`);
  text = text.replace(PERCENT_RE, "yüzde $1");
  text = text.replace(PERMILLE_RE, "binde $1");
  text = text.replace(RATE_UNIT_RE, rateUnit);
  text = text.replace(PER_QTY_RE, perQuantity);
  text = text.replace(PER_UNIT_RATE_RE, perUnitRate);
  text = text.replace(CURRENCY_SYMBOL_RE, (_, sym, n) => `${n} ${lookupCi(CURRENCIES, sym)}`);
  text = text.replace(UNIT_AFTER_NUM_RE, (_, n, u) => `${n} ${lookupCi(UNITS, u)}`);
  text = text.replace(BARE_UNIT_RE, (_, u) => lookupCi(UNITS, u));
  text = text.replace(CURRENCY_WORD_RE, (_, c) => lookupCi(CURRENCIES, c));
  text = text.replace(THOUSANDS_RE, (_, a, b) => a + b.replaceAll(".", ""));
  text = text.replace(TIME_RANGE_RE, (_, h1, m1, h2, m2) => `${timeToTurkish(h1, m1)} ile ${timeToTurkish(h2, m2)}`);
  text = text.replace(TIME_RE, (_, h, m) => timeToTurkish(h, m));
  text = text.replace(ORDINAL_CTX_RE, (_, n) => toOrdinalTr(n) + " ");
  text = text.replace(LIST_MARKER_RE, (_, lead, n) => `${lead}${toOrdinalTr(n)}, `);
  text = text.replace(ORDINAL_APOS_RE, (_, n) => toOrdinalTr(n));
  text = text.replace(DISTRIB_APOS_RE, (_, n) => distributive(intToTurkish(n)));
  text = text.replace(ROMAN_AFTER_NOUN_RE, romanAfterNoun);
  text = text.replace(ROMAN_CENTURY_RE, romanCentury);
  text = text.replace(ROMAN_ORDINAL_RE, romanOrdinal);
  text = text.replace(DOT_TIME_RANGE_RE, (_, h1, m1, h2, m2) =>
    `saat ${timeToTurkish(h1, m1)} ile saat ${timeToTurkish(h2, m2)} arasında`);
  text = text.replace(RANGE_RE, (_, a, b) => `${a} ile ${b}`);
  text = text.replace(MINUS_RE, "eksi ");
  text = text.replace(PLUS_RE, "artı ");
  text = text.replace(APPROX_RE, "yaklaşık ");
  text = text.replace(HALF_RE, (_, n) => `${n} buçuk`);
  text = text.replace(FRACTION_RE, fraction);
  text = text.replace(RATIO_RE, (_, a, b) => `${dative(intToTurkish(a))} ${intToTurkish(b)}`);
  text = text.replace(POWER_RE, (_, n, sup) => `${intToTurkish(n)} üzeri ${intToTurkish(SUPERSCRIPTS[sup])}`);
  text = text.replace(ROOT_RE, (_, n) => `${genitive(intToTurkish(n))} karekökü`);
  text = text.replace(DECIMAL_RE, decimal);
  text = text.replace(INT_RE, intWords);
  text = text.replace(MATH_BETWEEN_RE, (_, op) => ` ${get(MATH_OPS, op)} `);
  text = text.replace(INFINITY_RE, "sonsuz");
  text = text.replace(AMPERSAND_RE, " ve ");
  text = text.replace(HASH_NUM_RE, "numara ");
  text = text.replace(DROP_SYMBOLS_RE, "");
  text = text.replace(STRAY_STAR_RE, "");
  text = text.replace(QUOTES_RE, "");
  text = text.replace(PARENS_RE, "");
  text = text.replace(UNDERSCORE_RE, " ");
  text = text.replace(ELLIPSIS_RE, ".");
  text = text.replace(APOS_GENITIVE_RE, (_, w) => genitive(w));
  text = text.replace(APOSTROPHE_RE, "$1$2");
  text = text.replace(STRAY_APOSTROPHE_RE, "");
  text = text.replace(MULTISPACE_RE, " ");
  text = text.replace(/\s+([.,!?;:])/gu, "$1");
  text = text.replace(/\n{2,}/g, "\n");
  return text.trim();
}

// `pronunciations`: array of [word, respelling] pairs, added after the defaults (same word replaces).
export function normalize(text, pronunciations = []) {
  const merged = new Map(DEFAULT_PRONUNCIATIONS);
  for (const [w, s] of pronunciations) merged.set(w, s);
  text = respell(text, [...merged]);
  text = text.replace(PHONE_RE, (m) => spellPhone(m));
  return expand(text);
}

export const _internals = { intToTurkish, toOrdinalTr, genitive, dative, locative, distributive };
