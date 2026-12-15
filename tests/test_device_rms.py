"""Device-form RMS scorer (benchmark/learned/PROTOCOL_MIMIC.md) on synthetic windows."""
import importlib.util
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'/'learned'))
spec = importlib.util.spec_from_file_location('device_rms', ROOT/'benchmark'/'learned'/'device_rms.py')
dr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dr)


def test_verdicts_and_reference_range(tmp_path):
    """Fails if the 4-70 filter or the verdict rule is wrong: the network (RMS 1) is within
    3, the hybrid (RMS 5) is above it, and out-of-range references are dropped."""
    rng = np.random.default_rng(4)
    n = 6000
    ref = rng.uniform(5, 40, n)
    ref[:100] = 2.0
    sign = rng.choice([-1.0, 1.0], n)
    neural = ref + sign*1.0
    neural[:100] = 60.0
    rates = np.repeat((ref + sign*5.0)[:, None], 6, 1)
    record = np.array([f'p{i % 120}@middle' for i in range(n)])
    path = tmp_path/'w.npz'
    np.savez(path, ref=ref, neural=neural, rates=rates, record=record)
    out = dr.score(path)
    assert out['network']['windows'] == n - 100
    assert abs(out['network']['rms'] - 1.0) < 1e-9 and out['network']['verdict'] == 'within_limit'
    assert abs(out['hybrid']['rms'] - 5.0) < 1e-9 and out['hybrid']['verdict'] == 'above_limit'
