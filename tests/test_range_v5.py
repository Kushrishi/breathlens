"""Range v5 (benchmark/learned/PROTOCOL_RANGE_V5.md) on synthetic data."""
import importlib.util
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'/'learned'))
spec = importlib.util.spec_from_file_location('range_v5', ROOT/'benchmark'/'learned'/'range_v5.py')
rv5 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rv5)


def test_frozen_constants():
    assert rv5.EDGES == (2.0, 5.0)
    assert (rv5.LEVEL, rv5.MIN_BIN_WINDOWS, rv5.DEV_COVERAGE, rv5.DEV_WIDTH_RATIO) == (0.9, 200, 0.85, 1.6)


def test_bins_are_left_closed():
    assert list(rv5.bin_of([0, 1.99, 2.0, 4.99, 5.0, 30])) == [0, 0, 1, 1, 2, 2]


def _windows(rng, n):
    """Error grows with the gap d; the scale does not see it."""
    d = rng.exponential(2.5, n)
    scale = rng.uniform(0.5, 2.0, n)
    err = np.abs(rng.normal(0, 1, n))*scale*(1+d/2)
    return err, scale, d


def test_widening_restores_coverage_where_one_multiplier_fails():
    """Fails if the bins are ignored: one pooled multiplier under-covers the large-gap bin."""
    rng = np.random.default_rng(5)
    err, scale, d = _windows(rng, 20000)
    v3 = float(np.quantile(err/scale, 0.9))
    spec = rv5.calibrate(err/scale, d, v3)
    e2, s2, d2 = _windows(rng, 20000)
    w5 = rv5.half_width(spec, s2, d2)
    big = rv5.bin_of(d2) == 2
    assert np.mean(e2[big] <= w5[big]) >= 0.88
    assert np.mean(e2[big] <= v3*s2[big]) < 0.85
    assert spec['multipliers'][0] < spec['multipliers'][2]


def test_sparse_bin_uses_fallback():
    rng = np.random.default_rng(6)
    err, scale, _ = _windows(rng, 3000)
    d = np.where(np.arange(3000) < 2950, 1.0, 3.0)  # 50 windows in bin 1, none in bin 2
    spec = rv5.calibrate(err/scale, d, 2.0)
    assert spec['fallback_bins'] == [1, 2]
    assert spec['multipliers'][1] == spec['multipliers'][2] == max(2.0, spec['multipliers'][0])


def test_calibration_people_match_v3_split():
    import range_v3
    rec = np.repeat(np.array([f'p{i:03d}' for i in range(50)]), 3)
    rows = rv5.cal_rows(rec)
    ids = np.unique(rec)
    expected = set(np.random.default_rng(range_v3.SEED).choice(ids, 20, replace=False))
    assert set(rec[rows]) == expected and rows.sum() == 60
