/* GubiAI web: text-to-speech studio, chat and image generation, all running in the browser. */
import { CHAT_MODELS, IMAGE_MODEL, brand, stripCjk, setCatalog } from "./models.js";

const $ = (s) => document.querySelector(s);
const store = {
  get(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* full or private mode */ } },
};

const MODELS = [
  { id: "tts", mode: "tts", label: "🔊 Seslendirme · 30 ses" },
  ...CHAT_MODELS.map((m) => ({ id: m.id, mode: "chat", label: `${m.icon} ${m.name}` })),
  { id: IMAGE_MODEL.id, mode: "image", label: `🎨 ${IMAGE_MODEL.name}` },
];

const state = {
  catalog: null,
  lang: store.get("gubiai.lang", null),
  model: store.get("gubiai.model", "tts"),
  chats: store.get("gubiai.chats", []),
  current: store.get("gubiai.current", null),
  ttsHistory: store.get("gubiai.ttsHistory", []),
  busy: false,
  abort: null,
};
const modelInfo = () => MODELS.find((m) => m.id === state.model) || MODELS[0];
const mode = () => modelInfo().mode;

const t = (key) => {
  const pack = window.I18N[state.lang] || window.I18N.en;
  return pack[key] ?? window.I18N.tr[key] ?? window.I18N.en[key] ?? key;
};
const fmt = (key, vals) => t(key).replace(/\{(\w+)\}/g, (_, k) => (k in vals ? vals[k] : `{${k}}`));

// ------------------------------------------------------------------ status line + download progress
const status = { text: "", kind: "", pct: null };
function setStatus(text, kind = "", pct = null) {
  Object.assign(status, { text, kind, pct });
  const el = $("#status");
  el.className = `status ${kind}`;
  el.querySelector(".status-text").textContent = text;
  $("#progress").hidden = pct === null;
  if (pct !== null) $("#progressBar").style.width = `${Math.max(2, Math.min(100, pct))}%`;
}
const mb = (n) => (n / 1e6).toFixed(n > 1e8 ? 0 : 1);

// ------------------------------------------------------------------ markdown (safe, tiny)
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
function inline(s) {
  return s.replace(/`([^`\n]+)`/g, "<code>$1</code>").replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>");
}
function renderMarkdown(src) {
  // GubiAI 2.0 writes image ideas as <gorsel>prompt</gorsel>: shown as a card that opens Gubi Image
  src = src.replace(/<gorsel>([\s\S]*?)(<\/gorsel>|$)/g, (_, p) => `\u0000G${encodeURIComponent(p.trim())}\u0000`);
  const parts = src.split(/```/);
  let html = "";
  parts.forEach((part, i) => {
    if (i % 2 === 1) {
      const nl = part.indexOf("\n");
      const lang = nl > 0 ? part.slice(0, nl).trim() : "";
      const code = nl >= 0 ? part.slice(nl + 1) : part;
      html += `<div class="code"><div class="code-head"><span>${esc(lang)}</span><button class="tool" data-copycode>${esc(t("copy"))}</button></div><pre><code>${esc(code.replace(/\n$/, ""))}</code></pre></div>`;
      return;
    }
    const lines = esc(part).split("\n");
    let list = null, para = [];
    const flushPara = () => { if (para.length) { html += `<p>${inline(para.join("<br>"))}</p>`; para = []; } };
    const flushList = () => { if (list) { html += `<${list.tag}>${list.items.map((x) => `<li>${inline(x)}</li>`).join("")}</${list.tag}>`; list = null; } };
    for (const line of lines) {
      const ul = line.match(/^\s*[-*•]\s+(.*)$/);
      const ol = line.match(/^\s*\d+[.)]\s+(.*)$/);
      const h = line.match(/^\s*#{1,6}\s+(.*)$/);
      if (ul || ol) {
        flushPara();
        const tag = ul ? "ul" : "ol";
        if (!list || list.tag !== tag) { flushList(); list = { tag, items: [] }; }
        list.items.push((ul || ol)[1]);
      } else if (h) { flushPara(); flushList(); html += `<p><strong>${inline(h[1])}</strong></p>`; }
      else if (!line.trim()) { flushPara(); flushList(); }
      else { flushList(); para.push(line); }
    }
    flushPara(); flushList();
  });
  return html.replace(/\u0000G([^\u0000]*)\u0000/g, (_, p) => {
    const prompt = decodeURIComponent(p);
    return `<div class="gorsel"><div class="gorsel-text">🎨 ${esc(prompt)}</div><button class="btn primary" data-draw="${esc(prompt)}">${esc(t("drawIt"))}</button></div>`;
  });
}

// ------------------------------------------------------------------ text-to-speech client (worker)
class TtsClient {
  constructor() {
    this.worker = null;
    this.seq = 0;
    this.pending = new Map();
  }
  ensure() {
    if (this.worker) return;
    this.worker = new Worker(new URL("./engine/tts-worker.js", import.meta.url), { type: "module" });
    this.worker.onmessage = (e) => {
      const m = e.data;
      if (m.type === "progress") {
        const pct = m.total ? (100 * m.loaded) / m.total : null;
        setStatus(`${m.label}: ${mb(m.loaded)}${m.total ? " / " + mb(m.total) : ""} MB`, "", pct);
        if (m.total && m.loaded >= m.total) setTimeout(() => { if (status.pct !== null && status.pct >= 100) setStatus(t("ready"), "ok"); }, 400);
        return;
      }
      if (m.type === "ready") { if (status.pct !== null || !status.text) setStatus(t("ready"), "ok"); return; }
      const p = this.pending.get(m.id);
      if (m.type === "error" && !p) { setStatus(m.error, "error"); return; }
      if (!p) return;
      this.pending.delete(m.id);
      if (m.type === "error") p.reject(new Error(m.error));
      else { if (status.pct !== null) setStatus(t("ready"), "ok"); p.resolve(m); }
    };
    this.worker.onerror = (e) => setStatus(`${t("errorPrefix")}: ${e.message || "worker"}`, "error");
  }
  synth(text, voice, speed, emotion) {
    this.ensure();
    const id = ++this.seq;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.worker.postMessage({ type: "synth", id, text, voice, speed, emotion });
    });
  }
  cancel() { if (this.worker) this.worker.postMessage({ type: "cancel" }); }
  warmup(voice) { this.ensure(); this.worker.postMessage({ type: "warmup", voice }); }
}
const tts = new TtsClient();

function makeWav(chunks, rate) {
  const n = chunks.reduce((a, c) => a + c.length, 0);
  const buf = new ArrayBuffer(44 + n * 2);
  const v = new DataView(buf);
  const str = (o, x) => { for (let i = 0; i < x.length; i++) v.setUint8(o + i, x.charCodeAt(i)); };
  str(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); str(8, "WAVE");
  str(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
  str(36, "data"); v.setUint32(40, n * 2, true);
  let o = 44;
  for (const c of chunks) for (let i = 0; i < c.length; i++, o += 2) v.setInt16(o, Math.max(-1, Math.min(1, c[i])) * 32767, true);
  return new Blob([buf], { type: "audio/wav" });
}

// Finds sentence ends in streaming text, outside code fences.
function sentenceEnds(text, from) {
  const ends = [];
  const re = /[.!?…。！？]+["'”»)\]]*(?=\s)|\n/g;
  re.lastIndex = from;
  let m;
  while ((m = re.exec(text))) {
    const end = m.index + m[0].length;
    if (((text.slice(0, end).match(/```/g) || []).length) % 2 === 1) continue;
    ends.push(end);
  }
  return ends;
}

// Splits free text into speakable pieces with offsets (sentences; long ones at commas/spaces).
function speechSegments(text, maxLen = 300) {
  const segs = [];
  const push = (s, e) => {
    while (s < e && /\s/.test(text[s])) s++;
    while (e > s && /\s/.test(text[e - 1])) e--;
    if (e <= s) return;
    if (!/[\p{L}\p{N}]/u.test(text.slice(s, e))) {
      if (segs.length && s - segs[segs.length - 1].end < 4) segs[segs.length - 1].end = e;
      return;
    }
    if (e - s <= maxLen) { segs.push({ start: s, end: e }); return; }
    const win = text.slice(s, s + maxLen);
    const marks = [...win.matchAll(/[,;:–—]\s/g)];
    const m = marks.length ? marks[marks.length - 1] : null;
    let cut;
    if (m && m.index > maxLen * 0.4) cut = s + m.index + 1;
    else { const sp = win.lastIndexOf(" "); cut = sp > maxLen * 0.4 ? s + sp : s + maxLen; }
    push(s, cut); push(cut, e);
  };
  let from = 0;
  for (const end of sentenceEnds(text, 0)) { push(from, end); from = end; }
  push(from, text.length);
  return segs;
}

class Speaker {
  constructor() { this.queue = []; this.gen = 0; this.audio = new Audio(); this.playing = false; }
  get active() { return this.playing || this.queue.length > 0; }
  say(text, voice, speed, emotion, tag = null) {
    text = (text || "").trim();
    if (!text || !/[\p{L}\p{N}]/u.test(text)) return;
    this.queue.push({ text, voice, speed, emotion: emotion || "", tag, gen: this.gen, job: null });
    this._prefetch();
    this._pump();
    this._changed();
  }
  _prefetch() {
    for (const item of this.queue.slice(0, 2)) {
      if (item.job) continue;
      item.job = tts.synth(item.text, item.voice, item.speed, item.emotion)
        .then((r) => (r.cancelled || !r.audio.length ? null : makeWav([r.audio], r.sampleRate)))
        .catch((err) => { setStatus(`${t("errorPrefix")}: ${err.message}`, "error"); return null; });
    }
  }
  async _pump() {
    if (this.playing) return;
    this.playing = true;
    while (this.queue.length) {
      this._prefetch();
      const item = this.queue.shift();
      this._prefetch();
      const blob = await item.job;
      if (item.gen !== this.gen) continue;
      if (!blob) { if (this.onfail) this.onfail(item.tag); continue; }
      const url = URL.createObjectURL(blob);
      if (this.onitem) this.onitem(item.tag);
      await new Promise((resolve) => {
        this.audio.src = url;
        this.audio.onended = this.audio.onerror = () => resolve();
        this._stopResolve = resolve;
        this.audio.play().catch(() => resolve());
      });
      URL.revokeObjectURL(url);
    }
    this.playing = false;
    this._changed();
  }
  stop() {
    this.gen++;
    this.queue = [];
    tts.cancel();
    try { this.audio.pause(); } catch { /* ignore */ }
    if (this._stopResolve) this._stopResolve();
    this._changed();
  }
  _changed() { if (this.onchange) this.onchange(); }
}
const speaker = new Speaker();

// ------------------------------------------------------------------ languages + voices
function langInfo(code) { return state.catalog.languages.find((l) => l.code === code); }
function voiceFor(lang) {
  const info = langInfo(lang);
  const saved = store.get(`gubiai.voice.${lang}`, null);
  return info.voices.find((v) => v.id === saved) ? saved : info.voices[0].id;
}
const emotionFor = (lang) => (lang === "tr" ? $("#emotion").value : "");
const ttsSettings = () => ({ voice: voiceFor(state.lang), speed: parseFloat($("#speed").value), emotion: emotionFor(state.lang) });

// ------------------------------------------------------------------ text-to-speech studio
const studio = { active: false, segs: [], text: "", current: -1, exporting: null, error: "", notice: "" };

function renderTts() {
  const text = $("#ttsText").value;
  const chars = text.trim().length;
  let info = chars ? fmt("ttsInfo", { chars: chars.toLocaleString(), parts: speechSegments(text).length }) : "";
  if (studio.notice) info = studio.notice;
  if (studio.active && studio.current >= 0) info = fmt("ttsReading", { i: studio.current + 1, n: studio.segs.length });
  if (studio.exporting) info = fmt("ttsPreparing", { i: studio.exporting.done, n: studio.exporting.total });
  if (studio.error) info = studio.error;
  const el = $("#ttsInfo");
  el.textContent = info;
  el.classList.toggle("err", !!studio.error);
  const play = $("#ttsPlay");
  play.textContent = studio.active ? `■ ${t("ttsStop")}` : `▶ ${t("ttsPlay")}`;
  play.classList.toggle("stop", studio.active);
  play.disabled = !chars && !studio.active;
  const dl = $("#ttsDownload");
  dl.textContent = studio.exporting ? `✕ ${t("ttsCancel")}` : `⬇ ${t("ttsDownload")}`;
  dl.disabled = !chars && !studio.exporting;
  $("#ttsClear").disabled = !chars || studio.active;
  $("#ttsSample").disabled = studio.active;
}

function renderTtsPreview() {
  const pv = $("#ttsPreview"), ta = $("#ttsText");
  if (!studio.active) { pv.hidden = true; ta.hidden = false; return; }
  let html = "", pos = 0;
  studio.segs.forEach((sg, i) => {
    const cls = i === studio.current ? " now" : i < studio.current ? " done" : "";
    html += esc(studio.text.slice(pos, sg.start)) + `<span class="seg${cls}" data-seg="${i}">${esc(studio.text.slice(sg.start, sg.end))}</span>`;
    pos = sg.end;
  });
  pv.innerHTML = html + esc(studio.text.slice(pos));
  ta.hidden = true;
  pv.hidden = false;
  const now = pv.querySelector(".now");
  if (now) now.scrollIntoView({ block: "nearest" });
}

function renderTtsList() {
  const list = $("#ttsList");
  if (!state.ttsHistory.length) { list.innerHTML = `<div class="list-empty">${esc(t("ttsNoRecent"))}</div>`; return; }
  list.innerHTML = state.ttsHistory.map((h) => `
    <div class="chat-item" data-tts="${h.id}">
      <span class="lang">${esc((h.lang || "").toUpperCase())}</span>
      <span class="title">${esc(h.text.slice(0, 80))}</span>
      <button class="del" data-ttsdel="${h.id}" title="${esc(t("del"))}">✕</button>
    </div>`).join("");
}

const uid = () => Math.random().toString(36).slice(2, 10) + Date.now().toString(36);
function rememberText(text) {
  const s = text.trim().slice(0, 20000);
  if (!s) return;
  state.ttsHistory = [{ id: uid(), text: s, lang: state.lang, ts: Date.now() }, ...state.ttsHistory.filter((h) => h.text !== s)].slice(0, 30);
  store.set("gubiai.ttsHistory", state.ttsHistory);
  renderTtsList();
}
function setTtsText(text) {
  $("#ttsText").value = text;
  store.set("gubiai.ttsText", text);
  studio.error = studio.notice = "";
  renderTts();
}

function ttsPlay(start = 0) {
  const text = $("#ttsText").value;
  const segs = speechSegments(text);
  if (!segs.length) return;
  speaker.stop();
  Object.assign(studio, { active: true, segs, text, current: start, error: "", notice: "" });
  const { voice, speed, emotion } = ttsSettings();
  for (let i = start; i < segs.length; i++) speaker.say(text.slice(segs[i].start, segs[i].end), voice, speed, emotion, i);
  rememberText(text);
  renderTtsPreview();
  renderTts();
}
function ttsFinish() {
  if (!studio.active) return;
  studio.active = false;
  studio.current = -1;
  renderTtsPreview();
  renderTts();
}
function ttsStop() { speaker.stop(); ttsFinish(); }

const fileStamp = () => {
  const d = new Date(), z = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}${z(d.getMonth() + 1)}${z(d.getDate())}-${z(d.getHours())}${z(d.getMinutes())}${z(d.getSeconds())}`;
};
function download(blob, name) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 120000);
}

async function ttsDownload() {
  if (studio.exporting) { studio.exporting.cancel = true; tts.cancel(); return; }
  const text = $("#ttsText").value;
  const segs = speechSegments(text);
  if (!segs.length) return;
  const job = { cancel: false, done: 0, total: segs.length };
  Object.assign(studio, { exporting: job, error: "", notice: "" });
  renderTts();
  const { voice, speed, emotion } = ttsSettings();
  const chunks = [];
  let rate = 0;
  try {
    for (const sg of segs) {
      if (job.cancel) break;
      const r = await tts.synth(text.slice(sg.start, sg.end), voice, speed, emotion);
      if (job.cancel) break;
      if (!rate) rate = r.sampleRate;
      if (chunks.length) chunks.push(new Float32Array(Math.round(rate * 0.25)));
      chunks.push(r.audio);
      job.done++;
      renderTts();
    }
    if (!job.cancel && chunks.length) {
      const blob = makeWav(chunks, rate);
      const v = langInfo(state.lang).voices.find((x) => x.id === voice);
      const label = (v ? v.label : voice).replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-|-$/g, "");
      const name = `gubiai-${state.lang}-${label}-${fileStamp()}.wav`;
      download(blob, name);
      const seconds = chunks.reduce((n, c) => n + c.length, 0) / rate;
      window.GubiAI.lastWav = { name, blob, seconds, rate };
      studio.notice = fmt("ttsSaved", { name, sec: seconds.toFixed(1) });
      rememberText(text);
    }
  } catch (err) {
    studio.error = `${t("errorPrefix")}: ${err.message}`;
  } finally {
    studio.exporting = null;
    renderTts();
  }
}

// ------------------------------------------------------------------ chat
let llm = null; // lazily imported (pulls in the WebGPU runtime)
async function chatEngine() {
  if (!llm) llm = await import("./llm/llm-client.js");
  return llm;
}
const save = () => { store.set("gubiai.chats", state.chats.slice(0, 200)); store.set("gubiai.current", state.current); };
const currentChat = () => state.chats.find((c) => c.id === state.current) || null;
const chatModel = () => CHAT_MODELS.find((m) => m.id === state.model) || CHAT_MODELS[0];

function newChat() {
  speaker.stop();
  state.current = null;
  save();
  renderAll();
  $("#input").focus();
}

function renderChatList() {
  const chats = state.chats.filter((c) => (c.model || CHAT_MODELS[0].id) === state.model);
  $("#chatList").innerHTML = chats.length ? chats.map((c) => `
    <div class="chat-item ${c.id === state.current ? "active" : ""}" data-id="${c.id}">
      <span class="lang">${esc((c.lang || "").toUpperCase())}</span>
      <span class="title">${esc(c.title || "…")}</span>
      <button class="del" data-del="${c.id}" title="${esc(t("del"))}">✕</button>
    </div>`).join("") : `<div class="list-empty">${esc(t("noChats"))}</div>`;
}

function msgEl(m, idx) {
  const div = document.createElement("div");
  div.className = `msg ${m.role}`;
  div.dataset.idx = idx;
  const avatar = m.role === "assistant" ? "G" : "🙂";
  const body = m.role === "assistant" ? renderMarkdown(m.content || "") : esc(m.content || "");
  div.innerHTML = `<div class="avatar">${avatar}</div><div class="bubble ${m.error ? "err" : ""}">${body}${
    m.role === "assistant" && !m.error ? `<div class="tools">
      <button class="tool" data-speak="${idx}">🔊 ${esc(t("speak"))}</button>
      <button class="tool" data-copy="${idx}">${esc(t("copy"))}</button>
      ${m.meta ? `<span class="meta">${esc(m.meta)}</span>` : ""}
    </div>` : ""}</div>`;
  return div;
}

function renderMessages() {
  const box = $("#messages");
  const chat = currentChat();
  box.innerHTML = "";
  if (!chat || !chat.messages.length) {
    const cm = chatModel();
    const sugg = (cm.suggestions || t("suggestions")).map((s) => `<button type="button" data-suggest="${esc(s)}">${esc(s)}</button>`).join("");
    box.innerHTML = `<div class="empty"><img src="icon.svg" alt=""><h1>${esc(cm.name)}</h1>
      <p>${esc(cm.blurb)}</p><p class="small">${esc(fmt("chatSize", { gb: cm.sizeGB }))}</p><div class="suggest">${sugg}</div></div>`;
    return;
  }
  chat.messages.forEach((m, i) => box.appendChild(msgEl(m, i)));
  box.scrollTop = box.scrollHeight;
}

function renderSendBtn() {
  const b = $("#sendBtn");
  b.classList.toggle("stop", state.busy);
  b.setAttribute("aria-label", state.busy ? t("stop") : t("send"));
  b.innerHTML = state.busy
    ? '<svg viewBox="0 0 24 24" width="18" height="18"><rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor"/></svg>'
    : '<svg viewBox="0 0 24 24" width="20" height="20"><path fill="currentColor" d="M3.4 20.4 21 12 3.4 3.6l.1 6.5L15 12l-11.5 1.9z"/></svg>';
}

async function send(text) {
  text = (text || "").trim();
  if (!text || state.busy) return;
  speaker.stop();
  const cm = chatModel();
  let chat = currentChat();
  if (!chat || (chat.model || CHAT_MODELS[0].id) !== cm.id) {
    chat = { id: uid(), title: text.slice(0, 48), lang: state.lang, model: cm.id, messages: [], created: Date.now() };
    state.chats.unshift(chat);
    state.current = chat.id;
  }
  chat.messages.push({ role: "user", content: text });
  const reply = { role: "assistant", content: "", lang: state.lang };
  chat.messages.push(reply);
  state.chats = [chat, ...state.chats.filter((c) => c.id !== chat.id)];
  save();
  renderChatList();
  renderMessages();
  const box = $("#messages");
  const node = box.lastElementChild;
  const bubble = node.querySelector(".bubble");
  bubble.innerHTML = "";
  bubble.classList.add("cursor");

  const auto = $("#autoRead").checked;
  const { voice, speed, emotion } = ttsSettings();
  let spokenTo = 0;
  const speakUpTo = (final) => {
    if (!auto) return;
    for (const end of sentenceEnds(reply.content, spokenTo)) {
      const seg = reply.content.slice(spokenTo, end);
      if (seg.trim().length < 2) continue;
      speaker.say(seg, voice, speed, emotion);
      spokenTo = end;
    }
    if (final && spokenTo < reply.content.length) { speaker.say(reply.content.slice(spokenTo), voice, speed, emotion); spokenTo = reply.content.length; }
  };

  state.busy = true;
  renderSendBtn();
  const ctrl = { aborted: false };
  state.abort = ctrl;
  const t0 = performance.now();
  let tokens = 0;
  try {
    const engine = await chatEngine();
    await engine.load(cm, (p) => setStatus(p.text, "", p.pct));
    setStatus(fmt("writing", { name: cm.name }), "ok");
    const history = chat.messages.slice(0, -1).map((m) => ({ role: m.role, content: m.content }));
    const system = cm.system(state.lang);
    for await (const piece of engine.stream(cm, system, history, ctrl)) {
      tokens++;
      reply.content = stripCjk(brand(reply.content + piece));
      bubble.innerHTML = renderMarkdown(reply.content);
      box.scrollTop = box.scrollHeight;
      speakUpTo(false);
    }
    speakUpTo(true);
    const secs = (performance.now() - t0) / 1000;
    reply.meta = `${tokens} tok · ${secs.toFixed(1)}s`;
    setStatus(t("ready"), "ok");
  } catch (err) {
    if (ctrl.aborted) speakUpTo(true);
    else {
      reply.error = true;
      reply.content = `${t("errorPrefix")}: ${err.message || err}`;
      setStatus(reply.content, "error");
    }
  } finally {
    state.busy = false;
    state.abort = null;
    if (!reply.content) reply.content = "…";
    save();
    if (state.current === chat.id) node.replaceWith(msgEl(reply, chat.messages.length - 1));
    renderSendBtn();
    box.scrollTop = box.scrollHeight;
  }
}

function speakMessage(idx, btn) {
  const chat = currentChat();
  if (!chat) return;
  if (speaker.active) { speaker.stop(); return; }
  const msg = chat.messages[idx];
  const mlang = msg.lang && langInfo(msg.lang) ? msg.lang : state.lang;
  const voice = voiceFor(mlang), speed = parseFloat($("#speed").value), emotion = emotionFor(mlang);
  const text = msg.content.replace(/<gorsel>[\s\S]*?(<\/gorsel>|$)/g, " ");
  let from = 0;
  for (const end of sentenceEnds(text, 0)) { speaker.say(text.slice(from, end), voice, speed, emotion); from = end; }
  if (from < text.length) speaker.say(text.slice(from), voice, speed, emotion);
  if (btn) btn.classList.add("on");
}

// ------------------------------------------------------------------ image
let imgEngine = null;
const images = { items: [], busy: false };
async function loadImages() {
  try { images.items = (await (await import("./image/gallery.js")).listImages()).slice(0, 40); } catch { images.items = []; }
  renderImgList();
}
function renderImgList() {
  $("#imgList").innerHTML = images.items.length
    ? images.items.map((it) => `<img src="${it.url}" alt="${esc(it.prompt)}" title="${esc(it.prompt)}" data-img="${it.id}">`).join("")
    : `<div class="list-empty">${esc(t("imgNoRecent"))}</div>`;
}
function renderImgBtn() {
  const b = $("#imgBtn");
  b.classList.toggle("stop", images.busy);
  b.innerHTML = images.busy
    ? '<svg viewBox="0 0 24 24" width="18" height="18"><rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor"/></svg>'
    : '<svg viewBox="0 0 24 24" width="20" height="20"><path fill="currentColor" d="M12 2l2.4 6.6L21 11l-6.6 2.4L12 20l-2.4-6.6L3 11l6.6-2.4z"/></svg>';
}
function showImage(it) {
  $("#imgStage").innerHTML = `<figure><img src="${it.url}" alt=""><figcaption>${esc(it.prompt)}
    <button class="tool" data-imgdl="${it.id}">⬇ PNG</button></figcaption></figure>`;
}
async function generateImage(prompt) {
  prompt = (prompt || "").trim();
  if (!prompt) return;
  if (images.busy) { if (imgEngine) imgEngine.cancel(); return; }
  images.busy = true;
  renderImgBtn();
  $("#imgStage").innerHTML = `<div class="img-wait"><div class="spinner"></div><p id="imgWaitText">${esc(t("imgStarting"))}</p></div>`;
  const size = parseInt($("#imgSize").value, 10);
  try {
    imgEngine = imgEngine || (await import("./image/image-client.js"));
    const res = await imgEngine.generate({ prompt, width: size, height: size }, (p) => {
      setStatus(p.text, "", p.pct ?? null);
      const w = $("#imgWaitText");
      if (w) w.textContent = p.text;
    });
    if (res) {
      const gallery = await import("./image/gallery.js");
      const it = await gallery.saveImage(res.blob, prompt, { width: size, height: size, ms: res.ms });
      images.items = [it, ...images.items].slice(0, 40);
      renderImgList();
      showImage(it);
      setStatus(fmt("imgDone", { s: (res.ms / 1000).toFixed(1) }), "ok");
    } else {
      $("#imgStage").innerHTML = "";
      setStatus(t("ready"), "ok");
    }
  } catch (err) {
    $("#imgStage").innerHTML = `<div class="img-wait err">${esc(t("errorPrefix"))}: ${esc(err.message || err)}</div>`;
    setStatus(`${t("errorPrefix")}: ${err.message || err}`, "error");
  } finally {
    images.busy = false;
    renderImgBtn();
  }
}

// ------------------------------------------------------------------ rendering
function applyI18n() {
  document.documentElement.lang = state.lang;
  document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  $("#input").placeholder = t("placeholder");
  $("#ttsText").placeholder = t("ttsPlaceholder");
  $("#imgPrompt").placeholder = t("imgPlaceholder");
  $("#aboutText").textContent = t("aboutText");
}

function renderModels() {
  const sel = $("#modelSelect");
  sel.innerHTML = MODELS.map((m) => `<option value="${m.id}">${esc(m.label)}</option>`).join("");
  sel.value = state.model;
  const info = modelInfo();
  let note = "";
  if (info.mode === "chat") note = chatModel().blurb;
  else if (info.mode === "image") note = IMAGE_MODEL.blurb;
  else note = t("ttsNote");
  $("#modelNote").textContent = note;
}

function renderMode() {
  const m = mode();
  $("#sideChat").hidden = m !== "chat";
  $("#sideTts").hidden = m !== "tts";
  $("#sideImage").hidden = m !== "image";
  $("#messages").hidden = m !== "chat";
  $("#composer").hidden = m !== "chat";
  $("#ttsView").hidden = m !== "tts";
  $("#imageView").hidden = m !== "image";
  $("#autoReadCtl").hidden = m !== "chat";
  $("#imgCtl").hidden = m !== "image";
  document.querySelectorAll(".voice-ctl").forEach((el) => { el.hidden = m === "image" || (el.id === "emotionCtl" && state.lang !== "tr"); });
}

function renderLangs() {
  const sel = $("#langSelect");
  sel.innerHTML = state.catalog.languages.map((l) => `<option value="${l.code}">${esc(l.name)} (${l.code.toUpperCase()})</option>`).join("");
  sel.value = state.lang;
}

function renderVoices() {
  const info = langInfo(state.lang);
  const active = voiceFor(state.lang);
  $("#voicePills").innerHTML = info.voices.map((v) => {
    const g = v.gender === "f" ? "♀" : "♂";
    return `<button type="button" class="voice-pill ${v.id === active ? "active" : ""}" data-voice="${v.id}" role="radio"
      aria-checked="${v.id === active}">${esc(v.label)} <span class="g">${g}</span></button>`;
  }).join("");
}

function renderAll() {
  applyI18n();
  renderModels();
  renderMode();
  renderLangs();
  renderVoices();
  renderTts();
  renderTtsPreview();
  renderTtsList();
  renderChatList();
  renderMessages();
  renderSendBtn();
  renderImgBtn();
  if (!status.text) setStatus(t("ready"), "ok");
}

function setModel(id) {
  if (id === state.model) return;
  ttsStop();
  if (state.busy && state.abort) state.abort.aborted = true;
  state.model = id;
  store.set("gubiai.model", id);
  if (mode() === "chat") {
    const chat = currentChat();
    if (chat && (chat.model || CHAT_MODELS[0].id) !== id) state.current = null;
  }
  renderAll();
  $("#sidebar").classList.remove("open");
  if (mode() === "image" && !images.items.length) loadImages();
  (mode() === "chat" ? $("#input") : mode() === "image" ? $("#imgPrompt") : $("#ttsText")).focus();
}

// ------------------------------------------------------------------ events
function bind() {
  $("#modelSelect").addEventListener("change", (e) => setModel(e.target.value));
  $("#composer").addEventListener("submit", (e) => {
    e.preventDefault();
    if (state.busy) { if (state.abort) state.abort.aborted = true; return; }
    const v = $("#input").value;
    $("#input").value = "";
    autosize();
    send(v);
  });
  const input = $("#input");
  const autosize = () => { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, 200) + "px"; };
  input.addEventListener("input", autosize);
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("#composer").requestSubmit(); }
  });
  $("#imgComposer").addEventListener("submit", (e) => { e.preventDefault(); generateImage($("#imgPrompt").value); });
  $("#imgPrompt").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("#imgComposer").requestSubmit(); }
  });
  $("#newChat").addEventListener("click", newChat);
  $("#langSelect").addEventListener("change", (e) => {
    ttsStop();
    const wasSample = $("#ttsText").value === t("ttsSampleText");
    state.lang = e.target.value;
    store.set("gubiai.lang", state.lang);
    if (wasSample) setTtsText(t("ttsSampleText"));
    renderAll();
  });
  $("#voicePills").addEventListener("click", (e) => {
    const b = e.target.closest("[data-voice]");
    if (!b) return;
    store.set(`gubiai.voice.${state.lang}`, b.dataset.voice);
    renderVoices();
    tts.warmup(b.dataset.voice);
  });
  $("#speed").addEventListener("input", (e) => {
    $("#speedVal").textContent = `${parseFloat(e.target.value).toFixed(1)}×`;
    store.set("gubiai.speed", e.target.value);
  });
  $("#emotion").addEventListener("change", (e) => store.set("gubiai.emotion", e.target.value));
  $("#autoRead").addEventListener("change", (e) => { store.set("gubiai.auto", e.target.checked); if (!e.target.checked) speaker.stop(); });
  $("#chatList").addEventListener("click", (e) => {
    const del = e.target.closest("[data-del]");
    if (del) {
      e.stopPropagation();
      if (!confirm(t("confirmDelete"))) return;
      state.chats = state.chats.filter((c) => c.id !== del.dataset.del);
      if (state.current === del.dataset.del) state.current = null;
      save();
      renderAll();
      return;
    }
    const item = e.target.closest("[data-id]");
    if (!item) return;
    speaker.stop();
    state.current = item.dataset.id;
    const chat = currentChat();
    if (chat && chat.lang && chat.lang !== state.lang && langInfo(chat.lang)) { state.lang = chat.lang; store.set("gubiai.lang", state.lang); }
    save();
    renderAll();
    $("#sidebar").classList.remove("open");
  });
  $("#messages").addEventListener("click", (e) => {
    const s = e.target.closest("[data-suggest]");
    if (s) return send(s.dataset.suggest);
    const sp = e.target.closest("[data-speak]");
    if (sp) return speakMessage(parseInt(sp.dataset.speak, 10), sp);
    const draw = e.target.closest("[data-draw]");
    if (draw) { const p = draw.dataset.draw; setModel(IMAGE_MODEL.id); $("#imgPrompt").value = p; generateImage(p); return; }
    const cc = e.target.closest("[data-copycode]");
    if (cc) { navigator.clipboard?.writeText(cc.closest(".code").querySelector("code").textContent); return; }
    const cp = e.target.closest("[data-copy]");
    if (cp) {
      navigator.clipboard?.writeText(currentChat().messages[parseInt(cp.dataset.copy, 10)].content);
      cp.textContent = t("copied");
      setTimeout(() => { cp.textContent = t("copy"); }, 1200);
    }
  });
  $("#imgList").addEventListener("click", (e) => {
    const im = e.target.closest("[data-img]");
    const it = im && images.items.find((x) => x.id === im.dataset.img);
    if (it) { showImage(it); $("#imgPrompt").value = it.prompt; $("#sidebar").classList.remove("open"); }
  });
  $("#imgStage").addEventListener("click", (e) => {
    const b = e.target.closest("[data-imgdl]");
    const it = b && images.items.find((x) => x.id === b.dataset.imgdl);
    if (it) download(it.blob, `gubi-image-${fileStamp()}.png`);
  });
  $("#menuBtn").addEventListener("click", () => $("#sidebar").classList.toggle("open"));
  $("#aboutBtn").addEventListener("click", () => $("#aboutDlg").showModal());

  const ttsText = $("#ttsText");
  ttsText.addEventListener("input", () => { store.set("gubiai.ttsText", ttsText.value); studio.error = studio.notice = ""; renderTts(); });
  ttsText.addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); ttsPlay(); } });
  $("#ttsPlay").addEventListener("click", () => (studio.active ? ttsStop() : ttsPlay()));
  $("#ttsDownload").addEventListener("click", ttsDownload);
  $("#ttsClear").addEventListener("click", () => { setTtsText(""); ttsText.focus(); });
  $("#ttsSample").addEventListener("click", () => {
    const cur = ttsText.value.trim();
    if (cur && cur !== t("ttsSampleText") && !confirm(t("ttsReplace"))) return;
    setTtsText(t("ttsSampleText"));
  });
  $("#ttsPreview").addEventListener("click", (e) => { const seg = e.target.closest("[data-seg]"); if (seg) ttsPlay(parseInt(seg.dataset.seg, 10)); });
  $("#ttsList").addEventListener("click", (e) => {
    const del = e.target.closest("[data-ttsdel]");
    if (del) {
      e.stopPropagation();
      state.ttsHistory = state.ttsHistory.filter((h) => h.id !== del.dataset.ttsdel);
      store.set("gubiai.ttsHistory", state.ttsHistory);
      renderTtsList();
      return;
    }
    const item = e.target.closest("[data-tts]");
    const h = item && state.ttsHistory.find((x) => x.id === item.dataset.tts);
    if (!h) return;
    ttsStop();
    if (h.lang && h.lang !== state.lang && langInfo(h.lang)) { state.lang = h.lang; store.set("gubiai.lang", state.lang); }
    setTtsText(h.text);
    renderAll();
    $("#sidebar").classList.remove("open");
  });

  speaker.onchange = () => {
    if (speaker.active) return;
    document.querySelectorAll(".tool.on").forEach((b) => b.classList.remove("on"));
    ttsFinish();
  };
  speaker.onitem = (tag) => { if (!studio.active || tag === null) return; studio.current = tag; renderTtsPreview(); renderTts(); };
  speaker.onfail = (tag) => { if (!studio.active || tag === null) return; studio.error = t("ttsFailed"); renderTts(); };
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") ttsStop(); });
}

async function init() {
  state.catalog = await (await fetch("catalog.json")).json();
  setCatalog(state.catalog);
  const codes = state.catalog.languages.map((l) => l.code);
  if (!codes.includes(state.lang)) {
    const nav = (navigator.language || "tr").slice(0, 2).toLowerCase();
    state.lang = codes.includes(nav) ? nav : state.catalog.default;
  }
  if (!MODELS.some((m) => m.id === state.model)) state.model = "tts";
  if (state.current && !currentChat()) state.current = null;
  $("#speed").value = store.get("gubiai.speed", "1");
  $("#speedVal").textContent = `${parseFloat($("#speed").value).toFixed(1)}×`;
  $("#autoRead").checked = store.get("gubiai.auto", false);
  $("#emotion").value = store.get("gubiai.emotion", "");
  $("#ttsText").value = store.get("gubiai.ttsText", null) ?? t("ttsSampleText");
  bind();
  renderAll();
  if (mode() === "image") loadImages();
  (mode() === "chat" ? $("#input") : mode() === "image" ? $("#imgPrompt") : $("#ttsText")).focus();
}

window.GubiAI = { state, speaker, studio, tts, speechSegments, sentenceEnds, renderMarkdown, ttsPlay, ttsStop, ttsDownload, setModel, send, generateImage };
init();
