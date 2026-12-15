# SPDX-License-Identifier: GPL-3.0-or-later
"""Range v2: the learned range calibrated separately by breathing mode (PROTOCOL_RANGE_V2.md).

    python benchmark/learned/range_v2.py calibrate TEST2_DIR --write   # quantiles from test-2 windows
    python benchmark/learned/range_v2.py test WINDOWS.npz --mode spontaneous --out result.json

The signal-quality scale model is the shipped v1 tree ensemble, unchanged. Only
the conformal multipliers change: one set per breathing mode ("spontaneous",
"ventilated"), fitted on the second held-out test's windows, which are now seen
data. `test` scores a new, never-used set of windows with the frozen multipliers.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT/'src'))

LEVELS = ('0.8', '0.9', '0.95')
MODES = {'spontaneous': 'spontaneous', 'ventilated': 'general'}   # mode -> test-2 stratum
SEGMENTS = ('middle', 'end')
SEED = 20261216
MODEL_PATH = ROOT/'src'/'breathlens_modulation'/'assets'/'confidence_model.json'
CALIBRATION = ROOT/'benchmark'/'results'/'learned'/'range_v2_calibration.json'


def conformal(scores, level):
    """Split-conformal quantile with the finite-sample (n+1) correction (as v1)."""
    scores = np.sort(np.asarray(scores, dtype=float))
    n = len(scores)
    k = int(np.ceil((n+1)*float(level)))
    return float(scores[min(k, n)-1])


def _model():
    from breathlens_modulation.confidence import TreeEnsemble
    return TreeEnsemble(json.loads(MODEL_PATH.read_text()))


def windows(path, model=None):
    """Errors, scales, record ids and the neural error for one window file."""
    d = np.load(path)
    est = np.median(d['rates'], 1)
    ref = d['ref']
    model = model or _model()
    scale = model.scale(d['feats']) if len(ref) else np.zeros(0)
    nn = d['neural'] if 'neural' in d.files else np.full(len(ref), np.nan)
    return dict(err=np.abs(est-ref), scale=scale, rec=np.asarray(d['record']).astype(str),
                neural_err=np.abs(nn-ref))


def cat(parts):
    return {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}


def fit_mode(data):
    """Multipliers for the hybrid-centred range (primary) and the network-centred range
    (secondary, same scale), plus a constant range for the width comparison."""
    out = dict(windows=int(len(data['err'])), records=int(len(np.unique(data['rec']))))
    out['hybrid'] = {lv: conformal(data['err']/data['scale'], lv) for lv in LEVELS}
    out['constant'] = {lv: conformal(data['err'], lv) for lv in LEVELS}
    ok = np.isfinite(data['neural_err'])
    out['neural'] = {lv: conformal(data['neural_err'][ok]/data['scale'][ok], lv) for lv in LEVELS}
    out['neural_constant'] = {lv: conformal(data['neural_err'][ok], lv) for lv in LEVELS}
    return out


def record_bootstrap(rec, fn, draws=2000, seed=SEED):
    ids = np.unique(rec)
    index = {r: np.flatnonzero(rec == r) for r in ids}
    rng = np.random.default_rng(seed)
    vals = [fn(np.concatenate([index[r] for r in rng.choice(ids, len(ids))])) for _ in range(draws)]
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]


def evaluate(data, q):
    """Coverage and width of the frozen v2 range on windows of one mode."""
    err, scale, rec = data['err'], data['scale'], data['rec']
    nerr = data['neural_err']
    ok = np.isfinite(nerr)
    out = dict(windows=int(len(err)), records=int(len(np.unique(rec))))
    for lv in LEVELS:
        w = q['hybrid'][lv]*scale
        wc = np.full(len(err), q['constant'][lv])
        wn = q['neural'][lv]*scale
        out[f'level_{lv}'] = dict(
            hybrid=dict(coverage=float(np.mean(err <= w)), mean_half_width=float(w.mean()),
                        coverage_ci=record_bootstrap(rec, lambda i: np.mean(err[i] <= w[i]))),
            constant=dict(coverage=float(np.mean(err <= wc)), mean_half_width=float(wc.mean())),
            width_ratio=float(w.mean()/wc.mean()),
            width_ratio_ci=record_bootstrap(rec, lambda i: w[i].mean()/wc[i].mean()),
            neural=dict(coverage=float(np.mean(nerr[ok] <= wn[ok])) if ok.any() else None,
                        mean_half_width=float(wn[ok].mean()) if ok.any() else None))
    return out


def checks(result):
    """The pre-set tests of PROTOCOL_RANGE_V2.md, 90% level."""
    lv = result['level_0.9']
    return dict(coverage_at_least_85=lv['hybrid']['coverage'] >= 0.85,
                coverage_ci_reaches_90=lv['hybrid']['coverage_ci'][1] >= 0.90,
                width_ratio_below_1=lv['width_ratio_ci'][1] < 1)


def calibrate(test2_dir, write):
    model = _model()
    out = dict(protocol='benchmark/learned/PROTOCOL_RANGE_V2.md',
               confidence_model_sha256=hashlib.sha256(MODEL_PATH.read_bytes()).hexdigest(),
               source='second held-out test windows (PROTOCOL_TEST2.md), middle and end segments',
               modes={}, development_check={})
    for mode, stratum in MODES.items():
        parts = [windows(Path(test2_dir)/f'w60_test2_{stratum}_{seg}.npz', model) for seg in SEGMENTS]
        data = cat(parts)
        out['modes'][mode] = fit_mode(data)
        # Development check only: fit on half the records, score the other half.
        ids = np.unique(data['rec'])
        half = set(np.random.default_rng(SEED).choice(ids, len(ids)//2, replace=False))
        a = np.array([r in half for r in data['rec']])
        fitted = fit_mode({k: v[a] for k, v in data.items()})
        out['development_check'][mode] = evaluate({k: v[~a] for k, v in data.items()}, fitted)
    text = json.dumps(out, indent=1)+'\n'
    if write:
        CALIBRATION.write_text(text)
    for mode, q in out['modes'].items():
        dev = out['development_check'][mode]['level_0.9']['hybrid']['coverage']
        print(f"{mode}: {q['records']} records, q90 {q['hybrid']['0.9']:.3f}, split-half coverage {dev:.3f}")
    return out


def test(path, mode, out_path):
    spec = json.loads(CALIBRATION.read_text())
    result = dict(protocol='benchmark/learned/PROTOCOL_RANGE_V2.md', mode=mode,
                  windows_file=str(path),
                  calibration_sha256=hashlib.sha256(CALIBRATION.read_bytes()).hexdigest())
    result.update(evaluate(windows(path), spec['modes'][mode]))
    result['checks'] = checks(result)
    Path(out_path).write_text(json.dumps(result, indent=1)+'\n')
    print(json.dumps(result['checks']))
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='action', required=True)
    c = sub.add_parser('calibrate')
    c.add_argument('test2_dir', type=Path)
    c.add_argument('--write', action='store_true')
    t = sub.add_parser('test')
    t.add_argument('windows', type=Path)
    t.add_argument('--mode', choices=tuple(MODES), required=True)
    t.add_argument('--out', type=Path, required=True)
    a = p.parse_args(argv)
    if a.action == 'calibrate':
        calibrate(a.test2_dir, a.write)
    else:
        test(a.windows, a.mode, a.out)


if __name__ == '__main__':
    main()
