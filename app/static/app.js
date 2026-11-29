/* GubiAI Open web UI: chats in localStorage, streaming replies, sentence-by-sentence speech. */
(() => {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* private mode */ } },
  };

  const state = {
    catalog: null,
    status: null,
    lang: store.get("gubiai.lang", null),
    chats: store.get("gubiai.chats", []),
    current: store.get("gubiai.current", null),
    busy: false,
    abort: null,
  };

  const t = (key) => {
    const pack = window.I18N[state.lang] || window.I18N.en;
    return pack[key] ?? window.I18N.en[key] ?? key;
  };

  // ------------------------------------------------------------------ markdown (safe, tiny)
  const esc = (s) => s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  function inline(s) {
    return s
      .replace(/`([^`\n]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>");
  }
  function renderMarkdown(src) {
    const parts = src.split(/```/);
    let html = "";
    parts.forEach((part, i) => {
      if (i % 2 === 1) {
        const nl = part.indexOf("\n");
        const code = nl >= 0 ? part.slice(nl + 1) : part;
        html += `<pre><code>${esc(code.replace(/\n$/, ""))}</code></pre>`;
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
        } else if (h) {
          flushPara(); flushList(); html += `<p><strong>${inline(h[1])}</strong></p>`;
        } else if (!line.trim()) {
          flushPara(); flushList();
        } else {
          flushList(); para.push(line);
        }
      }
      flushPara(); flushList();
    });
    return html;
  }

  // ------------------------------------------------------------------ speech
  // Finds sentence ends in streaming text, outside code fences.
  function sentenceEnds(text, from) {
    const ends = [];
    const re = /[.!?…。！？]+["'”»)\]]*(?=\s)|\n/g;
    re.lastIndex = from;
    let m;
    while ((m = re.exec(text))) {
      const end = m.index + m[0].length;
      const fences = (text.slice(0, end).match(/```/g) || []).length;
      if (fences % 2 === 1) continue; // inside a code block: wait for it to close
      ends.push(end);
    }
    return ends;
  }

  class Speaker {
    constructor() {
      this.queue = [];
      this.gen = 0;
      this.audio = new Audio();
      this.playing = false;
      this.onchange = null;
    }
    get active() { return this.playing || this.queue.length > 0; }
    say(text, voice, speed, emotion) {
      text = (text || "").trim();
      if (!text || !/[\p{L}\p{N}]/u.test(text)) return;
      this.queue.push({ text, voice, speed, emotion: emotion || "", gen: this.gen, job: null });
      this._prefetch();
      this._pump();
      this._changed();
    }
    // Synthesize at most two sentences ahead, so stopping does not leave the server busy.
    _prefetch() {
      for (const item of this.queue.slice(0, 2)) {
        if (item.job) continue;
        item.job = fetch("/api/tts", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: item.text, voice: item.voice, speed: item.speed, emotion: item.emotion }),
        }).then((r) => (r.ok ? r.blob() : null)).catch(() => null);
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
        if (item.gen !== this.gen || !blob || blob.size < 200) continue;
        const url = URL.createObjectURL(blob);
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
      try { this.audio.pause(); } catch { /* ignore */ }
      if (this._stopResolve) this._stopResolve();
      this._changed();
    }
    _changed() { if (this.onchange) this.onchange(); }
  }
  const speaker = new Speaker();

  // ------------------------------------------------------------------ chats
  const uid = () => Math.random().toString(36).slice(2, 10) + Date.now().toString(36);
  const save = () => { store.set("gubiai.chats", state.chats.slice(0, 200)); store.set("gubiai.current", state.current); };
  const currentChat = () => state.chats.find((c) => c.id === state.current) || null;
  function newChat() {
    speaker.stop();
    state.current = null;
    save();
    renderAll();
    $("#input").focus();
  }

  // ------------------------------------------------------------------ rendering
  function langInfo(code) { return state.catalog.languages.find((l) => l.code === code); }
  function voiceFor(lang) {
    const info = langInfo(lang);
    const saved = store.get(`gubiai.voice.${lang}`, null);
    return info.voices.find((v) => v.id === saved) ? saved : info.voices[0].id;
  }

  function applyI18n() {
    document.documentElement.lang = state.lang;
    document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
    $("#input").placeholder = t("placeholder");
    $("#aboutText").textContent = t("aboutText");
  }

  function renderLangs() {
    const sel = $("#langSelect");
    sel.innerHTML = state.catalog.languages.map((l) => `<option value="${l.code}">${esc(l.name)} (${l.code.toUpperCase()})</option>`).join("");
    sel.value = state.lang;
  }

  const emotionFor = (lang) => (lang === "tr" ? $("#emotion").value : "");

  function renderVoices() {
    $("#emotionCtl").hidden = state.lang !== "tr";
    const info = langInfo(state.lang);
    const active = voiceFor(state.lang);
    const avail = (state.status && state.status.voices) || {};
    $("#voicePills").innerHTML = info.voices.map((v) => {
      const ok = avail[v.id] !== false;
      const g = v.gender === "f" ? "♀" : "♂";
      return `<button type="button" class="voice-pill ${v.id === active ? "active" : ""}" data-voice="${v.id}" role="radio"
        aria-checked="${v.id === active}" ${ok ? "" : "disabled"} title="${ok ? esc(v.label) : esc(t("noVoice"))}">
        ${esc(v.label)} <span class="g">${g}</span></button>`;
    }).join("");
  }

  function renderChatList() {
    $("#chatList").innerHTML = state.chats.map((c) => `
      <div class="chat-item ${c.id === state.current ? "active" : ""}" data-id="${c.id}">
        <span class="lang">${esc((c.lang || "").toUpperCase())}</span>
        <span class="title">${esc(c.title || "…")}</span>
        <button class="del" data-del="${c.id}" title="${esc(t("del"))}">✕</button>
      </div>`).join("");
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
      const sugg = t("suggestions").map((s) => `<button type="button" data-suggest="${esc(s)}">${esc(s)}</button>`).join("");
      box.innerHTML = `<div class="empty"><img src="/static/icon.svg" alt=""><h1>${esc(t("emptyTitle"))}</h1>
        <p>${esc(t("emptySub"))}</p><div class="suggest">${sugg}</div></div>`;
      return;
    }
    chat.messages.forEach((m, i) => box.appendChild(msgEl(m, i)));
    box.scrollTop = box.scrollHeight;
  }

  function renderStatus() {
    const s = state.status || {};
    const el = $("#status");
    const key = s.llm === "ok" ? "ready" : s.llm === "error" ? "error" : s.llm === "down" ? "down" : "loading";
    el.className = `status ${s.llm || ""}`;
    el.querySelector(".status-text").textContent = t(key);
    el.title = s.llm_error || "";
    $("#modelName").textContent = s.model || "";
    $("#aboutVersion").textContent = s.version ? `v${s.version}` : "";
  }

  function renderSendBtn() {
    const b = $("#sendBtn");
    b.classList.toggle("stop", state.busy);
    b.setAttribute("aria-label", state.busy ? t("stop") : t("send"));
    b.innerHTML = state.busy
      ? '<svg viewBox="0 0 24 24" width="18" height="18"><rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor"/></svg>'
      : '<svg viewBox="0 0 24 24" width="20" height="20"><path fill="currentColor" d="M3.4 20.4 21 12 3.4 3.6l.1 6.5L15 12l-11.5 1.9z"/></svg>';
  }

  function renderAll() {
    applyI18n();
    renderLangs();
    renderVoices();
    renderChatList();
    renderMessages();
    renderStatus();
    renderSendBtn();
  }

  // ------------------------------------------------------------------ chat flow
  async function send(text) {
    text = (text || "").trim();
    if (!text || state.busy) return;
    speaker.stop();
    let chat = currentChat();
    if (!chat) {
      chat = { id: uid(), title: text.slice(0, 48), lang: state.lang, messages: [], created: Date.now() };
      state.chats.unshift(chat);
      state.current = chat.id;
    }
    chat.lang = state.lang;
    chat.messages.push({ role: "user", content: text });
    const reply = { role: "assistant", content: "", lang: state.lang };
    chat.messages.push(reply);
    // move chat to top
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
    const voice = voiceFor(state.lang);
    const speed = parseFloat($("#speed").value);
    const emotion = emotionFor(state.lang);
    let spokenTo = 0;
    const speakUpTo = (final) => {
      if (!auto) return;
      const ends = sentenceEnds(reply.content, spokenTo);
      for (const end of ends) {
        const seg = reply.content.slice(spokenTo, end);
        if (seg.trim().length < 2) continue;
        speaker.say(seg, voice, speed, emotion);
        spokenTo = end;
      }
      if (final && spokenTo < reply.content.length) {
        speaker.say(reply.content.slice(spokenTo), voice, speed, emotion);
        spokenTo = reply.content.length;
      }
    };

    state.busy = true;
    renderSendBtn();
    const ctrl = new AbortController();
    state.abort = ctrl;
    let meta = "";
    try {
      const res = await fetch("/api/chat", {
        method: "POST", headers: { "Content-Type": "application/json" }, signal: ctrl.signal,
        body: JSON.stringify({ lang: state.lang, messages: chat.messages.slice(0, -1) }),
      });
      if (!res.ok || !res.body) throw new Error((await res.json().catch(() => ({}))).error || `HTTP ${res.status}`);
      const reader = res.body.getReader();
      const dec = new TextDecoder();
      let buf = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        let i;
        while ((i = buf.indexOf("\n\n")) >= 0) {
          const line = buf.slice(0, i).trim();
          buf = buf.slice(i + 2);
          if (!line.startsWith("data:")) continue;
          const ev = JSON.parse(line.slice(5));
          if (ev.error) throw new Error(ev.error);
          if (ev.t) {
            reply.content += ev.t;
            bubble.innerHTML = renderMarkdown(reply.content);
            box.scrollTop = box.scrollHeight;
            speakUpTo(false);
          }
          if (ev.done) meta = `${ev.tokens} tok · ${ev.seconds}s`;
        }
      }
      speakUpTo(true);
      reply.meta = meta;
    } catch (err) {
      if (err.name === "AbortError") {
        speakUpTo(true);
      } else {
        reply.error = true;
        reply.content = `${t("errorPrefix")}: ${err.message}`;
      }
    } finally {
      state.busy = false;
      state.abort = null;
      if (!reply.content) reply.content = "…";
      save();
      const idx = chat.messages.length - 1;
      if (state.current === chat.id) node.replaceWith(msgEl(reply, idx));
      renderSendBtn();
      box.scrollTop = box.scrollHeight;
    }
  }

  function speakMessage(idx, btn) {
    const chat = currentChat();
    if (!chat) return;
    if (speaker.active) { speaker.stop(); return; }
    const msg = chat.messages[idx];
    const text = msg.content;
    const mlang = msg.lang && langInfo(msg.lang) ? msg.lang : state.lang;
    const voice = voiceFor(mlang);
    const speed = parseFloat($("#speed").value);
    const emotion = emotionFor(mlang);
    let from = 0;
    for (const end of sentenceEnds(text, 0)) {
      speaker.say(text.slice(from, end), voice, speed, emotion);
      from = end;
    }
    if (from < text.length) speaker.say(text.slice(from), voice, speed, emotion);
    if (btn) btn.classList.add("on");
  }

  // ------------------------------------------------------------------ events
  function bind() {
    $("#composer").addEventListener("submit", (e) => {
      e.preventDefault();
      if (state.busy) { if (state.abort) state.abort.abort(); return; }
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
    $("#newChat").addEventListener("click", newChat);
    $("#langSelect").addEventListener("change", (e) => {
      speaker.stop();
      state.lang = e.target.value;
      store.set("gubiai.lang", state.lang);
      renderAll();
      warmup();
    });
    $("#voicePills").addEventListener("click", (e) => {
      const b = e.target.closest("[data-voice]");
      if (!b || b.disabled) return;
      store.set(`gubiai.voice.${state.lang}`, b.dataset.voice);
      renderVoices();
      warmup();
    });
    $("#speed").addEventListener("input", (e) => {
      $("#speedVal").textContent = `${parseFloat(e.target.value).toFixed(1)}×`;
      store.set("gubiai.speed", e.target.value);
    });
    $("#emotion").addEventListener("change", (e) => store.set("gubiai.emotion", e.target.value));
    $("#autoRead").addEventListener("change", (e) => {
      store.set("gubiai.auto", e.target.checked);
      if (!e.target.checked) speaker.stop();
    });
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
      if (chat && chat.lang && chat.lang !== state.lang && langInfo(chat.lang)) {
        state.lang = chat.lang;
        store.set("gubiai.lang", state.lang);
      }
      save();
      renderAll();
      $("#sidebar").classList.remove("open");
    });
    $("#messages").addEventListener("click", (e) => {
      const s = e.target.closest("[data-suggest]");
      if (s) return send(s.dataset.suggest);
      const sp = e.target.closest("[data-speak]");
      if (sp) return speakMessage(parseInt(sp.dataset.speak, 10), sp);
      const cp = e.target.closest("[data-copy]");
      if (cp) {
        const chat = currentChat();
        navigator.clipboard?.writeText(chat.messages[parseInt(cp.dataset.copy, 10)].content);
        cp.textContent = t("copied");
        setTimeout(() => { cp.textContent = t("copy"); }, 1200);
      }
    });
    $("#menuBtn").addEventListener("click", () => $("#sidebar").classList.toggle("open"));
    $("#aboutBtn").addEventListener("click", () => $("#aboutDlg").showModal());
    speaker.onchange = () => {
      if (!speaker.active) document.querySelectorAll(".tool.on").forEach((b) => b.classList.remove("on"));
    };
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") speaker.stop(); });
  }

  function warmup() {
    fetch("/api/warmup", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ voice: voiceFor(state.lang) }) }).catch(() => {});
  }

  async function pollStatus() {
    try {
      const r = await fetch("/api/status");
      state.status = await r.json();
      renderStatus();
      renderVoices();
    } catch { state.status = { llm: "down" }; renderStatus(); }
    setTimeout(pollStatus, state.status && state.status.llm === "ok" ? 15000 : 2000);
  }

  async function init() {
    state.catalog = await (await fetch("/api/catalog")).json();
    const codes = state.catalog.languages.map((l) => l.code);
    if (!codes.includes(state.lang)) {
      const nav = (navigator.language || "tr").slice(0, 2).toLowerCase();
      state.lang = codes.includes(nav) ? nav : state.catalog.default;
    }
    if (state.current && !currentChat()) state.current = null;
    $("#speed").value = store.get("gubiai.speed", "1");
    $("#speedVal").textContent = `${parseFloat($("#speed").value).toFixed(1)}×`;
    $("#autoRead").checked = store.get("gubiai.auto", true);
    $("#emotion").value = store.get("gubiai.emotion", "");
    bind();
    renderAll();
    pollStatus();
    warmup();
    $("#input").focus();
  }

  window.GubiAI = { state, speaker, sentenceEnds, renderMarkdown }; // for tests
  init();
})();
