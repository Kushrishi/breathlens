# SPDX-License-Identifier: GPL-3.0-or-later
"""Pass rule of the wrist retraining (benchmark/learned/PROTOCOL_WRIST_RETRAIN.md)."""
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

import wrist_retrain as wr  # noqa: E402


def data(old, new, people=15, seed=0):
    rng = np.random.default_rng(seed)
    rec = np.repeat(np.arange(people), 50)
    ref = rng.uniform(8, 30, len(rec))
    return ref+new*rng.normal(size=len(rec)), ref+old*rng.normal(size=len(rec)), ref, rec


@pytest.mark.parametrize(('wesad', 'bidmc', 'passes'), [(2.0, 1.0, True), (3.8, 1.0, False), (2.0, 3.0, False)])
def test_every_part_of_the_rule_is_needed(wesad, bidmc, passes):
    res = dict(dalia=wr.compare(*data(4, 2)), wesad=wr.compare(*data(4, wesad)), bidmc=wr.compare(*data(1, bidmc)))
    assert wr.verdict(res)['passes'] is passes


def test_people_count_equally():
    err, rec = np.array([0.0]*90+[10.0]), np.array([0]*90+[1])
    assert wr.person_mae(err, rec).mean() == 5
