// Generated images, kept in this browser (IndexedDB) so they survive a reload.

const DB = "gubiai-images";
const STORE = "images";

function open() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB, 1);
    req.onupgradeneeded = () => req.result.createObjectStore(STORE, { keyPath: "id" });
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

function tx(db, mode, fn) {
  return new Promise((resolve, reject) => {
    const t = db.transaction(STORE, mode);
    const s = t.objectStore(STORE);
    const out = fn(s);
    t.oncomplete = () => resolve(out && "result" in out ? out.result : undefined);
    t.onerror = () => reject(t.error);
  });
}

export async function saveImage(blob, prompt, meta = {}) {
  const it = { id: Math.random().toString(36).slice(2, 10) + Date.now().toString(36), prompt, blob, ts: Date.now(), ...meta };
  try { const db = await open(); await tx(db, "readwrite", (s) => s.put(it)); } catch { /* storage unavailable */ }
  return { ...it, url: URL.createObjectURL(blob) };
}

export async function listImages() {
  const db = await open();
  const all = await tx(db, "readonly", (s) => s.getAll());
  return (all || []).sort((a, b) => b.ts - a.ts).map((it) => ({ ...it, url: URL.createObjectURL(it.blob) }));
}
