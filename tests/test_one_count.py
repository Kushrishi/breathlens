# SPDX-License-Identifier: GPL-3.0-or-later
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'benchmark'/'learned'))
import one_count  # noqa: E402


def windows(n_people=40, n=120, bias_sd=0.0, seed=0):
    rng = np.random.default_rng(seed)
    b = rng.normal(0, bias_sd, n_people)
    base = rng.uniform(10, 25, n_people)
    rec = np.repeat([f'p{i}' for i in range(n_people)], n)
    t0 = np.tile(np.arange(n)*3.0, n_people)
    ref = np.repeat(base, n)+rng.normal(0, 1, n_people*n)
    net = ref+np.repeat(b, n)+rng.normal(0, 1, n_people*n)
    return dict(X=np.zeros((len(rec), 1)), ref=ref, net=net, t0=t0, record=rec, rec=rec,
                seg=np.zeros(len(rec), int), scale=np.ones(len(rec)))


def test_count_windows_are_left_out():
    w = one_count.add_count(windows(n_people=3), sd=0.0, seed=1)
    assert w['t0'].min() >= one_count.EXCLUDE_S
    assert len(w['ref']) == 3*(120-20)


def test_count_is_whole_number_from_first_window():
    raw = windows(n_people=2)
    w = one_count.add_count(raw, sd=0.0, seed=1)
    assert np.all(w['count'] == np.round(w['count']))
    assert w['count'][0] == np.round(raw['ref'][0])


def test_no_person_bias_gives_no_correction_and_fails():
    cal = one_count.add_count(windows(bias_sd=0.0, seed=2), 2.8, 3)
    ev = one_count.add_count(windows(bias_sd=0.0, seed=4), 2.8, 5)
    s = one_count.fit(cal, v6=3.0)
    assert s['lam'] == 0.0
    r = one_count.score(ev, s)
    assert not r['checks']['share_gain']
    assert not r['passes']


def test_person_bias_is_corrected():
    cal = one_count.add_count(windows(bias_sd=5.0, seed=6), 0.0, 7)
    ev = one_count.add_count(windows(bias_sd=5.0, seed=8), 0.0, 9)
    s = one_count.fit(cal, v6=3.0)
    assert s['lam'] >= 0.8
    r = one_count.score(ev, s)
    assert r['gain_share_vs_v6'] > 0.2
    assert r['checks']['share_gain']
