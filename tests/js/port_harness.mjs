// Reads {"cases": [{"ppg": [...], "fs": n, "window": s, "step": s}], "quality": [[...]]} on stdin
// and prints the browser port's channels, per-window estimates and quality features as JSON. Used by tests/test_camera_port.py.
import { readFileSync } from "node:fs";
import { qualityFeatures } from "../../web/camera/quality.js";
import { modulationChannels, estimatesHybrid, estimatesCountAdvanced, windowChannels } from "../../web/camera/core.js";

const input = JSON.parse(readFileSync(0, "utf-8"));
const clean = (v) => (Number.isFinite(v) ? v : null);
const out = input.cases.map(({ ppg, fs, window, step }) => {
  const r = modulationChannels(ppg, fs);
  const duration = ppg.length / fs, windows = [];
  for (let t0 = 0; t0 + window <= duration + 1e-9; t0 += step) {
    const seg = windowChannels(r.channels, t0, window);
    const d = estimatesHybrid(seg), a = estimatesCountAdvanced(seg);
    windows.push({ t0, cta: d.cta.map(clean), ar: d.ar.map(clean), D: clean(d.rate), D_agree: clean(d.agreement), A: clean(a.rate), A_fusion: clean(a.agreement) });
  }
  return { peaks: r.peaks, onsets: r.onsets, channels: r.channels.map((c) => Array.from(c)), windows };
});
const quality = (input.quality || []).map((x) => qualityFeatures(x, 30).features);
process.stdout.write(JSON.stringify(input.quality ? { cases: out, quality } : out));
