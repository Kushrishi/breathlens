# SPDX-License-Identifier: GPL-3.0-or-later
"""Why the chest range is so wide (PROTOCOL_RANGE_PEOPLE.md). Development data only.

    python benchmark/learned/range_people.py out/w60c_wesad.npz out/w60c_dalia.npz --out out/range_people.json
"""
import argparse
import json
from pathlib import Path

import numpy as np

import chest_motion as cm
import range_v3
import wrist_motion as wm

ENOUGH = 0.40


def scale_model(Z, err):
    from sklearn.ensemble import HistGradientBoostingRegressor
    return HistGradientBoostingRegressor(**range_v3.PARAMS).fit(Z, np.log(err+range_v3.OFFSET))


def cross_scales(Z, err, rec, folds=5):
    """Scale of every window from a model that never saw that person."""
    ids = np.random.default_rng(wm.SEED).permutation(np.unique(rec))
    out = np.empty(len(err))
    for part in np.array_split(ids, folds):
        held = np.isin(rec, part)
        out[held] = np.exp(scale_model(Z[~held], err[~held]).predict(Z[held]))
    return out


def multipliers(err, scale, rec, lv, exact=False):
    """One 90% multiplier per movement level, every person weighted equally."""
    level = float(wm.LEVEL)
    out = []
    for k in range(3):
        s = lv == k
        # The ceiling asks for 90% itself, without the finite-sample step.
        q = level/(1+1/len(np.unique(rec[s]))) if exact and s.any() else level
        out.append(wm.person_weighted_quantile(err[s]/scale[s], rec[s], q) if s.any() else np.inf)
    return np.array(out)


def summary(err, hw, mult):
    ans = hw <= cm.CAP
    return dict(multipliers=[float(m) for m in mult], answered_share=float(ans.mean()),
                coverage_all=float((err <= hw).mean()), median_half_width=float(np.median(hw)),
                coverage_answered=float((err <= hw)[ans].mean()) if ans.any() else None)


def compare(src, dst, est_src, est_dst, edges):
    e_s, e_d = np.abs(est_src-src['ref']), np.abs(est_dst-dst['ref'])
    X_s = range_v3.inputs(src['feats'], src['rates'], est_src)
    X_d = range_v3.inputs(dst['feats'], dst['rates'], est_dst)
    lv_s, lv_d = wm.level_of(src['M'], edges), wm.level_of(dst['M'], edges)
    out = {}
    spec = wm.build(X_s, src['M'], e_s, src['rec'], edges, seed=wm.SEED)
    unit = wm.apply(dict(spec, multipliers=[1.0]*3, cap=cm.CAP), X_d, dst['M'])[0]
    m = np.array([np.inf if v is None else v for v in spec['multipliers']])
    out['six_people'] = summary(e_d, m[lv_d]*unit, m)
    m = multipliers(e_d, unit, dst['rec'], lv_d, exact=True)
    out['ceiling'] = summary(e_d, m[lv_d]*unit, m)
    Z_s, Z_d = np.column_stack([X_s, src['M']]), np.column_stack([X_d, dst['M']])
    m = multipliers(e_s, cross_scales(Z_s, e_s, src['rec']), src['rec'], lv_s)
    full = np.exp(scale_model(Z_s, e_s).predict(Z_d))
    out['all_people'] = summary(e_d, m[lv_d]*full, m)
    one = np.ones(len(e_d))
    m = multipliers(e_d, one, dst['rec'], lv_d, exact=True)
    out['no_scale_ceiling'] = summary(e_d, m[lv_d]*one, m)
    return out


def reading(res):
    """The rule fixed in the protocol."""
    enough = {d: all(r['ceiling']['answered_share'] >= ENOUGH for r in res[d].values()) for d in ('D1', 'D2')}
    return dict(ceiling_reaches_40=enough, mainly_the_people=any(enough.values()))


def main(argv=None):
    import neural as nn_ref
    import torch
    import wrist_net as wn
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('wesad', type=Path)
    p.add_argument('dalia', type=Path)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args(argv)
    torch.set_num_threads(4)
    wn.CHANNELS = 6
    sets = dict(wesad=cm.load(a.wesad), dalia=cm.load(a.dalia))
    edges = [float(v) for v in np.quantile(np.concatenate([s['M'][:, 0] for s in sets.values()]), [1/3, 2/3])]
    res = {}
    for design in ('D0', 'D1', 'D2'):
        res[design] = {}
        for s, t in (('wesad', 'dalia'), ('dalia', 'wesad')):
            src, dst = sets[s], sets[t]
            if design == 'D2':
                est_src = wn.out_of_fold(src)
                est_dst = nn_ref.predict([wn.train_one(src['C'], src['ref'], k) for k in wn.FINAL_SEEDS], dst['C'])
            else:
                est_src, est_dst = src[design], dst[design]
            res[design][f'{s}_to_{t}'] = compare(src, dst, est_src, est_dst, edges)
            print(design, s, t, json.dumps(res[design][f'{s}_to_{t}']), flush=True)
    out = dict(protocol='benchmark/learned/PROTOCOL_RANGE_PEOPLE.md', note='Development data only. The ceilings use the answers.',
               cap=cm.CAP, designs=res, reading=reading(res))
    a.out.write_text(json.dumps(out, indent=1)+'\n')
    print(json.dumps(out['reading']))


if __name__ == '__main__':
    main()
