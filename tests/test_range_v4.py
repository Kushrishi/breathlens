"""Range v4 (benchmark/learned/PROTOCOL_RANGE_V4.md) on synthetic data."""
import importlib.util
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'/'learned'))
spec = importlib.util.spec_from_file_location('range_v4', ROOT/'benchmark'/'learned'/'range_v4.py')
rv4 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rv4)


def test_frozen_constants():
    assert (rv4.PERSON_COVERAGE, rv4.PEOPLE_LEVEL, rv4.BINS, rv4.MIN_WINDOWS) == (0.8, 0.8, 3, 10)


def test_person_multiplier_is_smallest_covering_value():
    s = np.arange(1.0, 11.0)
    m = rv4.person_multiplier(s)
    assert m == 8.0 and np.mean(s <= m) >= 0.8 and np.mean(s < m) < 0.8


def _people(rng, n_people, rows=60):
    """Each person has their own error level the scale does not explain."""
    rec = np.repeat(np.arange(n_people).astype(str), rows)
    scale = rng.uniform(0.5, 2.0, len(rec))
    own = np.repeat(rng.lognormal(0, 0.5, n_people), rows)
    err = np.abs(rng.normal(0, 1, len(rec)))*scale*own
    return err/scale, scale, rec, err


def test_person_level_guarantee_holds_on_new_people():
    """Fails if the multiplier is calibrated over windows instead of people: the share of
    new people at 80% or more must reach about PEOPLE_LEVEL."""
    rng = np.random.default_rng(3)
    score, scale, rec, _ = _people(rng, 300)
    spec = rv4.calibrate(score, scale, rec)
    _, scale_new, rec_new, err_new = _people(rng, 2000)
    w = rv4.half_width(spec, scale_new)
    _, cov, _ = rv4.person_table(err_new, w, rec_new)
    assert np.mean(cov >= 0.8) >= 0.76
    window_level = rv4.range_v2.conformal(score, 0.8)*scale_new
    _, cov_window, _ = rv4.person_table(err_new, window_level, rec_new)
    assert np.mean(cov_window >= 0.8) < 0.6
