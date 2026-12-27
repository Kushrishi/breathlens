# SPDX-License-Identifier: GPL-3.0-or-later
"""Chest accelerometer helpers (benchmark/learned/PROTOCOL_CHEST_MOTION.md)."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'/'learned'))
sys.path.insert(0, str(ROOT/'benchmark'))

import chest_motion as cm  # noqa: E402
from breathlens_modulation import neural  # noqa: E402


def chest(rate, seconds=180, cadence=0.0):
    """700 Hz chest acceleration in g: gravity on x, a tilt at the breathing rate, optional steps at 1.9 Hz."""
    t = np.arange(0, seconds, 1/700)
    b = np.sin(2*np.pi*rate/60*t)
    step = cadence*np.sin(2*np.pi*1.9*t)
    return np.column_stack([1+0.002*b+step, 0.02*b+step, 0.01*b])


def test_resampling_keeps_time_and_units():
    c = cm.chest_counts(chest(15))
    assert abs(len(c)-180*32) <= 1
    assert abs(np.median(c[:, 0])/64-1) < 0.01


def test_shipped_network_reads_a_chest_tilt():
    for rate in (10, 15, 24):
        for cadence in (0.0, 0.1):
            x = cm.chest_channels(cm.chest_counts(chest(rate, cadence=cadence)))[:, 240:480]
            assert abs(neural.rate(x)-rate) < 1.5, (rate, cadence, neural.rate(x))


def test_bands_cover_every_rate_once():
    for r in np.arange(4, 60, 0.5):
        assert sum(lo < r <= hi for _, lo, hi in cm.BANDS) == 1


def test_protocol_pins_the_fixed_values():
    text = (ROOT/'benchmark'/'learned'/'PROTOCOL_CHEST_MOTION.md').read_text()
    for v in ('±4.5', '85%', '80%', '40%', 'two, and no more', 'six input channels'):
        assert v in text, v
    assert cm.CAP == 4.5
