// Text preparation for the character-based Ukrainian voice (port of app/uk_text.py):
// numbers spelled out in Ukrainian, Latin words transliterated to Cyrillic.

const ONES = ["нуль", "один", "два", "три", "чотири", "п'ять", "шість", "сім", "вісім", "дев'ять",
  "десять", "одинадцять", "дванадцять", "тринадцять", "чотирнадцять", "п'ятнадцять",
  "шістнадцять", "сімнадцять", "вісімнадцять", "дев'ятнадцять"];
const TENS = ["", "", "двадцять", "тридцять", "сорок", "п'ятдесят", "шістдесят", "сімдесят", "вісімдесят", "дев'яносто"];
const HUNDREDS = ["", "сто", "двісті", "триста", "чотириста", "п'ятсот", "шістсот", "сімсот", "вісімсот", "дев'ятсот"];
const SCALES = [["", "", "", false], ["тисяча", "тисячі", "тисяч", true], ["мільйон", "мільйони", "мільйонів", false],
  ["мільярд", "мільярди", "мільярдів", false]];

function triple(n, feminine) {
  const words = [];
  if (n >= 100) { words.push(HUNDREDS[Math.floor(n / 100)]); n %= 100; }
  if (n >= 20) { words.push(TENS[Math.floor(n / 10)]); n %= 10; }
  if (n || !words.length) {
    if (n === 0) return words;
    let w = ONES[n];
    if (feminine && n === 1) w = "одна";
    else if (feminine && n === 2) w = "дві";
    words.push(w);
  }
  return words;
}

function plural(n, forms) {
  if (n % 100 >= 11 && n % 100 <= 14) return forms[2];
  return n % 10 === 1 ? forms[0] : n % 10 >= 2 && n % 10 <= 4 ? forms[1] : forms[2];
}

// `digits` is a string of ASCII digits (any length).
export function numberToWords(digits) {
  const s = String(digits).replace(/^0+(?=\d)/, "");
  if (s === "0") return ONES[0];
  if (s.length > 12) return Array.from(s, (d) => ONES[+d]).join(" ");
  let n = Number(s);
  const parts = [];
  let scale = 0;
  while (n) {
    const chunk = n % 1000;
    n = Math.floor(n / 1000);
    if (chunk) {
      const [one, few, many, fem] = SCALES[scale];
      const words = triple(chunk, fem);
      if (scale) words.push(plural(chunk, [one, few, many]));
      parts.unshift(words.join(" "));
    }
    scale++;
  }
  return parts.join(" ");
}

const LATIN_MULTI = [["shch", "щ"], ["sch", "ш"], ["sh", "ш"], ["ch", "ч"], ["zh", "ж"], ["kh", "х"], ["ts", "ц"],
  ["th", "т"], ["ph", "ф"], ["ck", "к"], ["oo", "у"], ["ee", "і"], ["ya", "я"], ["yu", "ю"],
  ["yo", "йо"], ["ye", "є"], ["qu", "кв"]];
const LATIN = { a: "а", b: "б", c: "к", d: "д", e: "е", f: "ф", g: "ґ", h: "х", i: "і", j: "дж",
  k: "к", l: "л", m: "м", n: "н", o: "о", p: "п", q: "к", r: "р", s: "с", t: "т",
  u: "у", v: "в", w: "в", x: "кс", y: "і", z: "з" };
const SPECIAL = { gubiai: "ґубі ей ай", open: "оупен", ai: "ей ай", ok: "окей", ios: "ай о ес",
  "wi-fi": "вай фай", wifi: "вай фай", email: "імейл", google: "ґуґл" };

export function transliterate(word) {
  const w = word.toLowerCase();
  if (Object.prototype.hasOwnProperty.call(SPECIAL, w)) return SPECIAL[w];
  let out = "";
  let i = 0;
  while (i < w.length) {
    const hit = LATIN_MULTI.find(([lat]) => w.startsWith(lat, i));
    if (hit) { out += hit[1]; i += hit[0].length; }
    else { out += LATIN[w[i]] ?? w[i]; i++; }
  }
  return out;
}

const NUM = /(?<![\p{L}\p{N}_])(\d+)(?:[.,](\d+))?(?![\p{L}\p{N}_])/gu;
const LATIN_WORD = /[A-Za-z][A-Za-z-]*/g;

export function prepareUk(text) {
  let t = text.replaceAll("’", "'").replaceAll("ʼ", "'").replaceAll("`", "'");
  t = t.replaceAll("%", " відсотків").replaceAll("№", "номер ").replaceAll("&", " і ").replaceAll("+", " плюс ");
  t = t.replace(NUM, (_, whole, frac) =>
    frac ? `${numberToWords(whole)} кома ${numberToWords(frac)}` : numberToWords(whole));
  t = t.replace(/\d/g, (d) => " " + ONES[+d] + " ");
  t = t.replace(LATIN_WORD, (w) => transliterate(w));
  return t.replace(/\s+/g, " ").trim();
}
