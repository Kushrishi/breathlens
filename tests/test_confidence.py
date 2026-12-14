# SPDX-License-Identifier: GPL-3.0-or-later
"""The learned reading range: shipped model, evaluator and per-minute output."""
import json
import unittest
from pathlib import Path

import numpy as np

from breathlens_modulation.confidence import FEATURE_NAMES, TreeEnsemble, load_model, reading_ranges, window_features
from breathlens_modulation.ppg import modulation_channels

HERE = Path(__file__).resolve().parent


def synthetic_ppg(fs=125.0, seconds=180, breaths_per_min=15, noise=0.0, seed=0):
    t = np.arange(int(seconds*fs))/fs
    resp = np.sin(2*np.pi*breaths_per_min/60*t)
    hr = 72/60*(1+0.03*resp)
    phase = 2*np.pi*np.cumsum(hr)/fs
    pulse = (1+0.15*resp)*(np.sin(phase)+0.4*np.sin(2*phase-0.6))+0.3*resp
    return pulse+noise*np.random.default_rng(seed).standard_normal(len(t))


class ConfidenceTests(unittest.TestCase):
    def test_model_matches_reference_vectors(self):
        model = load_model()
        self.assertEqual(model.feature_names, FEATURE_NAMES)
        ref = json.loads((HERE/'fixtures'/'confidence_vectors.json').read_text())
        X = np.array(ref['features'])
        np.testing.assert_allclose(model.raw(X), ref['raw'], rtol=0, atol=1e-12)
        np.testing.assert_allclose(model.half_width(X, '0.9'), ref['half_width_90'], rtol=1e-12)

    def test_quantiles_increase_with_level(self):
        q = load_model().quantiles
        self.assertLess(q['0.8'], q['0.9'])
        self.assertLess(q['0.9'], q['0.95'])

    def test_evaluator_follows_missing_values(self):
        spec = dict(baseline=1.0, feature_names=['a'], conformal_quantiles={'0.9': 2.0},
                    trees=[[[0, 0.5, 1, 2, 0.0, 1], [-1, 0, 0, 0, 10.0, 0], [-1, 0, 0, 0, 20.0, 0]]])
        m = TreeEnsemble(spec)
        np.testing.assert_array_equal(m.raw([[0.1], [0.9], [np.nan]]), [11.0, 21.0, 11.0])

    def test_clean_signal_gets_narrow_range_around_true_rate(self):
        fs = 125.0
        t, x, beats = modulation_channels(synthetic_ppg(fs), fs)
        ranges = reading_ranges(x, beats, fs, x.shape[1]//240)
        self.assertEqual(len(ranges), 3)
        for r in ranges:
            self.assertIsNotNone(r)
            self.assertLessEqual(r['low'], 15.0)
            self.assertGreaterEqual(r['high'], 15.0)
            self.assertEqual(r['kind'], 'prediction range')
            self.assertEqual(r['level'], 0.9)

    def test_noise_widens_the_range(self):
        fs = 125.0
        widths = []
        for noise in (0.0, 1.5):
            t, x, beats = modulation_channels(synthetic_ppg(fs, noise=noise), fs)
            ranges = [r for r in reading_ranges(x, beats, fs, 3) if r]
            widths.append(np.mean([r['high']-r['low'] for r in ranges]))
        self.assertGreater(widths[1], widths[0])

    def test_features_are_finite(self):
        fs = 125.0
        t, x, beats = modulation_channels(synthetic_ppg(fs), fs)
        a, b = 0, int(60*fs)
        inside = (beats['peaks'] >= a) & (beats['peaks'] < b)
        f = window_features(beats['raw'][a:b], fs, beats['peaks'][inside], beats['onsets'][inside],
                            x[:, :240], np.array([15, 15, 15, 15, 15, 15.1]))
        self.assertEqual(len(f), len(FEATURE_NAMES))
        self.assertTrue(np.isfinite(f).all())


if __name__ == '__main__':
    unittest.main()
