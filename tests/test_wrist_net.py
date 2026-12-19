# SPDX-License-Identifier: GPL-3.0-or-later
"""Wrist-trained network helpers (benchmark/learned/PROTOCOL_WRIST_NET.md)."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'/'learned'))
sys.path.insert(0, str(ROOT/'benchmark'))

import wrist_motion as wm  # noqa: E402


def test_accelerometer_channels_are_4hz_and_in_g():
    t = np.arange(0, 120, 1/wm.ACC_FS)
    acc = np.column_stack([np.zeros_like(t), np.zeros_like(t), 64+6.4*np.sin(2*np.pi*0.25*t)])
    x = wm.acc_channels(acc, 10)
    assert x.shape == (4, 240) and x.dtype == np.float32
    assert abs(np.median(x[3])-1.0) < 0.05
    f = np.fft.rfftfreq(240, 1/4)[np.argmax(np.abs(np.fft.rfft(x[2]-x[2].mean())))]
    assert abs(f-0.25) < 0.02


def test_accelerometer_channels_missing_when_short():
    acc = np.ones((100, 3))*64
    assert np.isnan(wm.acc_channels(acc, 0)).all()


def test_stretch_keeps_every_channel():
    try:
        import wrist_net as wn
    except ImportError:   # PyTorch is research-only
        return
    rng = np.random.default_rng(0)
    C = rng.normal(size=(5, 7, 240)).astype(np.float32)
    S, y = wn.stretch(C, np.full(5, 20.0), rng)
    assert S.shape == C.shape and np.all(y <= 20.0)


def test_protocol_pins_the_fixed_values():
    text = (ROOT/'benchmark'/'learned'/'PROTOCOL_WRIST_NET.md').read_text()
    for v in ('±6', '0.029', '0.085', '85%', '80%', '40%', '20261219', 'input channels instead of three'):
        assert v in text, v
