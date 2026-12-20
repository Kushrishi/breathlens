"""MIMIC-IV Waveform Database reader for the range v6 fresh test, on synthetic files."""
import importlib.util
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'/'learned'))
sys.path.insert(0, str(ROOT/'src'))
spec = importlib.util.spec_from_file_location('mimic4_test', ROOT/'benchmark'/'learned'/'mimic4_test.py')
m4 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m4)

MASTER = """81739927/4 7 62.4725/999.56 6661120 09:00:17.566 16/8/2148
81739927_0000 0
81739927_0001 320
81739927_0002 40000
81739927_0003 50000
"""
SEG = """81739927_{n} 5 62.4725/999.56(102400) 50000
81739927_{n}e.dat 516x4 200/mV 14 8192 0 48899 0 II
81739927_{n}e.dat 516x4 200/mV 14 8192 0 22037 0 V
81739927_{n}e.dat 516x4 200/mV 14 8192 0 48121 0 aVR
81739927_{n}p.dat 516x2 4096(0)/NU 12 2048 0 35745 0 Pleth
81739927_{n}r.dat 516 1637(1230)/Ohm 12 2048 0 41767 0 Resp
"""


def test_frozen_constants():
    assert (m4.MINUTES, m4.FS, m4.MIN_PEOPLE, m4.COVERAGE_BAR) == (10.0, 125.0, 60, 0.85)
    assert m4.BASE == 'https://physionet.org/files/mimic4wdb/0.1.0/'


def test_parse_master_and_segment():
    m = m4.parse_header(MASTER)
    assert m['segments'][2] == ('81739927_0002', 40000) and m['frame_fs'] == 62.4725
    s = m4.parse_header(SEG.format(n='0002'))
    p, r = m4.find(s['signals'], 'pleth'), m4.find(s['signals'], 'resp')
    assert (p['spf'], p['gain'], p['baseline'], p['file']) == (2, 4096.0, 0.0, '81739927_0002p.dat')
    assert (r['spf'], r['gain'], r['baseline']) == (1, 1637.0, 1230.0)


def test_first_long_enough_segment_with_both_signals():
    m = m4.parse_header(MASTER)
    no_resp = SEG.format(n='0002').replace(' Resp', ' CO2')
    heads = {'81739927_0002': m4.parse_header(no_resp), '81739927_0003': m4.parse_header(SEG.format(n='0003'))}
    assert m4.frames_needed(62.4725) == 37484
    assert m4.choose_segment(m, heads) == '81739927_0003'
    heads['81739927_0002'] = m4.parse_header(SEG.format(n='0002'))
    assert m4.choose_segment(m, heads) == '81739927_0002'


def test_flac_signal_round_trip(tmp_path):
    """Format 516 is a FLAC stream of 16-bit samples; -32768 marks a missing sample."""
    try:
        import soundfile as sf
    except ImportError:  # optional: only the fresh-test workflow installs it
        return
    raw = (np.sin(np.arange(80000)/50)*3000).astype(np.int16)
    raw[100:110] = -32768
    sf.write(str(tmp_path/'x.dat'), raw, 2*62, format='FLAC', subtype='PCM_16')
    sig = dict(fmt='516', spf=2, gain=4096.0, baseline=0.0)
    x = m4.read_signal(tmp_path/'x.dat', sig, 37484)
    assert len(x) == 74968 and np.isnan(x[100:110]).all()
    assert np.allclose(x[200:300], raw[200:300]/4096.0)


def test_resampling_keeps_gaps_and_rate():
    fs = 2*62.4725
    t = np.arange(int(600*fs))/fs
    x = np.sin(2*np.pi*0.25*t)
    x[1000:1100] = np.nan
    y = m4.to_rate(x, fs, 125.0, 600)
    assert len(y) == 75000
    g = np.arange(75000)/125.0
    ok = np.isfinite(y)
    assert np.nanmax(np.abs(y[ok]-np.sin(2*np.pi*0.25*g[ok]))) < 1e-3
    assert np.isnan(y[(g > 1000/fs+0.02) & (g < 1099/fs-0.02)]).all()


def test_multi_signal_flac_reads_the_right_channel(tmp_path):
    """Several signals can share one FLAC file; each is read from its own channel
    (the first MIMIC-IV run could not read these; deviation note of 20 Dec 2026)."""
    try:
        import soundfile as sf
    except ImportError:  # optional: only the fresh-test workflow installs it
        return
    a = (np.sin(np.arange(4000)/30)*2000).astype(np.int16)
    b = (np.cos(np.arange(4000)/7)*1000).astype(np.int16)
    sf.write(str(tmp_path/'m.dat'), np.column_stack([a, b, -a]), 125, format='FLAC', subtype='PCM_16')
    sig = dict(fmt='516', spf=1, gain=100.0, baseline=0.0)
    x = m4.read_signal(tmp_path/'m.dat', sig, 4000, channel=1, channels=3)
    assert np.allclose(x, b/100.0)
    try:
        m4.read_signal(tmp_path/'m.dat', sig, 4000, channel=0, channels=2)
    except ValueError:
        pass
    else:
        raise AssertionError('a channel-count mismatch was not caught')
