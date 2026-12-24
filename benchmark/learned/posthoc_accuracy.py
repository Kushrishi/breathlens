# SPDX-License-Identifier: GPL-3.0-or-later
"""Accuracy, error by reference-rate band and a fixed-width range (post hoc, descriptive).

Plan written before running: posthoc-plan-2026-12-24.md, Analysis B.

    python benchmark/learned/posthoc_accuracy.py test1   W60_VDBTEST_NPZ
    python benchmark/learned/posthoc_accuracy.py auricle AURICLE_DIR   # w60_auricle_rest.npz
    python benchmark/learned/posthoc_accuracy.py af      AF_DIR        # w60_af.npz, w60_non_af.npz
    python benchmark/learned/posthoc_accuracy.py perform PERFORM_DIR   # w60_train_a.npz, w60_test_a.npz
    python benchmark/learned/posthoc_accuracy.py mimic4  MIMIC4_DIR    # w60_mimic4.npz
    python benchmark/learned/posthoc_accuracy.py constants TEST2_DIR PERFORM_DIR   # run this first

Each test run first reproduces its saved pre-set summary exactly (windows, people,
pooled coverage) or stops and writes nothing. Results go to
benchmark/results/learned/posthoc_accuracy.json. Nothing is fitted or tuned;
the constants are split-conformal quantiles of the network's absolute error on
the calibration windows the learned ranges already used.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(ROOT/'src'))
RES = ROOT/'benchmark'/'results'/'learned'
OUT = RES/'posthoc_accuracy.json'
SEED, BOOT = 20261224, 2000
BANDS = (('<=8', -np.inf, 8.5), ('9-11', 8.5, 11.5), ('12-20', 11.5, 20.5), ('21-24', 20.5, 24.5), ('>=25', 24.5, np.inf))


def require(name, got, want):
    if (isinstance(want, float) and abs(got-want) > 1e-12) or (not isinstance(want, float) and got != want):
        raise SystemExit(f'control failed: {name} = {got!r}, saved summary has {want!r}; nothing written')


def boot(rec, fn):
    ids = np.unique(rec)
    idx = {r: np.flatnonzero(rec == r) for r in ids}
    rng = np.random.default_rng(SEED)
    vals = [fn(np.concatenate([idx[r] for r in rng.choice(ids, len(ids))])) for _ in range(BOOT)]
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]


def agreement(diff, rec):
    ids = np.unique(rec)
    pm = np.array([diff[rec == r].mean() for r in ids])
    sd, psd = float(diff.std(ddof=1)), float(pm.std(ddof=1))
    b = float(diff.mean())
    return dict(mae=float(np.abs(diff).mean()), mae_ci=boot(rec, lambda i: np.abs(diff[i]).mean()),
                bias=b, bias_ci=boot(rec, lambda i: diff[i].mean()),
                loa_windows=[b-1.96*sd, b+1.96*sd],
                bias_person_means=float(pm.mean()), loa_person_means=[float(pm.mean()-1.96*psd), float(pm.mean()+1.96*psd)])


def bands(ref, ndiff, err, width, rec):
    out = {}
    for name, lo, hi in BANDS:
        i = (ref > lo) & (ref <= hi)
        if not i.any():
            out[name] = dict(windows=0, people=0)
            continue
        out[name] = dict(windows=int(i.sum()), people=int(len(np.unique(rec[i]))),
                         network_median_signed_error=None if ndiff is None else float(np.median(ndiff[i])),
                         range_coverage=float(np.mean(err[i] <= width[i])),
                         range_mean_half_width=float(width[i].mean()))
    return out


def shuffle_null(err, width, rec, size=20, reps=2000):
    """Chance spread of per-patient coverage with the real within-record miss runs kept.

    Each patient's windows, in file (time) order, are cut into runs of `size`; the runs
    are dealt at random to patients, each patient keeping its own number of runs.
    Overlap within a run is kept; any lasting difference between patients is removed.
    Added after Analysis A's block model proved too sensitive to the block length.
    """
    miss = err > width
    ids = np.unique(rec)
    chunks, owner = [], []
    for j, r in enumerate(ids):
        m = miss[rec == r]
        for s in range(0, len(m), size):
            chunks.append(m[s:s+size]); owner.append(j)
    owner = np.array(owner)
    hits = np.array([float((~c).sum()) for c in chunks]); lens = np.array([float(len(c)) for c in chunks])
    obs = np.array([np.mean(~miss[rec == r]) for r in ids])
    rng = np.random.default_rng(SEED)
    sd, u80, u50 = np.empty(reps), np.empty(reps), np.empty(reps)
    for k in range(reps):
        p = rng.permutation(len(chunks))
        cov = np.bincount(owner, hits[p], len(ids))/np.bincount(owner, lens[p], len(ids))
        sd[k], u80[k], u50[k] = cov.std(ddof=1), np.mean(cov < 0.8), np.mean(cov < 0.5)
    q = lambda x: [float(np.percentile(x, 2.5)), float(np.percentile(x, 97.5))]
    return dict(run_length=size, replicates=reps, observed_sd=float(obs.std(ddof=1)), null_sd_mean=float(sd.mean()),
                null_sd_95=q(sd), observed_share_under_80=float(np.mean(obs < 0.8)),
                null_share_under_80_mean=float(u80.mean()), null_share_under_80_95=q(u80),
                observed_share_under_50=float(np.mean(obs < 0.5)), null_share_under_50_mean=float(u50.mean()),
                null_share_under_50_95=q(u50),
                share_of_null_sd_at_or_above_observed=float(np.mean(sd >= obs.std(ddof=1))))


def block(ref, neural, hybrid, err, width, rec, note, range_name):
    nd = None if neural is None else neural-ref
    hd = hybrid-ref
    return dict(note=note, range=range_name, windows=int(len(ref)), people=int(len(np.unique(rec))),
                network=None if nd is None else agreement(nd, rec), hybrid=agreement(hd, rec),
                bands=bands(ref, nd, err, width, rec),
                per_patient_chance=dict(runs_20=shuffle_null(err, width, rec, 20), runs_60=shuffle_null(err, width, rec, 60)),
                _err=err, _width=width, _rec=rec)


def raw(path, min_windows=0):
    """Windows exactly as range_v3.load_windows keeps them, with ref and both centres."""
    import range_v3
    w = range_v3.load_windows(path)
    z = np.load(path)
    ok = np.isfinite(z['neural'])
    w.update(ref=z['ref'][ok], neural=z['neural'][ok], hybrid=np.median(z['rates'][ok], 1))
    return w


def cat(parts):
    return {k: np.concatenate([p[k] for p in parts]) for k in ('X', 'err', 'rec', 'ref', 'neural', 'hybrid')}


def keep_min(d, n):
    if not n:
        return d
    c = {r: int((d['rec'] == r).sum()) for r in np.unique(d['rec'])}
    k = np.isin(d['rec'], [r for r, m in c.items() if m >= n])
    return {key: (v[k] if isinstance(v, np.ndarray) and len(v) == len(k) else v) for key, v in d.items()}


def v3_width(X):
    import range_v3
    from breathlens_modulation.confidence import TreeEnsemble
    ens = TreeEnsemble(json.loads(range_v3.model_path('spontaneous').read_text()))
    return ens.quantiles['0.9']*ens.scale(X)


def test1(path):
    import confidence
    from breathlens_modulation.confidence import TreeEnsemble
    saved = json.loads((RES/'confidence_vitaldb_test_w60.json').read_text())['result']
    spec = json.loads(confidence.MODEL_PATH.read_text())
    require('model_sha256', hashlib.sha256(confidence.MODEL_PATH.read_bytes()).hexdigest(), saved['model_sha256'])
    d = confidence.load(path, 'vitaldb_test')
    w = spec['conformal_quantiles']['0.9']*TreeEnsemble(spec).scale(d['X'])
    require('windows', int(len(d['err'])), saved['windows'])
    require('coverage', float(np.mean(d['err'] <= w)), saved['level_0.9']['learned']['coverage'])
    return {'test1': block(d['ref'], None, d['est'], d['err'], w, d['rec'],
                          'Test 1, all scored windows; range v1 is centred on the hybrid; no network estimates saved', 'v1')}


def auricle(folder):
    saved = json.loads((RES/'auricle_summary.json').read_text())['range_v3']
    d = raw(folder/'w60_auricle_rest.npz')
    w = v3_width(d['X'])
    require('windows', int(len(d['err'])), saved['windows'])
    require('coverage', float(np.mean(d['err'] <= w)), saved['level_0.9']['v3']['coverage'])
    return {'test3': block(d['ref'], d['neural'], d['hybrid'], d['err'], w, d['rec'], 'Test 3 (Auricle rest)', 'v3')}


def af(folder):
    import af_test
    saved = json.loads((RES/'af_summary.json').read_text())['modes']['spontaneous']
    out = {}
    for g in ('af', 'non_af'):
        d = keep_min(raw(folder/f'w60_{g}.npz'), af_test.MIN_WINDOWS)
        w = v3_width(d['X'])
        require(f'{g} windows', int(len(d['err'])), saved[g]['windows'])
        require(f'{g} coverage', float(np.mean(d['err'] <= w)), saved[g]['v3_coverage'])
        out[f'test4_{g}'] = block(d['ref'], d['neural'], d['hybrid'], d['err'], w, d['rec'], f'Test 4 ({g})', 'v3')
    return out


def perform(folder):
    import perform_test
    s = json.loads((RES/'perform_summary.json').read_text())['modes']['spontaneous']['pooled']
    d = keep_min(cat([raw(folder/'w60_train_a.npz'), raw(folder/'w60_test_a.npz')]), perform_test.MIN_WINDOWS)
    w = v3_width(d['X'])
    require('windows', int(len(d['err'])), s['windows'])
    require('coverage', float(np.mean(d['err'] <= w)), s['v3_coverage'])
    return {'test5': block(d['ref'], d['neural'], d['hybrid'], d['err'], w, d['rec'], 'Test 5 (PERform, pooled)', 'v3')}


def mimic4(folder):
    import mimic4_test
    import range_v3
    import range_v6
    from breathlens_modulation.confidence import TreeEnsemble
    saved = json.loads(mimic4_test.RESULT.read_text())['modes']['spontaneous']
    d = keep_min(raw(folder/'w60_mimic4.npz'), mimic4_test.MIN_WINDOWS)
    m6, _ = range_v6.multipliers('spontaneous')
    w = m6*TreeEnsemble(json.loads(range_v3.model_path('spontaneous').read_text())).scale(d['X'])
    require('windows', int(len(d['err'])), saved['windows'])
    require('people', int(len(np.unique(d['rec']))), saved['people'])
    require('coverage', float(np.mean(d['err'] <= w)), saved['v6_coverage'])
    return {'test6': block(d['ref'], d['neural'], d['hybrid'], d['err'], w, d['rec'], 'Test 6 (MIMIC-IV)', 'v6')}


def constants(test2_dir, perform_dir):
    import range_v2
    import range_v5
    t2 = range_v5.cat([range_v5.load(Path(test2_dir)/f'w60_test2_spontaneous_{seg}.npz') for seg in range_v2.SEGMENTS])
    t2err = t2['err'][range_v5.cal_rows(t2['rec'])]
    pa = range_v5.load(Path(perform_dir)/'w60_train_a.npz')['err']
    v6 = json.loads((RES/'range_v6_spontaneous.json').read_text())
    require('v6 calibration windows', int(len(t2err)+len(pa)), v6['calibration_windows'])
    return {'constants': dict(v3_calibration=dict(windows=int(len(t2err)), half_width=range_v2.conformal(t2err, 0.9)),
                              v6_calibration=dict(windows=int(len(t2err)+len(pa)),
                                                  half_width=range_v2.conformal(np.concatenate([t2err, pa]), 0.9)))}


FIXED = {'test4_af': 'v3_calibration', 'test4_non_af': 'v3_calibration', 'test5': 'v3_calibration',
         'test6': 'v6_calibration'}


def fixed(b, c):
    """Constant half-width from the same calibration windows, against the learned range."""
    err, w, rec = b['_err'], b['_width'], b['_rec']
    h = c['half_width']
    ids = np.unique(rec)
    share = lambda width: float(np.mean([np.mean(err[rec == r] <= width[rec == r]) >= 0.8 for r in ids]))
    return dict(constant_half_width=h, constant_coverage=float(np.mean(err <= h)),
                constant_coverage_ci=boot(rec, lambda i: np.mean(err[i] <= h)),
                learned_coverage=float(np.mean(err <= w)), learned_mean_half_width=float(w.mean()),
                constant_share_people_at_least_80=share(np.full(len(err), h)),
                learned_share_people_at_least_80=share(w),
                learned_minus_constant_coverage=float(np.mean(err <= w)-np.mean(err <= h)),
                learned_minus_constant_coverage_ci=boot(rec, lambda i: np.mean(err[i] <= w[i])-np.mean(err[i] <= h)),
                width_ratio_learned_over_constant=float(w.mean()/h),
                width_ratio_ci=boot(rec, lambda i: w[i].mean()/h),
                note='paired patient bootstrap on the same windows; constant from calibration windows only')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('test', choices=('test1', 'auricle', 'af', 'perform', 'mimic4', 'constants'))
    p.add_argument('paths', type=Path, nargs='*')
    p.add_argument('--out', type=Path, default=OUT)
    a = p.parse_args(argv)
    out = json.loads(a.out.read_text()) if a.out.exists() else dict(
        note='Post hoc, descriptive (plan: posthoc-plan-2026-12-24.md, Analysis B). Each block reproduced its saved '
             'pre-set summary exactly first. Signed error = estimate minus reference. ')
    if a.test == 'constants':
        new = constants(*a.paths)
    else:
        new = dict(test1=test1, auricle=auricle, af=af, perform=perform, mimic4=mimic4)[a.test](a.paths[0])
    for k, v in new.items():
        if k in FIXED:
            v['fixed_width'] = (fixed(v, out['constants'][FIXED[k]]) if 'constants' in out
                                else 'not run: run the constants step first, then this test again')
        for u in ('_err', '_width', '_rec'):
            v.pop(u, None)
    out.update(new)
    a.out.write_text(json.dumps(out)+'\n')
    for k, v in new.items():
        print(k, json.dumps(v)[:1500])


if __name__ == '__main__':
    main()
