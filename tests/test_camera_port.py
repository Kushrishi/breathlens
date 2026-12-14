"""The browser port in web/camera/core.js must give the Python package's answers.

Runs tests/js/port_harness.mjs under Node (skipped when Node is missing) on the public
BIDMC example at 125 Hz and on seeded synthetic pulse signals at 30 and 60 Hz, then
compares beats exactly and channels and every window's rates within tolerance.
"""
import csv
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np

from breathlens_modulation.count_advanced import count_advanced, estimates
from breathlens_modulation.ppg import modulation_channels
from breathlens_modulation.spectral import channel_ar_rate, estimates_hybrid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"benchmark"/"camera"))
from sqi import NAMES, features  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")


def synthetic(fs, seconds, seed, breaths_per_min=14.0, heart_bpm=68.0):
    """Pulse wave with baseline, amplitude and timing modulation by breathing, plus noise."""
    rng = np.random.default_rng(seed)
    t = np.arange(0, seconds, 1/fs)
    resp = np.sin(2*np.pi*breaths_per_min/60*t)
    phase = np.cumsum(2*np.pi*heart_bpm/60*(1+0.04*resp)/fs)
    beat = np.sin(phase)+0.35*np.sin(2*phase+0.9)
    return (1+0.15*resp)*beat+0.4*resp+0.05*rng.standard_normal(len(t))


def python_windows(ppg, fs, window, step):
    t, ch, beats = modulation_channels(ppg, fs)
    rows, t0 = [], 0.0
    while t0+window <= len(ppg)/fs+1e-9:
        seg = ch[:, int(round(t0*4)):int(round((t0+window)*4))]
        d = estimates_hybrid(seg)
        a = estimates(seg)
        rows.append(dict(cta=[count_advanced(x) for x in seg], ar=[channel_ar_rate(x) for x in seg],
                         D=d[3], D_agree=d[4], A=a[3], A_fusion=a[4]))
        t0 += step
    return ch, beats, rows


def bidmc_example():
    with open(ROOT/"web"/"example-bidmc_01.csv", newline="") as f:
        rows = list(csv.reader(f))
    return np.array([float(r[1]) for r in rows[1:]])


@unittest.skipUnless(NODE, "Node.js is not installed")
class CameraPortTest(unittest.TestCase):
    def test_port_matches_python(self):
        cases = [(bidmc_example()[:125*180], 125, 64, 9),
                 (synthetic(30, 100, 1), 30, 64, 3),
                 (synthetic(60, 100, 2, breaths_per_min=22, heart_bpm=95), 60, 64, 6),
                 (synthetic(30, 80, 3, breaths_per_min=8, heart_bpm=55), 30, 64, 4)]
        payload = {"cases": [dict(ppg=list(map(float, p)), fs=fs, window=w, step=s) for p, fs, w, s in cases]}
        run = subprocess.run([NODE, str(ROOT/"tests"/"js"/"port_harness.mjs")], input=json.dumps(payload),
                             capture_output=True, text=True, check=True)
        results = json.loads(run.stdout)
        windows = 0
        for (ppg, fs, w, s), js in zip(cases, results):
            ch, beats, rows = python_windows(ppg, fs, w, s)
            self.assertEqual(js["peaks"], beats["peaks"].tolist())
            self.assertEqual(js["onsets"], beats["onsets"].tolist())
            np.testing.assert_allclose(np.array(js["channels"]), ch, rtol=0, atol=1e-9*np.abs(ch).max())
            self.assertEqual(len(js["windows"]), len(rows))
            for jw, pw in zip(js["windows"], rows):
                for key in ("cta", "ar"):
                    for a, b in zip(jw[key], pw[key]):
                        self.assertEqual(a is None, not np.isfinite(b))
                        if a is not None:
                            self.assertAlmostEqual(a, b, delta=1e-6)
                for key in ("D", "D_agree", "A", "A_fusion"):
                    b = pw[key]
                    self.assertEqual(jw[key] is None, not np.isfinite(b), key)
                    if jw[key] is not None:
                        self.assertAlmostEqual(jw[key], b, delta=1e-6)
                windows += 1
        self.assertGreater(windows, 20)


    def test_quality_features_match_python(self):
        rng = np.random.default_rng(7)
        clips = [synthetic(30, 10, s, breaths_per_min=12+s, heart_bpm=55+9*s)+(200 if s % 2 else 0) for s in range(6)]
        clips.append(rng.standard_normal(300))                     # noise only
        clips.append(np.r_[synthetic(30, 5, 9), 5+synthetic(30, 5, 10)])  # a step
        payload = {"cases": [], "quality": [list(map(float, c)) for c in clips]}
        run = subprocess.run([NODE, str(ROOT/"tests"/"js"/"port_harness.mjs")], input=json.dumps(payload),
                             capture_output=True, text=True, check=True)
        js = json.loads(run.stdout)["quality"]
        for clip, got in zip(clips, js):
            want = features(clip)
            for name, value in zip(NAMES, got):
                self.assertAlmostEqual(value, want[name], delta=1e-9*max(1.0, abs(want[name])), msg=name)


if __name__ == "__main__":
    unittest.main()
