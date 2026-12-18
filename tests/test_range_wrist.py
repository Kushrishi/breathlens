# SPDX-License-Identifier: GPL-3.0-or-later
"""Wrist range and DaLiA test helpers (benchmark/learned/PROTOCOL_RANGE_WRIST.md)."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'/'learned'))
sys.path.insert(0, str(ROOT/'benchmark'))

import dalia_test as dt  # noqa: E402
import range_wrist as rw  # noqa: E402


def test_seated_share_reads_the_window():
    act = np.r_[np.ones(4*60), np.full(4*60, 7)]   # one minute sitting, one walking
    assert dt.seated_share(act, 0) == 1.0
    assert dt.seated_share(act, 30) == 0.5
    assert dt.seated_share(act, 60) == 0.0


def test_recal_multiplier_covers_its_own_windows():
    from breathlens_modulation.confidence import FEATURE_NAMES
    rng = np.random.default_rng(1)
    X = rng.normal(size=(500, len(FEATURE_NAMES)+4))
    err = np.abs(rng.normal(size=500))*3
    built = rw.build_recal(X, err, np.repeat(['a', 'b'], 250))
    w = rw.half_width(built, X)
    assert 0.89 <= np.mean(err <= w) <= 0.93


def test_published_values_are_the_ones_in_the_protocol():
    text = (ROOT/'benchmark'/'learned'/'PROTOCOL_RANGE_WRIST.md').read_text()
    for p in dt.PUBLISHED:
        assert f"{p['mae']:.2f}" in text, p
    assert '0.90' in text and '85%' in text and '88%' in text
