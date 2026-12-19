# SPDX-License-Identifier: GPL-3.0-or-later
"""WESAD fresh-test helpers (benchmark/learned/PROTOCOL_WESAD.md)."""
import pickle
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'/'learned'))
sys.path.insert(0, str(ROOT/'benchmark'))

import wesad_test as wt  # noqa: E402


class _Evil:
    def __reduce__(self):
        import os
        return (os.system, ('echo pwned',))


def test_pickle_loader_reads_arrays_and_blocks_code():
    obj = {'signal': {'wrist': {'BVP': np.arange(6.0).reshape(-1, 1)}}, 'subject': 'S2'}
    back = wt.load_pickle(pickle.dumps(obj, protocol=2))
    assert np.array_equal(back['signal']['wrist']['BVP'], obj['signal']['wrist']['BVP'])
    try:
        wt.load_pickle(pickle.dumps(_Evil(), protocol=2))
    except pickle.UnpicklingError:
        pass
    else:
        raise AssertionError('a pickle that runs code was not blocked')


def test_resampling_keeps_duration_and_rate():
    t64 = np.arange(64*120)/64
    t700 = np.arange(700*120)/700
    obj = {'signal': {'wrist': {'BVP': np.sin(2*np.pi*1.2*t64)[:, None]},
                      'chest': {'Resp': np.sin(2*np.pi*0.25*t700)[:, None]}}}
    ppg, resp = wt.signals(obj)
    assert abs(len(ppg) - 125*120) <= 2 and len(ppg) == len(resp)
    spec = np.abs(np.fft.rfft(resp - resp.mean()))
    peak_hz = np.fft.rfftfreq(len(resp), 1/125)[spec.argmax()]
    assert abs(peak_hz - 0.25) < 0.01


def test_rank_reads_only_the_interval_for_claims():
    pub = [dict(method='A', mae=1.5), dict(method='B', mae=2.5), dict(method='C', mae=3.5)]
    r = wt.rank(2.0, [1.8, 2.4], pub)
    assert (r['position'], r['of']) == (2, 4)
    assert r['shown_better_than'] == ['B', 'C'] and r['shown_worse_than'] == ['A']
    r = wt.rank(2.0, [1.0, 4.0], pub)
    assert r['shown_better_than'] == [] and r['shown_worse_than'] == []


def test_published_values_are_the_ones_in_the_protocol():
    text = (ROOT/'benchmark'/'learned'/'PROTOCOL_WESAD.md').read_text()
    for p in wt.PUBLISHED:
        assert f"{p['mae']:.2f}" in text, p
