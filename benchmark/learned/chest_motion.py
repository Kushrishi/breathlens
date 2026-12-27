# SPDX-License-Identifier: GPL-3.0-or-later
"""Chest accelerometer as a second signal for the range (PROTOCOL_CHEST_MOTION.md)

    python benchmark/learned/chest_motion.py extract wesad WESAD.zip out
    python benchmark/learned/chest_motion.py extract dalia DALIA.zip out
    python benchmark/learned/chest_motion.py dev out/w60c_wesad.npz out/w60c_dalia.npz --out out/chest_motion_dev.json

Development data only: WESAD and PPG-DaLiA were already spent as fresh tests.
D2 requires PyTorch (research only).
"""
import argparse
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

import range_v3  # noqa: E402
import wesad_test as wt  # noqa: E402
import wrist_motion as wm  # noqa: E402

CAP, REPORT_CAP = 4.5, 6.0
SEED = 20261227
BANDS = (('<=8', -np.inf, 8.5), ('9-11', 8.5, 11.5), ('12-20', 11.5, 20.5), ('21-24', 20.5, 24.5), ('>=25', 24.5, np.inf))


def chest_counts(acc):
    """Chest acceleration (n, 3) in g at 700 Hz -> 32 Hz in the 1/64 g counts wrist_motion reads."""
    from scipy.signal import resample_poly
    a = np.asarray(acc, float)
    return resample_poly(a, 8, 175, axis=0, padtype='line')*wm.ACC_UNIT


def chest_channels(counts):
    """x, y, z at 4 Hz over the whole recording, band-passed as the pulse channels are."""
    from scipy.signal import resample_poly
    from breathlens_modulation import ppg
    a = resample_poly(np.asarray(counts, float)/wm.ACC_UNIT, 1, wm.ACC_FS//4, axis=0, padtype='line')
    return np.array([ppg._bandpass(v-np.mean(v), ppg.FS_OUT, ppg.BAND_BPM[0]/60, ppg.BAND_BPM[1]/60) for v in a.T])


def _one(args):
    import auricle
    import extract
    from breathlens_modulation import neural
    dataset, zpath, name = args
    with zipfile.ZipFile(zpath) as z:
        obj = wt.load_pickle(z.read(name))
    rid = Path(name).stem
    ppg, resp = wt.signals(obj)
    rec = auricle.record_from_arrays(rid, ppg, resp, np.zeros(len(ppg)), float(wt.FS))
    counts = chest_counts(obj['signal']['chest']['ACC'])
    bvp = obj['signal']['wrist']['BVP']
    activity = obj.get('activity')
    del obj
    chest = chest_channels(counts)
    rows = [] if rec is None else extract.process(rec, wt.WINDOW, wt.STEP)
    for w in rows:
        i = int(round(w['t0']*4))
        c = chest[:, i:i+240].astype(np.float32)
        w['neural'] = neural.rate(w['channels'])
        w['chest'] = c if c.shape == (3, 240) else np.full((3, 240), np.nan, np.float32)
        w['chest_rate'] = neural.rate(w['chest'])
        w['motion'] = wm.motion_features(counts, bvp, w['t0'])
        if dataset == 'dalia':
            import dalia_test
            w['seated'] = dalia_test.seated_share(activity, w['t0'])
        else:
            w['seated'] = np.nan
    return rid, rows


def extract_dataset(dataset, zpath, out, workers):
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zpath) as z:
        names = sorted(n for n in z.namelist() if n.endswith('.pkl'))
    if len(names) != 15:
        raise SystemExit(f'expected 15 people, found {len(names)}')
    rows = []
    with Pool(workers, maxtasksperchild=1) as pool:
        for rid, r in pool.imap(_one, [(dataset, zpath, n) for n in names]):
            rows.extend(r)
            print(rid, len(r), flush=True)
    keys = ('record', 't0', 'ref', 'rates', 'feats', 'neural', 'chest_rate', 'motion', 'seated')
    np.savez_compressed(out/f'w60c_{dataset}.npz', **{k: np.array([r[k] for r in rows]) for k in keys},
                        channels=np.array([r['channels'] for r in rows], np.float32),
                        chest=np.array([r['chest'] for r in rows], np.float32))


def load(path):
    """The same windows for every design: all inputs finite, at least 10 windows per person."""
    d = np.load(path)
    ok = (np.isfinite(d['neural']) & np.isfinite(d['chest_rate']) & np.isfinite(d['motion']).all(1)
          & np.isfinite(d['channels']).all((1, 2)) & np.isfinite(d['chest']).all((1, 2)))
    rec = np.array([range_v3.person(r) for r in d['record'][ok]])
    ids, n = np.unique(rec, return_counts=True)
    sel = np.flatnonzero(ok)[np.isin(rec, ids[n >= wt.MIN_WINDOWS])]
    return dict(C=np.concatenate([d['channels'][sel], d['chest'][sel]], 1), ref=d['ref'][sel], feats=d['feats'][sel],
                rates=d['rates'][sel], D0=d['neural'][sel], D1=d['chest_rate'][sel], M=d['motion'][sel],
                seated=d['seated'][sel], rec=np.array([range_v3.person(r) for r in d['record'][sel]]),
                dropped=int((~ok).sum()), left_out=ids[n < wt.MIN_WINDOWS].tolist())


def range_for(src, est, edges):
    X = range_v3.inputs(src['feats'], src['rates'], est)
    return wm.build(X, src['M'], np.abs(est-src['ref']), src['rec'], edges, seed=wm.SEED)


def person_mae(err, rec):
    return np.array([err[rec == r].mean() for r in np.unique(rec)])


def boot(diff):
    rng = np.random.default_rng(SEED)
    draws = diff[rng.integers(0, len(diff), (wt.DRAWS, len(diff)))].mean(1)
    return [float(v) for v in np.percentile(draws, [2.5, 97.5])]


def evaluate(spec, dst, est):
    X = range_v3.inputs(dst['feats'], dst['rates'], est)
    signed = est-dst['ref']
    err, rec = np.abs(signed), dst['rec']
    d = dict(X=X, M=dst['M'], err=err, rec=rec, seated=dst['seated'])
    main = wm.score(dict(spec, cap=CAP), d)
    main['gate'] = wm.gate(main)
    six = wm.score(dict(spec, cap=REPORT_CAP), d)
    hw, ans, lv = wm.apply(dict(spec, cap=CAP), X, dst['M'])
    main['at_6'] = {k: six[k] for k in ('answered_share', 'coverage_answered', 'mean_half_width_answered')}
    main['all_windows'] = dict(coverage=float((err <= hw).mean()), mean_half_width=float(hw.mean()),
                               median_half_width=float(np.median(hw)))
    pm = person_mae(err, rec)
    main['centre'] = dict(person_mae=float(pm.mean()), person_mae_minus_pulse=float((pm-person_mae(np.abs(dst['D0']-dst['ref']), rec)).mean()),
                          person_mae_minus_pulse_ci=boot(pm-person_mae(np.abs(dst['D0']-dst['ref']), rec)),
                          p90_error=float(np.percentile(err, 90)),
                          p90_error_by_level=[float(np.percentile(err[lv == k], 90)) if (lv == k).any() else None
                                              for k in range(3)])
    main['bands'] = {}
    for name, lo, hi in BANDS:
        b = (dst['ref'] > lo) & (dst['ref'] <= hi)
        a = b & ans
        main['bands'][name] = dict(windows=int(b.sum()), people=int(len(np.unique(rec[b]))),
                                   median_signed_error=float(np.median(signed[b])) if b.any() else None,
                                   answered_share=float(ans[b].mean()) if b.any() else None,
                                   coverage_answered=float((err <= hw)[a].mean()) if a.any() else None)
    main['multipliers'] = spec['multipliers']
    return main


def dev(wesad, dalia, out):
    import neural as nn_ref
    import torch
    import wrist_net as wn
    torch.set_num_threads(4)
    wn.CHANNELS = 6
    sets = dict(wesad=load(wesad), dalia=load(dalia))
    edges = [float(v) for v in np.quantile(np.concatenate([s['M'][:, 0] for s in sets.values()]), [1/3, 2/3])]
    res = dict(protocol='benchmark/learned/PROTOCOL_CHEST_MOTION.md', note='Development data only.', cap=CAP,
               level_edges_g=edges, designs={},
               data={k: dict(windows=len(s['ref']), people=len(np.unique(s['rec'])), dropped=s['dropped'],
                             left_out=s['left_out']) for k, s in sets.items()})
    for design in ('D0', 'D1', 'D2'):
        res['designs'][design] = {}
        for a, b in (('wesad', 'dalia'), ('dalia', 'wesad')):
            src, dst = sets[a], sets[b]
            if design == 'D2':
                est_src = wn.out_of_fold(src)
                est_dst = nn_ref.predict([wn.train_one(src['C'], src['ref'], s) for s in wn.FINAL_SEEDS], dst['C'])
            else:
                est_src, est_dst = src[design], dst[design]
            r = evaluate(range_for(src, est_src, edges), dst, est_dst)
            r['source_person_mae'] = float(person_mae(np.abs(est_src-src['ref']), src['rec']).mean())
            res['designs'][design][f'{a}_to_{b}'] = r
            print(design, a, b, json.dumps({k: r[k] for k in ('answered_share', 'coverage_answered', 'gate', 'centre')}), flush=True)
        res['designs'][design]['passes'] = all(all(r['gate'].values()) for r in res['designs'][design].values())
    out.write_text(json.dumps(res, indent=1)+'\n')
    print(json.dumps(res, indent=1))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='action', required=True)
    e = sub.add_parser('extract')
    e.add_argument('dataset', choices=('wesad', 'dalia'))
    e.add_argument('zip', type=Path)
    e.add_argument('out', type=Path)
    e.add_argument('--workers', type=int, default=3)
    d = sub.add_parser('dev')
    d.add_argument('wesad', type=Path)
    d.add_argument('dalia', type=Path)
    d.add_argument('--out', type=Path, required=True)
    a = p.parse_args(argv)
    if a.action == 'extract':
        extract_dataset(a.dataset, a.zip, a.out, a.workers)
    else:
        dev(a.wesad, a.dalia, a.out)


if __name__ == '__main__':
    main()
