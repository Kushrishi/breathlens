// SPDX-License-Identifier: GPL-3.0-or-later
// Signal-quality check for 10 s of camera PPG at 30 Hz. Port of benchmark/camera/sqi.py;
// the model weights come from benchmark/camera/train_quality.py (BUT PPG 2.0.0).
import { FILTERS } from "./filters.js";
import { detectBeats, sosfiltfilt, median } from "./core.js";

export const QUALITY_FS = 30;
const GRID = Array.from({ length: 151 }, (_, i) => 0.5 + 0.05 * i); // Hz, 0.5 to 8 in 0.05 steps
const mean = (a) => { let s = 0; for (const v of a) s += v; return s / a.length; };
const pstd = (a) => { const m = mean(a); let s = 0; for (const v of a) s += (v - m) ** 2; return Math.sqrt(s / a.length); };

function spectrum(x, fs) {
  const n = x.length, m = mean(x);
  const xw = Array.from(x, (v, i) => (v - m) * (0.5 - 0.5 * Math.cos(2 * Math.PI * i / (n - 1))));
  return GRID.map((f) => {
    let re = 0, im = 0;
    for (let k = 0; k < n; k++) { const w = -2 * Math.PI * (f / fs) * k; re += xw[k] * Math.cos(w); im += xw[k] * Math.sin(w); }
    return re * re + im * im;
  });
}

function corrcoef(a, b) {
  const ma = mean(a), mb = mean(b); let sab = 0, saa = 0, sbb = 0;
  for (let i = 0; i < a.length; i++) { const da = a[i] - ma, db = b[i] - mb; sab += da * db; saa += da * da; sbb += db * db; }
  const r = sab / Math.sqrt(saa * sbb);
  return Number.isFinite(r) ? r : 0;
}

/** The seven features of sqi.py, in its NAMES order, plus the beat-based heart rate. */
export function qualityFeatures(ppg, fs = QUALITY_FS) {
  const x = sosfiltfilt(FILTERS.rates[String(fs)].beat_band, ppg);
  const p = spectrum(x, fs);
  let i0 = 2;
  for (let i = 3; i < 57; i++) if (p[i] > p[i0]) i0 = i; // pulse peak in 0.6 to 3.3 Hz
  const f0 = GRID[i0];
  let near = 0, total = 0;
  p.forEach((v, i) => { total += v; if (Math.abs(i - i0) <= 2 || Math.abs(i - (2 * i0 + 10)) <= 2) near += v; });
  const concentration = total > 0 ? near / total : 0;
  const { peaks } = detectBeats(ppg, fs);
  let templateR = 0, ibiCv = 1, hrMismatch = 1, heartRate = NaN;
  if (peaks.length >= 3) {
    const ibi = peaks.slice(1).map((v, i) => v - peaks[i]);
    ibiCv = pstd(ibi) / mean(ibi);
    heartRate = 60 * fs / median(ibi);
    hrMismatch = Math.abs(heartRate - 60 * f0) / (60 * f0);
    const w = Math.trunc(median(ibi)), a = Math.floor(w / 3), b = w - Math.floor(w / 3);
    const segs = peaks.filter((q) => q - a >= 0 && q + b <= x.length).map((q) => x.slice(q - a, q + b));
    if (segs.length >= 2) {
      const t = segs[0].map((_, j) => mean(segs.map((s) => s[j])));
      templateR = mean(segs.map((s) => corrcoef(s, t)));
    }
  }
  const resid = Array.from(ppg, (v, i) => v - x[i]);
  const drift = pstd(resid) / (pstd(x) + 1e-12);
  const xm = mean(x); let m2 = 0, m4 = 0;
  for (const v of x) { const c = v - xm; m2 += c * c; m4 += c ** 4; }
  m2 /= x.length; m4 /= x.length;
  const kurt = m2 > 0 ? m4 / (m2 * m2) - 3 : 0;
  const perf = pstd(x) / (Math.abs(mean(ppg)) + 1e-9);
  return {
    features: [concentration, templateR, Math.min(ibiCv, 1), Math.min(hrMismatch, 1),
      Math.log10(drift + 1e-6), Math.min(kurt, 20), Math.log10(perf + 1e-9)],
    heartRate,
  };
}

/** Probability that the 10 s are good enough to read a pulse from, by the logistic model. */
export function qualityProbability(model, features) {
  let z = model.intercept;
  features.forEach((f, i) => { z += model.coef[i] * (f - model.mean[i]) / model.scale[i]; });
  return 1 / (1 + Math.exp(-z));
}
