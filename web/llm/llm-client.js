// Chat models on WebGPU through WebLLM, running in a worker. Only one model is resident at a time.
import { CreateWebWorkerMLCEngine } from "../vendor/web-llm/index.js";
import { CHAT_MODELS, modelUrl } from "../models.js";

const SITE = new URL("../", import.meta.url);
const MAX_HISTORY_CHARS = 9000; // the libraries are compiled for a 4k-token window

let engine = null;
let loadedId = null;
let loading = null;

function appConfig() {
  return {
    model_list: CHAT_MODELS.map((m) => ({
      model: modelUrl(m.repo),
      model_id: m.id,
      model_lib: new URL(`vendor/web-llm/libs/${m.lib}`, SITE).href,
      vram_required_MB: m.vramMB,
      low_resource_required: false,
      overrides: { context_window_size: 4096 },
    })),
  };
}

export function webgpuAvailable() { return typeof navigator !== "undefined" && !!navigator.gpu; }

export async function load(cm, onProgress) {
  if (!webgpuAvailable()) throw new Error("Bu tarayıcıda WebGPU yok. Sohbet modelleri için güncel Chrome veya Edge gerekir.");
  if (loadedId === cm.id && engine) return;
  if (loading) await loading.catch(() => {});
  if (loadedId === cm.id && engine) return;
  const progress = (r) => {
    const pct = Math.round((r.progress || 0) * 100);
    const fetching = /fetch|download/i.test(r.text || "");
    onProgress({ pct: pct >= 100 ? null : pct, text: fetching ? `${cm.name} indiriliyor… %${pct}` : `${cm.name} hazırlanıyor… %${pct}` });
  };
  loading = (async () => {
    if (!engine) {
      const worker = new Worker(new URL("./llm-worker.js", import.meta.url), { type: "module" });
      engine = await CreateWebWorkerMLCEngine(worker, cm.id, { appConfig: appConfig(), initProgressCallback: progress });
    } else {
      engine.setInitProgressCallback(progress);
      await engine.reload(cm.id);
    }
    loadedId = cm.id;
  })();
  try { await loading; } finally { loading = null; }
}

function trimHistory(history) {
  const out = [];
  let chars = 0;
  for (let i = history.length - 1; i >= 0; i--) {
    const m = history[i];
    if (m.role !== "user" && m.role !== "assistant") continue;
    const content = String(m.content || "").slice(0, 6000);
    if (out.length && chars + content.length > MAX_HISTORY_CHARS) break;
    chars += content.length;
    out.unshift({ role: m.role, content });
  }
  while (out.length && out[0].role !== "user") out.shift();
  return out;
}

export async function* stream(cm, system, history, ctrl) {
  const messages = [{ role: "system", content: system }, ...trimHistory(history)];
  const chunks = await engine.chat.completions.create({
    messages, stream: true, temperature: cm.temperature, top_p: cm.top_p,
    repetition_penalty: cm.repetition_penalty, max_tokens: cm.id.includes("code") ? 2048 : 1024,
  });
  for await (const c of chunks) {
    if (ctrl.aborted) { engine.interruptGenerate(); break; }
    const d = c.choices[0]?.delta?.content;
    if (d) yield d;
  }
}

export async function unload() {
  if (engine) { await engine.unload(); loadedId = null; }
}
