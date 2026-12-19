# SPDX-License-Identifier: GPL-3.0-or-later
"""Movement-aware wrist range and EmoWear reader (benchmark/learned/PROTOCOL_WRIST_MOTION.md)."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'/'learned'))
sys.path.insert(0, str(ROOT/'benchmark'))

import emowear_test as et  # noqa: E402
import wrist_motion as wm  # noqa: E402


def _signals(swing):
    rng = np.random.default_rng(0)
    t = np.arange(0, 120, 1/wm.ACC_FS)
    acc = np.column_stack([64+0.3*rng.standard_normal(len(t)) for _ in range(3)])
    if swing:
        acc += np.column_stack([20*np.sin(2*np.pi*0.3*t)]*3)
    tb = np.arange(0, 120, 1/wm.BVP_FS)
    bvp = np.sin(2*np.pi*1.2*tb)+(0.5*np.sin(2*np.pi*0.3*tb) if swing else 0)
    return acc, bvp


def test_movement_inputs_separate_still_from_rhythmic_swing():
    still, swing = (wm.motion_features(*_signals(s), 10) for s in (False, True))
    assert still[0] < 0.01 < swing[0]
    assert still[1] == 0.0 and swing[1] == 1.0
    assert still[2] < swing[2]
    assert swing[3] > 0.5 > still[3]


def test_short_window_gives_missing_inputs():
    acc, bvp = _signals(False)
    assert np.isnan(wm.motion_features(acc, bvp, 100)).all()


def test_person_weighted_quantile_weights_people_not_windows():
    scores = np.r_[np.ones(99), 10.0]
    rec = np.array(['a']*99+['b'])
    # with windows weighted, 10 is a 1% outlier; with people weighted, it is half the weight
    assert wm.person_weighted_quantile(scores, rec, 0.9) == 10.0
    assert wm.person_weighted_quantile(scores, rec, 0.3) == 1.0


def test_abstains_above_the_cap():
    from breathlens_modulation.confidence import FEATURE_NAMES
    rng = np.random.default_rng(2)
    n = 3000
    X = rng.normal(size=(n, len(FEATURE_NAMES)+4))
    M = np.column_stack([rng.uniform(0, 0.2, n), rng.uniform(0, 1, n), rng.normal(-4, 1, n), rng.uniform(0, 1, n)])
    err = np.abs(rng.normal(size=n))*(1+20*M[:, 0])
    rec = np.repeat([f'p{i}' for i in range(10)], n//10)
    spec = wm.build(X, M, err, rec, [0.02, 0.08])
    hw, ans, lv = wm.apply(spec, X, M)
    assert set(np.unique(lv)) <= {0, 1, 2}
    assert np.all(hw[ans] <= wm.CAP) and np.all(hw[~ans] > wm.CAP)
    assert ans[lv == 0].mean() > ans[lv == 2].mean()


def test_grid_marks_gaps_missing():
    ts = np.r_[np.arange(0, 10, 0.04), np.arange(12, 20, 0.04)]
    grid, v = et.on_grid(ts, np.sin(ts), 125, 0, 20)
    assert np.isnan(v[(grid > 10.6) & (grid < 11.4)]).all()
    assert np.isfinite(v[grid < 9.9]).all()
    assert abs(v[grid < 9.9][-1]-np.sin(grid[grid < 9.9][-1])) < 1e-3


def test_read_csv_and_phase_intervals():
    tab, names = et.read_csv(b'seq,exp,newExp,preB,vidB,postB,surveyB,walkB,walkE,walkDetect,walkFinish\n'
                             b'2,5,200,202,207,267,270,300,319,302,320\n1,3,0,2,7,67,70,100,119,101,121\n')
    walk, away = et.phase_intervals(tab, names)
    assert walk == [(101, 121), (302, 320)]
    assert away == [(100, 200), (300, np.inf)]
    assert et.overlap(90, 150, walk) == 20/60


def test_protocol_pins_the_numbers_the_code_uses():
    text = (ROOT/'benchmark'/'learned'/'PROTOCOL_WRIST_MOTION.md').read_text()
    for value in ('±6', '85%', '80%', '50%', '0.90', '4,000', str(et.SEED), et.MD5, '0.02 g'):
        assert value in text, value
