"""AF test helpers (benchmark/learned/PROTOCOL_AF.md)."""
import importlib.util
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'/'learned'))
spec = importlib.util.spec_from_file_location('af_test', ROOT/'benchmark'/'learned'/'af_test.py')
af = importlib.util.module_from_spec(spec)
spec.loader.exec_module(af)


def test_signal_pick():
    assert af.pick(['II', 'PLETH', 'RESP'], af.PPG_NAMES) == 1
    assert af.pick(['ecg', 'ppg', 'imp'], af.RESP_NAMES) == 2
    assert af.pick(['ecg'], af.RESP_NAMES) is None
    assert af.pick(['PPG,', 'ECG,', 'resp,'], af.RESP_NAMES) == 2  # real MIMIC PERform header


def test_difference_detects_a_real_gap():
    """Fails if groups are mixed up: AF covered 70%, non-AF 95%, so the interval is below 0."""
    rng = np.random.default_rng(0)

    def group(p, n=20, rows=60):
        rec = np.repeat(np.arange(n).astype(str), rows)
        err = (rng.random(n*rows) > p).astype(float)*2.0
        return err, np.ones(n*rows), rec

    out = af.difference(group(0.7), group(0.95))
    assert abs(out['af_minus_non_af'] + 0.25) < 0.05 and out['ci'][1] < -0.1


def test_impedance_counted_like_the_belt():
    """Fails if the reference path breaks for a 125 Hz impedance signal: 15 breaths/min in,
    both detectors count 15."""
    fs = 125.0
    t = np.arange(int(300*fs))/fs
    resp = np.sin(2*np.pi*0.25*t)
    ppg = np.sin(2*np.pi*1.2*t)
    rec = af.__dict__.get('auricle') or __import__('auricle')
    r = rec.record_from_arrays('x', ppg, resp, np.zeros(len(t)), fs)
    for breaths in r['breaths']:
        rate = 60/np.median(np.diff(breaths))
        assert abs(rate - 15) < 0.5


def test_wfdb_reader_round_trip(tmp_path):
    """Fails if gain, baseline or channel order is read wrongly from a format-16 record."""
    fs = 125
    x = np.array([[100, -200, 5], [300, 400, -32767]], dtype='<i2')
    (tmp_path/'r.dat').write_bytes(np.tile(x, (5, 1)).tobytes())
    (tmp_path/'r.hea').write_text(
        '# subject 42\nr 3 125 10\n'
        'r.dat 16 100(0)/NU 16 0 0 0 0 PPG\n'
        'r.dat 16 50(10)/Ohm 16 0 0 0 0 RESP\n'
        'r.dat 16 200/mV 16 0 0 0 0 II\n')
    got_fs, names, sig, comments = af.read_wfdb(tmp_path/'r.hea')
    assert got_fs == fs and names == ['PPG', 'RESP', 'II'] and comments == ['subject 42']
    np.testing.assert_allclose(sig[:2, 0], [1.0, 3.0])
    np.testing.assert_allclose(sig[:2, 1], [-4.2, 7.8])
