// Pocket TTS (Kyutai architecture) on ONNX Runtime (web or node), used for Turkish.
// Port of app/tts_pocket.py, whose loop follows KevinAHM/pocket-tts-onnx (CC-BY-4.0).
// `ort` is the onnxruntime module (onnxruntime-web in the browser).

import { SentencePieceBPE } from "./sp-bpe.js";
import { TextFrontend } from "./tr-frontend.js";

export const SENTENCE_GAP_MS = 150;
const FADE_MS = 8;
const EOS_THRESHOLD = -4.0;
const TOKENS_PER_SECOND_ESTIMATE = 3.0;
const GEN_SECONDS_PADDING = 2.0;
// respellings for words the Turkish model would read letter by letter or oddly
export const PRONUNCIATIONS = [["GubiAI Open", "Gubi Ey Ay Opın"], ["GubiAI", "Gubi Ey Ay"], ["AI", "Ey Ay"],
  ["llama.cpp", "lama si pi pi"], ["ChatGPT", "Çet Ci Pi Ti"]];

// Minimal .npy reader (little-endian float32, C order).
export function parseNpy(buf) {
  const u8 = new Uint8Array(buf);
  if (u8[0] !== 0x93 || String.fromCharCode(...u8.slice(1, 6)) !== "NUMPY") throw new Error("not a .npy file");
  const major = u8[6];
  const hlen = major >= 2 ? new DataView(buf).getUint32(8, true) : new DataView(buf).getUint16(8, true);
  const start = major >= 2 ? 12 : 10;
  const header = new TextDecoder().decode(u8.slice(start, start + hlen));
  if (!/'descr':\s*'<f4'/.test(header) || /'fortran_order':\s*True/.test(header)) throw new Error("unsupported .npy: " + header);
  const shape = (header.match(/'shape':\s*\(([^)]*)\)/)[1].match(/\d+/g) || []).map(Number);
  const off = start + hlen;
  return { shape, data: new Float32Array(buf.slice(off, off + 4 * shape.reduce((a, b) => a * b, 1))) };
}

function gauss() {
  let u = 0, v = 0;
  while (u === 0) u = Math.random();
  while (v === 0) v = Math.random();
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
}

const DTYPES = { float32: Float32Array, int64: BigInt64Array, bool: Uint8Array, float16: Uint16Array };

export class PocketTTS {
  // assets: {bundle, tokenizer, models: {text_conditioner, flow_lm_main, flow_lm_flow, mimi_decoder} (ArrayBuffer|Uint8Array),
  //          bos: ArrayBuffer(.npy) | null, voices: {name: ArrayBuffer(.npy)}}
  static async create(ort, assets, { sessionOptions = {}, temperature = 0.3, lsdSteps = 1, dynamicCache = false } = {}) {
    const self = new PocketTTS();
    self.ort = ort;
    const meta = assets.bundle;
    self.meta = meta;
    self.sampleRate = meta.sample_rate;
    self.latentDim = meta.latent_dim;
    self.condDim = meta.conditioning_dim;
    self.frameRate = meta.frame_rate;
    self.padShort = !!meta.pad_with_spaces_for_short_inputs;
    self.removeSemicolons = !!meta.remove_semicolons;
    self.framesAfterEosMeta = meta.model_recommended_frames_after_eos;
    self.insertBos = !!meta.insert_bos_before_voice;
    self.flowManifest = meta.flow_lm_state_manifest;
    self.mimiManifest = meta.mimi_state_manifest;
    self.temperature = temperature;
    self.dynamicCache = dynamicCache;
    self.voiceLens = new Map();
    self.dt = 1 / lsdSteps;
    self.st = Array.from({ length: lsdSteps }, (_, j) => [j * self.dt, j * self.dt + self.dt]);
    self.tokenizer = new SentencePieceBPE(assets.tokenizer);
    self.frontend = new TextFrontend(self.tokenizer, PRONUNCIATIONS);
    self.bos = assets.bos ? parseNpy(assets.bos) : null;
    const mk = (b) => ort.InferenceSession.create(b instanceof Uint8Array ? b : new Uint8Array(b), sessionOptions);
    [self.textConditioner, self.flowMain, self.flowHead, self.decoder] = await Promise.all([
      mk(assets.models.text_conditioner), mk(assets.models.flow_lm_main),
      mk(assets.models.flow_lm_flow), mk(assets.models.mimi_decoder)]);
    self.voiceFiles = assets.voices;
    self.voiceStates = new Map();
    return self;
  }

  tensor(type, data, dims) { return new this.ort.Tensor(type, data, dims); }

  initState(manifest) {
    const state = {};
    for (const e of manifest) {
      const n = e.shape.reduce((a, b) => a * b, 1);
      const Arr = DTYPES[e.dtype];
      const data = new Arr(n);
      if (e.fill === "nan") data.fill(NaN);
      else if (e.fill === "ones") data.fill(e.dtype === "int64" ? 1n : 1);
      state[e.input_name] = this.tensor(e.dtype, data, e.shape);
    }
    return state;
  }

  static update(state, result, manifest) {
    for (const e of manifest) state[e.input_name] = result[e.output_name];
  }

  async voiceState(voice) {
    if (!this.voiceStates.has(voice)) {
      const file = this.voiceFiles[voice];
      if (!file) throw new Error(`unknown voice ${voice}`);
      const v = parseNpy(file);
      const d = this.condDim;
      let emb = v.data;
      if (this.insertBos && this.bos) {
        const joined = new Float32Array(this.bos.data.length + emb.length);
        joined.set(this.bos.data, 0);
        joined.set(emb, this.bos.data.length);
        emb = joined;
      }
      const state = this.initState(this.flowManifest);
      const res = await this.flowMain.run({
        sequence: this.tensor("float32", new Float32Array(0), [1, 0, this.latentDim]),
        text_embeddings: this.tensor("float32", emb, [1, emb.length / d, d]),
        ...state,
      });
      PocketTTS.update(state, res, this.flowManifest);
      this.voiceStates.set(voice, state);
      this.voiceLens.set(voice, emb.length / d);
    }
    return { ...this.voiceStates.get(voice) }; // tensors are immutable inputs; a shallow copy is enough
  }

  // Same preparation as pocket_tts.prepare_text_prompt.
  prompt(text) {
    text = text.trim().replaceAll("\n", " ").replaceAll("\r", " ").split("  ").join(" ");
    if (this.removeSemicolons) text = text.replaceAll(";", ",");
    const words = text.split(/\s+/).filter(Boolean).length;
    const guess = words <= 4 ? 3 : 1;
    const chars = Array.from(text);
    if (!/\p{Lu}/u.test(chars[0])) chars[0] = chars[0].toUpperCase();
    if (/[\p{L}\p{N}]/u.test(chars[chars.length - 1])) chars.push(".");
    text = chars.join("");
    if (this.padShort && text.split(/\s+/).filter(Boolean).length < 5) text = " ".repeat(8) + text;
    return { text, guess };
  }

  prepare(text, emotion = null) { return this.frontend.prepare(text, emotion); }

  // The exported cache holds 1000 positions, but one sentence needs at most voice + text + frame limit.
  // With a graph whose cache length is symbolic (tools/build_web.py), a shorter cache gives identical
  // audio and far less copying per step, which is what limits speed in WebAssembly.
  shrinkCache(base, needed) {
    if (!this.dynamicCache) return { ...base };
    const state = { ...base };
    for (const e of this.flowManifest) {
      if (e.key !== "cache") continue;
      const full = base[e.input_name];
      const [two, b, len, heads, dim] = full.dims;
      const n = Math.min(len, needed);
      if (n === len) continue;
      const block = heads * dim;
      const data = new Float32Array(two * b * n * block);
      for (let i = 0; i < two * b; i++) data.set(full.data.subarray(i * len * block, i * len * block + n * block), i * n * block);
      state[e.input_name] = this.tensor("float32", data, [two, b, n, heads, dim]);
    }
    return state;
  }

  async sentenceLatents(base, sentence, shouldStop, voiceLen = 1000) {
    const { text, guess } = this.prompt(sentence);
    const ids = this.tokenizer.encode(text);
    const framesAfterEos = this.framesAfterEosMeta ?? guess + 2;
    const limitFrames = Math.ceil((ids.length / TOKENS_PER_SECOND_ESTIMATE + GEN_SECONDS_PADDING) * this.frameRate);
    const state = this.shrinkCache(base, voiceLen + ids.length + limitFrames + 4);
    let emb = (await this.textConditioner.run({
      token_ids: this.tensor("int64", BigInt64Array.from(ids, BigInt), [1, ids.length]),
    }))[this.textConditioner.outputNames[0]];
    if (emb.dims.length === 2) emb = this.tensor("float32", emb.data, [1, ...emb.dims]);
    const emptySeq = this.tensor("float32", new Float32Array(0), [1, 0, this.latentDim]);
    const emptyTxt = this.tensor("float32", new Float32Array(0), [1, 0, this.condDim]);
    let res = await this.flowMain.run({ sequence: emptySeq, text_embeddings: emb, ...state });
    PocketTTS.update(state, res, this.flowManifest);

    const limit = limitFrames;
    let curr = this.tensor("float32", new Float32Array(this.latentDim).fill(NaN), [1, 1, this.latentDim]);
    const out = [];
    let eosStep = null;
    const std = this.temperature > 0 ? Math.sqrt(this.temperature) : 0;
    const [condName, eosName] = this.flowMain.outputNames;
    for (let step = 0; step < limit; step++) {
      if (shouldStop && shouldStop()) break;
      res = await this.flowMain.run({ sequence: curr, text_embeddings: emptyTxt, ...state });
      const cond = res[condName];
      const eos = res[eosName].data[0];
      PocketTTS.update(state, res, this.flowManifest);
      if (eosStep === null && eos > EOS_THRESHOLD) eosStep = step;
      if (eosStep !== null && step >= eosStep + framesAfterEos) break;
      let x = new Float32Array(this.latentDim);
      if (std) for (let i = 0; i < x.length; i++) x[i] = gauss() * std;
      for (const [s, t] of this.st) {
        const r = await this.flowHead.run({
          c: cond, s: this.tensor("float32", new Float32Array([s]), [1, 1]),
          t: this.tensor("float32", new Float32Array([t]), [1, 1]), x: this.tensor("float32", x, [1, this.latentDim]),
        });
        const dir = r[this.flowHead.outputNames[0]].data;
        const nx = new Float32Array(this.latentDim);
        for (let i = 0; i < nx.length; i++) nx[i] = x[i] + dir[i] * this.dt;
        x = nx;
      }
      out.push(x);
      curr = this.tensor("float32", x, [1, 1, this.latentDim]);
    }
    return out; // array of Float32Array(latentDim)
  }

  async decode(latents, chunk = 15) {
    const state = this.initState(this.mimiManifest);
    const pieces = [];
    const d = this.latentDim;
    for (let i = 0; i < latents.length; i += chunk) {
      const part = latents.slice(i, i + chunk);
      const flat = new Float32Array(part.length * d);
      part.forEach((f, j) => flat.set(f, j * d));
      const res = await this.decoder.run({ latent: this.tensor("float32", flat, [1, part.length, d]), ...state });
      pieces.push(res[this.decoder.outputNames[0]].data);
      PocketTTS.update(state, res, this.mimiManifest);
    }
    return concat(pieces);
  }

  // Mono Float32Array at sampleRate (empty if there is nothing to say).
  async synthesize(text, voice, { emotion = null, shouldStop = null } = {}) {
    const sentences = this.prepare(text, emotion);
    if (!sentences.length) return new Float32Array(0);
    const base = await this.voiceState(voice);
    const parts = [];
    for (const s of sentences) {
      if (shouldStop && shouldStop()) break;
      const audio = await this.decode(await this.sentenceLatents(base, s, shouldStop, this.voiceLens.get(voice)));
      if (audio.length) parts.push(audio);
    }
    return joinParts(parts, this.sampleRate);
  }
}

function concat(arrays) {
  const out = new Float32Array(arrays.reduce((n, a) => n + a.length, 0));
  let o = 0;
  for (const a of arrays) { out.set(a, o); o += a.length; }
  return out;
}

// Concatenate clips with short fades and a pause between them.
export function joinParts(parts, sampleRate, gapMs = SENTENCE_GAP_MS) {
  if (!parts.length) return new Float32Array(0);
  const fade = Math.floor((sampleRate * FADE_MS) / 1000);
  const gap = new Float32Array(Math.floor((sampleRate * gapMs) / 1000));
  const out = [];
  parts.forEach((p, i) => {
    const part = Float32Array.from(p);
    const n = Math.min(part.length, fade);
    const ramp = (k) => (n > 1 ? k / (n - 1) : 0); // np.linspace(0, 1, n)
    if (i > 0) {
      for (let k = 0; k < n; k++) part[k] *= ramp(k);
      out.push(gap);
    }
    if (i < parts.length - 1) for (let k = 0; k < n; k++) part[part.length - n + k] *= 1 - ramp(k);
    out.push(part);
  });
  return concat(out);
}
