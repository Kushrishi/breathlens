# SPDX-License-Identifier: GPL-3.0-or-later
"""Movement-aware wrist range that can decline to answer (PROTOCOL_WRIST_MOTION.md)

    python benchmark/learned/wrist_motion.py extract wesad WESAD.zip out/wesad
    python benchmark/learned/wrist_motion.py extract dalia DALIA.zip out/dalia
    python benchmark/learned/wrist_motion.py dev out/wesad/w60m_wesad.npz out/dalia/w60m_dalia.npz --write
    python benchmark/learned/wrist_motion.py freeze out/wesad/w60m_wesad.npz out/dalia/w60m_dalia.npz --write

Development uses WESAD and PPG-DaLiA only; both were already spent as fresh
tests, so nothing here is test evidence. The centre is the shipped network's
estimate, unchanged. The range is:

* a scale model (range v3's 34 inputs plus four movement inputs from the wrist
  accelerometer), fitted on 60% of the people;
* one 90% multiplier per movement level (three levels by accelerometer spread),
  set on the other 40% with every person weighted equally;
* "no reading" when the 90% half-width would be wider than CAP breaths/min.
"""
import argparse
import io
import json
import sys
import zipfile
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT/'src'))

import range_v2  # noqa: E402
import range_v3  # noqa: E402
import wesad_test as wt  # noqa: E402

ACC_FS, BVP_FS = 32, 64
ACC_UNIT = 64.0              # Empatica E4: 1/64 g per count
ACC_TO_COUNTS = dict(wesad=1.0, dalia=64.0)   # WESAD pickles store counts, PPG-DaLiA pickles store g
BAND = (0.1, 0.7)            # breathing band, Hz
EPOCH_S = 1.0
MOVING_SD = 0.02             # g; a 1-second epoch counts as moving above this spread
MOTION_NAMES = ['acc_magnitude_sd', 'moving_share', 'acc_band_power_log10', 'ppg_acc_coherence']
LEVEL = '0.9'
REPORT_LEVELS = ('0.8', '0.95')   # reported only; answering is decided at 0.9
CAP = 6.0                    # breaths/min; wider than this -> no reading
LEVEL_EDGES = None           # pooled development tertiles; written here and in Part B at the freeze
SEED = 20261219
MODEL = range_v3.MODEL_DIR/'wrist_motion.json'
DEV = range_v3.MODEL_DIR/'wrist_motion_dev.json'
DALIA_SEATED = (1, 8)


# ---------------------------------------------------------------- features

def motion_features(acc, bvp, t0, window=wt.WINDOW):
    """Four movement inputs for the window [t0, t0+window) from raw E4 signals.

    acc: (n, 3) counts at 32 Hz; bvp: (m,) at 64 Hz. Both start at the same time.
    """
    from scipy.signal import coherence, resample_poly, welch
    a = np.asarray(acc, float)[int(round(t0*ACC_FS)):int(round((t0+window)*ACC_FS))]/ACC_UNIT
    b = np.asarray(bvp, float).ravel()[int(round(t0*BVP_FS)):int(round((t0+window)*BVP_FS))]
    if len(a) < 0.9*window*ACC_FS or len(b) < 0.9*window*BVP_FS:
        return [np.nan]*4
    mag = np.sqrt((a**2).sum(1))
    e = int(EPOCH_S*ACC_FS)
    ep = mag[:len(mag)//e*e].reshape(-1, e).std(1)
    nper = 16*ACC_FS
    band_power, coh = [], []
    b32 = resample_poly(b, 1, 2)
    n = min(len(b32), len(a))
    for k in range(3):
        f, p = welch(a[:, k], ACC_FS, nperseg=nper, detrend='linear')
        sel = (f >= BAND[0]) & (f <= BAND[1])
        band_power.append(np.trapezoid(p[sel], f[sel]))
        fc, c = coherence(b32[:n], a[:n, k], ACC_FS, nperseg=nper, detrend='linear')
        selc = (fc >= BAND[0]) & (fc <= BAND[1])
        coh.append(float(np.nanmean(c[selc])) if np.isfinite(c[selc]).any() else 0.0)
    return [float(mag.std()), float(np.mean(ep > MOVING_SD)),
            float(np.log10(max(band_power)+1e-10)), float(max(coh))]


def acc_channels(acc, t0, window=wt.WINDOW):
    """Accelerometer x, y, z and magnitude (g) of the window at 4 Hz (4, 240), for the
    wrist network. acc: (n, 3) counts at 32 Hz."""
    from scipy.signal import resample_poly
    a = np.asarray(acc, float)[int(round(t0*ACC_FS)):int(round((t0+window)*ACC_FS))]/ACC_UNIT
    n = int(window*4)
    if len(a) < window*ACC_FS or not np.isfinite(a).all():
        return np.full((4, n), np.nan, np.float32)
    x = np.column_stack([a, np.sqrt((a**2).sum(1))])
    return resample_poly(x, 1, ACC_FS//4, axis=0)[:n].T.astype(np.float32)


# -------------------------------------------------------------- extraction

def _one(args):
    """Windows of one person: the standard rows plus movement inputs."""
    import auricle
    import extract
    from breathlens_modulation import neural
    dataset, zpath, inner, name = args
    with zipfile.ZipFile(zpath) as z:
        if inner:
            with zipfile.ZipFile(io.BytesIO(z.read(inner))) as zi:
                raw = zi.read(name)
        else:
            raw = z.read(name)
    rid = Path(name).stem
    obj = wt.load_pickle(raw)
    del raw
    ppg, resp = wt.signals(obj)
    rec = auricle.record_from_arrays(rid, ppg, resp, np.zeros(len(ppg)), float(wt.FS))
    rows = [] if rec is None else extract.process(rec, wt.WINDOW, wt.STEP)
    acc = np.asarray(obj['signal']['wrist']['ACC'], float)*ACC_TO_COUNTS[dataset]
    bvp = obj['signal']['wrist']['BVP']
    for w in rows:
        w['neural'] = neural.rate(w['channels'])
        w['session'] = rid
        w['motion'] = motion_features(acc, bvp, w['t0'])
        w['acc4'] = acc_channels(acc, w['t0'])
        w['channels'] = w['channels'].astype(np.float32)
        if dataset == 'dalia':
            import dalia_test
            w['seated'] = dalia_test.seated_share(obj['activity'], w['t0'])
        else:
            w['seated'] = np.nan
    return rid, rows


def _pickles(zpath):
    """(inner zip or '', pickle name) for every pickle; the UCI archive nests a zip."""
    with zipfile.ZipFile(zpath) as z:
        for n in sorted(z.namelist()):
            if n.endswith('.pkl'):
                yield '', n
            elif n.endswith('.zip'):
                with zipfile.ZipFile(io.BytesIO(z.read(n))) as inner:
                    yield from ((n, m) for m in sorted(inner.namelist()) if m.endswith('.pkl'))


def save(path, rows):
    np.savez_compressed(
        path, record=np.array([r['record'] for r in rows]), session=np.array([r['session'] for r in rows]),
        t0=np.array([r['t0'] for r in rows]), ref=np.array([r['ref'] for r in rows]),
        rates=np.array([r['rates'] for r in rows]).reshape(-1, 6), pim=np.array([r['pim'] for r in rows]),
        feats=np.array([r['feats'] for r in rows]), neural=np.array([r['neural'] for r in rows]),
        motion=np.array([r['motion'] for r in rows], float).reshape(-1, 4),
        seated=np.array([r['seated'] for r in rows], float),
        **({} if not rows or 'acc4' not in rows[0] else dict(
            channels=np.array([r['channels'] for r in rows], np.float32),
            acc4=np.array([r['acc4'] for r in rows], np.float32))))


def extract_dataset(dataset, zpath, out, workers=4):
    out.mkdir(parents=True, exist_ok=True)
    jobs = [(dataset, zpath, inner, n) for inner, n in _pickles(zpath)]
    rows, meta = [], []
    with Pool(workers) as pool:
        for rid, r in pool.imap(_one, jobs):
            rows.extend(r)
            meta.append(dict(record=rid, windows=len(r)))
            print(rid, len(r), flush=True)
    save(out/f'w60m_{dataset}.npz', rows)
    (out/'records.json').write_text(json.dumps(meta, indent=1)+'\n')


# ---------------------------------------------------------------- the range

def load(path):
    d = np.load(path)
    ok = np.isfinite(d['neural']) & np.isfinite(d['motion']).all(1)
    rec = np.array([range_v3.person(r) for r in np.asarray(d['record'])[ok]])
    X = range_v3.inputs(d['feats'][ok], d['rates'][ok], d['neural'][ok])
    counts = {r: int((rec == r).sum()) for r in np.unique(rec)}
    keep = np.isin(rec, [r for r, n in counts.items() if n >= wt.MIN_WINDOWS])
    return dict(X=X[keep], M=d['motion'][ok][keep], err=np.abs(d['neural'][ok]-d['ref'][ok])[keep],
                rec=rec[keep], seated=d['seated'][ok][keep],
                dropped_no_estimate_or_motion=int((~ok).sum()),
                people_left_out_few_windows=sorted(r for r, n in counts.items() if n < wt.MIN_WINDOWS))


def pooled_edges(*paths):
    """1/3 and 2/3 quantiles of the accelerometer spread over all development windows."""
    m = np.concatenate([load(p)['M'][:, 0] for p in paths])
    return [float(v) for v in np.quantile(m, [1/3, 2/3])]


def level_of(M, edges):
    return np.searchsorted(np.asarray(edges, float), M[:, 0], side='right')


def person_weighted_quantile(scores, rec, level=float(LEVEL)):
    """Split-conformal quantile with every person weighted equally (each person's
    windows share one unit of weight); finite-sample step over people."""
    scores, rec = np.asarray(scores, float), np.asarray(rec)
    ids, inv, n = np.unique(rec, return_inverse=True, return_counts=True)
    w = 1.0/n[inv]
    order = np.argsort(scores)
    cw = np.cumsum(w[order])/len(ids)
    target = min(1.0, level*(1+1/len(ids)))
    k = int(np.searchsorted(cw, target-1e-12))
    return float(scores[order][min(k, len(scores)-1)])


def build(X, M, err, rec, edges, seed=SEED):
    from sklearn.ensemble import HistGradientBoostingRegressor
    from breathlens_modulation.confidence import TreeEnsemble
    ids = np.unique(rec)
    cal_ids = np.random.default_rng(seed).choice(ids, int(round(range_v3.CAL_FRACTION*len(ids))), replace=False)
    cal = np.isin(rec, cal_ids)
    Z = np.column_stack([X, M])
    model = HistGradientBoostingRegressor(**range_v3.PARAMS).fit(Z[~cal], np.log(err[~cal]+range_v3.OFFSET))
    spec = range_v3.export(model, {}, {})
    spec['feature_names'] = spec['feature_names']+MOTION_NAMES
    scale = TreeEnsemble(dict(spec, conformal_quantiles={})).scale(Z[cal])
    lv = level_of(M[cal], edges)
    mult, extra = [], {}
    for k in range(len(edges)+1):
        s = lv == k
        mult.append(person_weighted_quantile(err[cal][s]/scale[s], rec[cal][s]) if s.any() else None)
        for q in REPORT_LEVELS:
            extra.setdefault(q, []).append(
                person_weighted_quantile(err[cal][s]/scale[s], rec[cal][s], float(q)) if s.any() else None)
    return dict(spec, schema='breathlens.wrist_motion.v1', level_edges=[float(e) for e in edges],
                multipliers=mult, report_multipliers=extra, cap=CAP, motion_names=MOTION_NAMES,
                fit_people=int(len(ids)-len(cal_ids)), calibration_people=int(len(cal_ids)),
                protocol='benchmark/learned/PROTOCOL_WRIST_MOTION.md')


def apply(spec, X, M):
    """(half_width, answered, level) per window."""
    from breathlens_modulation.confidence import TreeEnsemble
    scale = TreeEnsemble(dict(spec, conformal_quantiles={})).scale(np.column_stack([X, M]))
    lv = level_of(M, spec['level_edges'])
    mult = np.array([np.inf if m is None else m for m in spec['multipliers']])
    hw = mult[lv]*scale
    return hw, hw <= spec['cap'], lv


def v3_halfwidth(X):
    from breathlens_modulation.confidence import TreeEnsemble
    ens = TreeEnsemble(json.loads(range_v3.model_path('spontaneous').read_text()))
    return ens.quantiles[LEVEL]*ens.scale(X)


def score(spec, d):
    hw, ans, lv = apply(spec, d['X'], d['M'])
    err, rec = d['err'], d['rec']
    cov = err <= hw
    out = dict(people=int(len(np.unique(rec))), windows=int(len(err)),
               answered_share=float(ans.mean()),
               coverage_answered=float(cov[ans].mean()) if ans.any() else None,
               mean_half_width_answered=float(hw[ans].mean()) if ans.any() else None,
               levels=[])
    for k in range(len(spec['level_edges'])+1):
        s = lv == k
        a = s & ans
        out['levels'].append(dict(level=k, windows=int(s.sum()), answered=int(a.sum()),
                                  answered_share=float(a.sum()/max(s.sum(), 1)),
                                  coverage_answered=float(cov[a].mean()) if a.any() else None,
                                  mean_half_width_answered=float(hw[a].mean()) if a.any() else None))
    per = [cov[ans & (rec == r)].mean() for r in np.unique(rec) if (ans & (rec == r)).sum() >= wt.MIN_WINDOWS]
    out['share_people_covered_80'] = float(np.mean(np.array(per) >= 0.8)) if per else None
    if np.isfinite(d['seated']).any():
        st = d['seated'] >= 1.0
        out['seated'] = dict(windows=int(st.sum()), answered_share=float(ans[st].mean()),
                             coverage_answered=float(cov[st & ans].mean()) if (st & ans).any() else None)
    w3 = v3_halfwidth(d['X'])
    out['v3_all'] = dict(coverage=float((err <= w3).mean()), mean_half_width=float(w3.mean()))
    if ans.any():
        n = int(ans.sum())
        narrow = np.argsort(w3, kind='stable')[:n]
        out['v3_matched_share'] = dict(coverage=float((err[narrow] <= w3[narrow]).mean()),
                                       mean_half_width=float(w3[narrow].mean()))
    return out


def gate(s):
    lv_ok = all(l['coverage_answered'] >= 0.80 for l in s['levels'] if l['answered'] >= 1)
    return dict(coverage_85=bool(s['coverage_answered'] is not None and s['coverage_answered'] >= 0.85),
                every_level_80=bool(lv_ok), answered_40=bool(s['answered_share'] >= 0.40))


def dev(wesad, dalia, edges, write):
    a, b = load(wesad), load(dalia)
    out = dict(protocol='benchmark/learned/PROTOCOL_WRIST_MOTION.md', level_edges=list(edges), cap=CAP,
               note='Development only: WESAD and PPG-DaLiA were already spent as fresh tests.',
               wesad=dict(windows=len(a['err']), left_out=a['people_left_out_few_windows']),
               dalia=dict(windows=len(b['err']), left_out=b['people_left_out_few_windows']), directions={})
    for name, src, dst in (('wesad_to_dalia', a, b), ('dalia_to_wesad', b, a)):
        spec = build(src['X'], src['M'], src['err'], src['rec'], edges)
        s = score(spec, dst)
        s['multipliers'] = spec['multipliers']
        s['gate'] = gate(s)
        out['directions'][name] = s
    out['gate_met'] = all(all(v['gate'].values()) for v in out['directions'].values())
    if write:
        DEV.write_text(json.dumps(out, indent=1)+'\n')
    print(json.dumps(out, indent=1))
    return out


def freeze(wesad, dalia, edges, write):
    a, b = load(wesad), load(dalia)
    cat = {k: np.concatenate([a[k], b[k]]) for k in ('X', 'M', 'err', 'rec')}
    spec = build(cat['X'], cat['M'], cat['err'], cat['rec'], edges)
    if write:
        MODEL.write_text(json.dumps(spec)+'\n')
    print(json.dumps(dict(multipliers=spec['multipliers'], edges=spec['level_edges'])))
    return spec


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='action', required=True)
    e = sub.add_parser('extract')
    e.add_argument('dataset', choices=('wesad', 'dalia'))
    e.add_argument('zip', type=Path)
    e.add_argument('out', type=Path)
    e.add_argument('--workers', type=int, default=4)
    for name in ('dev', 'freeze'):
        s = sub.add_parser(name)
        s.add_argument('wesad', type=Path)
        s.add_argument('dalia', type=Path)
        s.add_argument('--edges', default='', help='comma-separated accelerometer-spread cut points (g)')
        s.add_argument('--write', action='store_true')
    a = p.parse_args(argv)
    if a.action == 'extract':
        extract_dataset(a.dataset, a.zip, a.out, a.workers)
        return
    edges = [float(v) for v in a.edges.split(',')] if a.edges else (list(LEVEL_EDGES) if LEVEL_EDGES
                                                                     else pooled_edges(a.wesad, a.dalia))
    print('level edges (g):', edges)
    (dev if a.action == 'dev' else freeze)(a.wesad, a.dalia, edges, a.write)


if __name__ == '__main__':
    main()
