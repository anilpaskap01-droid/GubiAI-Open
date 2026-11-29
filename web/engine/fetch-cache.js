// Downloads with progress, kept in the browser's Cache Storage so every model is fetched only once.

export async function cachedFetch(url, { cacheName = "gubiai-files-v1", onProgress = null, signal = null } = {}) {
  let cache = null;
  try { cache = await caches.open(cacheName); } catch { /* no Cache Storage (private mode) */ }
  if (cache) {
    const hit = await cache.match(url);
    if (hit) return hit.arrayBuffer();
  }
  const res = await fetch(url, { signal });
  if (!res.ok) throw new Error(`${res.status} ${url}`);
  const total = Number(res.headers.get("Content-Length")) || 0;
  let buf;
  if (onProgress && res.body) {
    const reader = res.body.getReader();
    const chunks = [];
    let loaded = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      chunks.push(value);
      loaded += value.length;
      onProgress(loaded, total);
    }
    const out = new Uint8Array(loaded);
    let o = 0;
    for (const c of chunks) { out.set(c, o); o += c.length; }
    buf = out.buffer;
  } else {
    buf = await res.arrayBuffer();
  }
  if (cache) {
    try {
      await cache.put(url, new Response(buf.slice(0), { headers: { "Content-Type": res.headers.get("Content-Type") || "application/octet-stream" } }));
    } catch { /* quota: keep working without caching */ }
  }
  return buf;
}

export async function isCached(url, cacheName = "gubiai-files-v1") {
  try { return !!(await (await caches.open(cacheName)).match(url)); } catch { return false; }
}
