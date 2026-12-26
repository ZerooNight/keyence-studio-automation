// VT STUDIO 的 .vfx ＝ LZH（-lh5-、level 2 標頭）裡放一個 ~VTxxxx.tmp
// node lzh.js x in.vfx out.raw            解開（自己的解碼器，核對 CRC）
// node lzh.js c in.raw ref.vfx out.vfx    用 ref 的標頭重新包起來（只換大小和 CRC）
const fs = require('fs');
const T16 = new Uint16Array(256);
for (let i = 0; i < 256; i++) { let r = i; for (let k = 0; k < 8; k++) r = r & 1 ? (r >> 1) ^ 0xA001 : r >> 1; T16[i] = r; }
const crc16 = (b, r = 0) => { for (let i = 0; i < b.length; i++) r = (r >> 8) ^ T16[(r ^ b[i]) & 255]; return r; };
const NC = 510, NP = 14, NT = 19, DIC = 8192, MAXM = 256, MINM = 3, BLOCK = 16384;

function header(a) {
  if (a.toString('latin1', 2, 7) !== '-lh5-' || a[20] !== 2) throw new Error('不是 lh5 level 2');
  const total = a.readUInt16LE(0); let q = 24, n, crcAt = -1, name = '';
  while ((n = a.readUInt16LE(q))) { const t = a[q + 2]; if (t === 0) crcAt = q + 3; if (t === 1) name = a.toString('latin1', q + 3, q + n); q += n; }
  if (q + 2 !== total) throw new Error('標頭長度不合 ' + (q + 2) + '/' + total);
  return { total, crcAt, name, csize: a.readUInt32LE(7), osize: a.readUInt32LE(11), crc: a.readUInt16LE(21) };
}
function checkHeader(a) {
  const h = header(a), b = Buffer.from(a.subarray(0, h.total)), w = b.readUInt16LE(h.crcAt);
  b.writeUInt16LE(0, h.crcAt); const c = crc16(b);
  if (c !== w) throw new Error('標頭 CRC 不合 ' + c.toString(16) + '/' + w.toString(16));
  return h;
}

class BitW {
  constructor(n) { this.b = Buffer.alloc(n); this.p = 0; this.a = 0; this.n = 0; }
  put(n, v) { while (n > 0) { const k = Math.min(n, 8 - this.n); this.a = (this.a << k) | ((v >>> (n - k)) & ((1 << k) - 1)); this.n += k; n -= k; if (this.n === 8) { this.b[this.p++] = this.a; this.a = 0; this.n = 0; } } }
  end() { if (this.n) this.put(8 - this.n, 0); return this.b.subarray(0, this.p); }
}
function tree(freq) {                    // 回傳 {len, code, root}；只有一個符號時 root＝那個符號
  const N = freq.length; let used = []; for (let i = 0; i < N; i++) if (freq[i]) used.push(i);
  if (used.length < 2) return { len: new Uint8Array(N), code: new Uint16Array(N), root: used.length ? used[0] : 0, single: true };
  let f = Array.from(freq), len;
  for (;;) {
    const nodes = used.map(i => ({ w: f[i], s: i })).sort((x, y) => x.w - y.w || x.s - y.s), q2 = []; let i = 0, j = 0;
    const pop = () => (j >= q2.length || (i < nodes.length && nodes[i].w <= q2[j].w)) ? nodes[i++] : q2[j++];
    while ((nodes.length - i) + (q2.length - j) > 1) { const x = pop(), y = pop(); q2.push({ w: x.w + y.w, l: x, r: y }); }
    len = new Uint8Array(N); let mx = 0; const st = [[q2[q2.length - 1], 0]];
    while (st.length) { const [n, d] = st.pop(); if (n.s !== undefined) { len[n.s] = d; if (d > mx) mx = d; } else st.push([n.l, d + 1], [n.r, d + 1]); }
    if (mx <= 16) break;
    for (const s of used) f[s] = (f[s] + 1) >> 1;
  }
  const cnt = new Array(18).fill(0); for (const s of used) cnt[len[s]]++;
  const st = new Array(18).fill(0); for (let i = 1; i <= 16; i++) st[i + 1] = (st[i] + cnt[i]) << 1;
  const code = new Uint16Array(N); for (let i = 0; i < N; i++) if (len[i]) code[i] = st[len[i]]++;
  return { len, code, root: -1, single: false };
}
function writePt(w, t, n, nbit, special) {
  while (n > 0 && !t.len[n - 1]) n--;
  w.put(nbit, n); let i = 0;
  while (i < n) {
    const k = t.len[i++];
    if (k <= 6) w.put(3, k); else w.put(k - 3, (1 << (k - 3)) - 2);
    if (i === special) { while (i < 6 && !t.len[i]) i++; w.put(2, (i - 3) & 3); }
  }
}
function cRuns(len, emit) {              // emit(pt 符號, 額外位元數, 值)
  let n = NC; while (n > 0 && !len[n - 1]) n--;
  let i = 0;
  while (i < n) {
    const k = len[i++];
    if (k) { emit(k + 2, 0, 0); continue; }
    let c = 1; while (i < n && !len[i]) { i++; c++; }
    if (c <= 2) for (let j = 0; j < c; j++) emit(0, 0, 0);
    else if (c <= 18) emit(1, 4, c - 3);
    else if (c === 19) { emit(0, 0, 0); emit(1, 4, 15); } else emit(2, 9, c - 20);
  }
  return n;
}
function flush(w, sym, pos, n) {
  const cf = new Uint32Array(NC), pf = new Uint32Array(NP); const pc = p => 32 - Math.clz32(p);
  for (let i = 0; i < n; i++) { cf[sym[i]]++; if (sym[i] >= 256) pf[pc(pos[i])]++; }
  const C = tree(cf), P = tree(pf);
  w.put(16, n);
  if (C.single) { w.put(5, 0); w.put(5, 0); w.put(9, 0); w.put(9, C.root); } else {
    const tf = new Uint32Array(NT); const cn = cRuns(C.len, s => tf[s]++); const T = tree(tf);
    if (T.single) { w.put(5, 0); w.put(5, T.root); } else writePt(w, T, NT, 5, 3);
    w.put(9, cn); cRuns(C.len, (s, b, v) => { if (!T.single) w.put(T.len[s], T.code[s]); if (b) w.put(b, v); });
  }
  if (P.single) { w.put(4, 0); w.put(4, P.root); } else writePt(w, P, NP, 4, -1);
  for (let i = 0; i < n; i++) {
    const s = sym[i]; if (!C.single) w.put(C.len[s], C.code[s]);
    if (s >= 256) { const p = pos[i], c = pc(p); if (!P.single) w.put(P.len[c], P.code[c]); if (c > 1) w.put(c - 1, p & ((1 << (c - 1)) - 1)); }
  }
}
function pack(d) {
  const N = d.length, w = new BitW(N + (N >> 3) + 1024), head = new Int32Array(1 << 15).fill(-1), prev = new Int32Array(DIC);
  const sym = new Uint16Array(BLOCK), pos = new Uint16Array(BLOCK); let n = 0, i = 0;
  const H = i => ((d[i] << 10) ^ (d[i + 1] << 5) ^ d[i + 2]) & 32767;
  const ins = i => { if (i + 2 < N) { const h = H(i); prev[i & (DIC - 1)] = head[h]; head[h] = i; } };
  let ml = 0, mp = 0;
  const find = i => {
    ml = 0; if (i + MINM > N) return; const mx = Math.min(MAXM, N - i); let c = head[H(i)], g = 96; const lo = i - DIC;
    while (c >= 0 && c >= lo && g-- > 0) {
      if (d[c + ml] === d[i + ml]) { let l = 0; while (l < mx && d[c + l] === d[i + l]) l++; if (l > ml) { ml = l; mp = i - c - 1; if (l === mx) break; } }
      const nx = prev[c & (DIC - 1)]; if (nx >= c) break; c = nx;
    }
  };
  const out = (s, p) => { sym[n] = s; pos[n++] = p; if (n === BLOCK) { flush(w, sym, pos, n); n = 0; } };
  find(0);
  while (i < N) {
    const l = ml, p = mp; ins(i);
    if (l >= MINM) { find(i + 1); if (ml > l) { out(d[i++], 0); continue; } out(l - MINM + 256, p); for (let k = 1; k < l; k++) ins(i + k); i += l; find(i); } else { out(d[i++], 0); find(i); }
  }
  if (n) flush(w, sym, pos, n);
  return w.end();
}

function unpack(a, N) {
  let p = 0, bb = 0, bn = 0;
  const get = n => { let v = 0; while (n > 0) { if (!bn) { bb = p < a.length ? a[p++] : 0; bn = 8; } const k = Math.min(n, bn); v = (v * (1 << k)) + ((bb >> (bn - k)) & ((1 << k) - 1)); bn -= k; n -= k; } return v; };
  const mk = len => { const cnt = new Array(18).fill(0), syms = []; for (const l of len) if (l) cnt[l]++; let c = 0, k = 0; const first = [], off = []; let kraft = 0; for (let l = 1; l <= 16; l++) { first[l] = c; off[l] = k; c = (c + cnt[l]) << 1; k += cnt[l]; kraft += cnt[l] * 2 ** (16 - l); for (let s = 0; s < len.length; s++) if (len[s] === l) syms.push(s); } if (kraft !== 65536) throw new Error('碼表不完整'); return () => { let c = 0; for (let l = 1; l <= 16; l++) { c = (c << 1) | get(1); if (c - first[l] < cnt[l] && c >= first[l]) return syms[off[l] + c - first[l]]; } throw new Error('壞碼'); }; };
  const readPt = (nn, nbit, sp) => { const n = get(nbit); if (!n) { const r = get(nbit); return () => r; } const L = new Uint8Array(nn); let i = 0; while (i < n) { let c = get(3); if (c === 7) while (get(1)) c++; L[i++] = c; if (i === sp) { let z = get(2); while (z-- > 0) L[i++] = 0; } } return mk(L); };
  const o = Buffer.alloc(N); let q = 0, left = 0, C, P;
  while (q < N) {
    if (!left) {
      left = get(16); const T = readPt(NT, 5, 3), n = get(9);
      if (!n) { const r = get(9); C = () => r; } else { const L = new Uint8Array(NC); let i = 0; while (i < n) { const s = T(); if (s > 2) L[i++] = s - 2; else i += s === 0 ? 1 : s === 1 ? get(4) + 3 : get(9) + 20; } C = mk(L); }
      P = readPt(NP, 4, -1);
    }
    left--; const s = C(); if (s < 256) { o[q++] = s; continue; }
    const c = P(), d = c === 0 ? 0 : c === 1 ? 1 : (1 << (c - 1)) + get(c - 1); let l = s - 256 + MINM, f = q - d - 1; if (f < 0) throw new Error('參照超出開頭'); while (l-- && q < N) o[q++] = o[f++];
  }
  return o;
}
function open(a) { const h = checkHeader(a), r = unpack(a.subarray(h.total, h.total + h.csize), h.osize), c = crc16(r); if (c !== h.crc) throw new Error('內容 CRC 不合'); return { h, r }; }
function wrap(raw, ref) {
  const h = checkHeader(ref), hd = Buffer.from(ref.subarray(0, h.total)), z = pack(raw);
  hd.writeUInt32LE(z.length, 7); hd.writeUInt32LE(raw.length, 11); hd.writeUInt16LE(crc16(raw), 21);
  hd.writeUInt16LE(0, h.crcAt); hd.writeUInt16LE(crc16(hd), h.crcAt);
  return Buffer.concat([hd, z, Buffer.from([0])]);
}
module.exports = { open, wrap, crc16, checkHeader };
if (require.main === module) {
  const [, , m, a, b, c] = process.argv;
  if (m === 'x') { const { h, r } = open(fs.readFileSync(a)); fs.writeFileSync(b, r); console.log('解開', h.name, r.length); } else if (m === 'c') {
    if (fs.existsSync(c)) throw new Error('已經有這個檔，不覆蓋：' + c);
    const raw = fs.readFileSync(a), v = wrap(raw, fs.readFileSync(b)), t = open(v).r;
    if (!t.equals(raw)) throw new Error('自己解回來不一樣'); fs.writeFileSync(c, v); console.log('包好', v.length, 'raw', raw.length);
  }
}
