# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic-input tests for ext_ppg_rate.py. No MIMIC-III-Ext-PPG data is used."""
import sys
from pathlib import Path

import numpy as np

try:
    import pytest
except ImportError:          # the package CI runs unittest without pytest; run these with pytest
    import unittest
    raise unittest.SkipTest('needs pytest')

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'/'learned'))
sys.path.insert(0, str(ROOT/'benchmark'))
sys.path.insert(0, str(ROOT/'src'))

import ext_ppg_rate as e  # noqa: E402


def _row(subject, record, event, seg, start, fold=8, rr='20', sqi='1'):
    return dict(subject_id=subject, record_id=record, event_id=event, segment_id=seg, start_segment=start,
                strat_fold=fold, signal_file_name=f'{record}_{event}_{seg}', folder_path='p00/p000001',
                median_30s_rr=rr, resp_sqi=sqi)


def _all_folds():
    return [_row(str(100+f), f'40000{f}_0001', '0001', 0, 0, fold=f) for f in range(10)]


# ------------------------------------------------------------ ids, exclusions, format

def test_id_normalisation():
    assert e.subject_key('p000946') == e.subject_key('946') == e.subject_key('946.0') == '946'
    assert e.record_key('3000190_0010m') == e.record_key('3000190') == '3000190'
    assert e.record_key('3008714_0005;') == '3008714'


def test_excluded_sets_from_repository_file():
    subjects, records = e.excluded_sets()
    assert len(subjects) == 117 and '946' in subjects
    assert len(records) == 234 and '3000190' in records


def test_record_match_drops_the_whole_subject():
    rows = _all_folds() + [_row('7', '3000190_0010', '0001', 0, 0), _row('7', '3555555_0001', '0001', 0, 0),
                           _row('7', '3555555_0001', '0001', 1, 30), _row('946', '3000003_0001', '0001', 0, 0, fold=9),
                           _row('8', '3666666_0001', '0001', 1, 0), _row('8', '3666666_0001', '0001', 0, 30)]
    drop, counts = e.check_rows(rows, frozenset({'946'}), frozenset({'3000190'}))
    assert drop == {'7', '946'}
    pairs, prev, c = e.pair_segments(rows, drop)
    assert [e.subject_key(a['subject_id']) for a, _ in pairs] == ['8']


@pytest.mark.parametrize('mutate, message', [
    (lambda rows: [dict(r, strat_fold=10) if r['strat_fold'] == 3 else r for r in rows], 'folds are'),
    (lambda rows: rows + [_row('100', '4999999_0001', '0001', 0, 0, fold=5)], 'more than one fold'),
    (lambda rows: [{k: v for k, v in r.items() if k != 'resp_sqi'} for r in rows], 'missing columns'),
    (lambda rows: [dict(r, strat_fold='8.5') if r['strat_fold'] == 8 else r for r in rows], 'non-integer'),
])
def test_format_surprises_stop_loudly(mutate, message):
    rows = mutate(_all_folds() + [_row('946', '3000003_0001', '0001', 0, 0, fold=9)])
    with pytest.raises(e.FormatError, match=message):
        e.check_rows(rows, frozenset({'946'}), frozenset())


def test_no_exclusion_match_stops():
    with pytest.raises(e.FormatError, match='no excluded subject'):
        e.check_rows(_all_folds(), frozenset({'946'}), frozenset({'3000190'}))


def test_folds_as_float_strings_are_accepted():
    rows = [dict(r, strat_fold=f"{r['strat_fold']}.0") for r in _all_folds() + [_row('946', '3', '1', 0, 0),
                                                                                 _row('7', '3000190_0001', '1', 0, 0)]]
    drop, _ = e.check_rows(rows, frozenset({'946'}), frozenset({'3000190'}))
    assert drop == {'946', '7'}


def test_one_zero_match_needs_a_written_note():
    rows = _all_folds() + [_row('946', '3000003_0001', '0001', 0, 0, fold=9)]
    with pytest.raises(e.FormatError, match='record matches 0'):
        e.check_rows(rows, frozenset({'946'}), frozenset({'3000190'}))
    with pytest.raises(e.FormatError, match='record matches 0'):
        e.check_rows(rows, frozenset({'946'}), frozenset({'3000190'}), note='  ')
    drop, c = e.check_rows(rows, frozenset({'946'}), frozenset({'3000190'}), note='2027-01-10: record ids differ')
    assert drop == {'946'} and c['exclusion_note'] is True


def test_sample_index_start_stops_instead_of_zero_pairs():
    rows = [_row('1', '3000001_0001', '0001', s, t) for s, t in ((1, 0), (0, 3750))]
    with pytest.raises(e.FormatError, match='median gap'):
        e.pair_segments(rows)


def test_pairing_contiguous_only_and_preceding_link():
    rows = [_row('1', '3000001_0001', '0001', s, t) for s, t in ((5, 0), (4, 30), (3, 60), (2, 90), (1, 120), (0, 155))]
    rows += [_row('2', '3000002_0001', '0001', 0, 0, fold=3), _row('2', '3000002_0001', '0001', 1, 30, fold=3)]
    pairs, prev, counts = e.pair_segments(rows)
    assert [(a['start_segment'], b['start_segment']) for a, b in pairs] == [(0, 30), (60, 90)]
    assert prev.tolist() == [-1, 0]
    assert counts['unpaired'] == 2 and counts['pairs_with_preceding'] == 1


def test_strict_reference():
    ref = np.full(6, 30.0)
    got = e.strict_reference(ref, np.array([29, 33, 30, 30, 33, 31.]), np.array([31, 30, 30, np.nan, 32, 34.]),
                             np.array([1, 1, -12, 1, 1, 1.]), np.ones(6))
    assert np.isfinite(got).tolist() == [True, False, False, False, False, False]


# ------------------------------------------------------------ analysis on synthetic windows

@pytest.fixture(autouse=True)
def few_draws(monkeypatch):
    monkeypatch.setattr(e, 'DRAWS', 300)


def _series(rng, n_people=300, per=80, lo=10, hi=45):
    """Per patient, a slowly drifting true rate in consecutive 60 s windows."""
    person, true = [], []
    for p in range(n_people):
        walk = rng.uniform(lo, hi) + np.cumsum(rng.normal(0, 0.6, per))
        true.append(np.clip(walk, 6, 55))
        person += [str(p)]*per
    return np.array(person), np.concatenate(true)


def _prev(x, person):
    prev = np.r_[np.nan, x[:-1]]
    prev[np.r_[True, person[1:] != person[:-1]]] = np.nan
    return prev


def _run(person, net, hyb, ref, w3=None, audit=None):
    n = len(ref)
    w3 = np.full(n, 8.0) if w3 is None else w3
    widths = dict(v3=w3, v4=w3, v6=w3*1.3)
    d = dict(ref=ref, prev_ref=_prev(ref, person), net=net, hyb=hyb, person=person, strict_ref=ref.copy())
    return e.analyse(d, widths, dict(v3=8.0, v6=10.5), audit)


def test_real_fast_under_reading_is_replicated_in_both_primaries():
    rng = np.random.default_rng(1)
    person, true = _series(rng)
    pull = np.clip(true - 20, 0, None)
    net = true - 0.7*pull + rng.normal(0, 1, len(true))
    hyb = true - 0.9*pull + rng.normal(0, 1.5, len(true))     # a shared failure, as the review simulated
    ref = true + rng.normal(0, 0.5, len(true))
    r = _run(person, net, hyb, ref)
    assert r['P1_reference_band']['verdict'] == 'confirmed'
    assert r['P2_preceding_window_band']['verdict'] == 'confirmed'
    assert r['fast_breathing_verdict'] == 'replicated; persistent reference error not excluded'


def test_transient_reference_error_alone_is_not_replicated_by_p2():
    """Failure control: an unbiased network, no truly fast windows, and transient
    gross reference errors that push single windows into the fast band."""
    rng = np.random.default_rng(2)
    person, true = _series(rng, lo=10, hi=18)
    net = true + rng.normal(0, 1, len(true))
    gross = rng.random(len(true)) < 0.25
    ref = true + np.where(gross, 14.0, 0.0) + rng.normal(0, 0.5, len(true))
    r = _run(person, net, net, ref)
    assert r['P1_reference_band']['verdict'] == 'confirmed'
    assert r['P2_preceding_window_band']['verdict'] != 'confirmed'
    assert 'not excluded' not in r['fast_breathing_verdict']


def test_audit_condition_and_full_confirmation():
    rng = np.random.default_rng(3)
    person, true = _series(rng)
    pull = np.clip(true - 20, 0, None)
    net = true - 0.8*pull + rng.normal(0, 1, len(true))
    ref = true + rng.normal(0, 0.3, len(true))
    good = e.audit_result({i: ref[i] for i in range(200)}, ref)
    assert good['wrong'] == 0 and good['q_upper_95'] < 0.02 and good['frame_fast_windows'] == int((ref > e.FAST).sum())
    r = _run(person, net, net, ref, audit=good)
    assert r['audit']['condition_met'] is True
    assert r['fast_breathing_verdict'] == 'confirmed against audited impedance'
    bad = e.audit_result({i: np.nan for i in range(200)}, ref)        # nothing countable
    r = _run(person, net, net, ref, audit=bad)
    assert r['audit']['condition_met'] is False
    assert r['fast_breathing_verdict'] == 'replicated; persistent reference error not excluded'


def test_audit_needs_more_than_the_wrong_share():
    """Half the fast windows under-read: above q = 0.36, but below (1+q)/2 = 0.68."""
    rng = np.random.default_rng(11)
    person, true = _series(rng)
    net = np.where((true > 25) & (rng.random(len(true)) < 0.5), true - 10, true) + rng.normal(0, 0.5, len(true))
    frame = int((true > e.FAST).sum())
    audit = dict(windows=200, wrong=60, uncountable=0, q_upper_95=0.36, frame_fast_windows=frame)
    r = _run(person, net, net, true, audit=audit)
    lo = r['audit']['share_below_bar_interval'][0]
    assert r['audit']['share_needed'] == pytest.approx(0.68)
    assert 0.36 < lo < 0.68 and r['audit']['condition_met'] is False


def test_audit_limit_is_scaled_to_the_p1_windows():
    """q is multiplied by frame windows / P1 windows, capped at 1."""
    rng = np.random.default_rng(12)
    person, true = _series(rng)
    net = np.where(true > 25, true - 10, true) + rng.normal(0, 0.5, len(true))
    p1 = int((true > e.FAST).sum())
    for frame, q_scaled in ((p1, 0.2), (2*p1, 0.4), (10*p1, 1.0)):
        r = _run(person, net, net, true, audit=dict(windows=200, wrong=0, uncountable=0, q_upper_95=0.2,
                                                     frame_fast_windows=frame))
        assert r['audit']['q_scaled_to_p1'] == pytest.approx(q_scaled)
        assert r['audit']['share_needed'] == pytest.approx((1+q_scaled)/2)
    assert r['audit']['condition_met'] is False                       # (1+1)/2 can never be exceeded


def test_verdict_needs_the_whole_interval():
    assert e._verdict([-5.0, -4.0]) == 'confirmed'
    assert e._verdict([-4.0, -2.0]) == 'not_established'
    assert e._verdict([-2.0, -1.0]) == 'refuted'


def test_audit_counts_a_window_wrong_beyond_three():
    ref = np.array([30.0, 30.0, 30.0, 30.0])
    r = e.audit_result({0: 30.0, 1: 33.0, 2: 35.0, 3: np.nan}, ref)
    assert r['wrong'] == 2 and r['uncountable'] == 1


def _manual_people_boot(values, fn, alpha):
    rng = np.random.default_rng(e.SEED)
    vals = [fn(values[rng.integers(0, len(values), len(values))]) for _ in range(e.DRAWS)]
    return [float(np.percentile(vals, 100*alpha/2)), float(np.percentile(vals, 100*(1-alpha/2)))]


def test_equal_weight_resamples_patients_with_multiplicity():
    rng = np.random.default_rng(13)
    person = np.repeat(np.arange(150).astype(str), 12)
    signed = rng.normal(-6, 3, len(person)) + np.repeat(rng.normal(0, 4, 150), 12)
    band = np.ones(len(person), bool)
    r = e.under_reading(signed, person, band, 'x', equal_weight=True)
    medians = np.array([np.median(signed[person == p]) for p in sorted(set(person))])
    assert r['interval'] == pytest.approx(_manual_people_boot(medians, np.median, e.ALPHA))
    err = np.abs(signed + 6)
    w = np.repeat(rng.uniform(3, 9, 150), 12)
    f = e.fixed_width(err, w, 5.0, person, e.ALPHA, equal_weight=True)
    order = sorted(set(person))
    wp = np.array([w[person == p].mean() for p in order])
    assert f['width_ratio_interval'] == pytest.approx(_manual_people_boot(wp, lambda v: v.mean()/5.0, e.ALPHA))
    cp = np.array([np.mean(err[person == p] <= 5.0) - np.mean(err[person == p] <= w[person == p]) for p in order])
    assert f['constant_minus_learned_interval'] == pytest.approx(_manual_people_boot(cp, np.mean, e.ALPHA))


# ------------------------------------------------------------ order of steps and files

def test_sheet_x_is_uncountable_and_empty_stops(tmp_path):
    sheet = tmp_path/'counts.csv'
    sheet.write_text('blind_id,breaths_in_60s\n0,28\n1,x\n')
    v = e.read_sheet(sheet)
    assert v[0] == 28 and np.isnan(v[1])
    sheet.write_text('blind_id,breaths_in_60s\n0,28\n1,\n')
    with pytest.raises(e.FormatError, match='unfinished'):
        e.read_sheet(sheet)


def test_audit_lock_order(tmp_path):
    with pytest.raises(e.FormatError, match='no audit sheet'):
        e.lock_audit(tmp_path)
    (tmp_path/'audit').mkdir()
    sheet = tmp_path/'audit'/'counts.csv'
    sheet.write_text('blind_id,breaths_in_60s\n0,28\n1,\n')
    with pytest.raises(e.FormatError, match='unfinished'):
        e.lock_audit(tmp_path)
    sheet.write_text('blind_id,breaths_in_60s\n0,28\n1,x\n')
    state = e.lock_audit(tmp_path)
    assert state['audit'] == 'done' and e.lock_audit(tmp_path) == state     # rerun of extract is fine
    sheet.write_text('blind_id,breaths_in_60s\n0,29\n1,x\n')
    with pytest.raises(e.FormatError, match='changed after it was locked'):
        e.lock_audit(tmp_path)
    other = tmp_path/'b'
    (other/'audit').mkdir(parents=True)
    (other/'audit'/'ABANDONED.txt').write_text('2027-01-12: could not finish')
    assert e.lock_audit(other)['audit'] == 'abandoned'


def test_extract_stops_before_any_signal_without_a_finished_audit(tmp_path):
    with pytest.raises(e.FormatError, match='no audit sheet'):
        e.run_extract(tmp_path/'no-data-needed', tmp_path)


def test_audit_draw_never_overwrites(tmp_path):
    (tmp_path/'audit').mkdir()
    (tmp_path/'audit'/'counts.csv').write_text('blind_id,breaths_in_60s\n0,28\n')
    with pytest.raises(e.FormatError, match='never overwrites'):
        e.run_audit_draw(tmp_path/'no-data-needed', tmp_path)
    assert (tmp_path/'audit'/'counts.csv').read_text().endswith('0,28\n')


def test_score_runs_once_but_survives_a_crash(tmp_path):
    (tmp_path/'ext_ppg_rate_summary.partial.json').write_text('{}')       # crash before the rename
    with pytest.raises(FileNotFoundError):                                # not blocked; fails later on missing input
        e.score(tmp_path, write=False)
    (tmp_path/'ext_ppg_rate_summary.json').write_text('{}')
    with pytest.raises(e.FormatError, match='score runs once'):
        e.score(tmp_path, write=False)


def test_score_stops_if_the_sheet_changed_after_extract(tmp_path):
    (tmp_path/'audit').mkdir()
    (tmp_path/'audit'/'counts.csv').write_text('blind_id,breaths_in_60s\n0,28\n')
    e.lock_audit(tmp_path)
    (tmp_path/'audit'/'counts.csv').write_text('blind_id,breaths_in_60s\n0,31\n')
    with pytest.raises(e.FormatError, match='differs from the one locked'):
        e.score(tmp_path, write=False)


def test_empty_shard_loads(tmp_path):
    from breathlens_modulation.confidence import FEATURE_NAMES
    (tmp_path/'shards').mkdir()
    e.write_shard(tmp_path/'shards'/'w60_00000.npz', [], {'no PLETH or RESP channel': 3})
    row = dict(pair=7, session='12', ref=30.0, rates=np.arange(6.0), feats=np.zeros(len(FEATURE_NAMES)), neural=22.0,
               label_a=30.0, label_b=31.0, sqi_a=1.0, sqi_b=1.0)
    e.write_shard(tmp_path/'shards'/'w60_00001.npz', [row], {})
    z, causes = e._load_shards(tmp_path)
    assert z['feats'].shape == (1, len(FEATURE_NAMES)) and z['session'].tolist() == ['12']
    assert causes == {'no PLETH or RESP channel': 3}
    assert not list((tmp_path/'shards').glob('*.partial*'))


def test_no_effect_is_refuted():
    rng = np.random.default_rng(4)
    person, true = _series(rng)
    ref = true + rng.normal(0, 0.5, len(true))
    r = _run(person, true + rng.normal(0, 1, len(true)), true, ref)
    assert r['P1_reference_band']['verdict'] == 'refuted'
    assert r['fast_breathing_verdict'] == 'median under-reading of 3 breaths/min or more refuted'


def test_small_under_reading_inside_device_bar_is_refuted():
    rng = np.random.default_rng(7)
    person, true = _series(rng)
    net = true - np.where(true > 24.5, 1.5, 0.0) + rng.normal(0, 0.5, len(true))
    r = _run(person, net, true, true + rng.normal(0, 0.3, len(true)))
    assert r['P1_reference_band']['verdict'] == 'refuted'


def test_too_few_fast_people_is_not_established():
    rng = np.random.default_rng(5)
    person, true = _series(rng, n_people=40)
    r = _run(person, true - 10, true - 10, true.copy())
    assert r['P1_reference_band']['verdict'] == 'not_established'
    assert r['fast_breathing_verdict'] == 'not established'


@pytest.mark.parametrize('v1, v2, audit, reading', [
    ('confirmed', 'confirmed', True, 'confirmed against audited impedance'),
    ('confirmed', 'confirmed', False, 'replicated; persistent reference error not excluded'),
    ('confirmed', 'confirmed', None, 'replicated; persistent reference error not excluded'),
    ('confirmed', 'not_established', None, 'replicated; transient reference error unresolved'),
    ('confirmed', 'refuted', None, 'replicated only when banded by the same window'),
    ('refuted', 'confirmed', True, 'median under-reading of 3 breaths/min or more refuted'),
    ('not_established', 'confirmed', None, 'not established'),
])
def test_readings_are_exclusive_and_complete(v1, v2, audit, reading):
    assert e.combined(dict(verdict=v1), dict(verdict=v2), audit).startswith(reading)


def test_fixed_width_verdicts_need_width_too():
    rng = np.random.default_rng(6)
    person, true = _series(rng)
    noise = rng.normal(0, 1, len(true))*rng.choice([1.0, 6.0], len(true))
    net = true + noise
    informative = np.where(np.abs(noise) > 3, 14.0, 3.0)
    assert _run(person, net, net, true, w3=informative)['P3_fixed_width_v3']['verdict'] == 'not_shown'
    same = np.full(len(true), 8.2) + rng.normal(0, 0.1, len(true))
    assert _run(person, net, net, true, w3=same)['P3_fixed_width_v3']['verdict'] == 'constant_preferred'
    narrow = np.full(len(true), 6.0)
    v = _run(person, net, net, true, w3=narrow)['P3_fixed_width_v3']['verdict']
    assert v == 'non_inferior_coverage_width_advantage_not_shown'


def test_coverage_margin_is_two_points():
    rng = np.random.default_rng(9)
    person = np.repeat(np.arange(400).astype(str), 50)
    err = np.abs(rng.normal(0, 5, len(person)))
    w = np.full(len(person), 9.0)
    for gap, shown in ((-0.035, False), (-0.005, True)):
        constant = float(np.quantile(err, np.mean(err <= w) + gap))
        r = e.fixed_width(err, w, constant, person, e.ALPHA)
        assert (r['verdict'] != 'not_shown') == shown, (gap, r['constant_minus_learned_interval'])


def test_audit_draw_is_blind_and_complete():
    rng = np.random.default_rng(8)
    person = np.repeat(np.arange(300).astype(str), 20)
    ref = rng.uniform(8, 40, len(person))
    entries = e.draw_audit(ref, person)
    roles = [r for r, _ in entries]
    assert roles.count('fast') == 200 and roles.count('decoy') == 40 and roles.count('repeat') == 20
    fast = [i for r, i in entries if r == 'fast']
    assert len(set(fast)) == 200 and all(ref[i] > 24.5 for i in fast)
    assert {i for r, i in entries if r == 'repeat'} <= set(fast)
    assert all(11.5 < ref[i] <= 20.5 for r, i in entries if r == 'decoy')
    assert roles != sorted(roles)


def test_window_from_pair_on_synthetic_wfdb(tmp_path):
    """End to end on two synthetic 30 s WFDB segments breathing at 30 breaths/min."""
    wfdb = pytest.importorskip('wfdb')
    fs, rr, hr = 125, 30.0, 80.0
    t = np.arange(int(60*fs))/fs
    resp = np.sin(2*np.pi*rr/60*t)
    ppg = (1 + 0.15*resp)*(0.5 + 0.5*np.sin(2*np.pi*hr/60*t)**21) + 0.2*resp
    rows = []
    folder = tmp_path/'p00'/'p000001'
    folder.mkdir(parents=True)
    for k, sl in enumerate((slice(0, 30*fs), slice(30*fs, 60*fs))):
        name = f'3999999_0001_0_{1-k}'
        wfdb.wrsamp(name, fs=fs, units=['NU', 'Ohm'], sig_name=['PLETH', 'RESP'],
                    p_signal=np.column_stack([ppg[sl], resp[sl]]), fmt=['16', '16'], write_dir=str(folder))
        rows.append(_row('1', '3999999_0001', '0001', 1-k, 30*k, rr='30'))
        rows[-1]['signal_file_name'] = name
    pairs, _, _ = e.pair_segments(rows)
    ref, cause = e.reference_only(tmp_path, *pairs[0])
    assert cause is None and abs(ref - rr) < 1.5
    x, cause = e.window_from_pair(tmp_path, *pairs[0])
    assert cause is None and abs(x['ref'] - ref) < 1e-9
    assert x['label_a'] == 30.0 and np.isfinite(x['neural'])


# ------------------------------------------------------------ amendment 1 (1 Jan 2027): against a fixed guess

def test_guess_is_fixed_at_16_and_outside_the_primary_family():
    assert e.GUESS == 16.0 and e.GUESS_ALPHA == 0.05 and e.ALPHA == 0.05/3


def test_accurate_network_beats_the_guess():
    rng = np.random.default_rng(11)
    person, true = _series(rng)
    ref = true + rng.normal(0, 0.5, len(true))
    net = true + rng.normal(0, 1, len(true))
    g = _run(person, net, net, ref)['amendment_1_against_always_16']['network']
    assert g['verdict'] == 'better' and g['interval'][1] < 0


def test_network_that_ignores_the_signal_is_worse_than_the_guess():
    rng = np.random.default_rng(12)
    person, true = _series(rng, lo=12, hi=20)
    ref = true + rng.normal(0, 0.5, len(true))
    net = rng.uniform(8, 30, len(true))                 # no information about the rate
    g = _run(person, net, net, ref)['amendment_1_against_always_16']['network']
    assert g['verdict'] == 'worse' and g['interval'][0] > 0


def test_network_equal_to_the_guess_is_not_shown():
    rng = np.random.default_rng(13)
    person, true = _series(rng)
    ref = true + rng.normal(0, 0.5, len(true))
    net = np.full(len(true), 16.0)
    g = _run(person, net, net, ref)['amendment_1_against_always_16']['network']
    assert g['verdict'] == 'not_shown' and g['difference'] == 0


def test_guess_comparison_needs_100_patients():
    rng = np.random.default_rng(14)
    person, true = _series(rng, n_people=99)
    ref = true + rng.normal(0, 0.5, len(true))
    g = _run(person, true, true, ref)['amendment_1_against_always_16']['network']
    assert g['verdict'] == 'not_established' and g['people'] == 99


def test_guess_comparison_weights_each_patient_once():
    person = np.array(['a']*10 + ['b']*40)
    ref = np.full(50, 16.0)
    err_est = np.r_[np.full(10, 4.0), np.zeros(40)]
    g = e.against_guess(err_est, np.abs(16.0 - ref), person, 'x')
    assert g['difference'] == 2.0                        # mean of 4 and 0, not the window mean of 0.8


def test_amendment_leaves_every_earlier_output_unchanged():
    rng = np.random.default_rng(15)
    person, true = _series(rng)
    ref = true + rng.normal(0, 0.5, len(true))
    net = true + rng.normal(0, 1, len(true))
    r = _run(person, net, net, ref)
    g = r.pop('amendment_1_against_always_16')
    assert set(r) == {'protocol', 'windows', 'people', 'P1_reference_band', 'P2_preceding_window_band',
                      'P3_fixed_width_v3', 'fast_breathing_verdict', 'secondary'} and 'network' in g


def test_guess_interval_that_crosses_zero_is_not_shown_either_way():
    for sign in (1, -1):
        person = np.repeat([str(p) for p in range(200)], 10)
        d = np.repeat(np.where(np.arange(200) % 2, 1.0, -1.0) + sign*0.02, 10)
        g = e.against_guess(np.abs(d) + np.where(d > 0, d, 0), np.abs(d) - np.where(d < 0, d, 0), person, 'x')
        assert abs(g['difference'] - sign*0.02) < 1e-9
        assert g['interval'][0] < 0 < g['interval'][1] and g['verdict'] == 'not_shown'


def test_network_and_hybrid_are_judged_separately():
    rng = np.random.default_rng(16)
    person, true = _series(rng)
    ref = true + rng.normal(0, 0.5, len(true))
    r = _run(person, true + rng.normal(0, 1, len(true)), np.full(len(true), 16.0), ref)['amendment_1_against_always_16']
    assert r['network']['verdict'] == 'better' and r['hybrid_descriptive']['verdict'] == 'not_shown'
