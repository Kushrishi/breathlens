# SPDX-License-Identifier: GPL-3.0-or-later
"""Irregular-rhythm guard for the reading range (PROTOCOL_MIMIC.md, "Irregular-rhythm guard").

    python benchmark/learned/af_guard.py fit TEST2_DIR PERFORM_DIR --write

The AF test (PROTOCOL_AF.md) showed range v3 under-covers when the heart rhythm
is irregular. The guard flags a window when the spread of its beat intervals is
high: ibi_cv, the standard deviation of the PPG beat-to-beat intervals divided
by their mean, already computed for every window (confidence.FEATURE_NAMES).
Normalised beat-interval dispersion is the core feature of PPG AF screening
(McManus et al. 2013, Heart Rhythm 10:315, doi:10.1016/j.hrthm.2012.12.001, used
RMSSD over the mean interval; ibi_cv is its standard-deviation form).

Fitted on seen data only, per breathing mode:
* threshold: the 95th percentile of ibi_cv over the second held-out test's
  windows of that mode (VitalDB, artifact of run 49427772061);
* widening multiplier (secondary arm): the split-conformal 90% quantile of
  error / v3 half-width over flagged MIMIC PERform AF-test windows (both groups,
  artifact of run 49661951112), so flagged windows get k times the v3 range.
Primary arm: flagged windows show no reading.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT/'src'))

IBI_CV = 9  # index of 'ibi_cv' in confidence.FEATURE_NAMES (checked in the tests)
PERCENTILE = 95
LEVEL = 0.9
MODES = {'spontaneous': 'spontaneous', 'ventilated': 'general'}   # mode -> test-2 stratum
SEGMENTS = ('middle', 'end')
SEED = 20261216
DRAWS = 4000
MODEL = ROOT/'benchmark'/'results'/'learned'/'af_guard.json'


def score(feats):
    """Guard score per window: ibi_cv (higher = more irregular)."""
    return np.asarray(feats, float)[:, IBI_CV]


def conformal_quantile(x, level=LEVEL):
    x = np.sort(np.asarray(x, float))
    k = int(np.ceil((len(x)+1)*level))
    return float(x[min(k, len(x))-1])


def v3_half_width(d, mode):
    import range_v3
    from breathlens_modulation.confidence import TreeEnsemble
    ens = TreeEnsemble(json.loads(range_v3.model_path(mode).read_text()))
    return ens.quantiles['0.9']*ens.scale(d['X'])


def person_boot(rec, fn, seed=SEED, draws=DRAWS):
    ids = np.unique(rec)
    index = {r: np.flatnonzero(rec == r) for r in ids}
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(draws):
        idx = np.concatenate([index[r] for r in rng.choice(ids, len(ids))])
        v = fn(idx)
        if np.isfinite(v):
            vals.append(v)
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))] if vals else None


def evaluate(err, w3, flag, rec, k):
    """Guarded outcomes for one group of windows."""
    shown = ~flag
    widened = np.where(flag, k*w3, w3)

    def cov_shown(i):
        s = shown[i]
        return float(np.mean(err[i][s] <= w3[i][s])) if s.any() else np.nan

    return dict(
        people=int(len(np.unique(rec))), windows=int(len(err)),
        withheld_share=float(np.mean(flag)),
        withheld_share_ci=person_boot(rec, lambda i: float(np.mean(flag[i]))),
        v3_coverage=float(np.mean(err <= w3)),
        coverage_shown=float(np.mean(err[shown] <= w3[shown])) if shown.any() else None,
        coverage_shown_ci=person_boot(rec, cov_shown),
        coverage_widened=float(np.mean(err <= widened)),
        coverage_widened_ci=person_boot(rec, lambda i: float(np.mean(err[i] <= widened[i]))),
        mean_half_width_widened=float(np.mean(widened)),
    )


def auroc(pos, neg):
    """Probability a positive window scores above a negative one (ties count half)."""
    from scipy.stats import rankdata
    x = np.concatenate([pos, neg])
    r = rankdata(x)[:len(pos)]
    return float((r.sum() - len(pos)*(len(pos)+1)/2)/(len(pos)*len(neg)))


def fit(test2_dir, perform_dir, write):
    import range_v3
    out = dict(protocol='benchmark/learned/PROTOCOL_MIMIC.md', feature='ibi_cv', percentile=PERCENTILE,
               level=LEVEL, modes={})
    af = range_v3.load_windows(Path(perform_dir)/'w60_af.npz')
    non = range_v3.load_windows(Path(perform_dir)/'w60_non_af.npz')
    for mode, stratum in MODES.items():
        dev = [range_v3.load_windows(Path(test2_dir)/f'w60_test2_{stratum}_{seg}.npz') for seg in SEGMENTS]
        s_dev = np.concatenate([score(d['feats']) for d in dev])
        threshold = float(np.percentile(s_dev, PERCENTILE))
        groups = {}
        for name, d in (('af', af), ('non_af', non)):
            w3 = v3_half_width(d, mode)
            groups[name] = (d['err'], w3, score(d['feats']) > threshold, d['rec'], score(d['feats']))
        ratios = np.concatenate([(e/w)[f] for e, w, f, _, _ in groups.values()])
        k = max(1.0, conformal_quantile(ratios)) if len(ratios) else 1.0
        out['modes'][mode] = dict(
            threshold=threshold, multiplier=k,
            development_windows=int(len(s_dev)), flagged_perform_windows=int(len(ratios)),
            perform={name: evaluate(e, w, f, r, k) for name, (e, w, f, r, _) in groups.items()},
            perform_auroc=auroc(groups['af'][4], groups['non_af'][4]),
        )
    if write:
        MODEL.write_text(json.dumps(out, indent=1, sort_keys=True)+'\n')
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='action', required=True)
    f = sub.add_parser('fit')
    f.add_argument('test2_dir', type=Path)
    f.add_argument('perform_dir', type=Path)
    f.add_argument('--write', action='store_true')
    a = p.parse_args(argv)
    print(json.dumps(fit(a.test2_dir, a.perform_dir, a.write), indent=1))


if __name__ == '__main__':
    main()
