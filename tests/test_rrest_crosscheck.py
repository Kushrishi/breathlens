# SPDX-License-Identifier: GPL-3.0-or-later
"""BreathLens Count Advanced and fusion against RRest's own CtA.m and SFu.m run in Octave.

See tests/fixtures/rrest_v3/README.md for the source commit, file hashes and driver.
"""
import gzip
from pathlib import Path
import unittest

import numpy as np

from breathlens_modulation.count_advanced import count_advanced, estimates

FIXTURE = Path(__file__).resolve().parent/'fixtures'/'rrest_v3'


class RRestCrossCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with gzip.open(FIXTURE/'windows.csv.gz', 'rt') as f:
            cls.windows = np.loadtxt(f, delimiter=',')
        cls.cta = np.loadtxt(FIXTURE/'octave_cta.csv')
        cls.sfu = np.loadtxt(FIXTURE/'octave_sfu.csv')

    def test_fixture_shape(self):
        self.assertEqual(self.windows.shape, (237, 240))
        self.assertEqual(len(self.cta), 237)
        self.assertEqual(len(self.sfu), 79)
        self.assertGreater(np.isfinite(self.cta[self.cta != -1]).sum(), 200)

    def test_count_advanced_matches_rrest(self):
        for i, (window, expected) in enumerate(zip(self.windows, self.cta)):
            got = count_advanced(window)
            with self.subTest(window=i):
                if expected == -1:
                    # Octave's prctile rejects an empty vector; RRest then has no rate.
                    self.assertTrue(np.isnan(got))
                elif np.isnan(expected):
                    self.assertTrue(np.isnan(got))
                else:
                    self.assertAlmostEqual(got, expected, delta=1e-9)

    def test_fusion_matches_smart_fusion(self):
        for k, expected in enumerate(self.sfu):
            triple = self.windows[3*k:3*k+3]
            if (self.cta[3*k:3*k+3] == -1).any():
                continue
            got = estimates(triple)[4]
            with self.subTest(triple=k):
                if np.isnan(expected):
                    self.assertTrue(np.isnan(got))
                else:
                    self.assertAlmostEqual(got, expected, delta=1e-9)


if __name__ == '__main__':
    unittest.main()
