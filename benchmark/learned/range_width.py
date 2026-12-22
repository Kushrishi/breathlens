# SPDX-License-Identifier: GPL-3.0-or-later
"""Range width: where the v6 width comes from, and narrower designs with "no reading".

    python benchmark/learned/range_width.py TEST2_DIR PERFORM_DIR --out range_width_dev.json

Development data only (PROTOCOL_RANGE_WIDTH.md): the VitalDB second held-out test
and the MIMIC PERform train_a adults. Spontaneous model throughout, except the
breathing-mode check, which also reads the ventilated (general) test 2 windows.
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
import range_v5  # noqa: E402

PROTOCOL = 'benchmark/learned/PROTOCOL_RANGE_WIDTH.md'
RESULT = ROOT/'benchmark'/'results'/'learned'/'range_width_dev.json'
LEVEL = 0.90
TARGET = 4.5          # widest NEWS2 band (12-20) is 9 breaths/min wide
STRETCH = 3.0
GRID = np.arange(2, 101, 2)
GATE = dict(coverage=0.85, answered=0.40, news2_answered=0.25, people=20)


def load(path):
    """range_v3 windows plus the reference rate, on the same rows."""
    w = range_v3.load_windows(path)
    z = np.load(path)
    w['ref'] = z['ref'][np.isfinite(z['neural'])]
    return {k: w[k] for k in ('X', 'err', 'rec', 'ref')}


def cat(parts):
    return {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}


def take(w, rows):
    return {k: v[rows] for k, v in w.items()}


def news2(ref):
    """Windows whose reference rate scores in NEWS2 (<=11 or >=21 breaths/min)."""
    return (ref <= 11) | (ref >= 21)


def ensemble(mode):
    from breathlens_modulation.confidence import TreeEnsemble
    return TreeEnsemble(json.loads(range_v3.model_path(mode).read_text()))


def fast_scale(ens, X):
    """TreeEnsemble.scale, vectorised over rows (same trees, same answer)."""
    X = np.asarray(X, float)
    out = np.full(len(X), ens.baseline)
    for tree in ens.trees:
        node = np.zeros(len(X), int)
        live = tree[node, 0] >= 0
        while live.any():
            i = np.flatnonzero(live)
            n = node[i]
            f = tree[n, 0].astype(int)
            x = X[i, f]
            left = np.where(np.isnan(x), tree[n, 5] > 0, x <= tree[n, 1])
            node[i] = np.where(left, tree[n, 2], tree[n, 3]).astype(int)
            live = tree[node, 0] >= 0
        out += tree[node, 4]
    return np.exp(out)


def person_ci(rec, fn):
    return range_v2.record_bootstrap(rec, fn)


# ---------------------------------------------------------------- part 1

def decompose(t2s, t2g, pa, v6):
    ens_s, ens_g = ensemble('spontaneous'), ensemble('ventilated')
    q3s, q3g = float(ens_s.quantiles['0.9']), float(ens_g.quantiles['0.9'])
    cal_s, cal_g = range_v5.cal_rows(t2s['rec']), range_v5.cal_rows(t2g['rec'])
    sets = dict(test2_cal=take(t2s, cal_s), perform_train_a=pa)
    out = dict(multipliers=dict(v3=q3s, v6=v6))
    for name, w in sets.items():
        s = fast_scale(ens_s, w['X'])
        w['scale'] = s
        hw = v6*s
        out[name] = dict(
            people=int(len(np.unique(w['rec']))), windows=int(len(s)),
            centre_abs_error_percentiles={p: float(np.percentile(w['err'], p)) for p in (50, 75, 90, 95)},
            share_error_within_target=float(np.mean(w['err'] <= TARGET)),
            scale_percentiles={p: float(np.percentile(s, p)) for p in (10, 50, 90)},
            v6_mean_half_width=float(hw.mean()), v6_median_half_width=float(np.median(hw)),
            v6_share_half_width_within_target=float(np.mean(hw <= TARGET)),
            own_multiplier=range_v2.conformal(w['err']/s, LEVEL),
            constant_half_width_90=range_v2.conformal(w['err'], LEVEL))
    # mode: spontaneous range on ventilated windows and the reverse
    g = take(t2g, cal_g)
    sg_s, sg_g = fast_scale(ens_s, g['X']), fast_scale(ens_g, g['X'])
    ss_g = fast_scale(ens_g, sets['test2_cal']['X'])
    sp = sets['test2_cal']
    pooled = np.concatenate([sp['err']/sp['scale'], g['err']/sg_s])
    out['mode'] = dict(
        ventilated_windows=int(len(g['err'])), ventilated_people=int(len(np.unique(g['rec']))),
        ventilated_centre_error_p90=float(np.percentile(g['err'], 90)),
        v3_ventilated_multiplier=q3g,
        ventilated_range_on_ventilated=dict(coverage=float(np.mean(g['err'] <= q3g*sg_g)),
                                            mean_half_width=float((q3g*sg_g).mean())),
        v6_spontaneous_range_on_ventilated=dict(coverage=float(np.mean(g['err'] <= v6*sg_s)),
                                                mean_half_width=float((v6*sg_s).mean())),
        ventilated_range_on_spontaneous=dict(coverage=float(np.mean(sp['err'] <= q3g*ss_g)),
                                             mean_half_width=float((q3g*ss_g).mean())),
        one_spontaneous_scale_multiplier_for_both=range_v2.conformal(pooled, LEVEL))
    # a few hard people
    pool = cat([take(sets['test2_cal'], slice(None)), sets['perform_train_a']])
    score = pool['err']/pool['scale']
    ids = np.unique(pool['rec'])
    med = np.array([np.median(score[pool['rec'] == r]) for r in ids])
    order = ids[np.argsort(-med)]
    miss = pool['err'] > TARGET
    hard = {}
    for frac in (0.05, 0.10):
        worst = set(order[:int(round(frac*len(ids)))])
        sel = np.array([r in worst for r in pool['rec']])
        hard[f'worst_{int(frac*100)}pct'] = dict(
            people=len(worst), share_of_windows=float(sel.mean()),
            share_of_errors_beyond_target=float(miss[sel].sum()/max(miss.sum(), 1)),
            multiplier_without_them=range_v2.conformal(score[~sel], LEVEL),
            mean_half_width_without_them=float(
                (range_v2.conformal(score[~sel], LEVEL)*pool['scale'][~sel]).mean()))
    out['hard_people'] = dict(pooled_people=int(len(ids)), ranked_by='median |error|/scale', **hard)
    return out


# ---------------------------------------------------------------- part 2

def selective(cal_score, cal_scale, cap):
    """Design B rule: scale cut-off t and multiplier m_t that answer the most calibration windows."""
    best = None
    for p in GRID:
        t = float(np.percentile(cal_scale, p))
        keep = cal_scale <= t
        if keep.sum() < 50:
            continue
        m = range_v2.conformal(cal_score[keep], LEVEL)
        n = int((keep & (m*cal_scale <= cap)).sum())
        if best is None or n > best[2]:
            best = (t, m, n)
    return dict(cutoff=best[0], multiplier=best[1], calibration_answered=best[2])


def evaluate(w, half_width, cap):
    ans = half_width <= cap
    cov = w['err'] <= half_width
    nw = news2(w['ref'])
    rec = w['rec']

    def cov_fn(i):
        return np.mean(cov[i][ans[i]]) if ans[i].any() else np.nan
    r = dict(windows=int(len(ans)), people=int(len(np.unique(rec))),
             answered=float(ans.mean()), answered_ci=person_ci(rec, lambda i: np.mean(ans[i])),
             coverage_answered=float(cov[ans].mean()) if ans.any() else None,
             coverage_answered_ci=person_ci(rec, cov_fn) if ans.any() else None,
             people_answered=int(len(np.unique(rec[ans]))),
             news2_windows=int(nw.sum()),
             news2_answered=float(ans[nw].mean()) if nw.any() else None,
             mean_half_width_answered=float(half_width[ans].mean()) if ans.any() else None)
    r['passes'] = bool(r['coverage_answered'] is not None and r['coverage_answered'] >= GATE['coverage']
                       and r['answered'] >= GATE['answered'] and (r['news2_answered'] or 0) >= GATE['news2_answered']
                       and r['people_answered'] >= GATE['people'])
    r['established'] = r['people_answered'] >= GATE['people']
    return r


def refit_scale(w):
    """Design C: v3 inputs and settings, fitted on 60% of the side's people."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    ids = np.unique(w['rec'])
    cal_ids = set(np.random.default_rng(range_v3.SEED).choice(
        ids, int(round(range_v3.CAL_FRACTION*len(ids))), replace=False))
    cal = np.array([r in cal_ids for r in w['rec']])
    model = HistGradientBoostingRegressor(**range_v3.PARAMS).fit(
        w['X'][~cal], np.log(w['err'][~cal]+range_v3.OFFSET))
    return model, cal


def designs(t2s, pa, v6):
    ens = ensemble('spontaneous')
    t2cal = take(t2s, range_v5.cal_rows(t2s['rec']))
    for w in (t2s, t2cal, pa):
        w['scale'] = fast_scale(ens, w['X'])
    directions = {'test2_to_perform': (t2cal, t2s, pa), 'perform_to_test2': (pa, pa, t2cal)}
    out = {}
    for cap_name, cap in (('target', TARGET), ('stretch', STRETCH)):
        res = {}
        for dname, (cal, fit_side, ev) in directions.items():
            d = {}
            d['A_v6_abstain'] = evaluate(ev, v6*ev['scale'], cap)
            b = selective(cal['err']/cal['scale'], cal['scale'], cap)
            hw = np.where(ev['scale'] <= b['cutoff'], b['multiplier']*ev['scale'], np.inf)
            d['B_selective'] = dict(rule=b, **evaluate(ev, hw, cap))
            model, cal_rows = refit_scale(fit_side)
            s_cal = np.exp(model.predict(fit_side['X'][cal_rows]))
            c = selective(fit_side['err'][cal_rows]/s_cal, s_cal, cap)
            ev_c = t2s if dname == 'perform_to_test2' else ev
            s_ev = np.exp(model.predict(ev_c['X']))
            hw = np.where(s_ev <= c['cutoff'], c['multiplier']*s_ev, np.inf)
            d['C_refit_selective'] = dict(rule=c, **evaluate(ev_c, hw, cap))
            res[dname] = d
        res['passes'] = {k: bool(all(res[dn][k]['passes'] for dn in directions)) for k in res['test2_to_perform']}
        out[cap_name] = res
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('test2_dir', type=Path)
    p.add_argument('perform_dir', type=Path)
    p.add_argument('--out', type=Path, default=RESULT)
    a = p.parse_args(argv)
    t2s = cat([load(a.test2_dir/f'w60_test2_spontaneous_{s}.npz') for s in range_v2.SEGMENTS])
    t2g = cat([load(a.test2_dir/f'w60_test2_general_{s}.npz') for s in range_v2.SEGMENTS])
    pa = load(a.perform_dir/'w60_train_a.npz')
    v6 = float(json.loads((ROOT/'benchmark'/'results'/'learned'/'range_v6_spontaneous.json').read_text())['multiplier'])
    out = dict(protocol=PROTOCOL, target_half_width=TARGET, stretch_half_width=STRETCH, level=LEVEL, gate=GATE,
               decomposition=decompose(dict(t2s), dict(t2g), dict(pa), v6),
               designs=designs(t2s, pa, v6))
    t = out['designs']['target']['passes']
    out['goes_to_fresh_test'] = bool(any(t.values()))
    a.out.write_text(json.dumps(out, indent=1)+'\n')
    print(json.dumps(t), 'fresh test:', out['goes_to_fresh_test'])


if __name__ == '__main__':
    main()
