# SPDX-License-Identifier: GPL-3.0-or-later
"""Per-person coverage for Tests 1, 3, 4 and 5 (post hoc, descriptive).

    python benchmark/learned/posthoc_people.py test1   W60_VDBTEST_NPZ
    python benchmark/learned/posthoc_people.py auricle AURICLE_DIR      # w60_auricle_rest.npz
    python benchmark/learned/posthoc_people.py af      AF_DIR           # w60_af.npz, w60_non_af.npz
    python benchmark/learned/posthoc_people.py perform PERFORM_DIR      # w60_train_a.npz, w60_test_a.npz

Each run applies the frozen range and scoring of that test (v1 for Test 1, v3 for
Tests 3 to 5, spontaneous model) and stops unless it first reproduces the saved
summary exactly. It then adds rows per person and their quantiles to
benchmark/results/learned/people_posthoc.json. No range is refitted and no
verdict changes.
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
OUT = RES/'people_posthoc.json'
MIN_WINDOWS = 10


def table(err, width, rec):
    ids = np.unique(rec)
    cov = np.array([np.mean(err[rec == p] <= width[rec == p]) for p in ids])
    n = np.array([int((rec == p).sum()) for p in ids])
    hw = np.array([float(width[rec == p].mean()) for p in ids])
    mae = np.array([float(err[rec == p].mean()) for p in ids])
    return ids, cov, n, hw, mae


def describe(err, width, rec, note):
    ids, cov, n, hw, mae = table(err, width, rec)
    q = lambda p: float(np.percentile(cov, p))
    return dict(note=note, people=int(len(ids)), windows=int(len(err)),
                window_coverage=float(np.mean(err <= width)),
                quantiles=dict(p10=q(10), p25=q(25), p50=q(50), p75=q(75), p90=q(90)),
                min=float(cov.min()), share_at_least_50=float(np.mean(cov >= 0.5)),
                share_at_least_80=float(np.mean(cov >= 0.8)), share_at_least_90=float(np.mean(cov >= 0.9)),
                mean_of_people=float(cov.mean()),
                rows=[dict(person=str(i), windows=int(k), coverage=float(c), mean_half_width=h, centre_mae=m)
                      for i, k, c, h, m in zip(ids, n, cov, hw, mae)])


def require(name, got, want):
    if got != want:
        raise SystemExit(f'control failed: {name} = {got!r}, saved summary has {want!r}; nothing written')


def v3_group(paths, min_windows):
    import range_v3
    from breathlens_modulation.confidence import TreeEnsemble
    parts = [range_v3.load_windows(p) for p in paths]
    d = {k: np.concatenate([p[k] for p in parts]) for k in ('X', 'err', 'rec')}
    ens = TreeEnsemble(json.loads(range_v3.model_path('spontaneous').read_text()))
    w3 = ens.quantiles['0.9']*ens.scale(d['X'])
    err, rec = d['err'], d['rec']
    if min_windows:
        keep = np.isin(rec, [r for r in np.unique(rec) if (rec == r).sum() >= min_windows])
        err, rec, w3 = err[keep], rec[keep], w3[keep]
    return err, w3, rec


def test1(path):
    import confidence
    from breathlens_modulation.confidence import TreeEnsemble
    saved = json.loads((RES/'confidence_vitaldb_test_w60.json').read_text())['result']
    spec = json.loads(confidence.MODEL_PATH.read_text())
    require('model_sha256', hashlib.sha256(confidence.MODEL_PATH.read_bytes()).hexdigest(), saved['model_sha256'])
    data = confidence.load(path, 'vitaldb_test')
    w = spec['conformal_quantiles']['0.9']*TreeEnsemble(spec).scale(data['X'])
    err, rec = data['err'], data['rec']
    require('windows', int(len(err)), saved['windows'])
    require('records', int(len(np.unique(rec))), saved['records'])
    require('coverage', float(np.mean(err <= w)), saved['level_0.9']['learned']['coverage'])
    return {'test1_v1': describe(err, w, rec, 'Test 1, range v1 (hybrid centre), all scored cases; post hoc')}


def auricle(folder):
    saved = json.loads((RES/'auricle_summary.json').read_text())['range_v3']
    err, w, rec = v3_group([folder/'w60_auricle_rest.npz'], 0)
    require('windows', int(len(err)), saved['windows'])
    require('records', int(len(np.unique(rec))), saved['records'])
    require('coverage', float(np.mean(err <= w)), saved['level_0.9']['v3']['coverage'])
    return {'test3_v3': describe(err, w, rec, 'Test 3 (Auricle rest), range v3, spontaneous model; post hoc')}


def af(folder):
    saved = json.loads((RES/'af_summary.json').read_text())['modes']['spontaneous']
    out = {}
    for g, f in (('af', 'w60_af.npz'), ('non_af', 'w60_non_af.npz')):
        err, w, rec = v3_group([folder/f], MIN_WINDOWS)
        s = saved[g]
        require(f'{g} windows', int(len(err)), s['windows'])
        require(f'{g} people', int(len(np.unique(rec))), s['people'])
        require(f'{g} coverage', float(np.mean(err <= w)), s['v3_coverage'])
        d = describe(err, w, rec, f'Test 4 ({g}), range v3, spontaneous model; post hoc')
        require(f'{g} share 80', d['share_at_least_80'], s['v3_share_people_at_least_80'])
        out[f'test4_{g}_v3'] = d
    return out


def perform(folder):
    s = json.loads((RES/'perform_summary.json').read_text())['modes']['spontaneous']['pooled']
    err, w, rec = v3_group([folder/'w60_train_a.npz', folder/'w60_test_a.npz'], MIN_WINDOWS)
    require('windows', int(len(err)), s['windows'])
    require('people', int(len(np.unique(rec))), s['people'])
    require('coverage', float(np.mean(err <= w)), s['v3_coverage'])
    d = describe(err, w, rec, 'Test 5 (MIMIC PERform adults, pooled), range v3, spontaneous model; post hoc')
    require('share 80', d['share_at_least_80'], s['v3_share_people_at_least_80'])
    return {'test5_v3': d}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('test', choices=('test1', 'auricle', 'af', 'perform'))
    p.add_argument('path', type=Path)
    p.add_argument('--out', type=Path, default=OUT)
    a = p.parse_args(argv)
    new = dict(test1=test1, auricle=auricle, af=af, perform=perform)[a.test](a.path)
    out = json.loads(a.out.read_text()) if a.out.exists() else dict(
        note='Post hoc, descriptive per-person coverage; each block reproduced its saved summary exactly first.')
    out.update(new)
    a.out.write_text(json.dumps(out, indent=1)+'\n')
    for k, v in new.items():
        print(k, v['people'], 'median', round(v['quantiles']['p50'], 4), 'p10', round(v['quantiles']['p10'], 4),
              'share80', round(v['share_at_least_80'], 4))


if __name__ == '__main__':
    main()
