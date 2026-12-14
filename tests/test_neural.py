# SPDX-License-Identifier: GPL-3.0-or-later
"""The shipped neural rate estimator, run with NumPy."""
import unittest

import numpy as np

from breathlens_modulation import neural
from breathlens_modulation.ppg import modulation_channels


def synthetic_ppg(fs, seconds, bpm, seed=0):
    t = np.arange(int(seconds*fs))/fs
    resp = np.sin(2*np.pi*bpm/60*t)
    phase = 2*np.pi*np.cumsum(72/60*(1+0.03*resp))/fs
    return (1+0.15*resp)*(np.sin(phase)+0.4*np.sin(2*phase-0.6))+0.3*resp


class NeuralTests(unittest.TestCase):
    def test_weights_are_three_networks(self):
        w = neural.load_weights()
        self.assertEqual({k.split('.')[0] for k in w}, {'net0', 'net1', 'net2'})
        self.assertEqual(w['net0.fc2.w'].shape, (len(neural.BINS), 256))

    def test_recovers_rate_of_clean_breathing(self):
        fs = 125.0
        for bpm in (10, 15, 24):
            t, x, _ = modulation_channels(synthetic_ppg(fs, 120, bpm), fs)
            estimate = neural.rate(x[:, 240:480])
            self.assertLess(abs(estimate-bpm), 1.5, (bpm, estimate))

    def test_rejects_bad_input(self):
        self.assertTrue(np.isnan(neural.rate(np.zeros((3, 240)))))
        self.assertTrue(np.isnan(neural.rate(np.ones((3, 100)))))
        x = np.random.default_rng(0).standard_normal((3, 240))
        x[0, 5] = np.nan
        self.assertTrue(np.isnan(neural.rate(x)))

    def test_output_in_range(self):
        x = np.random.default_rng(1).standard_normal((3, 240))
        r = neural.rate(x)
        self.assertTrue(4 <= r <= 60)


if __name__ == '__main__':
    unittest.main()
