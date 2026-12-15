# SPDX-License-Identifier: GPL-3.0-or-later
"""Range v4: the v3 range with a person-level multiplier (PROTOCOL_RANGE_V4.md).

    python benchmark/learned/range_v4.py fit TEST2_DIR --write          # in Actions (saved windows)
    python benchmark/learned/range_v4.py develop TEST2_DIR --out dev.json
    python benchmark/learned/range_v4.py test WINDOWS.npz --mode spontaneous --out result.json

Range v3 covers 90% of windows overall, but coverage is uneven between people:
on the second held-out test, many spontaneous-breathing patients had their own
coverage under 80%. A window-level guarantee cannot fix that, because windows
of one person are not independent draws. Version 4 keeps the v3 centre and
scale model and changes only the multiplier, calibrating it over people instead
of windows (the hierarchical setting of Lee, Barber and Willett 2023, arXiv
2306.06342, where groups, not observations, are exchangeable):

* windows are put in three signal-quality bins by the v3 scale (tercile edges
  from the calibration windows), inside each breathing mode;
* for each calibration person with at least MIN_WINDOWS windows in a bin,
  m = the smallest multiplier that covers at least 80% of that person's windows
  in the bin;
* the bin's multiplier is the split-conformal 80% quantile of m over people.

If people are exchangeable, a new person with at least MIN_WINDOWS windows in a
bin has at least an 80% chance that their own coverage in that bin is 80% or
more. The cost is width, which the protocol caps against v3.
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

PERSON_COVERAGE = 0.80     # each person's own coverage target
PEOPLE_LEVEL = 0.80        # share of people meant to reach it
BINS = 3
MIN_WINDOWS = 10
MIN_PEOPLE = 10
FOLDS = 5
SEED = 20261216
MODEL_DIR = ROOT/'benchmark'/'results'/'learned'
PROTOCOL = 'benchmark/learned/PROTOCOL_RANGE_V4.md'


def model_path(mode):
    return MODEL_DIR/f'range_v4_{mode}.json'


def person_multiplier(scores):
    """Smallest m with mean(scores <= m) >= PERSON_COVERAGE."""
    s = np.sort(np.asarray(scores, float))
    k = int(np.ceil(PERSON_COVERAGE*len(s)))
    return float(s[k-1])


def bin_of(scale, edges):
    return np.searchsorted(np.asarray(edges, float), scale, side='right')


def calibrate(score, scale, rec):
    """Bin edges and one multiplier per bin from calibration windows."""
    edges = [float(v) for v in np.quantile(scale, np.arange(1, BINS)/BINS)]
    b = bin_of(scale, edges)
    whole = [person_multiplier(score[rec == p]) for p in np.unique(rec) if (rec == p).sum() >= MIN_WINDOWS]
    fallback = range_v2.conformal(whole, PEOPLE_LEVEL)
    mult, people = [], []
    for k in range(BINS):
        m = [person_multiplier(score[(b == k) & (rec == p)]) for p in np.unique(rec[b == k])
             if ((b == k) & (rec == p)).sum() >= MIN_WINDOWS]
        people.append(len(m))
        mult.append(range_v2.conformal(m, PEOPLE_LEVEL) if len(m) >= MIN_PEOPLE else fallback)
    return dict(edges=edges, multipliers=[float(v) for v in mult], people_per_bin=people,
                whole_person_multiplier=float(fallback))


def half_width(spec, scale):
    return np.asarray(spec['multipliers'])[bin_of(scale, spec['edges'])]*scale


def person_table(err, width, rec):
    ids = np.unique(rec)
    cov = np.array([np.mean(err[rec == p] <= width[rec == p]) for p in ids])
    n = np.array([(rec == p).sum() for p in ids])
    return ids, cov, n


def summary(err, w4, w3, rec):
    """Share of people at 80% or more (people with MIN_WINDOWS or more), widths, bootstraps."""
    ids, cov4, n = person_table(err, w4, rec)
    _, cov3, _ = person_table(err, w3, rec)
    keep = n >= MIN_WINDOWS
    ids, cov4, cov3 = ids[keep], cov4[keep], cov3[keep]
    rng = np.random.default_rng(SEED)
    draws = [rng.integers(0, len(ids), len(ids)) for _ in range(2000)]
    mask = np.isin(rec, ids)

    def ci(values):
        return [float(np.percentile(values, 2.5)), float(np.percentile(values, 97.5))]

    return dict(
        people=int(len(ids)), windows=int(mask.sum()),
        share_people_at_least_80=dict(
            v4=float(np.mean(cov4 >= PERSON_COVERAGE)), v3=float(np.mean(cov3 >= PERSON_COVERAGE)),
            v4_ci=ci([np.mean(cov4[i] >= PERSON_COVERAGE) for i in draws])),
        median_person_coverage=dict(v4=float(np.median(cov4)), v3=float(np.median(cov3))),
        window_coverage=dict(v4=float(np.mean(err[mask] <= w4[mask])), v3=float(np.mean(err[mask] <= w3[mask]))),
        mean_half_width=dict(v4=float(w4[mask].mean()), v3=float(w3[mask].mean())),
        width_ratio_v4_over_v3=float(w4[mask].mean()/w3[mask].mean()),
        width_ratio_ci=range_v2.record_bootstrap(rec[mask], lambda i: w4[mask][i].mean()/w3[mask][i].mean()))


def _scored(windows, mode):
    from breathlens_modulation.confidence import TreeEnsemble
    ens = TreeEnsemble(json.loads(range_v3.model_path(mode).read_text()))
    scale = ens.scale(windows['X'])
    return windows['err']/scale, scale, ens.quantiles['0.9']*scale


def _calibration_windows(test2_dir, mode):
    """The v3 calibration people's windows (v3's own split, not used to fit its scale model)."""
    stratum = range_v2.MODES[mode]
    parts = [range_v3.load_windows(Path(test2_dir)/f'w60_test2_{stratum}_{seg}.npz') for seg in range_v2.SEGMENTS]
    data = {k: np.concatenate([p[k] for p in parts]) for k in ('X', 'err', 'rec')}
    ids = np.unique(data['rec'])
    cal_ids = set(np.random.default_rng(range_v3.SEED).choice(
        ids, int(round(range_v3.CAL_FRACTION*len(ids))), replace=False))
    cal = np.array([r in cal_ids for r in data['rec']])
    return {k: v[cal] for k, v in data.items()}


def fit(test2_dir, write):
    out = {}
    for mode in range_v2.MODES:
        d = _calibration_windows(test2_dir, mode)
        score, scale, _ = _scored(d, mode)
        spec = calibrate(score, scale, d['rec'])
        spec.update(mode=mode, protocol=PROTOCOL, scale_model=f'range_v3_{mode}.json',
                    scale_model_sha256=hashlib.sha256(range_v3.model_path(mode).read_bytes()).hexdigest(),
                    calibration_people=int(len(np.unique(d['rec']))), calibration_windows=int(len(score)),
                    person_coverage=PERSON_COVERAGE, people_level=PEOPLE_LEVEL)
        out[mode] = spec
        if write:
            model_path(mode).write_text(json.dumps(spec, indent=1)+'\n')
        print(mode, spec['multipliers'], spec['people_per_bin'])
    return out


def develop(test2_dir):
    """Five-fold cross-fit over the v3 calibration people: each fold's people are scored
    with multipliers calibrated on the other four folds."""
    out = dict(protocol=PROTOCOL, folds=FOLDS)
    for mode in range_v2.MODES:
        d = _calibration_windows(test2_dir, mode)
        score, scale, w3 = _scored(d, mode)
        ids = np.unique(d['rec'])
        fold = dict(zip(np.random.default_rng(SEED).permutation(ids), np.arange(len(ids)) % FOLDS))
        f = np.array([fold[r] for r in d['rec']])
        w4 = np.zeros(len(score))
        for k in range(FOLDS):
            spec = calibrate(score[f != k], scale[f != k], d['rec'][f != k])
            w4[f == k] = half_width(spec, scale[f == k])
        out[mode] = summary(d['err'], w4, w3, d['rec'])
    return out


def test(path, mode, out_path):
    spec = json.loads(model_path(mode).read_text())
    d = range_v3.load_windows(path)
    _, scale, w3 = _scored(d, mode)
    w4 = half_width(spec, scale)
    result = dict(protocol=PROTOCOL, mode=mode, windows_file=str(path),
                  model_sha256=hashlib.sha256(model_path(mode).read_bytes()).hexdigest(),
                  **summary(d['err'], w4, w3, d['rec']))
    s = result['share_people_at_least_80']
    result['checks'] = dict(share_at_least_75=s['v4'] >= 0.75, share_ci_reaches_80=s['v4_ci'][1] >= 0.80,
                            width_at_most_1_6x_v3=result['width_ratio_ci'][1] <= 1.6)
    Path(out_path).write_text(json.dumps(result, indent=1)+'\n')
    print(json.dumps(result['checks']))
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='action', required=True)
    f = sub.add_parser('fit')
    f.add_argument('test2_dir', type=Path)
    f.add_argument('--write', action='store_true')
    d = sub.add_parser('develop')
    d.add_argument('test2_dir', type=Path)
    d.add_argument('--out', type=Path, required=True)
    t = sub.add_parser('test')
    t.add_argument('windows', type=Path)
    t.add_argument('--mode', choices=tuple(range_v2.MODES), required=True)
    t.add_argument('--out', type=Path, required=True)
    a = p.parse_args(argv)
    if a.action == 'fit':
        fit(a.test2_dir, a.write)
    elif a.action == 'develop':
        a.out.write_text(json.dumps(develop(a.test2_dir), indent=1)+'\n')
    else:
        test(a.windows, a.mode, a.out)


if __name__ == '__main__':
    main()
