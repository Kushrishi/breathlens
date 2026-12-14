# SPDX-License-Identifier: GPL-3.0-or-later
"""Train, export and evaluate the learned confidence range (see PROTOCOL.md).

    python benchmark/learned/confidence.py train  FEATURES_DIR      # writes the shipped model JSON
    python benchmark/learned/confidence.py lodo   FEATURES_DIR      # leave-one-dataset-out check
    python benchmark/learned/confidence.py test   FEATURES_DIR/w60_vdbtest.npz --out results.json

FEATURES_DIR holds w60_capnobase.npz, w60_bidmc.npz and w60_vdbdev.npz from extract.py.
Requires scikit-learn for training only; the shipped model is evaluated with NumPy.
"""
import argparse
import json
import platform
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
from breathlens_modulation.confidence import FEATURE_NAMES, TreeEnsemble  # noqa: E402

TRAIN_SETS = ('capnobase', 'bidmc', 'vdbdev')
OFFSET = 0.5            # target is log(|error| + OFFSET)
CAL_FRACTION = 0.25     # share of records held out of fitting for conformal calibration
SEED = 20261214
LEVELS = ('0.8', '0.9', '0.95')
PARAMS = dict(loss='quantile', quantile=0.5, max_iter=300, learning_rate=0.05, max_leaf_nodes=15,
              min_samples_leaf=50, random_state=0)
MODEL_PATH = ROOT/'src'/'breathlens_modulation'/'assets'/'confidence_model.json'


def load(path, name=None):
    d = np.load(path)
    name = name or str(d['dataset'])
    est = np.median(d['rates'], 1)
    return dict(X=d['feats'], ref=d['ref'], est=est, err=np.abs(est-d['ref']),
                rec=np.array([f'{name}:{r}' for r in d['record']]), sd=d['rates'].std(1, ddof=1))


def cat(parts):
    return {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}


def split_records(rec, fraction, seed):
    ids = np.unique(rec)
    rng = np.random.default_rng(seed)
    cal = set(rng.choice(ids, int(round(len(ids)*fraction)), replace=False))
    return np.array([r in cal for r in rec])


def fit(data):
    from sklearn.ensemble import HistGradientBoostingRegressor
    model = HistGradientBoostingRegressor(**PARAMS)
    model.fit(data['X'], np.log(data['err']+OFFSET))
    return model


def conformal(scores, level):
    """Split-conformal quantile with the finite-sample (n+1) correction."""
    n = len(scores)
    k = int(np.ceil((n+1)*float(level)))
    return float(np.sort(scores)[min(k, n)-1])


def export(model, quantiles, meta):
    trees = []
    for stage in model._predictors:
        nodes = stage[0].nodes
        trees.append([[-1 if n['is_leaf'] else int(n['feature_idx']), float(n['num_threshold']),
                       int(n['left']), int(n['right']), float(n['value']), int(n['missing_go_to_left'])]
                      for n in nodes])
    return dict(schema='breathlens.confidence.v1', target=f'log(|hybrid error| + {OFFSET})',
                baseline=float(np.ravel(model._baseline_prediction)[0]), trees=trees,
                feature_names=FEATURE_NAMES, conformal_quantiles=quantiles, **meta)


def train_calibrated(parts):
    data = cat(parts)
    cal = split_records(data['rec'], CAL_FRACTION, SEED)
    fitset = {k: v[~cal] for k, v in data.items()}
    calset = {k: v[cal] for k, v in data.items()}
    model = fit(fitset)
    s_cal = np.exp(model.predict(calset['X']))
    q = {lv: conformal(calset['err']/s_cal, lv) for lv in LEVELS}
    q_const = {lv: conformal(calset['err'], lv) for lv in LEVELS}
    q_sd = {lv: conformal(calset['err']/(calset['sd']+OFFSET), lv) for lv in LEVELS}
    counts = dict(fit_windows=int((~cal).sum()), calibration_windows=int(cal.sum()),
                  fit_records=len(np.unique(fitset['rec'])), calibration_records=len(np.unique(calset['rec'])))
    return model, q, q_const, q_sd, counts


def record_bootstrap(rec, fn, draws=2000, seed=SEED):
    ids = np.unique(rec)
    index = {r: np.flatnonzero(rec == r) for r in ids}
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(draws):
        pick = rng.choice(ids, len(ids))
        out.append(fn(np.concatenate([index[r] for r in pick])))
    return [float(np.percentile(out, 2.5)), float(np.percentile(out, 97.5))]


def evaluate(scale, data, q, q_const, q_sd):
    err, rec = data['err'], data['rec']
    sd_scale = data['sd']+OFFSET
    out = dict(windows=int(len(err)), records=int(len(np.unique(rec))), mae_all=float(err.mean()))
    for lv in LEVELS:
        w, wc, ws = q[lv]*scale, np.full(len(err), q_const[lv]), q_sd[lv]*sd_scale
        out[f'level_{lv}'] = dict(
            learned=dict(coverage=float(np.mean(err <= w)), mean_half_width=float(w.mean()),
                         coverage_ci=record_bootstrap(rec, lambda i: np.mean(err[i] <= w[i]))),
            constant=dict(coverage=float(np.mean(err <= wc)), mean_half_width=float(wc.mean())),
            spread=dict(coverage=float(np.mean(err <= ws)), mean_half_width=float(ws.mean())),
            width_ratio_learned_to_constant=float(w.mean()/wc.mean()),
            width_ratio_ci=record_bootstrap(rec, lambda i: w[i].mean()/wc[i].mean()),
        )

    def kept_mae(score, i, frac):
        o = i[np.argsort(score[i], kind='stable')][:max(1, int(len(i)*frac))]
        return err[o].mean()
    allidx = np.arange(len(err))
    for frac in (0.5, 0.8):
        out[f'keep_{frac}'] = dict(
            learned_mae=float(kept_mae(scale, allidx, frac)), spread_mae=float(kept_mae(sd_scale, allidx, frac)),
            difference_ci=record_bootstrap(rec, lambda i: kept_mae(scale, i, frac)-kept_mae(sd_scale, i, frac)))
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('action', choices=('train', 'lodo', 'test'))
    p.add_argument('path', type=Path)
    p.add_argument('--features', type=Path, help='FEATURES_DIR for test (to retrain baselines identically)')
    p.add_argument('--out', type=Path)
    p.add_argument('--window', type=int, default=60, choices=(60, 64),
                   help='64 trains the secondary variant for 64 s windows (benchmark/learned/confidence_model_w64.json)')
    a = p.parse_args(argv)
    prefix = 'w60_' if a.window == 60 else ''
    model_path = MODEL_PATH if a.window == 60 else HERE/'confidence_model_w64.json'
    import sklearn
    env = dict(python=platform.python_version(), numpy=np.__version__, sklearn=sklearn.__version__)
    if a.action == 'lodo':
        parts = {n: load(a.path/f'{prefix}{n}.npz', n) for n in TRAIN_SETS}
        result = {}
        for test in TRAIN_SETS:
            model, q, qc, qs, counts = train_calibrated([parts[n] for n in TRAIN_SETS if n != test])
            result[test] = evaluate(np.exp(model.predict(parts[test]['X'])), parts[test], q, qc, qs)
            r = result[test]
            print(f"{test}: cover90 {r['level_0.9']['learned']['coverage']:.3f} width ratio "
                  f"{r['level_0.9']['width_ratio_learned_to_constant']:.2f} keep50 learned "
                  f"{r['keep_0.5']['learned_mae']:.2f} vs spread {r['keep_0.5']['spread_mae']:.2f}")
    elif a.action == 'train':
        parts = [load(a.path/f'{prefix}{n}.npz', n) for n in TRAIN_SETS]
        model, q, qc, qs, counts = train_calibrated(parts)
        spec = export(model, q, dict(constant_quantiles=qc, spread_quantiles=qs, offset=OFFSET,
                                     training=dict(datasets=list(TRAIN_SETS), window_seconds=a.window, **counts),
                                     params={k: v for k, v in PARAMS.items()}, environment=env))
        check = TreeEnsemble(spec)
        X = cat(parts)['X'][:500]
        assert np.allclose(check.raw(X), model.predict(X), atol=1e-9), 'export mismatch'
        model_path.write_text(json.dumps(spec, separators=(',', ':'))+'\n')
        print(model_path, len(spec['trees']), 'trees', q)
        return
    else:
        spec = json.loads(model_path.read_text())
        model = TreeEnsemble(spec)
        data = load(a.path, 'vitaldb_test')
        result = dict(model_sha256=__import__('hashlib').sha256(model_path.read_bytes()).hexdigest(),
                      **evaluate(model.scale(data['X']), data, spec['conformal_quantiles'],
                                 spec['constant_quantiles'], spec['spread_quantiles']))
        print(json.dumps(result, indent=1))
    if a.out:
        a.out.write_text(json.dumps(dict(environment=env, result=result), indent=1)+'\n')


if __name__ == '__main__':
    main()
