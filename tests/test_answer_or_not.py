# SPDX-License-Identifier: GPL-3.0-or-later
"""Selector threshold and pass marks (benchmark/learned/PROTOCOL_ANSWER_OR_NOT.md)."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'/'learned'))
sys.path.insert(0, str(ROOT/'benchmark'))

import answer_or_not as an  # noqa: E402


def people(n=15, windows=400, seed=0):
    rng = np.random.default_rng(seed)
    score = rng.uniform(size=n*windows)
    return score, rng.uniform(size=len(score)) < score, np.repeat(np.arange(n), windows)


def test_threshold_meets_its_aim_and_is_the_lowest():
    score, right, rec = people()
    cut = an.threshold(score, right, rec)
    assert right[score >= cut].mean() >= an.AIM-0.01
    assert right[score >= cut-0.05].mean() < an.AIM


def test_threshold_declines_when_nothing_is_good_enough():
    score, right, rec = people()
    assert an.threshold(score, np.zeros_like(right), rec) == float('inf')


def test_equal_scores_are_never_split():
    _, right, rec = people()
    assert an.threshold(np.ones(len(rec)), right | True, rec) == 1.0


def test_people_weigh_the_same():
    rec = np.array([0]*90+[1]*10)
    w = an.person_weights(rec)
    assert abs(w[rec == 0].sum()-w[rec == 1].sum()) < 1e-9


def marks(est_error, ref, plain):
    rec, level = np.repeat(np.arange(10), len(ref)//10), np.tile([0, 1, 2], len(ref))[:len(ref)]
    return an.judge(np.ones(len(ref), bool), np.abs(est_error) <= 4.5, plain, ref, rec, level)['marks']


def test_a_constant_guess_cannot_pass():
    ref = np.random.default_rng(0).normal(16, 2, 1000)
    good = np.abs(16-ref) <= 4.5
    m = marks(16-ref, ref, good)
    assert m['right_85'] and not m['beats_constant']


def test_wrong_answers_on_fast_breathing_fail():
    ref = np.tile([16.0]*9+[30.0], 100)
    m = marks(np.where(ref == 30, -10, 0), ref, np.abs(16-ref) <= 4.5)
    assert m['right_85'] and not m['wrong_outside_10']
