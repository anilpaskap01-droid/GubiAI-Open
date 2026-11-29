// WSOLA time stretch (keeps pitch); port of app/tts.py `_time_stretch`. rate > 1 = faster.

export function timeStretch(audio, rate, frame = 720, tolerance = 180) {
  if (audio.length < frame * 4 || Math.abs(rate - 1) < 1e-3) return audio;
  const hopOut = frame >> 1;
  const hopIn = hopOut * rate;
  const win = new Float32Array(frame);
  for (let n = 0; n < frame; n++) win[n] = 0.5 - 0.5 * Math.cos((2 * Math.PI * n) / (frame - 1));
  const pad = new Float32Array(tolerance + audio.length + frame + tolerance + hopOut);
  pad.set(audio, tolerance);
  const nFrames = Math.floor((audio.length - frame) / hopIn) + 1;
  const out = new Float32Array(nFrames * hopOut + frame);
  const norm = new Float32Array(out.length);
  let delta = 0;
  for (let k = 0; k < nFrames; k++) {
    const pos = Math.floor(k * hopIn) + tolerance + delta;
    const o = k * hopOut;
    for (let n = 0; n < frame; n++) {
      out[o + n] += (pad[pos + n] || 0) * win[n];
      norm[o + n] += win[n];
    }
    const nat = pos + hopOut;
    const nxt = Math.floor((k + 1) * hopIn) + tolerance;
    const lo = Math.max(nxt - tolerance, 0);
    const regionEnd = Math.min(nxt + tolerance + frame, pad.length);
    const regionLen = regionEnd - lo;
    if (regionLen < frame || nat + frame > pad.length) { delta = 0; continue; }
    let best = -Infinity;
    let arg = 0;
    for (let s = 0; s + frame <= regionLen; s++) {
      let c = 0;
      const base = lo + s;
      for (let n = 0; n < frame; n++) c += pad[base + n] * pad[nat + n];
      if (c > best) { best = c; arg = s; }
    }
    delta = arg + lo - nxt;
  }
  for (let i = 0; i < out.length; i++) out[i] /= norm[i] < 1e-3 ? 1 : norm[i];
  return out;
}
