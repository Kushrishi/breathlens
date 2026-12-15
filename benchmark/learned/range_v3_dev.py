# SPDX-License-Identifier: GPL-3.0-or-later
"""Development of range v3 on the second held-out test's windows (now seen data).

    python benchmark/learned/range_v3_dev.py TEST2_DIR --out dev.json

Compares, with five person-grouped folds inside each breathing mode:

* ``v2``: hybrid median centre, shipped scale model, per-mode multipliers;
* ``neural_v2scale``: neural centre, shipped scale;
* ``neural_newscale``: neural centre, a new scale model for |neural error| whose
  inputs add the disagreement between the neural and hybrid estimates and the
  spread of the six hybrid rates;
* ``blend_newscale``: centre = mean of neural and hybrid, new scale.

Inside each training fold, 60% of people fit the scale model and 40% calibrate
the multiplier. Reported per mode: 90% coverage, mean half-width and centre MAE
on the held-out people. Development only: nothing here is a test.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent/'src'))
import range_v2  # noqa: E402

PARAMS = dict(max_iter=300, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=100,
              l2_regularization=1.0, random_state=20261215)
OFFSET = 0.25
FOLDS = 5
SEED = 20261215


def load(test2_dir, stratum):
    model = range_v2._model()
    parts = []
    for seg in range_v2.SEGMENTS:
        d = np.load(Path(test2_dir)/f'w60_test2_{stratum}_{seg}.npz')
        hybrid = np.median(d['rates'], 1)
        ok = np.isfinite(d['neural'])
        parts.append(dict(ref=d['ref'][ok], hybrid=hybrid[ok], neural=d['neural'][ok],
                          rates=d['rates'][ok], feats=d['feats'][ok],
                          rec=np.asarray(d['record']).astype(str)[ok]))
        parts[-1]['scale'] = model.scale(parts[-1]['feats'])
    return range_v2.cat(parts)


def new_inputs(d):
    q75, q25 = np.percentile(d['rates'], [75, 25], axis=1)
    return np.column_stack([d['feats'], np.abs(d['neural']-d['hybrid']), q75-q25,
                            d['neural'], d['hybrid']])


def subset(d, m):
    return {k: v[m] for k, v in d.items()}


def run_mode(d):
    from sklearn.ensemble import HistGradientBoostingRegressor
    ids = np.unique(d['rec'])
    rng = np.random.default_rng(SEED)
    fold_of = dict(zip(rng.permutation(ids), np.arange(len(ids)) % FOLDS))
    fold = np.array([fold_of[r] for r in d['rec']])
    centres = dict(hybrid=d['hybrid'], neural=d['neural'], blend=(d['hybrid']+d['neural'])/2)
    designs = dict(v2=('hybrid', 'v2'), neural_v2scale=('neural', 'v2'),
                   neural_newscale=('neural', 'new'), blend_newscale=('blend', 'new'))
    cover = {k: np.zeros(len(fold), bool) for k in designs}
    width = {k: np.zeros(len(fold)) for k in designs}
    X = new_inputs(d)
    for f in range(FOLDS):
        test, train = fold == f, fold != f
        tr_ids = np.unique(d['rec'][train])
        cal_ids = set(np.random.default_rng(SEED+f).choice(tr_ids, int(round(0.4*len(tr_ids))), replace=False))
        cal = train & np.array([r in cal_ids for r in d['rec']])
        fit = train & ~cal
        for name, (c, s) in designs.items():
            err = np.abs(centres[c]-d['ref'])
            if s == 'v2':
                scale = d['scale']
            else:
                m = HistGradientBoostingRegressor(**PARAMS).fit(X[fit], np.log(err[fit]+OFFSET))
                scale = np.exp(m.predict(X))
            q = range_v2.conformal(err[cal]/scale[cal], '0.9')
            cover[name][test] = err[test] <= q*scale[test]
            width[name][test] = q*scale[test]
    out = dict(records=int(len(ids)), windows=int(len(fold)))
    for name, (c, _) in designs.items():
        err = np.abs(centres[c]-d['ref'])
        per_rec = [float(np.mean(err[d['rec'] == r])) for r in ids]
        out[name] = dict(coverage_90=float(cover[name].mean()), mean_half_width=float(width[name].mean()),
                         centre_mae_per_record_median=float(np.median(per_rec)),
                         coverage_ci=range_v2.record_bootstrap(d['rec'], lambda i, n=name: cover[n][i].mean()),
                         width_ci=range_v2.record_bootstrap(d['rec'], lambda i, n=name: width[n][i].mean()))
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('test2_dir', type=Path)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args(argv)
    result = {mode: run_mode(load(a.test2_dir, stratum)) for mode, stratum in range_v2.MODES.items()}
    a.out.write_text(json.dumps(result, indent=1)+'\n')
    print('RANGE_V3_DEV '+json.dumps(result))


if __name__ == '__main__':
    main()
