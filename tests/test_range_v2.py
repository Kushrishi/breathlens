"""Range v2 (benchmark/learned/PROTOCOL_RANGE_V2.md) on synthetic windows."""
import importlib.util
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('range_v2', ROOT/'benchmark'/'learned'/'range_v2.py')
rv2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rv2)


def _write(path, n_rec, noise, rng):
    from breathlens_modulation.confidence import FEATURE_NAMES
    rows = 30
    ref = rng.uniform(8, 25, n_rec*rows)
    rates = ref[:, None] + rng.normal(0, noise, (len(ref), 6))
    np.savez(path, record=np.repeat([f'r{i}' for i in range(n_rec)], rows), ref=ref, rates=rates,
             feats=rng.normal(0, 1, (len(ref), len(FEATURE_NAMES))),
             neural=ref + rng.normal(0, noise/2, len(ref)))


def test_conformal_quantile():
    assert rv2.conformal(np.arange(1, 11), '0.9') == 10.0
    assert rv2.conformal(np.arange(1, 101), '0.9') == 91.0


def test_calibrate_and_test(tmp_path, monkeypatch):
    rng = np.random.default_rng(0)
    for stratum, noise in (('spontaneous', 4.0), ('general', 1.0)):
        for seg in rv2.SEGMENTS:
            _write(tmp_path/f'w60_test2_{stratum}_{seg}.npz', 40, noise, rng)
    monkeypatch.setattr(rv2, 'CALIBRATION', tmp_path/'cal.json')
    out = rv2.calibrate(tmp_path, write=True)
    q = out['modes']
    # Noisier mode gets a larger multiplier: the point of calibrating by mode.
    assert q['spontaneous']['hybrid']['0.9'] > 2*q['ventilated']['hybrid']['0.9']
    for mode in rv2.MODES:
        dev = out['development_check'][mode]['level_0.9']['hybrid']['coverage']
        assert 0.8 < dev < 0.97
    _write(tmp_path/'fresh.npz', 30, 4.0, rng)
    res = rv2.test(tmp_path/'fresh.npz', 'spontaneous', tmp_path/'res.json')
    assert res['checks']['coverage_at_least_85']
    # The ventilated multipliers must fail on spontaneous-like data: the check can fail.
    res_v = rv2.evaluate(rv2.windows(tmp_path/'fresh.npz'), q['ventilated'])
    assert not rv2.checks(res_v)['coverage_at_least_85']
    assert json.loads((tmp_path/'res.json').read_text())['mode'] == 'spontaneous'


def test_self_test_scoring():
    spec = importlib.util.spec_from_file_location('self_test', ROOT/'benchmark'/'camera'/'self_test.py')
    st = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(st)
    checks = [dict(guided=r, value=r+1, low=r-2, high=r+2) for r in (6, 10, 15, 20)]*10
    checks += [dict(guided=10, value=18, low=15, high=21), dict(guided=None, value=12, low=10, high=14)]
    out = st.score(checks)
    assert out['sessions'] == 41 and out['enough_sessions']
    assert out['coverage'] == round(40/41, 4) and out['checks']['coverage_at_least_80']
    assert out['median_abs_error'] == 1
    assert st.score(checks, exclude=[41])['coverage'] == 1.0
    bad = st.score([dict(guided=6, value=12, low=10, high=14)]*40)
    assert not bad['checks']['coverage_at_least_80'] and not bad['checks']['median_error_at_most_2']
