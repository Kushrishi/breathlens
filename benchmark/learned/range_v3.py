# SPDX-License-Identifier: GPL-3.0-or-later
"""Range v3: centred on the neural estimate, with a scale model for its error
(PROTOCOL_RANGE_V3.md).

    python benchmark/learned/range_v3.py fit TEST2_DIR --write      # in Actions (saved windows)
    python benchmark/learned/range_v3.py test WINDOWS.npz --mode spontaneous --out result.json

Version 2 centres the range on the hybrid median and scales it with the shipped
signal-quality model, which was trained for hybrid errors. Version 3 centres it
on the neural network's estimate, which had the smaller error in both breathing
modes, and fits a scale model for the neural error. Its inputs are the 30
signal-quality features plus four: how far the neural and hybrid estimates
disagree, the spread (IQR) of the six hybrid rates, and the two estimates.
One model and one multiplier per breathing mode, fitted only on the second
held-out test's windows (seen data): 60% of people fit the model, the other 40%
set the conformal multiplier.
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

PARAMS = dict(max_iter=300, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=100,
              l2_regularization=1.0, random_state=20261215)
OFFSET = 0.25
SEED = 20261215
CAL_FRACTION = 0.4
LEVELS = range_v2.LEVELS
EXTRA = ['neural_hybrid_disagreement', 'hybrid_rate_iqr', 'neural_rate', 'hybrid_rate']
MODEL_DIR = ROOT/'benchmark'/'results'/'learned'


def model_path(mode):
    return MODEL_DIR/f'range_v3_{mode}.json'


def person(record):
    return str(record).split('@')[0]


def inputs(feats, rates, neural):
    hybrid = np.median(rates, 1)
    q75, q25 = np.percentile(rates, [75, 25], axis=1)
    return np.column_stack([feats, np.abs(neural-hybrid), q75-q25, neural, hybrid])


def load_windows(path):
    d = np.load(path)
    ok = np.isfinite(d['neural'])
    return dict(X=inputs(d['feats'][ok], d['rates'][ok], d['neural'][ok]),
                err=np.abs(d['neural'][ok]-d['ref'][ok]),
                hybrid_err=np.abs(np.median(d['rates'][ok], 1)-d['ref'][ok]),
                feats=d['feats'][ok],
                rec=np.array([person(r) for r in np.asarray(d['record'])[ok]]),
                excluded_no_neural=int((~ok).sum()))


def export(model, quantiles, meta):
    from breathlens_modulation.confidence import FEATURE_NAMES
    trees = []
    for stage in model._predictors:
        nodes = stage[0].nodes
        trees.append([[-1 if n['is_leaf'] else int(n['feature_idx']), float(n['num_threshold']),
                       int(n['left']), int(n['right']), float(n['value']), int(n['missing_go_to_left'])]
                      for n in nodes])
    return dict(schema='breathlens.confidence.v1', target=f'log(|neural error| + {OFFSET})',
                baseline=float(np.ravel(model._baseline_prediction)[0]), trees=trees,
                feature_names=list(FEATURE_NAMES)+EXTRA, conformal_quantiles=quantiles, **meta)


def fit(test2_dir, write):
    from sklearn.ensemble import HistGradientBoostingRegressor
    from breathlens_modulation.confidence import TreeEnsemble
    out = {}
    for mode, stratum in range_v2.MODES.items():
        parts = []
        for seg in range_v2.SEGMENTS:
            parts.append(load_windows(Path(test2_dir)/f'w60_test2_{stratum}_{seg}.npz'))
        data = {k: np.concatenate([p[k] for p in parts]) for k in ('X', 'err', 'rec')}
        ids = np.unique(data['rec'])
        cal_ids = set(np.random.default_rng(SEED).choice(ids, int(round(CAL_FRACTION*len(ids))), replace=False))
        cal = np.array([r in cal_ids for r in data['rec']])
        model = HistGradientBoostingRegressor(**PARAMS).fit(data['X'][~cal], np.log(data['err'][~cal]+OFFSET))
        spec = export(model, {}, {})
        ens = TreeEnsemble(dict(spec, conformal_quantiles={}))
        scale = ens.scale(data['X'][cal])
        if not np.allclose(ens.raw(data['X'][cal][:200]), model.predict(data['X'][cal][:200]), atol=1e-6):
            raise RuntimeError('exported model does not match the fitted model')
        q = {lv: range_v2.conformal(data['err'][cal]/scale, lv) for lv in LEVELS}
        spec = export(model, q, dict(mode=mode, protocol='benchmark/learned/PROTOCOL_RANGE_V3.md',
                                     fit_people=int(len(ids)-len(cal_ids)), calibration_people=len(cal_ids),
                                     fit_windows=int((~cal).sum()), calibration_windows=int(cal.sum())))
        out[mode] = spec
        if write:
            model_path(mode).write_text(json.dumps(spec)+'\n')
        print(f"{mode}: q90 {q['0.9']:.3f}, {len(cal_ids)} calibration people")
    return out


def test(path, mode, out_path):
    from breathlens_modulation.confidence import TreeEnsemble
    spec = json.loads(model_path(mode).read_text())
    ens = TreeEnsemble(spec)
    d = load_windows(path)
    v2 = json.loads(range_v2.CALIBRATION.read_text())['modes'][mode]
    scale_v2 = range_v2._model().scale(d['feats'])
    scale = ens.scale(d['X'])
    rec, err, herr = d['rec'], d['err'], d['hybrid_err']
    result = dict(protocol='benchmark/learned/PROTOCOL_RANGE_V3.md', mode=mode, windows_file=str(path),
                  model_sha256=hashlib.sha256(model_path(mode).read_bytes()).hexdigest(),
                  windows=int(len(err)), records=int(len(np.unique(rec))),
                  excluded_no_neural=d['excluded_no_neural'])
    for lv in LEVELS:
        w3 = ens.quantiles[lv]*scale
        w2 = v2['hybrid'][lv]*scale_v2
        result[f'level_{lv}'] = dict(
            v3=dict(coverage=float(np.mean(err <= w3)), mean_half_width=float(w3.mean()),
                    coverage_ci=range_v2.record_bootstrap(rec, lambda i: np.mean(err[i] <= w3[i]))),
            v2_same_windows=dict(coverage=float(np.mean(herr <= w2)), mean_half_width=float(w2.mean())),
            width_ratio_v3_over_v2=float(w3.mean()/w2.mean()),
            width_ratio_ci=range_v2.record_bootstrap(rec, lambda i: w3[i].mean()/w2[i].mean()))
    lv = result['level_0.9']
    result['checks'] = dict(coverage_at_least_85=lv['v3']['coverage'] >= 0.85,
                            coverage_ci_reaches_90=lv['v3']['coverage_ci'][1] >= 0.90,
                            narrower_than_v2=lv['width_ratio_ci'][1] < 1)
    Path(out_path).write_text(json.dumps(result, indent=1)+'\n')
    print(json.dumps(result['checks']))
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='action', required=True)
    f = sub.add_parser('fit')
    f.add_argument('test2_dir', type=Path)
    f.add_argument('--write', action='store_true')
    t = sub.add_parser('test')
    t.add_argument('windows', type=Path)
    t.add_argument('--mode', choices=tuple(range_v2.MODES), required=True)
    t.add_argument('--out', type=Path, required=True)
    a = p.parse_args(argv)
    if a.action == 'fit':
        fit(a.test2_dir, a.write)
    else:
        test(a.windows, a.mode, a.out)


if __name__ == '__main__':
    main()
