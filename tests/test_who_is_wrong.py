# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic checks of the who-is-wrong study. No patient data."""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'/'learned'))
sys.path.insert(0, str(ROOT/'benchmark'))
pytest.importorskip('scipy')
import who_is_wrong as w  # noqa: E402


def rows(chest=30., cvp=30., third=30., net=30., guess=30., people=14, spread=8):
    """Each person has 10 fast windows (their own rate) and 10 normal ones where all agree."""
    out = []
    for p in range(people):
        d = (p % 7)*spread
        for _ in range(10):
            out.append(dict(person=f'p{p}', chest=chest+d, cvp=cvp+d, third=third+d, net=net+d, hybrid=net+d,
                            guesses=[guess+d, 6., 6.]))
            out.append(dict(person=f'p{p}', chest=16., cvp=16., third=16., net=16., hybrid=16., guesses=[16.]*3))
    return out


def test_all_agree_means_the_method_can_be_fixed():
    r = w.judge(rows(net=18.))
    assert (r['answer_key']['answer'], r['method']['answer'], r['pulse']['answer']) == ('no', 'yes', 'yes')
    assert r['verdict'] == 'method'


def test_wrong_chest_is_outvoted():
    r = w.judge(rows(chest=40.))
    assert r['answer_key']['chest_outvoted']['value'] == 1 and r['answer_key']['answer'] == 'yes'


def test_wrong_cvp_does_not_blame_the_chest():
    r = w.judge(rows(cvp=20.))
    assert r['answer_key']['chest_outvoted']['value'] == 0 and r['answer_key']['cvp_outvoted']['value'] == 1


def test_three_way_disagreement_blames_nobody():
    r = w.judge(rows(chest=40., cvp=30., third=20.))
    assert all(r['answer_key'][k]['value'] == 0 for k in ('chest_outvoted', 'cvp_outvoted', 'third_outvoted'))


def test_rate_missing_from_the_pulse():
    r = w.judge(rows(net=18., guess=15.))
    assert r['pulse']['answer'] == 'no' and r['verdict'] == 'limit of the pulse traces'


def test_same_rate_for_everyone_is_chance():
    assert w.judge(rows(spread=0))['pulse']['answer'] == 'no'


def test_bad_witness_stops_everything():
    x = rows()
    for r in x:
        if r['chest'] == 16.:
            r['cvp'] = 24.
    assert w.judge(x)['verdict'].startswith('stop')


def test_too_few_people():
    assert w.judge(rows(people=9))['verdict'] == 'not established'


def test_decode_and_channels():
    raw = np.array([[1, -32768], [3, 4]], '<i2').tobytes()
    x = w.decode(raw, '16').reshape(-1, 2)
    assert x[0, 0] == 1 and np.isnan(x[0, 1])
    assert np.isnan(w.decode(bytes([0, 200]), '80')[0]) and w.decode(bytes([0, 200]), '80')[1] == 72


def test_known_rates_come_back_from_signals(monkeypatch):
    """Chest breathes at 30, CVP at 30, pressure at 20; the pulse is amplitude-modulated at 30."""
    t = np.arange(int(w.BLOCK*w.FS))/w.FS
    beat = np.exp(-((t*1.6) % 1-.3)**2/.01)
    sig = dict(pulse=(1+.3*np.sin(2*np.pi*.5*t))*beat, chest=np.sin(2*np.pi*.5*t),
               cvp=8+2*np.sin(2*np.pi*.5*t+1)+.5*np.sin(2*np.pi*1.6*t), third=80+3*np.sin(2*np.pi/3*t)+20*beat)
    got = w.windows(sig)
    assert len(got) >= 8
    for r in got[1:-1]:
        assert abs(r['chest']-30) < 1 and abs(r['cvp']-30) < 1 and abs(r['third']-20) < 1
        assert min(abs(g-30) for g in r['guesses']) < 1
    assert all(np.isnan(r['cvp']) for r in w.windows(dict(sig, cvp=sig['cvp']+100)))


def test_selection_is_only_people_already_used():
    import json
    res = ROOT/'benchmark'/'results'/'learned'
    sel = json.loads(w.SELECTION.read_text())['people']
    used3 = {s for v in json.loads((res/'perform_subjects.json').read_text())['sets'].values() for s in v['subjects']}
    used4 = {r['patient'] for r in json.loads((res/'mimic4_records.json').read_text())['records']}
    assert len(sel) == 73 and all(p['person'] in (used3 if p['db'] == 'm3' else used4) for p in sel)
