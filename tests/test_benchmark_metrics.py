# SPDX-License-Identifier: GPL-3.0-or-later
"""Reference and summary rules used by benchmark/run.py."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'benchmark'))
import metrics  # noqa: E402


def record(breaths, **extra):
    return dict(breaths=breaths, ref_artefacts=np.zeros((0, 2)), fs=4.0, **extra)


class References(unittest.TestCase):
    def test_counted_rate_and_annotator_agreement(self):
        every4 = np.arange(0, 120, 4.0)            # 15/min
        every5 = np.arange(0, 120, 5.0)            # 12/min
        self.assertAlmostEqual(metrics.reference(record([every4]), 10, 42), 15.0)
        self.assertAlmostEqual(metrics.reference(record([every4, every4+0.5]), 10, 42), 15.0)
        self.assertTrue(np.isnan(metrics.reference(record([every4, every5]), 10, 42)))
        self.assertAlmostEqual(metrics.reference(record([every4, every5]), 10, 42, agreement=None), 13.5)
        self.assertTrue(np.isnan(metrics.reference(record([np.array([11.0])]), 10, 42)))

    def test_artefact_and_numeric_reference_rules(self):
        rec = record([np.arange(0, 120, 4.0)])
        rec['ref_artefacts'] = np.array([[40.0, 41.0]])
        self.assertTrue(np.isnan(metrics.reference(rec, 10, 42)))
        self.assertFalse(np.isnan(metrics.reference(rec, 42, 74)))
        numeric = dict(breaths=None, ref_artefacts=np.zeros((0, 2)), fs=1.0, missing=np.zeros(100, bool),
                       rr_numeric=np.r_[np.full(50, 12.0), np.full(50, 15.0)])
        self.assertEqual(metrics.reference(numeric, 0, 32), 12.0)
        self.assertTrue(np.isnan(metrics.reference(numeric, 40, 72)))   # 12 to 15 spans more than 2
        numeric['missing'][5] = True
        self.assertTrue(np.isnan(metrics.reference(numeric, 0, 32)))


class Summaries(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(3)
        self.records = {str(i): [dict(ref=r, good=r+e, bad=r+e+3, sparse=None if k % 2 else r)
                                 for k, (r, e) in enumerate(zip(rng.uniform(8, 30, 20), rng.normal(0, 0.5, 20)))]
                        for i in range(10)}

    def test_summary_detects_a_shifted_estimate(self):
        # Failure control: a 3/min offset must show in MAE, bias and the paired comparison.
        good, bad = metrics.summarise(self.records, 'good'), metrics.summarise(self.records, 'bad')
        self.assertLess(good['mae_median'], 0.6)
        self.assertGreater(bad['mae_median'], 2.5)
        self.assertAlmostEqual(bad['bias']-good['bias'], 3.0, places=6)
        p = metrics.paired(self.records, 'good', 'bad')
        self.assertEqual((p['a_better'], p['records']), (10, 10))
        self.assertLess(p['ci_high'], 0)

    def test_coverage_counts_withheld_windows(self):
        s = metrics.summarise(self.records, 'sparse')
        self.assertEqual((s['kept_mean'], s['mae_median'], s['windows']), (50.0, 0.0, 100))


if __name__ == '__main__':
    unittest.main()
