# SPDX-License-Identifier: GPL-3.0-or-later
"""Fresh test of the movement-aware wrist range on EmoWear (PROTOCOL_WRIST_MOTION.md)

    python benchmark/learned/emowear_test.py run out/emowear        # in Actions, after the freeze
    python benchmark/learned/emowear_test.py score out/emowear --write

EmoWear (Rahmani et al., Sci Data 2024, doi 10.1038/s41597-024-03429-3; Zenodo
10.5281/zenodo.10407279, CC BY 4.0): 48 people, about 1.5 hours each of seated
music videos and 38 short walks, Empatica E4 on the non-dominant wrist (BVP
64 Hz, accelerometer 32 Hz in milli-g) and a Zephyr BioHarness 3 chest
respiration waveform (25 Hz), synchronised by the authors (csv package, time 0 =
end of the synchronisation jumps). Signals are put on a regular grid by linear
interpolation of the published timestamps; samples further than MAX_GAP from
any recorded sample are marked missing. Reference and windows as for WESAD.
Nothing is fitted. Only summary numbers are stored.
"""
import argparse
import hashlib
import io
import json
import sys
import urllib.request
import zipfile
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT/'src'))

import wesad_test as wt  # noqa: E402
import wrist_motion as wm  # noqa: E402

URL = 'https://zenodo.org/records/10407279/files/csv.zip?download=1'
MD5 = '8157ec5e81c1c979d4cd2614bd4c3f89'
MAX_GAP = 0.5                # s
ACC_MG = 1000.0              # csv package: milli-g
SEED = 20261220
DRAWS = 4000
KARLEN_SD = 4.0              # Karlen et al. 2013 smart fusion: keep if the three rates agree within this SD
MIN_PEOPLE = 24              # fewer usable people -> not established
MIN_WINDOWS_TOTAL = 5000     # fewer kept windows -> not established
RESULT = ROOT/'benchmark'/'results'/'learned'/'emowear_summary.json'
FILES = dict(bvp='signals-e4-bvp.csv', acc='signals-e4-acc.csv', rsp='signals-bh3-rsp.csv',
             phase2='markers-phase2.csv')


# ------------------------------------------------------------------ reading

def read_csv(raw):
    """Numeric table from CSV bytes; a non-numeric first line is a header."""
    text = raw.decode('utf-8', 'replace').splitlines()
    head = text[0].split(',')
    try:
        [float(v) for v in head]
        start, names = 0, None
    except ValueError:
        start, names = 1, [h.strip() for h in head]
    rows = [ln for ln in text[start:] if ln.strip()]
    arr = np.genfromtxt(io.StringIO('\n'.join(rows)), delimiter=',', dtype=float)
    return np.atleast_2d(arr), names


def on_grid(ts, vals, fs, t0, t1):
    """Linear interpolation onto t0, t0+1/fs, ... < t1; NaN where the nearest
    recorded sample is more than MAX_GAP away."""
    ts, vals = np.asarray(ts, float), np.asarray(vals, float)
    ok = np.isfinite(ts) & np.isfinite(vals).all(1) if vals.ndim == 2 else np.isfinite(ts) & np.isfinite(vals)
    ts, vals = ts[ok], vals[ok]
    order = np.argsort(ts, kind='stable')
    ts, vals = ts[order], vals[order]
    grid = t0+np.arange(int(np.floor((t1-t0)*fs)))/fs
    if vals.ndim == 1:
        out = np.interp(grid, ts, vals)
    else:
        out = np.column_stack([np.interp(grid, ts, vals[:, k]) for k in range(vals.shape[1])])
    i = np.clip(np.searchsorted(ts, grid), 1, len(ts)-1)
    near = np.minimum(np.abs(grid-ts[i-1]), np.abs(ts[i]-grid))
    out[near > MAX_GAP] = np.nan
    return grid, out


def participants(z):
    """{folder: {kind: member name}} for folders holding all four files."""
    found = {}
    for n in z.namelist():
        parts = n.rstrip('/').split('/')
        for kind, fname in FILES.items():
            if parts[-1] == fname and len(parts) >= 2:
                found.setdefault(parts[-2], {})[kind] = n
    return {k: v for k, v in sorted(found.items()) if len(v) == len(FILES)}


def phase_intervals(phase2, names):
    """Walking intervals [walkDetect, walkFinish] and non-seated intervals
    [walkB_i, newExp_(i+1)] (walk, return, optional drink) from markers-phase2."""
    col = {n: i for i, n in enumerate(names or [])}
    p = phase2[np.argsort(phase2[:, col['seq']])]
    walk = [(a, b) for a, b in zip(p[:, col['walkDetect']], p[:, col['walkFinish']]) if np.isfinite(a) and np.isfinite(b)]
    nxt = list(p[1:, col['newExp']])+[np.inf]
    away = [(a, b) for a, b in zip(p[:, col['walkB']], nxt) if np.isfinite(a)]
    return walk, away


def overlap(t0, t1, intervals):
    return sum(max(0.0, min(t1, b)-max(t0, a)) for a, b in intervals)/(t1-t0)


def _one(args):
    import auricle
    import extract
    from breathlens_modulation import neural
    zpath, pid, members = args
    with zipfile.ZipFile(zpath) as z:
        tabs = {k: read_csv(z.read(m)) for k, m in members.items()}
    bvp, acc, rsp = tabs['bvp'][0], tabs['acc'][0], tabs['rsp'][0]
    start = max(0.0, bvp[:, 0].min(), acc[:, 0].min(), rsp[:, 0].min())
    end = min(bvp[:, 0].max(), acc[:, 0].max(), rsp[:, 0].max())
    meta = dict(participant=pid, start_s=round(float(start), 2), end_s=round(float(end), 2))
    if end-start < 2*wt.WINDOW:
        return meta | dict(windows=0, reason='too short'), []
    _, ppg125 = on_grid(bvp[:, 0], bvp[:, 1], wt.FS, start, end)
    _, rsp125 = on_grid(rsp[:, 0], rsp[:, 1], wt.FS, start, end)
    n = min(len(ppg125), len(rsp125))
    ppg125, rsp125 = ppg125[:n], rsp125[:n]
    _, bvp64 = on_grid(bvp[:, 0], bvp[:, 1], wm.BVP_FS, start, end)
    _, acc32 = on_grid(acc[:, 0], acc[:, 1:4]/ACC_MG*wm.ACC_UNIT, wm.ACC_FS, start, end)   # to E4 counts
    walk, away = phase_intervals(*tabs['phase2'])
    rec = auricle.record_from_arrays(pid, ppg125, rsp125, np.zeros(n), float(wt.FS))
    rows = [] if rec is None else extract.process(rec, wt.WINDOW, wt.STEP)
    for w in rows:
        w['neural'] = neural.rate(w['channels'])
        w['session'] = pid
        w['motion'] = wm.motion_features(acc32, bvp64, w['t0'])
        a0 = start+w['t0']
        w['walking'] = overlap(a0, a0+wt.WINDOW, walk)
        w['away'] = overlap(a0, a0+wt.WINDOW, away)
        w['acc4'] = wm.acc_channels(acc32, w['t0'])
        w['channels'] = w['channels'].astype(np.float32)
    meta['windows'] = len(rows)
    meta['missing_share'] = dict(ppg=float(np.isnan(ppg125).mean()), rsp=float(np.isnan(rsp125).mean()),
                                 acc=float(np.isnan(acc32).any(1).mean()))
    return meta, rows


def _download(path, attempts=4):
    for k in range(attempts):
        try:
            with urllib.request.urlopen(URL, timeout=900) as r, open(path, 'wb') as f:
                while chunk := r.read(1 << 22):
                    f.write(chunk)
            return
        except Exception:  # pragma: no cover - network
            if k == attempts-1:
                raise


def run(out, workers=4, zpath=None):
    out.mkdir(parents=True, exist_ok=True)
    if zpath is None:
        zpath = out/'csv.zip'
        _download(zpath)
    h = hashlib.md5()
    with open(zpath, 'rb') as f:
        while chunk := f.read(1 << 22):
            h.update(chunk)
    if h.hexdigest() != MD5:
        raise SystemExit(f'csv.zip md5 {h.hexdigest()} != {MD5}')
    with zipfile.ZipFile(zpath) as z:
        people = participants(z)
    print('participants with all files:', len(people), flush=True)
    rows, metas = [], []
    with Pool(workers) as pool:
        for meta, r in pool.imap(_one, [(zpath, p, m) for p, m in people.items()]):
            metas.append(meta)
            rows.extend(r)
            print(meta['participant'], meta['windows'], flush=True)
    wm.save(out/'w60m_emowear.npz', [dict(r, seated=np.nan) for r in rows])
    np.savez_compressed(out/'phases.npz', walking=np.array([r['walking'] for r in rows], float),
                        away=np.array([r['away'] for r in rows], float))
    (out/'records.json').write_text(json.dumps(dict(source=URL, md5=MD5, participants=metas), indent=1)+'\n')


# ------------------------------------------------------------------ scoring

def boot(rec, fn, seed=SEED):
    ids = np.unique(rec)
    index = {r: np.flatnonzero(rec == r) for r in ids}
    rng = np.random.default_rng(seed)
    vals = [fn(np.concatenate([index[r] for r in rng.choice(ids, len(ids))])) for _ in range(DRAWS)]
    vals = np.asarray(vals, float)
    vals = vals[np.isfinite(vals)]
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]


def person_mae(err, rec, mask):
    ids = [r for r in np.unique(rec) if (mask & (rec == r)).sum() >= wt.MIN_WINDOWS]
    return np.array([err[mask & (rec == r)].mean() for r in ids]), ids


def paired(a_err, b_err, rec, mask):
    """Per-person mean of a minus b on the same windows, person bootstrap."""
    ids = [r for r in np.unique(rec) if (mask & (rec == r)).sum() >= wt.MIN_WINDOWS]
    d = np.array([a_err[mask & (rec == r)].mean()-b_err[mask & (rec == r)].mean() for r in ids])
    rng = np.random.default_rng(SEED)
    draws = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(DRAWS)] if len(d) else [np.nan]
    ci = [float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))]
    verdict = 'first lower' if ci[1] < 0 else 'first higher' if ci[0] > 0 else 'not shown different'
    return dict(people=len(ids), mean_difference=float(d.mean()) if len(d) else None, ci=ci, verdict=verdict)


def score(out, write):
    import range_wrist
    spec = json.loads(wm.MODEL.read_text())
    raw = np.load(out/'w60m_emowear.npz')
    ph = np.load(out/'phases.npz')
    ok = np.isfinite(raw['neural']) & np.isfinite(raw['motion']).all(1)
    d = wm.load(out/'w60m_emowear.npz')
    rec_all = np.array([wm.range_v3.person(r) for r in np.asarray(raw['record'])[ok]])
    counts = {r: int((rec_all == r).sum()) for r in np.unique(rec_all)}
    keep = np.isin(rec_all, [r for r, n in counts.items() if n >= wt.MIN_WINDOWS])
    walking, away = ph['walking'][ok][keep], ph['away'][ok][keep]
    neural = raw['neural'][ok][keep]
    rates, ref = raw['rates'][ok][keep], raw['ref'][ok][keep]
    X, M, err, rec = d['X'], d['M'], d['err'], d['rec']
    hw, ans, lv = wm.apply(spec, X, M)
    cov = err <= hw
    w3 = wm.v3_halfwidth(X)
    ids = np.unique(rec)
    res = dict(protocol='benchmark/learned/PROTOCOL_WRIST_MOTION.md',
               model_sha256=hashlib.sha256(wm.MODEL.read_bytes()).hexdigest(),
               people=int(len(ids)), windows=int(len(err)),
               people_left_out_few_windows=d['people_left_out_few_windows'],
               windows_dropped_no_estimate_or_motion=d['dropped_no_estimate_or_motion'])

    # 1. coverage on answered windows
    n_ans = int(ans.sum())
    res['answered_share'] = float(ans.mean())
    res['answered_share_ci'] = boot(rec, lambda i: ans[i].mean())
    res['coverage_answered'] = float(cov[ans].mean()) if n_ans else None
    res['coverage_answered_ci'] = boot(rec, lambda i: cov[i][ans[i]].mean() if ans[i].any() else np.nan)
    res['mean_half_width_answered'] = float(hw[ans].mean()) if n_ans else None
    # 2. per person
    per = {r: cov[ans & (rec == r)].mean() for r in ids if (ans & (rec == r)).sum() >= wt.MIN_WINDOWS}
    res['people_with_10_answered'] = len(per)
    res['share_people_covered_80'] = float(np.mean(np.array(list(per.values())) >= 0.8)) if per else None
    # levels and phases
    res['levels'] = []
    for k in range(len(spec['level_edges'])+1):
        s = lv == k
        a = s & ans
        res['levels'].append(dict(level=k, windows=int(s.sum()), answered_share=float(a.sum()/max(s.sum(), 1)),
                                  coverage_answered=float(cov[a].mean()) if a.any() else None,
                                  mean_half_width_answered=float(hw[a].mean()) if a.any() else None))
    phases = dict(seated=away == 0, walking=walking > 0, away_not_walking=(away > 0) & (walking == 0))
    res['phases'] = {k: dict(windows=int(m.sum()), answered_share=float(ans[m].mean()) if m.any() else None,
                             coverage_answered=float(cov[m & ans].mean()) if (m & ans).any() else None)
                     for k, m in phases.items()}
    # other levels, reported only
    from breathlens_modulation.confidence import TreeEnsemble
    scale = TreeEnsemble(dict(spec, conformal_quantiles={})).scale(np.column_stack([X, M]))
    res['other_levels_on_answered'] = {}
    for q, mults in spec.get('report_multipliers', {}).items():
        mq = np.array([np.inf if m is None else m for m in mults])[lv]*scale
        res['other_levels_on_answered'][q] = float((err[ans] <= mq[ans]).mean()) if n_ans else None

    # 4. against range v3 answering the same share (its narrowest windows)
    order = np.argsort(w3, kind='stable')
    v3m = np.zeros(len(err), bool)
    v3m[order[:n_ans]] = True
    res['v3_all'] = dict(coverage=float((err <= w3).mean()), mean_half_width=float(w3.mean()))
    res['v3_matched'] = dict(coverage=float((err[v3m] <= w3[v3m]).mean()) if n_ans else None,
                             mean_half_width=float(w3[v3m].mean()) if n_ans else None)
    cut = float(w3[order[n_ans-1]]) if n_ans else -np.inf

    def ratio(i):
        a, b = ans[i], w3[i] <= cut
        return hw[i][a].mean()/w3[i][b].mean() if a.any() and b.any() else np.nan
    res['width_ratio_vs_v3_matched'] = float(hw[ans].mean()/w3[v3m].mean()) if n_ans else None
    res['width_ratio_vs_v3_matched_ci'] = boot(rec, ratio)
    low = M[:, 0] <= spec['level_edges'][0]
    res['v3_low_movement'] = dict(share=float(low.mean()), coverage=float((err[low] <= w3[low]).mean()),
                                  mean_half_width=float(w3[low].mean()))
    ww = range_wrist.load_model()(X)
    res['failed_wesad_wrist_range'] = dict(coverage=float((err <= ww).mean()), mean_half_width=float(ww.mean()))

    # point estimates: network, hybrid, Karlen smart fusion (published, abstains on disagreement)
    hybrid_err = np.abs(np.median(rates, 1)-ref)
    sf = rates[:, :3].mean(1)
    sf_keep = rates[:, :3].std(1) <= KARLEN_SD
    sf_err = np.abs(sf-ref)
    every = np.ones(len(err), bool)
    pm, _ = person_mae(err, rec, every)
    res['network_person_mae_all'] = float(pm.mean())
    res['network_person_mae_all_ci'] = boot(rec, lambda i: err[i].mean())
    res['hybrid_person_mae_all'] = float(person_mae(hybrid_err, rec, every)[0].mean())
    res['network_vs_hybrid_all'] = paired(err, hybrid_err, rec, every)
    res['network_person_mae_answered'] = float(person_mae(err, rec, ans)[0].mean()) if n_ans else None
    res['smart_fusion'] = dict(
        source='Karlen et al. 2013, IEEE TBME 60(7):1946 (SD of three rates <= 4 breaths/min)',
        kept_share=float(sf_keep.mean()),
        person_mae_kept=float(person_mae(sf_err, rec, sf_keep)[0].mean()) if sf_keep.any() else None,
        network_minus_smart_fusion_on_its_kept=paired(err, sf_err, rec, sf_keep))
    if n_ans:
        res['network_vs_smart_fusion_on_windows_both_answer'] = paired(err, sf_err, rec, ans & sf_keep)

    # verdict
    t = dict(
        coverage=bool(n_ans and res['coverage_answered'] >= 0.85 and res['coverage_answered_ci'][0] >= 0.80),
        per_person=bool(res['share_people_covered_80'] is not None and res['share_people_covered_80'] >= 0.80),
        useful_share=bool(res['answered_share'] >= 0.50),
        accelerometer_earns_place=bool(n_ans and (
            (res['coverage_answered'] >= 0.85 and res['v3_matched']['coverage'] < 0.85)
            or res['width_ratio_vs_v3_matched_ci'][1] < 0.90)))
    precision_short = bool(n_ans and res['coverage_answered'] >= 0.85 and res['coverage_answered_ci'][0] < 0.80
                           and t['per_person'] and t['useful_share'] and t['accelerometer_earns_place'])
    if len(ids) < MIN_PEOPLE or len(err) < MIN_WINDOWS_TOTAL or precision_short:
        verdict = 'not established'
    else:
        verdict = 'pass' if all(t.values()) else 'fail'
    res['tests'] = t
    res['verdict'] = verdict
    if write:
        RESULT.write_text(json.dumps(res, indent=1)+'\n')
    print(json.dumps(dict(verdict=verdict, tests=t, answered=res['answered_share'],
                          coverage=res['coverage_answered'], width=res['mean_half_width_answered'])))
    return res


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='action', required=True)
    r = sub.add_parser('run')
    r.add_argument('out', type=Path)
    r.add_argument('--workers', type=int, default=4)
    r.add_argument('--zip', type=Path)
    s = sub.add_parser('score')
    s.add_argument('out', type=Path)
    s.add_argument('--write', action='store_true')
    a = p.parse_args(argv)
    if a.action == 'run':
        run(a.out, a.workers, a.zip)
    else:
        score(a.out, a.write)


if __name__ == '__main__':
    main()
