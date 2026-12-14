# SPDX-License-Identifier: GPL-3.0-or-later
"""Device-style accuracy figures (benchmark/device_metrics.py)."""
import json
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'))
import device_metrics as dm  # noqa: E402


class Arms(unittest.TestCase):
    def test_root_mean_square(self):
        self.assertAlmostEqual(dm.arms([3.0, -4.0]), np.sqrt(12.5))
        self.assertEqual(dm.arms([0.0, 0.0]), 0.0)

    def test_reference_range_and_missing_estimates(self):
        result = {'records': {'r': [
            {'ref': 3.0, 'm': 5.0},     # reference below 4/min: left out
            {'ref': 10.0, 'm': 12.0},
            {'ref': 12.0, 'm': None},   # withheld: counts against windows reported
        ]}}
        errs, total = dm.record_errors(result, 'm')
        self.assertEqual(total, 2)
        self.assertEqual(list(errs['r']), [2.0])

    def test_verdict_needs_the_whole_interval(self):
        base = {'mean_error_95': [-0.5, 0.5]}
        self.assertEqual(dm.verdict({**base, 'arms_95': [2.0, 2.9]}), 'met')
        self.assertEqual(dm.verdict({**base, 'arms_95': [2.2, 3.3]}), 'unclear')
        self.assertEqual(dm.verdict({**base, 'arms_95': [3.1, 4.0]}), 'not met')
        self.assertEqual(dm.verdict({'arms_95': [2.0, 2.5], 'mean_error_95': [1.1, 1.5]}), 'not met')


class Committed(unittest.TestCase):
    def test_results_and_doc_match_the_code(self):
        fresh = dm.analyze()
        saved = json.loads((ROOT/'benchmark'/'results'/'device_metrics.json').read_text())
        self.assertEqual(json.loads(json.dumps(fresh, sort_keys=True)), saved)
        doc = (ROOT/'docs'/'benchmark.md').read_text()
        self.assertEqual(dm.table_in(doc), dm.render(fresh))


if __name__ == '__main__':
    unittest.main()
