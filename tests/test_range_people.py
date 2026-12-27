# SPDX-License-Identifier: GPL-3.0-or-later
"""Calibration-people check (benchmark/learned/PROTOCOL_RANGE_PEOPLE.md)."""
import sys
from pathlib import Path

import numpy as np

try:
    import pytest
except ImportError:          # the package CI runs unittest without pytest; run these with pytest
    import unittest
    raise unittest.SkipTest('needs pytest')

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'/'learned'))
sys.path.insert(0, str(ROOT/'benchmark'))

import range_people as rp  # noqa: E402
import wrist_motion as wm  # noqa: E402


def people(n, windows=200):
    rng = np.random.default_rng(0)
    return np.abs(rng.normal(size=n*windows)), np.repeat(np.arange(n), windows)


def test_six_people_take_the_largest_score_and_nine_do_not():
    err, rec = people(6)
    assert wm.person_weighted_quantile(err, rec) == err.max()
    err, rec = people(12)
    assert wm.person_weighted_quantile(err, rec) < err.max()


def test_ceiling_covers_ninety_percent():
    err, rec = people(15)
    lv = np.tile([0, 1, 2], len(err))[:len(err)]
    m = rp.multipliers(err, np.ones(len(err)), rec, lv, exact=True)
    assert abs((err <= m[lv]).mean()-0.9) < 0.01


def test_a_person_never_scales_their_own_windows():
    pytest.importorskip('sklearn')
    rng = np.random.default_rng(0)
    err, rec = people(10)
    Z = np.column_stack([rec == 3, rng.normal(size=len(err))]).astype(float)
    err = np.where(rec == 3, 50.0, err)
    scales = rp.cross_scales(Z, err, rec)
    assert np.median(scales[rec == 3]) < 5


@pytest.mark.parametrize(('a', 'b', 'answer'), [(0.5, 0.6, True), (0.5, 0.3, False)])
def test_reading_needs_both_directions(a, b, answer):
    low = {k: {'ceiling': {'answered_share': 0.0}} for k in ('x', 'y')}
    res = {'D1': low, 'D2': {'x': {'ceiling': {'answered_share': a}}, 'y': {'ceiling': {'answered_share': b}}}}
    assert rp.reading(res)['mainly_the_people'] is answer
