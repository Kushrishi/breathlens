"""Auricle interim test (benchmark/learned/PROTOCOL_AURICLE.md) on synthetic sessions."""
import importlib.util
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'))
sys.path.insert(0, str(ROOT/'benchmark'/'learned'))
spec = importlib.util.spec_from_file_location('auricle', ROOT/'benchmark'/'learned'/'auricle.py')
au = importlib.util.module_from_spec(spec)
spec.loader.exec_module(au)

FS = 1000.0


def _session(seconds=300, bpm=15.0, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds*FS))/FS
    resp = np.sin(2*np.pi*bpm/60*t)
    belt = resp + 0.05*rng.normal(size=len(t))
    hr = 1.2*(1 + 0.05*resp)
    phase = 2*np.pi*np.cumsum(hr)/FS
    ppg = (1 + 0.2*resp)*(np.sin(phase) + 0.3*np.sin(2*phase)) + 0.3*resp + 0.01*rng.normal(size=len(t))
    activity = np.zeros(len(t))
    activity[(t >= 100) & (t < 150)] = 3     # exercise
    return t, ppg, belt, activity


def test_frozen_settings():
    assert au.BASE.endswith('/auricle/1.0.1/')
    assert (au.PPG_FS, au.BELT_FS, au.BAND, au.REST, au.SETTLE) == (125.0, 25.0, (0.1, 0.75), 0, 30.0)
    assert (au.WINDOW, au.STEP) == (60, 3)


def test_header_and_format_32_round_trip():
    hea = ('X_1_1 2 1000 4\n'
           'X_1_1.dat 32 200.0(10)/mV 32 0 0 0 0 PPG_Finger\n'
           'X_1_1.dat 32 4.0(-2)/No-Units 32 0 0 0 0 Activity_Annotations\n')
    h = au.read_header(hea)
    assert h['fs'] == 1000.0 and h['samples'] == 4
    phys = np.array([[0.5, 0.0], [1.0, 1.0], [np.nan, 2.0], [-0.25, 3.0]])
    raw = np.empty((4, 2), '<i4')
    raw[:, 0] = np.where(np.isnan(phys[:, 0]), np.iinfo(np.int32).min,
                         np.round(np.nan_to_num(phys[:, 0])*200 + 10)).astype('<i4')
    raw[:, 1] = (phys[:, 1]*4 - 2).astype('<i4')
    out = au.read_signals(h, raw.tobytes(), ('PPG_Finger', 'Activity_Annotations'))
    assert np.isnan(out['PPG_Finger'][2])
    np.testing.assert_allclose(out['PPG_Finger'][[0, 1, 3]], [0.5, 1.0, -0.25])
    np.testing.assert_allclose(out['Activity_Annotations'], [0, 1, 2, 3])


def test_both_detectors_count_the_belt():
    t, _, belt, activity = _session()
    x = au.belt_filtered(belt, FS)
    scored = np.ones(len(x), bool)
    for detector in (au.breaths_zero_crossing, au.breaths_count_orig):
        b = detector(x, au.BELT_FS, scored)
        rate = 60*(len(b)-1)/(b[-1]-b[0])
        assert abs(rate - 15.0) < 0.3


def test_non_rest_periods_and_settling_are_excluded():
    _, _, _, activity = _session()
    iv = au.non_rest_intervals(activity, FS)
    np.testing.assert_allclose(iv, [[100.0, 180.0]])


def test_session_windows_skip_exercise_and_match_reference():
    import extract
    _, ppg, belt, activity = _session()
    rec = au.record_from_arrays('NCC_201', ppg, belt, activity, FS)
    assert rec['fs'] == au.PPG_FS and rec['id'] == 'NCC_201'
    rows = extract.process(rec, au.WINDOW, au.STEP)
    assert rows
    for r in rows:
        assert r['t0'] + au.WINDOW <= 100 or r['t0'] >= 180
        assert abs(r['ref'] - 15.0) < 0.5


def test_subject_groups_sessions():
    assert au.subject('NCC_201_1/NCC_201_1') == 'NCC_201'
    assert au.subject('NCC_201_2') == 'NCC_201'
