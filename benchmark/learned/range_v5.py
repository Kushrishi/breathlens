# SPDX-License-Identifier: GPL-3.0-or-later
"""Range v5: widen the range when the two estimators disagree (PROTOCOL_RANGE_V5.md).

    python benchmark/learned/range_v5.py fit TEST2_DIR PERFORM_DIR --write
    python benchmark/learned/range_v5.py develop PERFORM_DIR AURICLE_NPZ --out dev.json
    python benchmark/learned/range_v5.py test WINDOWS.npz --mode spontaneous --out result.json

v5 keeps the v3 centre (network) and scale model and changes only the multiplier.
Windows fall in three fixed bins of d = |network - hybrid| (breaths/min):
d < 2, 2 <= d < 5, d >= 5. Each bin's multiplier is the split-conformal 90%
quantile of |error| / scale over calibration windows in that bin.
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
sys.path.insert(0, str(ROOT/'src'))
import range_v2  # noqa: E402
import range_v3  # noqa: E402

EDGES = (2.0, 5.0)          # fixed before any v5 number was computed
LEVEL = 0.90
MIN_BIN_WINDOWS = 200
DEV_COVERAGE = 0.85
DEV_WIDTH_RATIO = 1.6
DEV_MIN_PEOPLE = 20
MODEL_DIR = ROOT/'benchmark'/'results'/'learned'
PROTOCOL = 'benchmark/learned/PROTOCOL_RANGE_V5.md'
PERFORM_CAL = ('train_a',)
PERFORM_DEV = ('test_a',)


def model_path(mode):
    return MODEL_DIR/f'range_v5_{mode}.json'


def bin_of(d):
    return np.searchsorted(np.asarray(EDGES), np.asarray(d, float), side='right')


def load(path):
    """range_v3 windows plus the estimator gap d, on the same rows."""
    w = range_v3.load_windows(path)
    z = np.load(path)
    ok = np.isfinite(z['neural'])
    w['d'] = np.abs(z['neural'][ok]-np.median(z['rates'][ok], 1))
    return w


def cat(parts):
    keys = ('X', 'err', 'rec', 'd')
    return {k: np.concatenate([p[k] for p in parts]) for k in keys}


def calibrate(score, d, v3_mult):
    b = bin_of(d)
    counts = [int((b == k).sum()) for k in range(len(EDGES)+1)]
    mult = [range_v2.conformal(score[b == k], LEVEL) if counts[k] >= MIN_BIN_WINDOWS else None
            for k in range(len(EDGES)+1)]
    ratios = [m/v3_mult for m in mult if m is not None]
    fallback = v3_mult*max(ratios) if ratios else v3_mult
    return dict(edges=list(EDGES), multipliers=[float(m if m is not None else fallback) for m in mult],
                windows_per_bin=counts, fallback_bins=[k for k, m in enumerate(mult) if m is None],
                v3_multiplier=float(v3_mult))


def half_width(spec, scale, d):
    return np.asarray(spec['multipliers'])[bin_of(d)]*scale


def _scale(X, mode):
    from breathlens_modulation.confidence import TreeEnsemble
    ens = TreeEnsemble(json.loads(range_v3.model_path(mode).read_text()))
    return ens.scale(X), float(ens.quantiles['0.9'])


def cal_rows(rec):
    """Rows of v3's own calibration people (same draw as range_v3 and range_v4)."""
    ids = np.unique(rec)
    cal = set(np.random.default_rng(range_v3.SEED).choice(
        ids, int(round(range_v3.CAL_FRACTION*len(ids))), replace=False))
    return np.array([r in cal for r in rec], bool)


def fit(test2_dir, perform_dir, write):
    out = {}
    for mode in range_v2.MODES:
        stratum = range_v2.MODES[mode]
        t2d = cat([load(Path(test2_dir)/f'w60_test2_{stratum}_{seg}.npz') for seg in range_v2.SEGMENTS])
        t2d = {k: v[cal_rows(t2d['rec'])] for k, v in t2d.items()}
        data = cat([t2d] + [load(Path(perform_dir)/f'w60_{g}.npz') for g in PERFORM_CAL])
        scale, q = _scale(data['X'], mode)
        spec = calibrate(data['err']/scale, data['d'], q)
        spec.update(mode=mode, protocol=PROTOCOL, scale_model=f'range_v3_{mode}.json',
                    scale_model_sha256=hashlib.sha256(range_v3.model_path(mode).read_bytes()).hexdigest(),
                    calibration_people=int(len(np.unique(data['rec']))), calibration_windows=int(len(scale)),
                    calibration_sources=['test2 v3 calibration people'] + [f'MIMIC PERform {g}' for g in PERFORM_CAL])
        out[mode] = spec
        if write:
            model_path(mode).write_text(json.dumps(spec, indent=1)+'\n')
        print(mode, spec['multipliers'], spec['windows_per_bin'])
    return out


def score(w, mode, spec=None):
    spec = spec or json.loads(model_path(mode).read_text())
    scale, q = _scale(w['X'], mode)
    w3, w5 = q*scale, half_width(spec, scale, w['d'])
    err, rec = w['err'], w['rec']
    b = bin_of(w['d'])
    return dict(
        people=int(len(np.unique(rec))), windows=int(len(err)),
        coverage=dict(v5=float(np.mean(err <= w5)), v3=float(np.mean(err <= w3))),
        coverage_ci_v5=range_v2.record_bootstrap(rec, lambda i: np.mean(err[i] <= w5[i])),
        mean_half_width=dict(v5=float(w5.mean()), v3=float(w3.mean())),
        width_ratio_v5_over_v3=float(w5.mean()/w3.mean()),
        width_ratio_ci=range_v2.record_bootstrap(rec, lambda i: w5[i].mean()/w3[i].mean()),
        by_bin=[dict(windows=int((b == k).sum()),
                     v5=float(np.mean(err[b == k] <= w5[b == k])) if (b == k).any() else None,
                     v3=float(np.mean(err[b == k] <= w3[b == k])) if (b == k).any() else None)
                for k in range(len(EDGES)+1)])


def develop(perform_dir, auricle):
    sets = {f'perform_{g}': [Path(perform_dir)/f'w60_{g}.npz'] for g in PERFORM_DEV}
    out = dict(protocol=PROTOCOL, rule=dict(coverage_at_least=DEV_COVERAGE, width_ratio_at_most=DEV_WIDTH_RATIO,
                                            min_people=DEV_MIN_PEOPLE), sets={})
    pairs = [(name, mode, paths) for name, paths in sets.items() for mode in range_v2.MODES]
    pairs.append(('auricle_rest', 'spontaneous', [Path(auricle)]))
    ok = True
    for name, mode, paths in pairs:
        r = score(cat([load(p) for p in paths]), mode)
        r['counted'] = r['people'] >= DEV_MIN_PEOPLE
        r['passes'] = bool(r['coverage']['v5'] >= DEV_COVERAGE and r['width_ratio_v5_over_v3'] <= DEV_WIDTH_RATIO)
        if r['counted']:
            ok &= r['passes']
        out['sets'][f'{name}/{mode}'] = r
    out['goes_to_fresh_test'] = bool(ok)
    print(json.dumps({k: (v['coverage']['v5'], v['width_ratio_v5_over_v3'], v['passes'])
                      for k, v in out['sets'].items()}), 'fresh test:', ok)
    return out


def test(path, mode, out_path):
    r = score(load(path), mode)
    r.update(protocol=PROTOCOL, mode=mode, windows_file=str(path),
             model_sha256=hashlib.sha256(model_path(mode).read_bytes()).hexdigest())
    r['checks'] = dict(coverage_at_least_85=r['coverage']['v5'] >= 0.85,
                       ci_reaches_85=r['coverage_ci_v5'][1] >= 0.85,
                       width_at_most_1_6x_v3=r['width_ratio_v5_over_v3'] <= DEV_WIDTH_RATIO)
    Path(out_path).write_text(json.dumps(r, indent=1)+'\n')
    print(json.dumps(r['checks']))
    return r


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='action', required=True)
    f = sub.add_parser('fit')
    f.add_argument('test2_dir', type=Path)
    f.add_argument('perform_dir', type=Path)
    f.add_argument('--write', action='store_true')
    d = sub.add_parser('develop')
    d.add_argument('perform_dir', type=Path)
    d.add_argument('auricle', type=Path)
    d.add_argument('--out', type=Path, required=True)
    t = sub.add_parser('test')
    t.add_argument('windows', type=Path)
    t.add_argument('--mode', choices=tuple(range_v2.MODES), required=True)
    t.add_argument('--out', type=Path, required=True)
    a = p.parse_args(argv)
    if a.action == 'fit':
        fit(a.test2_dir, a.perform_dir, a.write)
    elif a.action == 'develop':
        a.out.write_text(json.dumps(develop(a.perform_dir, a.auricle), indent=1)+'\n')
    else:
        test(a.windows, a.mode, a.out)


if __name__ == '__main__':
    main()
