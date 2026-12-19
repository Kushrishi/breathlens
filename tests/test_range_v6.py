"""Range v6 (benchmark/learned/PROTOCOL_RANGE_V6.md) on synthetic data."""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'/'learned'))
sys.path.insert(0, str(ROOT/'src'))
spec = importlib.util.spec_from_file_location('range_v6', ROOT/'benchmark'/'learned'/'range_v6.py')
rv6 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rv6)


def test_frozen_constants():
    assert (rv6.LEVEL, rv6.DEV_COVERAGE, rv6.DEV_WIDTH_RATIO, rv6.DEV_MIN_PEOPLE) == (0.9, 0.85, 1.6, 20)
    assert rv6.MODE == 'spontaneous'


def test_one_multiplier_is_the_conformal_quantile():
    """Fails if bins or any other split come back: one quantile over all windows."""
    rng = np.random.default_rng(7)
    score = np.abs(rng.normal(0, 1, 9999))
    spec = rv6.calibrate(score, 1.5)
    k = int(np.ceil(10000*0.9))
    assert spec['multiplier'] == np.sort(score)[k-1]
    assert np.isclose(spec['width_ratio_vs_v3'], spec['multiplier']/1.5)


def test_recalibration_restores_coverage_after_a_shift():
    """A population with larger errors than the v3 calibration: v3 under-covers it, v6 does not."""
    rng = np.random.default_rng(8)
    old = np.abs(rng.normal(0, 1, 20000))
    new = np.abs(rng.normal(0, 1.4, 20000))
    v3 = float(np.quantile(old, 0.9))
    m6 = rv6.calibrate(np.r_[old, new], v3)['multiplier']
    fresh = np.abs(rng.normal(0, 1.4, 20000))
    assert np.mean(fresh <= v3) < 0.85
    assert np.mean(fresh <= m6) > np.mean(fresh <= v3)


def test_ventilated_is_v3(tmp_path):
    import range_v3
    from breathlens_modulation.confidence import TreeEnsemble
    q = float(TreeEnsemble(json.loads(range_v3.model_path('ventilated').read_text())).quantiles['0.9'])
    assert rv6.multipliers('ventilated') == (q, q)
    m6, m3 = rv6.multipliers('spontaneous', dict(multiplier=4.2))
    assert m6 == 4.2 and m3 != 4.2
