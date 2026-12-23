# SPDX-License-Identifier: GPL-3.0-or-later
"""One manual count: does one hand count per person help the range? (PROTOCOL_ONE_COUNT.md)

    python benchmark/learned/one_count.py TEST2_DIR PERFORM_DIR --out one_count_dev.json

Development data only: VitalDB test 2 (v3 calibration people, spontaneous) and
MIMIC PERform train_a. Each arm is calibrated on one source and scored on the other.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT/'src'))
import range_v2  # noqa: E402
import range_v3  # noqa: E402
import range_v5  # noqa: E402

PROTOCOL = 'benchmark/learned/PROTOCOL_ONE_COUNT.md'
RESULT = ROOT/'benchmark'/'results'/'learned'/'one_count_dev.json'
LEVEL = 0.90
COUNT_SD = 2.8
NOISE_SEED = 20261223
EXCLUDE_S = 60.0
MIN_WINDOWS = 10
LAMBDAS = np.round(np.arange(0, 1.01, 0.1), 1)
SEGMENT_ORDER = {'middle': 0, 'end': 1}
GATE = dict(share_gain=0.08, coverage=0.85, people=20)


def load(path, segment=None):
    d = np.load(path)
    ok = np.isfinite(d['neural'])
    w = range_v3.load_windows(path)
    rec = np.asarray(d['record'])[ok].astype(str)
    return dict(X=w['X'], ref=d['ref'][ok].astype(float), net=d['neural'][ok].astype(float),
                t0=d['t0'][ok].astype(float), record=rec, rec=w['rec'],
                seg=np.full(len(rec), SEGMENT_ORDER.get(segment, 0)))


def cat(parts):
    return {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}


def take(w, rows):
    return {k: v[rows] for k, v in w.items()}


def scale_of(X):
    from breathlens_modulation.confidence import TreeEnsemble
    sys.path.insert(0, str(HERE))
    from range_width import fast_scale
    return fast_scale(TreeEnsemble(json.loads(range_v3.model_path('spontaneous').read_text())), X)


def add_count(w, sd, seed):
    """Count per person from the earliest window; drop windows sharing its signal."""
    rng = np.random.default_rng(seed)
    ids = np.unique(w['rec'])
    noise = dict(zip(ids, rng.normal(0.0, 1.0, len(ids))*sd))
    count = np.full(len(w['ref']), np.nan)
    net_c = np.full(len(w['ref']), np.nan)
    keep = np.ones(len(w['ref']), bool)
    for r in ids:
        i = np.flatnonzero(w['rec'] == r)
        first = i[np.lexsort((w['t0'][i], w['seg'][i]))[0]]
        c = float(np.round(w['ref'][first]+noise[r]))
        count[i], net_c[i] = c, w['net'][first]
        same = i[w['record'][i] == w['record'][first]]
        keep[same[np.abs(w['t0'][same]-w['t0'][first]) < EXCLUDE_S]] = False
    out = dict(w, count=count, net_c=net_c)
    out = take(out, keep)
    n = {r: int((out['rec'] == r).sum()) for r in np.unique(out['rec'])}
    return take(out, np.array([n[r] >= MIN_WINDOWS for r in out['rec']], bool))


def centre(w, lam):
    return w['net']+lam*(w['count']-w['net_c'])


def fit(cal, v6):
    """Every arm's settings, from the calibration source only."""
    lam = min(LAMBDAS, key=lambda l: (np.mean(np.abs(cal['ref']-centre(cal, l))), l))
    return dict(
        v6=v6,
        v6_recal=range_v2.conformal(np.abs(cal['ref']-cal['net'])/cal['scale'], LEVEL),
        carry_forward=range_v2.conformal(np.abs(cal['ref']-cal['count']), LEVEL),
        lam=float(lam),
        corrected=range_v2.conformal(np.abs(cal['ref']-centre(cal, lam))/cal['scale'], LEVEL))


def arms(ev, s):
    """(centre, half-width) for each arm on the evaluation windows."""
    return dict(
        v6=(ev['net'], s['v6']*ev['scale']),
        v6_recal=(ev['net'], s['v6_recal']*ev['scale']),
        carry_forward=(ev['count'], np.full(len(ev['ref']), s['carry_forward'])),
        corrected=(centre(ev, s['lam']), s['corrected']*ev['scale']))


def per_person(rec, x):
    """Per-person sums and window counts, people in sorted order."""
    ids, inv = np.unique(rec, return_inverse=True)
    return np.bincount(inv, x), np.bincount(inv).astype(float)


def share80(cov, rec):
    s, n = per_person(rec, cov)
    return float(np.mean(s/n >= 0.8))


def person_boot(stats, draws=2000, seed=range_v2.SEED):
    """95% interval of stats(people) over people resampled with replacement."""
    rng = np.random.default_rng(seed)
    n = stats.n_people
    vals = [stats(rng.integers(0, n, n)) for _ in range(draws)]
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]


def score(ev, s, ci=True):
    a = arms(ev, s)
    rec = ev['rec']
    cov = {k: (np.abs(ev['ref']-c) <= h).astype(float) for k, (c, h) in a.items()}
    hw = {k: h for k, (c, h) in a.items()}
    out = dict(people=int(len(np.unique(rec))), windows=int(len(rec)), settings=s, arms={})
    for k in a:
        out['arms'][k] = dict(coverage=float(cov[k].mean()), share_people_80=share80(cov[k], rec),
                              mean_half_width=float(hw[k].mean()))
    out['gain_share_vs_v6'] = out['arms']['corrected']['share_people_80']-out['arms']['v6']['share_people_80']
    out['width_ratio_vs_carry_forward'] = float(hw['corrected'].mean()/hw['carry_forward'].mean())
    if ci:
        pc = {k: per_person(rec, cov[k]) for k in ('corrected', 'v6')}
        ok = {k: pc[k][0]/pc[k][1] >= 0.8 for k in pc}
        hc, n = per_person(rec, hw['corrected'])
        hf, _ = per_person(rec, hw['carry_forward'])

        def gain(i):
            return float(np.mean(ok['corrected'][i])-np.mean(ok['v6'][i]))

        def ratio(i):
            return float(hc[i].sum()/hf[i].sum())
        gain.n_people = ratio.n_people = len(n)
        out['gain_share_vs_v6_ci'] = person_boot(gain)
        out['width_ratio_vs_carry_forward_ci'] = person_boot(ratio)
        A = out['arms']
        out['checks'] = dict(
            share_gain=bool(out['gain_share_vs_v6'] >= GATE['share_gain'] and out['gain_share_vs_v6_ci'][0] > 0),
            coverage=bool(A['corrected']['coverage'] >= GATE['coverage']),
            width_vs_v6=bool(A['corrected']['mean_half_width'] <= A['v6']['mean_half_width']),
            beats_carry_forward=bool(A['corrected']['share_people_80'] >= A['carry_forward']['share_people_80']
                                     and out['width_ratio_vs_carry_forward_ci'][1] < 1),
            people=bool(out['people'] >= GATE['people']))
        out['passes'] = bool(all(out['checks'].values()))
    return out


def run(t2, pa, v6, sd, seed, ci=True):
    t2c, pac = add_count(t2, sd, seed), add_count(pa, sd, seed)
    res = {'test2_to_perform': score(pac, fit(t2c, v6), ci),
           'perform_to_test2': score(t2c, fit(pac, v6), ci)}
    if ci:
        late = t2c['seg'] == SEGMENT_ORDER['end']
        res['perform_to_test2_end_segment_only'] = score(take(t2c, late), fit(pac, v6), False)
    return res


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('test2_dir', type=Path)
    p.add_argument('perform_dir', type=Path)
    p.add_argument('--out', type=Path, default=RESULT)
    a = p.parse_args(argv)
    t2 = cat([load(a.test2_dir/f'w60_test2_spontaneous_{s}.npz', s) for s in range_v2.SEGMENTS])
    t2 = take(t2, range_v5.cal_rows(t2['rec']))
    pa = load(a.perform_dir/'w60_train_a.npz')
    for w in (t2, pa):
        w['scale'] = scale_of(w['X'])
    v6 = float(json.loads((ROOT/'benchmark'/'results'/'learned'/'range_v6_spontaneous.json').read_text())['multiplier'])
    primary = run(t2, pa, v6, COUNT_SD, NOISE_SEED)
    out = dict(protocol=PROTOCOL, level=LEVEL, count_sd=COUNT_SD, noise_seed=NOISE_SEED, gate=GATE,
               primary=primary,
               passes=bool(primary['test2_to_perform']['passes'] and primary['perform_to_test2']['passes']))
    out['count_sd_sensitivity'] = {str(sd): run(t2, pa, v6, sd, NOISE_SEED, ci=False) for sd in (0.0, 4.0)}
    spread = {}
    for d in ('test2_to_perform', 'perform_to_test2'):
        g = [run(t2, pa, v6, COUNT_SD, NOISE_SEED+k, ci=False)[d]['gain_share_vs_v6'] for k in range(20)]
        spread[d] = dict(min=float(min(g)), median=float(np.median(g)), max=float(max(g)))
    out['noise_seed_spread_gain_share_vs_v6'] = spread
    a.out.write_text(json.dumps(out, indent=1)+'\n')
    print('passes:', out['passes'])


if __name__ == '__main__':
    main()
