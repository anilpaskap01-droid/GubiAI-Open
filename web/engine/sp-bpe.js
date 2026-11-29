// SentencePiece BPE encoder (the subset the Turkish voice needs): nmt_nfkc-style normalization,
// a dummy "▁" prefix, spaces as "▁", then greedy merges of the highest-scoring adjacent pair
// (leftmost on ties), exactly like sentencepiece's bpe_model.cc.
// The model comes from tools/build_web.py as {pieces: [[piece, score, type], ...], unk_id}.

const NORMAL = 1;
const USER_DEFINED = 4;

export class SentencePieceBPE {
  constructor(model) {
    this.unkId = model.unk_id ?? 0;
    this.map = new Map();
    model.pieces.forEach(([piece, score, type], id) => {
      if (type === NORMAL || type === USER_DEFINED) this.map.set(piece, [id, score]);
    });
    this._known = new Map();
  }

  static normalize(text) {
    const t = text.normalize("NFKC").replace(/\s+/gu, " ").trim();
    return t ? "▁" + t.replace(/ /g, "▁") : "";
  }

  encode(text) {
    const s = SentencePieceBPE.normalize(text);
    if (!s) return [];
    const sym = Array.from(s);
    for (;;) {
      let best = -1;
      let bestScore = -Infinity;
      for (let i = 0; i < sym.length - 1; i++) {
        const e = this.map.get(sym[i] + sym[i + 1]);
        if (e && e[1] > bestScore) {
          bestScore = e[1];
          best = i;
        }
      }
      if (best < 0) break;
      sym.splice(best, 2, sym[best] + sym[best + 1]);
    }
    // like sentencepiece, a run of unknown symbols becomes a single <unk>
    const ids = [];
    let prevUnk = false;
    for (const p of sym) {
      const e = this.map.get(p);
      if (e) { ids.push(e[0]); prevUnk = false; }
      else if (!prevUnk) { ids.push(this.unkId); prevUnk = true; }
    }
    return ids;
  }

  // True when the character encodes without an unknown piece.
  knows(ch) {
    let k = this._known.get(ch);
    if (k === undefined) {
      k = !this.encode(ch).includes(this.unkId);
      this._known.set(ch, k);
    }
    return k;
  }
}
