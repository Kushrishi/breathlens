"""Range v3 (benchmark/learned/PROTOCOL_RANGE_V3.md) on synthetic windows."""
import importlib.util
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'/'learned'))
spec = importlib.util.spec_from_file_location('range_v3', ROOT/'benchmark'/'learned'/'range_v3.py')
rv3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rv3)


def _write(path, n_people, rng, seg):
    from breathlens_modulation.confidence import FEATURE_NAMES
    rows = 40
    ref = rng.uniform(8, 25, n_people*rows)
    noise = rng.uniform(0.3, 3.0, len(ref))
    np.savez(path, record=np.repeat([f'{i:04d}@{seg}' for i in range(n_people)], rows), ref=ref,
             rates=ref[:, None] + rng.normal(0, 1, (len(ref), 6))*noise[:, None]*2,
             feats=np.column_stack([noise, rng.normal(0, 1, (len(ref), len(FEATURE_NAMES)-1))]),
             neural=ref + rng.normal(0, 1, len(ref))*noise)


def test_inputs_shape_and_order():
    rates = np.array([[10, 11, 12, 13, 14, 15.0]])
    x = rv3.inputs(np.zeros((1, 30)), rates, np.array([20.0]))
    assert x.shape == (1, 34)
    np.testing.assert_allclose(x[0, 30:], [7.5, 2.5, 20.0, 12.5])
    assert rv3.person('0123@middle') == '0123' and rv3.person('NCC_201') == 'NCC_201'


def test_fit_then_test(tmp_path, monkeypatch):
    try:
        import sklearn  # noqa: F401
    except ImportError:
        return
    rng = np.random.default_rng(0)
    for stratum in ('spontaneous', 'general'):
        for seg in ('middle', 'end'):
            _write(tmp_path/f'w60_test2_{stratum}_{seg}.npz', 40, rng, seg)
    monkeypatch.setattr(rv3, 'MODEL_DIR', tmp_path)
    out = rv3.fit(tmp_path, write=True)
    assert set(out) == {'spontaneous', 'ventilated'}
    _write(tmp_path/'fresh.npz', 30, np.random.default_rng(1), 'x')
    res = rv3.test(tmp_path/'fresh.npz', 'spontaneous', tmp_path/'r.json')
    assert 0.8 < res['level_0.9']['v3']['coverage'] < 0.97
    assert set(res['checks']) == {'coverage_at_least_85', 'coverage_ci_reaches_90', 'narrower_than_v2'}
