# SPDX-License-Identifier: GPL-3.0-or-later
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'benchmark'/'learned'))
import heldout2  # noqa: E402


class SelectionRules(unittest.TestCase):
    def test_candidates_exclude_used_ids_and_order_strata(self):
        rows = [dict(caseid=str(c), ane_type=t) for c, t in
                [(15, 'Spinal'), (300, 'Spinal'), (250, 'Sedationalgesia'), (3050, 'General'),
                 (400, 'General'), (500, 'General'), (600, 'General')]]
        order = heldout2.candidates(rows)
        self.assertEqual(order[:2], [(250, 'spontaneous'), (300, 'spontaneous')])
        general = [c for c, s in order if s == 'general']
        self.assertEqual(sorted(general), [400, 500, 600])
        self.assertEqual(order, heldout2.candidates(rows))  # fixed seed, same order

    def test_span_uses_presence_only(self):
        fs = 2.0
        ppg = np.zeros(40, bool)
        ppg[4:36] = True          # 2 s to 18 s
        rr = np.zeros(20, bool)
        rr[5:15] = True           # 5 s to 15 s
        self.assertEqual(heldout2.span(ppg, rr, fs), (5.0, 15.0))
        self.assertIsNone(heldout2.span(ppg, np.zeros(20, bool), fs))

    def test_segment_starts(self):
        self.assertEqual(heldout2.segment_starts(0, 479), {})
        self.assertEqual(heldout2.segment_starts(100, 700), {'middle': 160})
        self.assertEqual(heldout2.segment_starts(0, 1000), {'middle': 260, 'end': 520})


if __name__ == '__main__':
    unittest.main()
