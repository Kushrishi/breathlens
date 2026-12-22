import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT/'benchmark'/'learned'))
sys.path.insert(0, str(ROOT/'src'))
import range_width  # noqa: E402


class RangeWidthTest(unittest.TestCase):
    def test_fast_scale_matches_tree_ensemble(self):
        ens = range_width.ensemble('spontaneous')
        rng = np.random.default_rng(0)
        X = rng.normal(size=(40, len(ens.feature_names)))
        X[3, 2] = np.nan
        np.testing.assert_allclose(range_width.fast_scale(ens, X), ens.scale(X))

    def test_selective_answers_within_cap(self):
        rng = np.random.default_rng(1)
        scale = rng.uniform(0.5, 5, 2000)
        score = np.abs(rng.normal(size=2000))
        r = range_width.selective(score, scale, 4.5)
        answered = (scale <= r['cutoff']) & (r['multiplier']*scale <= 4.5)
        self.assertEqual(int(answered.sum()), r['calibration_answered'])

    def test_news2_bands(self):
        self.assertEqual(list(range_width.news2(np.array([8, 11, 12, 20, 21, 30]))),
                         [True, True, False, False, True, True])

    def test_gate_values_are_frozen(self):
        self.assertEqual(range_width.TARGET, 4.5)
        self.assertEqual(range_width.GATE, dict(coverage=0.85, answered=0.40, news2_answered=0.25, people=20))


if __name__ == '__main__':
    unittest.main()
