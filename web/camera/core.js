// SPDX-License-Identifier: GPL-3.0-or-later
// BreathLens in plain JavaScript: raw PPG to breathing rate, for the phone-camera page.
//
// A line-by-line port of src/breathlens_modulation/ppg.py (beats and channels),
// count_advanced.py (RRest Count Advanced, adapted from RRest, copyright (C) 2016
// King's College London) and spectral.py (Burg AR spectra and the hybrid median).
// tests/test_camera_port.py runs this file under Node and requires every output to
// match the Python package within 1e-6 breaths/min.
import { FILTERS } from "./filters.js";

export const FS_OUT = 4;
const AR_ORDERS = 19; // orders 2..19
const AR_FREQS = (() => {
  const f = [];
  // np.arange(4.0, 65.0 + 0.01, 0.1) / 60
  const n = Math.ceil((65.0 + 0.01 - 4.0) / 0.1);
  for (let i = 0; i < n; i++) f.push((4.0 + i * 0.1) / 60);
  return f;
})();

// ---------- small NumPy equivalents ----------
const pyRound = (v) => { // Python round(): ties to even
  const r = Math.round(v);
  return Math.abs(v % 1) === 0.5 && r % 2 !== 0 ? r - 1 : r;
};
const mean = (a) => { let s = 0; for (const v of a) s += v; return s / a.length; };
const std1 = (a) => { const m = mean(a); let s = 0; for (const v of a) s += (v - m) ** 2; return Math.sqrt(s / (a.length - 1)); };
export const median = (a) => {
  const s = Float64Array.from(a).sort(); const n = s.length;
  return n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2;
};
const argmax = (a, lo = 0, hi = a.length) => { let k = lo; for (let i = lo + 1; i < hi; i++) if (a[i] > a[k]) k = i; return k; };
const argmin = (a, lo = 0, hi = a.length) => { let k = lo; for (let i = lo + 1; i < hi; i++) if (a[i] < a[k]) k = i; return k; };

function percentileHazen(values, q) {
  const s = Float64Array.from(values).sort(); const n = s.length;
  let v = n * q + 0.5 - 1;
  v = Math.min(Math.max(v, 0), n - 1);
  const lo = Math.floor(v), hi = Math.min(lo + 1, n - 1), t = v - lo;
  const a = s[lo], b = s[hi], d = b - a;
  return t >= 0.5 ? b - d * (1 - t) : a + d * t; // NumPy's _lerp
}

function interp(x, xp, fp) {
  const out = new Float64Array(x.length); const n = xp.length;
  let j = 0;
  for (let i = 0; i < x.length; i++) {
    const v = x[i];
    if (v <= xp[0]) { out[i] = fp[0]; continue; }
    if (v >= xp[n - 1]) { out[i] = fp[n - 1]; continue; }
    while (j < n - 2 && xp[j + 1] <= v) j++;
    while (j > 0 && xp[j] > v) j--;
    if (v === xp[j]) { out[i] = fp[j]; continue; }
    const slope = (fp[j + 1] - fp[j]) / (xp[j + 1] - xp[j]);
    out[i] = slope * (v - xp[j]) + fp[j];
  }
  return out;
}

function convolveSame(y, w) {
  // np.convolve(y, np.ones(w)/w, mode="same") for len(y) >= w
  const n = y.length, k = 1 / w, off = Math.floor((w - 1) / 2), out = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    const c = i + off; let s = 0;
    for (let j = Math.max(0, c - w + 1); j <= Math.min(n - 1, c); j++) s += y[j] * k;
    out[i] = s;
  }
  return out;
}

// ---------- SciPy sosfiltfilt (padtype "odd", default padlen) ----------
function sosfilt(sos, x, zi) {
  const y = Float64Array.from(x);
  const z = zi.map((r) => r.slice());
  for (let n = 0; n < y.length; n++) {
    let cur = y[n];
    for (let s = 0; s < sos.length; s++) {
      const [b0, b1, b2, , a1, a2] = sos[s];
      const nxt = b0 * cur + z[s][0];
      z[s][0] = b1 * cur - a1 * nxt + z[s][1];
      z[s][1] = b2 * cur - a2 * nxt;
      cur = nxt;
    }
    y[n] = cur;
  }
  return y;
}

function sosfiltZi(sos) {
  let scale = 1; const zi = [];
  for (const [b0, b1, b2, a0, a1, a2] of sos) {
    // lfilter_zi for a 2nd-order section: solve (I - companion(a).T) z = b[1:] - a[1:] * b[0]
    const B0 = b1 - a1 * b0, B1 = b2 - a2 * b0, det = 1 + a1 + a2;
    zi.push([scale * (B0 + B1) / det, scale * ((1 + a1) * B1 - a2 * B0) / det]);
    scale *= (b0 + b1 + b2) / (a0 + a1 + a2);
  }
  return zi;
}

export function sosfiltfilt(sos, x) {
  let ntaps = 2 * sos.length + 1;
  ntaps -= Math.min(sos.filter((r) => r[2] === 0).length, sos.filter((r) => r[5] === 0).length);
  const pad = 3 * ntaps, n = x.length;
  if (n <= pad) throw new Error("The signal is too short to filter.");
  const ext = new Float64Array(n + 2 * pad);
  for (let i = 0; i < pad; i++) ext[i] = 2 * x[0] - x[pad - i];
  ext.set(x, pad);
  for (let i = 0; i < pad; i++) ext[pad + n + i] = 2 * x[n - 1] - x[n - 2 - i];
  const zi = sosfiltZi(sos);
  let y = sosfilt(sos, ext, zi.map((r) => r.map((v) => v * ext[0])));
  y.reverse();
  y = sosfilt(sos, y, zi.map((r) => r.map((v) => v * y[0])));
  y.reverse();
  return y.slice(pad, pad + n);
}

// ---------- ppg.py ----------
export const SUPPORTED_RATES = Object.keys(FILTERS.rates).map(Number);

export function detectBeats(ppg, fs) {
  const f = FILTERS.rates[String(fs)];
  if (!f) throw new Error(`Sampling rate ${fs} Hz has no filter table.`);
  if (!ppg.every(Number.isFinite)) throw new Error("PPG must be one finite series.");
  if (ppg.length < 10 * fs) throw new Error("PPG must be at least 10 seconds long.");
  const x = sosfiltfilt(f.beat_band, ppg);
  const y = x.map((v) => Math.max(v, 0) ** 2);
  const w1 = Math.max(1, pyRound(0.111 * fs)), w2 = Math.max(1, pyRound(0.667 * fs));
  const maPeak = convolveSame(y, w1), maBeat = convolveSame(y, w2);
  const thr = 0.02 * mean(y);
  const blocks = Array.from(maPeak, (v, i) => v > maBeat[i] + thr);
  let edges = [];
  for (let i = 0; i + 1 < blocks.length; i++) if (blocks[i] !== blocks[i + 1]) edges.push(i);
  if (blocks[0]) edges = [-1, ...edges];
  if (blocks[blocks.length - 1]) edges.push(blocks.length - 1);
  const peaks = [];
  for (let k = 0; k + 1 < edges.length; k += 2) {
    const s = edges[k] + 1, e = edges[k + 1] + 1;
    if (e - s >= w1) peaks.push(argmax(x, s, e));
  }
  const keep = [];
  for (const p of peaks) {
    if (keep.length && p - keep[keep.length - 1] < 0.25 * fs) {
      if (x[p] > x[keep[keep.length - 1]]) keep[keep.length - 1] = p;
    } else keep.push(p);
  }
  const raw = sosfiltfilt(f.raw_low, ppg);
  const r = Math.trunc(0.1 * fs);
  const pk = keep.map((p) => argmax(raw, Math.max(0, p - r), Math.min(raw.length, p + r + 1)));
  const onsets = pk.map((p, i) => {
    const lo = Math.max(i ? pk[i - 1] : 0, p - Math.trunc(1.5 * fs));
    return p > lo ? argmin(raw, lo, p + 1) : p;
  });
  return { peaks: pk, onsets, raw };
}

export function modulationChannels(ppg, fs) {
  const b = detectBeats(ppg, fs);
  const pk = [], on = [];
  b.peaks.forEach((p, i) => { if (p > b.onsets[i]) { pk.push(p); on.push(b.onsets[i]); } });
  if (pk.length < 4) throw new Error("Fewer than four pulses were detected.");
  const n = Math.ceil((ppg.length / fs) / (1 / FS_OUT));
  const t = Float64Array.from({ length: n }, (_, i) => i * (1 / FS_OUT));
  const raw = b.raw;
  const features = [
    [on.map((o) => raw[o]), on.map((o) => o / fs)],
    [pk.map((p, i) => raw[p] - raw[on[i]]), pk.map((p) => p / fs)],
    [pk.slice(1).map((p, i) => p / fs - pk[i] / fs), pk.slice(1).map((p) => p / fs)],
  ];
  const channels = features.map(([values, times]) => {
    const v = interp(t, times, values);
    const m = mean(v);
    return sosfiltfilt(FILTERS.channel, v.map((s) => s - m));
  });
  return { t, channels, peaks: pk, onsets: on, raw };
}

// ---------- count_advanced.py ----------
export function countAdvanced(trace, fs = FS_OUT) {
  const x = trace;
  if (x.length < 3 || !Array.prototype.every.call(x, Number.isFinite)) return NaN;
  let turns = [];
  for (let i = 1; i + 1 < x.length; i++) {
    const s0 = x[i] - x[i - 1], s1 = x[i + 1] - x[i];
    if ((s0 > 0 && s1 < 0) || (s0 < 0 && s1 > 0)) turns.push(i);
  }
  if (turns.length < 3) return NaN;
  const amps = (tt) => tt.slice(1).map((v, i) => Math.abs(x[v] - x[tt[i]]));
  const threshold = 0.3 * percentileHazen(amps(turns), 0.75);
  while (turns.length >= 3) {
    const a = amps(turns); const k = argmin(a);
    if (a[k] > threshold) break;
    turns.splice(k, 2);
  }
  if (turns.length < 3) return NaN;
  if (x[turns[0]] < x[turns[1]]) turns = turns.slice(1);
  if (x[turns[turns.length - 1]] < x[turns[turns.length - 2]]) turns = turns.slice(0, -1);
  if (turns.length < 3) return NaN;
  const cycles = (turns.length - 1) / 2;
  return 60 * fs * cycles / (turns[turns.length - 1] - turns[0]);
}

// ---------- spectral.py ----------
function burg(x0, maxOrder) {
  const m = mean(x0); const x = Array.from(x0, (v) => v - m);
  let f = x.slice(1), b = x.slice(0, -1);
  let a = [1]; let e = x.reduce((s, v) => s + v * v, 0) / x.length;
  const fits = [];
  for (let o = 0; o < maxOrder; o++) {
    let ff = 0, bb = 0, fb = 0;
    for (let i = 0; i < f.length; i++) { ff += f[i] * f[i]; bb += b[i] * b[i]; fb += f[i] * b[i]; }
    const den = ff + bb, k = den > 0 ? -2 * fb / den : 0;
    const ap = [...a, 0];
    a = ap.map((v, i) => v + k * ap[ap.length - 1 - i]);
    e *= 1 - k * k;
    fits.push([a.slice(), e]);
    const nf = f.map((v, i) => v + k * b[i]), nb = b.map((v, i) => v + k * f[i]);
    f = nf.slice(1); b = nb.slice(0, -1);
  }
  return fits;
}

function spectra(x, fs) {
  const fits = burg(x, AR_ORDERS);
  const out = [];
  for (let p = 2; p <= AR_ORDERS; p++) {
    const [a, e] = fits[p - 1];
    const s = AR_FREQS.map((fr) => {
      let re = 0, im = 0;
      for (let k = 0; k < a.length; k++) {
        const w = -2 * Math.PI * (fr / fs) * k;
        re += a[k] * Math.cos(w); im += a[k] * Math.sin(w);
      }
      return Math.sqrt(e / (re * re + im * im));
    });
    let mx = -Infinity; for (const v of s) if (v > mx) mx = v;
    out.push(s.map((v) => v / mx));
  }
  return out;
}

export function channelArRate(trace, fs = FS_OUT) {
  const x = Array.from(trace);
  if (x.length < 2 * AR_ORDERS || !x.every(Number.isFinite) || Math.max(...x) === Math.min(...x)) return NaN;
  const sp = spectra(x, fs);
  const med = AR_FREQS.map((_, j) => median(sp.map((s) => s[j])));
  return 60 * AR_FREQS[argmax(med)];
}

/** Hybrid estimator (method D): returns {cta: [3], ar: [3], rate, agreement, sd}. */
export function estimatesHybrid(channels) {
  const cta = channels.map((c) => countAdvanced(c));
  const ar = channels.map((c) => channelArRate(c));
  const six = [...cta, ...ar];
  if (!six.every(Number.isFinite)) return { cta, ar, rate: NaN, agreement: NaN, sd: NaN };
  const rate = median(six), sd = std1(six);
  return { cta, ar, rate, agreement: sd <= 4 ? rate : NaN, sd };
}

/** Default estimator (method A): median of the three Count Advanced rates, and the SD <= 4 mean. */
export function estimatesCountAdvanced(channels) {
  const cta = channels.map((c) => countAdvanced(c));
  if (!cta.every(Number.isFinite)) return { cta, rate: NaN, agreement: NaN };
  return { cta, rate: median(cta), agreement: std1(cta) <= 4 ? mean(cta) : NaN };
}

/** Slice the 4 Hz channels to the window [t0, t0 + seconds), as benchmark/run.py does. */
export function windowChannels(channels, t0, seconds) {
  const a = pyRound(t0 * FS_OUT), b = pyRound((t0 + seconds) * FS_OUT);
  return channels.map((c) => c.slice(a, b));
}
