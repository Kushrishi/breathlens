# SPDX-License-Identifier: GPL-3.0-or-later
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'/'learned'))
sys.path.insert(0, str(ROOT/'benchmark'))

import af_guard as g  # noqa: E402
from breathlens_modulation.confidence import FEATURE_NAMES  # noqa: E402


def test_feature_index():
    assert FEATURE_NAMES[g.IBI_CV] == 'ibi_cv'


def test_conformal_quantile_and_auroc():
    assert g.conformal_quantile(np.arange(1, 10), 0.9) == 9
    assert g.conformal_quantile(np.arange(1, 20), 0.9) == 18
    assert g.auroc(np.array([3.0, 4.0]), np.array([1.0, 2.0])) == 1.0
    assert g.auroc(np.array([1.0]), np.array([1.0])) == 0.5


def test_evaluate_withholds_flagged_windows():
    err = np.array([1.0, 5.0, 1.0, 5.0])
    w3 = np.array([2.0, 2.0, 2.0, 2.0])
    flag = np.array([False, True, False, True])
    rec = np.array(['a', 'a', 'b', 'b'])
    out = g.evaluate(err, w3, flag, rec, k=3.0)
    assert out['withheld_share'] == 0.5
    assert out['coverage_shown'] == 1.0
    assert out['v3_coverage'] == 0.5
    assert out['coverage_widened'] == 1.0


def _windows(path, n, irregular, rng):
    feats = rng.normal(1, 0.1, (n, len(FEATURE_NAMES)))
    feats[:, g.IBI_CV] = rng.uniform(0.3, 0.6, n) if irregular else rng.uniform(0.0, 0.1, n)
    ref = rng.uniform(10, 20, n)
    np.savez_compressed(path, dataset='x', record=np.array([f'p{i % 5}' for i in range(n)]),
                        session=np.array(['s']*n), t0=np.zeros(n), ref=ref,
                        rates=np.tile(ref[:, None], (1, 6)), pim=ref,
                        feats=feats, neural=ref + rng.normal(0, 6 if irregular else 1, n))


def test_fit_on_synthetic_windows(tmp_path):
    rng = np.random.default_rng(0)
    for stratum in g.MODES.values():
        for seg in g.SEGMENTS:
            _windows(tmp_path/f'w60_test2_{stratum}_{seg}.npz', 200, False, rng)
    _windows(tmp_path/'w60_af.npz', 200, True, rng)
    _windows(tmp_path/'w60_non_af.npz', 200, False, rng)
    out = g.fit(tmp_path, tmp_path, write=False)
    for mode in g.MODES:
        m = out['modes'][mode]
        assert 0.05 < m['threshold'] < 0.11
        assert m['perform']['af']['withheld_share'] == 1.0
        assert m['perform']['non_af']['withheld_share'] < 0.1
        assert m['multiplier'] >= 1.0
        assert m['perform_auroc'] == 1.0
