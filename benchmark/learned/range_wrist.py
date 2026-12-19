# SPDX-License-Identifier: GPL-3.0-or-later
"""Wrist range: a narrower 90% range for wrist PPG, developed on WESAD only
(PROTOCOL_RANGE_WRIST.md).

    python benchmark/learned/range_wrist.py dev out/wesad/w60_wesad.npz --write   # in Actions

Range v3 held on WESAD (91.8%) but at +-9.9 breaths/min. Two candidates, both
centred on the network estimate as in v3, are compared by leave-one-person-out
on WESAD (15 people), with nothing else seen:

* recal: v3's scale model, multiplier re-set by split conformal on wrist windows.
* refit: a new scale model with v3's inputs and settings, fitted on wrist
  windows (60% of the training people) and calibrated on the rest (40%).

For each held-out person the candidate is built from the other 14 only. The
winner is the narrower one whose pooled leave-one-person-out coverage is at
least 88%; if neither narrows v3 by at least 10% on WESAD, nothing is frozen.
The winner is then refitted on all 15 people and written to
range_wrist_spontaneous.json.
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

SEED = 20261218
LEVEL = '0.9'
MIN_COVERAGE = 0.88
MIN_NARROWING = 0.10
MODEL = range_v3.MODEL_DIR/'range_wrist_spontaneous.json'
DEV = range_v3.MODEL_DIR/'range_wrist_dev_wesad.json'


def v3_scale(X):
    from breathlens_modulation.confidence import TreeEnsemble
    ens = TreeEnsemble(json.loads(range_v3.model_path('spontaneous').read_text()))
    return ens.scale(X), float(ens.quantiles[LEVEL])


def build_recal(X, err, rec, seed=SEED):
    """v3 scale, multiplier from all given windows (split conformal over windows of these people)."""
    scale, _ = v3_scale(X)
    q = range_v2.conformal(err/scale, LEVEL)
    return dict(kind='recal', q=float(q))


def build_refit(X, err, rec, seed=SEED):
    """New scale model on 60% of the given people, multiplier from the other 40%."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    from breathlens_modulation.confidence import TreeEnsemble
    ids = np.unique(rec)
    cal_ids = set(np.random.default_rng(seed).choice(ids, int(round(range_v3.CAL_FRACTION*len(ids))),
                                                     replace=False))
    cal = np.isin(rec, list(cal_ids))
    model = HistGradientBoostingRegressor(**range_v3.PARAMS).fit(X[~cal], np.log(err[~cal]+range_v3.OFFSET))
    ens = TreeEnsemble(dict(range_v3.export(model, {}, {}), conformal_quantiles={}))
    q = range_v2.conformal(err[cal]/ens.scale(X[cal]), LEVEL)
    spec = range_v3.export(model, {LEVEL: float(q)}, dict(
        mode='spontaneous', protocol='benchmark/learned/PROTOCOL_RANGE_WRIST.md',
        fit_people=int(len(ids)-len(cal_ids)), calibration_people=len(cal_ids)))
    return dict(kind='refit', spec=spec)


def half_width(built, X):
    from breathlens_modulation.confidence import TreeEnsemble
    if built['kind'] == 'recal':
        return built['q']*v3_scale(X)[0]
    ens = TreeEnsemble(built['spec'])
    return ens.quantiles[LEVEL]*ens.scale(X)


def lopo(d, build):
    X, err, rec = d['X'], d['err'], d['rec']
    w = np.empty(len(err))
    for r in np.unique(rec):
        test = rec == r
        built = build(X[~test], err[~test], rec[~test])
        w[test] = half_width(built, X[test])
    return w


def dev(path, write):
    import perform_test as pt
    d = pt.load([path])
    err, rec = d['err'], d['rec']
    s3, q3 = v3_scale(d['X'])
    w3 = q3*s3
    out = dict(protocol='benchmark/learned/PROTOCOL_RANGE_WRIST.md', data='WESAD (dev only)',
               people=int(len(np.unique(rec))), windows=int(len(err)),
               v3=dict(coverage=float(np.mean(err <= w3)), mean_half_width=float(w3.mean())), candidates={})
    for name, build in (('recal', build_recal), ('refit', build_refit)):
        w = lopo(d, build)
        out['candidates'][name] = dict(
            lopo_coverage=float(np.mean(err <= w)), lopo_mean_half_width=float(w.mean()),
            width_ratio_vs_v3=float(w.mean()/w3.mean()),
            width_ratio_ci=pt._boot(rec, lambda i: float(w[i].mean()/w3[i].mean())))
    ok = {k: c for k, c in out['candidates'].items()
          if c['lopo_coverage'] >= MIN_COVERAGE and c['width_ratio_vs_v3'] <= 1-MIN_NARROWING}
    winner = min(ok, key=lambda k: ok[k]['lopo_mean_half_width']) if ok else None
    out['winner'] = winner
    if winner and write:
        built = (build_recal if winner == 'recal' else build_refit)(d['X'], err, rec)
        spec = built['spec'] if winner == 'refit' else dict(
            schema='breathlens.range_wrist.recal.v1', base='range_v3_spontaneous.json',
            conformal_quantiles={LEVEL: built['q']}, protocol='benchmark/learned/PROTOCOL_RANGE_WRIST.md')
        MODEL.write_text(json.dumps(spec)+'\n')
    if write:
        DEV.write_text(json.dumps(out, indent=1)+'\n')
    print(json.dumps(out, indent=1))
    return out


def load_model():
    """Half-width function of the frozen wrist range."""
    from breathlens_modulation.confidence import TreeEnsemble
    spec = json.loads(MODEL.read_text())
    if spec.get('schema') == 'breathlens.range_wrist.recal.v1':
        q = float(spec['conformal_quantiles'][LEVEL])
        return lambda X: q*v3_scale(X)[0]
    ens = TreeEnsemble(spec)
    return lambda X: ens.quantiles[LEVEL]*ens.scale(X)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='action', required=True)
    s = sub.add_parser('dev')
    s.add_argument('windows', type=Path)
    s.add_argument('--write', action='store_true')
    a = p.parse_args(argv)
    dev(a.windows, a.write)


if __name__ == '__main__':
    main()
