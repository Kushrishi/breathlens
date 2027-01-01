# SPDX-License-Identifier: GPL-3.0-or-later
"""The sensor-free comparison and the no-breathing check must be able to come out either way."""
import json
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'benchmark'/'learned'), str(ROOT/'src')]
import posthoc_no_breathing as breathing  # noqa: E402
import posthoc_no_sensor as sensor  # noqa: E402

SAVED = ROOT/'benchmark'/'results'/'learned'


class NoSensorTest(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(1)
        self.rec = np.repeat([f'p{i}' for i in range(40)], 12)
        self.ref = np.repeat(rng.uniform(8, 30, 40), 12)
        self.noise = rng.normal(0, 1, len(self.ref))

    def test_a_good_estimate_is_better_and_a_bad_one_worse(self):
        r = sensor.score(self.ref, self.rec, dict(good=self.ref+self.noise, bad=self.ref+15))
        self.assertEqual(r['people'], 40)
        self.assertEqual(r['against']['good']['always_16']['verdict'], 'better')
        self.assertEqual(r['against']['bad']['always_16']['verdict'], 'worse')

    def test_the_guess_itself_is_not_separated(self):
        r = sensor.score(self.ref, self.rec, dict(same=np.full(len(self.ref), 16.0)))
        self.assertEqual(r['against']['same']['always_16']['verdict'], 'not separated')

    def test_people_with_few_windows_are_left_out(self):
        rec = np.r_[self.rec, ['short']*3]
        ref = np.r_[self.ref, [16.0]*3]
        self.assertEqual(sensor.score(ref, rec, {})['people'], 40)

    def test_usual_rate_leaves_the_person_out(self):
        rec, ref = np.repeat(['a', 'b', 'c'], 10), np.repeat([10.0, 20.0, 40.0], 10)
        r = sensor.score(ref, rec, {})
        # others' medians: 30, 25, 15; errors 20, 5, 25
        self.assertAlmostEqual(r['mean_error']['usual_rate'], 50/3)

    def test_sensor_free_range_counts_people_equally(self):
        rec = np.array(['a']*1000+['b', 'c'])
        ref = np.array([10.0]*1000+[20.0, 30.0])
        self.assertEqual(sensor.sensor_free_range(ref, rec), (20.0, 10.0))

    def test_saved_people_counts_match_the_published_tests(self):
        saved = json.loads((SAVED/'posthoc_no_sensor.json').read_text())['sets']
        for name, (_, people) in sensor.SETS.items():
            if people:
                self.assertEqual(saved[name]['people'], people)


class NoBreathingTest(unittest.TestCase):
    def test_shuffling_keeps_the_beats_and_removes_the_rhythm(self):
        rng = np.random.default_rng(0)
        gaps = np.full(70, .84)
        t = np.r_[.2, .2+np.cumsum(gaps)]
        wave = np.sin(2*np.pi*t*15/60)
        gaps = gaps+.02*wave[1:]
        whole = breathing.channels([wave, wave, gaps], [t-.2, t, t[1:]])
        own = breathing.strength(whole, 71)
        null = [breathing.strength(breathing.reorder(wave, wave, gaps, .2, rng), 71) for _ in range(30)]
        self.assertGreater(own, max(null))

    def test_auroc(self):
        y = np.array([False, False, True, True])
        self.assertEqual(breathing.auroc([1, 2, 3, 4], y), 1.0)
        self.assertEqual(breathing.auroc([1, 1, 1, 1], y), .5)


if __name__ == '__main__':
    unittest.main()
