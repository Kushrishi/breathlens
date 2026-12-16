// SPDX-License-Identifier: GPL-3.0-or-later
// A small QR code encoder for the "open this on your phone" panel: byte mode, error
// correction level M, versions 1 to 6 (up to 106 bytes), one fixed mask. No network, no library.

const DATA = [0, 16, 28, 44, 64, 86, 108];                  // data codewords per version (level M)
const EC = [null, [10, 1], [16, 1], [26, 1], [18, 2], [24, 2], [16, 4]]; // EC codewords per block, blocks

const EXP = new Uint8Array(512), LOG = new Uint8Array(256);
for (let i = 0, x = 1; i < 255; i++) { EXP[i] = x; LOG[x] = i; x <<= 1; if (x & 256) x ^= 0x11d; }
for (let i = 255; i < 512; i++) EXP[i] = EXP[i - 255];
const mul = (a, b) => (a && b ? EXP[LOG[a] + LOG[b]] : 0);

function remainder(data, n) {
  let g = [1];
  for (let i = 0; i < n; i++) {
    const next = new Array(g.length + 1).fill(0);
    g.forEach((c, j) => { next[j] ^= c; next[j + 1] ^= mul(c, EXP[i]); });
    g = next;
  }
  const r = new Array(n).fill(0);
  for (const d of data) {
    const f = d ^ r.shift();
    r.push(0);
    for (let j = 0; j < n; j++) r[j] ^= mul(g[j + 1], f);
  }
  return r;
}

/** Rows of 0/1 modules for the text, or null when it is too long for version 6. */
export function qrMatrix(text) {
  const bytes = new TextEncoder().encode(text);
  let v = 1;
  while (v <= 6 && bytes.length + 2 > DATA[v]) v++;
  if (v > 6) return null;
  const bits = [];
  const put = (val, n) => { for (let i = n - 1; i >= 0; i--) bits.push((val >> i) & 1); };
  put(4, 4); put(bytes.length, 8);
  for (const b of bytes) put(b, 8);
  put(0, Math.min(4, DATA[v] * 8 - bits.length));
  while (bits.length % 8) bits.push(0);
  const data = [];
  for (let i = 0; i < bits.length; i += 8) data.push(bits.slice(i, i + 8).reduce((a, b) => (a << 1) | b, 0));
  for (let p = 0; data.length < DATA[v]; p++) data.push(p % 2 ? 0x11 : 0xec);
  const [ecn, nb] = EC[v], per = DATA[v] / nb;
  const blocks = [], ecs = [];
  for (let i = 0; i < nb; i++) { const b = data.slice(i * per, (i + 1) * per); blocks.push(b); ecs.push(remainder(b, ecn)); }
  const words = [];
  for (let i = 0; i < per; i++) for (const b of blocks) words.push(b[i]);
  for (let i = 0; i < ecn; i++) for (const e of ecs) words.push(e[i]);

  const size = 17 + 4 * v;
  const m = Array.from({ length: size }, () => new Array(size).fill(0));
  const fixed = Array.from({ length: size }, () => new Array(size).fill(false));
  const set = (y, x, on) => { m[y][x] = on ? 1 : 0; fixed[y][x] = true; };
  const finder = (r, c) => {
    for (let i = -1; i <= 7; i++) for (let j = -1; j <= 7; j++) {
      const y = r + i, x = c + j;
      if (y < 0 || x < 0 || y >= size || x >= size) continue;
      const ring = Math.max(Math.abs(i - 3), Math.abs(j - 3));
      set(y, x, ring !== 2 && ring !== 4);
    }
  };
  finder(0, 0); finder(0, size - 7); finder(size - 7, 0);
  for (let i = 8; i < size - 8; i++) { set(6, i, i % 2 === 0); set(i, 6, i % 2 === 0); }
  if (v > 1) {
    const a = size - 7;
    for (let i = -2; i <= 2; i++) for (let j = -2; j <= 2; j++) set(a + i, a + j, Math.max(Math.abs(i), Math.abs(j)) !== 1);
  }
  // Format information: level M (00), mask 0, BCH(15,5).
  let rem = 0;
  for (let i = 0; i < 10; i++) rem = (rem << 1) ^ ((rem >> 9) * 0x537);
  const fmt = (rem & 0x3ff) ^ 0x5412;
  const bit = (i) => (fmt >> i) & 1;
  for (let i = 0; i <= 5; i++) set(i, 8, bit(i));
  set(7, 8, bit(6)); set(8, 8, bit(7)); set(8, 7, bit(8));
  for (let i = 9; i < 15; i++) set(8, 14 - i, bit(i));
  for (let i = 0; i < 8; i++) set(8, size - 1 - i, bit(i));
  for (let i = 8; i < 15; i++) set(size - 15 + i, 8, bit(i));
  set(size - 8, 8, 1);
  // Data, in two-column zigzags from the bottom right, with mask 0 ((x + y) even flips).
  let k = 0;
  for (let right = size - 1; right >= 1; right -= 2) {
    if (right === 6) right = 5;
    for (let vert = 0; vert < size; vert++) for (let j = 0; j < 2; j++) {
      const x = right - j, y = ((right + 1) & 2) === 0 ? size - 1 - vert : vert;
      if (fixed[y][x]) continue;
      const b = k < words.length * 8 ? (words[k >> 3] >> (7 - (k & 7))) & 1 : 0;
      k++;
      m[y][x] = b ^ ((x + y) % 2 === 0 ? 1 : 0);
    }
  }
  return m;
}

/** Draw the code on a canvas with a 4-module quiet zone. Returns false if the text is too long. */
export function drawQr(canvas, text) {
  const m = qrMatrix(text);
  if (!m) return false;
  const n = m.length + 8, scale = Math.max(1, Math.floor(264 / n));
  canvas.width = canvas.height = n * scale;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.fillStyle = "#000";
  m.forEach((row, y) => row.forEach((on, x) => { if (on) ctx.fillRect((x + 4) * scale, (y + 4) * scale, scale, scale); }));
  return true;
}
