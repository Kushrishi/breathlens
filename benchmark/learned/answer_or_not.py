# SPDX-License-Identifier: GPL-3.0-or-later
"""Learn when to answer with a fixed ±4.5 (PROTOCOL_ANSWER_OR_NOT.md). Development data only.

    python benchmark/learned/answer_or_not.py out/w60c_wesad.npz out/w60c_dalia.npz --out out/answer_or_not.json
"""
import argparse
import json
from pathlib import Path

import numpy as np

import chest_motion as cm
import range_v3
import wrist_motion as wm

AIM, FLOOR_SHARE = 0.90, 0.05
ANSWERED, RIGHT, LEVEL_RIGHT, WRONG_OUTSIDE = 0.40, 0.85, 0.80, 0.10
LOW, HIGH = 11.5, 20.5


def person_weights(rec):
    _, inv, n = np.unique(rec, return_inverse=True, return_counts=True)
    return len(rec)/(len(n)*n[inv])


def fit(Z, right, rec):
    from sklearn.ensemble import HistGradientBoostingClassifier
    return HistGradientBoostingClassifier(**range_v3.PARAMS).fit(Z, right, sample_weight=person_weights(rec))


def cross_scores(Z, right, rec, folds=5):
    """Chance of being right, from a selector that never saw that person."""
    ids = np.random.default_rng(wm.SEED).permutation(np.unique(rec))
    out = np.empty(len(rec))
    for part in np.array_split(ids, folds):
        held = np.isin(rec, part)
        out[held] = fit(Z[~held], right[~held], rec[~held]).predict_proba(Z[held])[:, 1]
    return out


def threshold(score, right, rec):
    """Lowest score from which answers are right AIM of the time, there and at every higher cut."""
    order = np.argsort(-score, kind='stable')
    w = person_weights(rec)[order]
    share = np.cumsum(w*right[order])/np.cumsum(w)
    last = np.append(np.diff(score[order]) != 0, True)          # ends of groups of equal scores
    k = np.flatnonzero(last & (np.arange(1, len(score)+1) >= FLOOR_SHARE*len(score)))
    good = np.cumprod(share[k] >= AIM).astype(bool)
    return float(score[order][k[good][-1]]) if good.any() else float('inf')


def judge(ans, right, plain, ref, rec, level):
    """The five marks. `plain` is whether the source's average rate would have been right."""
    outside = (ref <= LOW) | (ref > HIGH)
    out = dict(windows=len(ref), people=len(np.unique(rec)), answered_share=float(ans.mean()),
               right_if_always_answering=float(right.mean()),
               right_answered=float(right[ans].mean()) if ans.any() else None,
               levels=[dict(level=k, answered_share=float(ans[level == k].mean()) if (level == k).any() else None,
                            right_answered=float(right[ans & (level == k)].mean()) if (ans & (level == k)).any() else None)
                       for k in range(3)],
               outside_12_20=dict(windows=int(outside.sum()), answered_share=float(ans[outside].mean()),
                                  wrong_share=float((ans & ~right)[outside].mean())),
               constant_right_answered=float(plain[ans].mean()) if ans.any() else None)
    ids = [r for r in np.unique(rec) if (ans & (rec == r)).any()]
    gain = np.array([right[ans & (rec == r)].mean()-plain[ans & (rec == r)].mean() for r in ids])
    out['gain_over_constant'] = float(gain.mean()) if ids else None
    out['gain_over_constant_ci'] = cm.boot(gain) if ids else None
    out['people_answered'] = len(ids)
    out['marks'] = dict(
        answered_40=bool(out['answered_share'] >= ANSWERED),
        right_85=bool(ans.any() and out['right_answered'] >= RIGHT),
        every_level_80=bool(ans.any() and all(v['right_answered'] >= LEVEL_RIGHT for v in out['levels']
                                              if v['right_answered'] is not None)),
        wrong_outside_10=bool(out['outside_12_20']['wrong_share'] <= WRONG_OUTSIDE),
        beats_constant=bool(ids and out['gain_over_constant_ci'][0] > 0))
    return out


def one_way(src, dst, est_src, est_dst, edges):
    Z_s = np.column_stack([range_v3.inputs(src['feats'], src['rates'], est_src), src['M']])
    Z_d = np.column_stack([range_v3.inputs(dst['feats'], dst['rates'], est_dst), dst['M']])
    right_s, right_d = np.abs(est_src-src['ref']) <= cm.CAP, np.abs(est_dst-dst['ref']) <= cm.CAP
    score = cross_scores(Z_s, right_s, src['rec'])
    cut = threshold(score, right_s, src['rec'])
    ans = fit(Z_s, right_s, src['rec']).predict_proba(Z_d)[:, 1] >= cut
    usual = float(np.mean([src['ref'][src['rec'] == r].mean() for r in np.unique(src['rec'])]))
    out = judge(ans, right_d, np.abs(usual-dst['ref']) <= cm.CAP, dst['ref'], dst['rec'], wm.level_of(dst['M'], edges))
    return dict(out, threshold=cut if np.isfinite(cut) else None, source_answered_share=float((score >= cut).mean()),
                constant_rate=usual)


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
            r = one_way(src, dst, est_src, est_dst, edges)
            res[design][f'{s}_to_{t}'] = r
            print(design, s, t, json.dumps(r), flush=True)
    passes = {d: all(all(r['marks'].values()) for r in res[d].values()) for d in ('D1', 'D2')}
    out = dict(protocol='benchmark/learned/PROTOCOL_ANSWER_OR_NOT.md', note='Development data only.', width=cm.CAP,
               designs=res, passes=passes, candidate=next((d for d in ('D1', 'D2') if passes[d]), None))
    a.out.write_text(json.dumps(out, indent=1)+'\n')
    print(json.dumps(dict(passes=passes, candidate=out['candidate'])))


if __name__ == '__main__':
    main()
