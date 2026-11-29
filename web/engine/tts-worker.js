// Text-to-speech worker: runs the Turkish voice (Pocket) and the Piper voices off the main thread.
// Messages in:  {type: "synth", id, text, voice, speed, emotion} | {type: "cancel"} | {type: "warmup", voice}
// Messages out: {type: "result", id, audio (Float32Array), sampleRate} | {type: "error", id, error}
//               {type: "progress", label, loaded, total}

import * as ort from "../vendor/ort/ort.wasm.min.mjs";
import { cachedFetch } from "./fetch-cache.js";
import { PocketTTS } from "./pocket.js";
import { PiperVoice, Phonemizer, prepareUk } from "./piper.js";
import { speakable } from "./textproc.js";
import { timeStretch } from "./wsola.js";

const ROOT = new URL("../", import.meta.url);
const MODELS = new URL("models/tts/", ROOT);
const MAX_CHARS = 1200;

ort.env.wasm.wasmPaths = new URL("vendor/ort/", ROOT).href;
ort.env.logLevel = "error";
ort.env.wasm.numThreads = self.crossOriginIsolated ? Math.max(1, Math.min(4, (navigator.hardwareConcurrency || 4) - 1)) : 1;

let catalogP = null;
const catalog = () => (catalogP ??= fetch(new URL("catalog.json", ROOT)).then((r) => r.json()));
const engines = new Map(); // model -> Promise<engine>
let phonemizerP = null;
let generation = 0;
let queue = Promise.resolve();

function progress(label) {
  let last = 0;
  return (loaded, total) => {
    const now = Date.now();
    if (now - last < 150 && loaded !== total) return;
    last = now;
    self.postMessage({ type: "progress", label, loaded, total });
  };
}
const get = (path, label) => cachedFetch(new URL(path, MODELS).href, { cacheName: "gubiai-tts-v1", onProgress: progress(label) });

async function phonemizer() {
  if (!phonemizerP) {
    phonemizerP = (async () => {
      const base = new URL("vendor/piper/", ROOT);
      const code = await (await fetch(new URL("piper_phonemize.js", base))).text();
      // emscripten glue (UMD): evaluate it and keep the factory
      const create = new Function(`${code}\n;return createPiperPhonemize;`)();
      return Phonemizer.create(create, (f) => new URL(f, base).href);
    })();
  }
  return phonemizerP;
}

async function voiceInfo(voiceId) {
  const cat = await catalog();
  for (const lang of cat.languages) {
    const v = lang.voices.find((x) => x.id === voiceId);
    if (v) return { lang: lang.code, ...v };
  }
  throw new Error(`unknown voice ${voiceId}`);
}

function engineFor(v) {
  if (!engines.has(v.model)) {
    const p = v.model.startsWith("pocket-") ? loadPocket(v.model) : loadPiper(v.model);
    p.catch(() => engines.delete(v.model));
    engines.set(v.model, p);
  }
  return engines.get(v.model);
}

async function loadPocket(model) {
  const dir = `${model}/`;
  const label = "Türkçe ses modeli";
  const bundle = JSON.parse(new TextDecoder().decode(await get(dir + "bundle.json", label)));
  const tokenizer = JSON.parse(new TextDecoder().decode(await get(dir + "tokenizer.json", label)));
  const names = ["text_conditioner", "flow_lm_main_int8_dyn", "flow_lm_flow_int8", "mimi_decoder_int8"];
  const files = [];
  for (const n of names) files.push(await get(`${dir}${n}.onnx`, label));
  const voices = {};
  for (const name of ["female_2", "male_1", "male_2"]) voices[name] = await get(`${dir}voices/${name}.npy`, label);
  const bos = await get(dir + "bos_before_voice.npy", label);
  return PocketTTS.create(ort, {
    bundle, tokenizer, bos, voices,
    models: { text_conditioner: files[0], flow_lm_main: files[1], flow_lm_flow: files[2], mimi_decoder: files[3] },
  }, { dynamicCache: true });
}

async function loadPiper(model) {
  const label = "Ses modeli";
  const [onnx, cfg, phon] = await Promise.all([
    get(`piper/${model}.onnx`, label),
    get(`piper/${model}.onnx.json`, label).then((b) => JSON.parse(new TextDecoder().decode(b))),
    phonemizer(),
  ]);
  return PiperVoice.create(ort, onnx, cfg, phon);
}

async function synth({ text, voice, speed = 1, emotion = null }, gen) {
  const v = await voiceInfo(voice);
  let clean = speakable(text).slice(0, MAX_CHARS).trim();
  const eng = await engineFor(v);
  if (!clean) return { audio: new Float32Array(0), sampleRate: eng.sampleRate };
  speed = Math.min(Math.max(Number(speed) || 1, 0.5), 2);
  const stop = () => gen !== generation;
  let audio;
  if (v.model.startsWith("pocket-")) {
    audio = await eng.synthesize(clean, v.voice, { emotion: emotion || null, shouldStop: stop });
    if (Math.abs(speed - 1) > 0.02 && audio.length) audio = timeStretch(audio, speed);
  } else {
    if (v.lang === "uk") clean = prepareUk(clean);
    audio = await eng.synthesize(clean, { speaker: v.speaker ?? null, lengthScale: 1 / speed });
  }
  return { audio, sampleRate: eng.sampleRate };
}

self.onmessage = (e) => {
  const msg = e.data;
  if (msg.type === "cancel") { generation++; return; }
  if (msg.type === "warmup") {
    queue = queue.then(async () => {
      try {
        const v = await voiceInfo(msg.voice);
        const eng = await engineFor(v);
        if (v.model.startsWith("pocket-")) await eng.voiceState(v.voice);
        self.postMessage({ type: "ready", voice: msg.voice });
      } catch (err) { self.postMessage({ type: "error", id: null, error: String(err.message || err) }); }
    });
    return;
  }
  if (msg.type === "synth") {
    const gen = generation;
    queue = queue.then(async () => {
      if (gen !== generation) { self.postMessage({ type: "result", id: msg.id, audio: new Float32Array(0), sampleRate: 22050, cancelled: true }); return; }
      try {
        const t0 = performance.now();
        const { audio, sampleRate } = await synth(msg, gen);
        self.postMessage({ type: "result", id: msg.id, audio, sampleRate, ms: Math.round(performance.now() - t0),
          cancelled: gen !== generation }, [audio.buffer]);
      } catch (err) {
        self.postMessage({ type: "error", id: msg.id, error: String(err.message || err) });
      }
    });
  }
};
