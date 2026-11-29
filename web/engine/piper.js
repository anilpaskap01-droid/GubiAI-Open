// Piper (VITS) voices on ONNX Runtime, with espeak-ng phonemes from the piper_phonemize wasm build.
// Mirrors piper-tts 1.3 (app/tts.py PiperModel): one chunk per sentence, peak-normalized, 0.12 s gap.

import { prepareUk } from "./uk-text.js";

const BOS = "^", EOS = "$", PAD = "_";
const SENTENCE_GAP_S = 0.12;

// Wraps one instance of the emscripten module (createPiperPhonemize) and reuses it for every call.
export class Phonemizer {
  static async create(createModule, locateFile) {
    const self = new Phonemizer();
    self.lines = [];
    self.mod = await createModule({
      print: (l) => self.lines.push(l),
      printErr: (l) => self.lines.push("ERR " + l),
      locateFile,
    });
    return self;
  }

  // espeak phonemes of one text, as a list of sentence phoneme lists (codepoints, like piper).
  phonemize(espeakVoice, text) {
    this.lines = [];
    this.mod.callMain(["-l", espeakVoice, "--input", JSON.stringify([{ text }]), "--espeak_data", "/espeak-ng-data"]);
    const sentences = [];
    for (const line of this.lines) {
      if (line.startsWith("ERR ")) continue;
      let obj;
      try { obj = JSON.parse(line); } catch { continue; }
      // language switch flags like "(en)" surround foreign words: drop them, as piper does
      const str = obj.phonemes.join("").replace(/\([^)]+\)/g, "").normalize("NFD");
      if (str) sentences.push(Array.from(str));
    }
    return sentences;
  }
}

function mergeVowelClusters(phones, clusters) {
  let maxLen = 0;
  for (const c of clusters.keys()) maxLen = Math.max(maxLen, c.split("\u0000").length);
  const out = [];
  let i = 0;
  while (i < phones.length) {
    let match = null;
    for (let n = Math.min(maxLen, phones.length - i); n > 1; n--) {
      const cand = phones.slice(i, i + n);
      if (clusters.has(cand.join("\u0000"))) { match = cand; break; }
    }
    if (match) { out.push(match.join("")); i += match.length; }
    else { out.push(phones[i]); i++; }
  }
  return out;
}

export class PiperVoice {
  static async create(ort, onnx, config, phonemizer, sessionOptions = {}) {
    const self = new PiperVoice();
    self.ort = ort;
    self.config = config;
    self.phonemizer = phonemizer;
    self.sampleRate = config.audio.sample_rate;
    self.textBased = config.phoneme_type === "text";
    self.idMap = config.phoneme_id_map;
    self.clusters = config.vowel_clusters ? new Map(config.vowel_clusters.map((c) => [c.join("\u0000"), true])) : null;
    self.session = await ort.InferenceSession.create(onnx instanceof Uint8Array ? onnx : new Uint8Array(onnx), sessionOptions);
    return self;
  }

  phonemize(text) {
    if (this.textBased) return [Array.from(text.normalize("NFD"))];
    const out = [];
    for (const piece of text.split(/(?<=[.!?…])\s+/u)) {
      if (!piece.trim()) continue;
      for (let s of this.phonemizer.phonemize(this.config.espeak.voice, piece)) {
        if (this.clusters) s = mergeVowelClusters(s, this.clusters);
        out.push(s);
      }
    }
    return out;
  }

  idsOf(phonemes) {
    const m = this.idMap;
    const ids = [...m[BOS], ...m[PAD]];
    for (const p of phonemes) {
      if (!m[p]) continue; // piper skips (and logs) phonemes missing from the map
      ids.push(...m[p], ...m[PAD]);
    }
    ids.push(...m[EOS]);
    return ids;
  }

  async synthesize(text, { speaker = null, lengthScale = null } = {}) {
    if (this.textBased) text = text.toLowerCase();
    const inf = this.config.inference;
    const chunks = [];
    for (const phonemes of this.phonemize(text)) {
      if (!phonemes.length) continue;
      const ids = this.idsOf(phonemes);
      const feeds = {
        input: new this.ort.Tensor("int64", BigInt64Array.from(ids, BigInt), [1, ids.length]),
        input_lengths: new this.ort.Tensor("int64", BigInt64Array.from([BigInt(ids.length)]), [1]),
        scales: new this.ort.Tensor("float32", Float32Array.from([inf.noise_scale, lengthScale ?? inf.length_scale, inf.noise_w]), [3]),
      };
      if ((this.config.num_speakers || 1) > 1) {
        feeds.sid = new this.ort.Tensor("int64", BigInt64Array.from([BigInt(speaker ?? 0)]), [1]);
      }
      const res = await this.session.run(feeds);
      const audio = Float32Array.from(res[this.session.outputNames[0]].data);
      let peak = 0;
      for (const v of audio) peak = Math.max(peak, Math.abs(v));
      if (peak < 1e-8) audio.fill(0);
      else for (let i = 0; i < audio.length; i++) audio[i] = Math.max(-1, Math.min(1, audio[i] / peak));
      chunks.push(audio);
    }
    if (!chunks.length) return new Float32Array(0);
    const gap = Math.floor(this.sampleRate * SENTENCE_GAP_S);
    const out = new Float32Array(chunks.reduce((n, c) => n + c.length, 0) + gap * (chunks.length - 1));
    let o = 0;
    chunks.forEach((c, i) => { if (i) o += gap; out.set(c, o); o += c.length; });
    return out;
  }
}

export { prepareUk };
