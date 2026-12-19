# SPDX-License-Identifier: GPL-3.0-or-later
"""Fresh test of the wrist range on PPG-DaLiA (PROTOCOL_RANGE_WRIST.md)

    python benchmark/learned/dalia_test.py run out/dalia      # in Actions, after the freeze
    python benchmark/learned/dalia_test.py score out/dalia --write

PPG-DaLiA (Reiss et al., Sensors 2019; UCI, CC BY 4.0): 15 people, about 2.5
hours each of daily activities, wrist blood volume pulse at 64 Hz (Empatica E4)
and chest respiration at 700 Hz (RespiBAN), read and resampled exactly as for
WESAD (wesad_test.py). Activity labels (4 Hz) mark seated windows for a
secondary analysis. Nothing is fitted.
"""
import argparse
import hashlib
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT/'src'))

import wesad_test as wt  # noqa: E402

URL = 'https://archive.ics.uci.edu/static/public/495/ppg+dalia.zip'
ACTIVITY_FS = 4
SEATED = (1, 8)          # sitting, working at a desk
SEED = 20261219
DRAWS = 4000
COVERAGE_BAR = 0.85
WIDTH_BAR = 0.90         # whole 95% interval of wrist/v3 mean half-width below this
RESULT = ROOT/'benchmark'/'results'/'learned'/'dalia_summary.json'

# Per-subject mean absolute error on PPG-DaLiA, breaths/min, 32-second windows,
# Kazemi et al. 2025, Proc. ACM IMWUT 9(1):7, Table 1. All trained on DaLiA.
PUBLISHED = [
    dict(method='Kazemi et al. transfer learning', mae=2.29),
    dict(method='Multi-scale CNN', mae=2.68),
    dict(method='CNN', mae=2.94),
    dict(method='RRWaveNet', mae=3.12),
    dict(method='Smart Fusion', mae=3.68),
    dict(method='CycleGAN', mae=4.65),
    dict(method='A-P Synthetise', mae=8.20),
]


def seated_share(activity, t0, window=wt.WINDOW):
    """Share of a window's activity labels that are seated (sitting or working)."""
    a = np.asarray(activity).ravel()
    i0, i1 = int(round(t0*ACTIVITY_FS)), int(round((t0+window)*ACTIVITY_FS))
    seg = a[i0:i1]
    return float(np.isin(seg, SEATED).mean()) if len(seg) else 0.0


def _download(path, attempts=4):
    for k in range(attempts):
        try:
            with urllib.request.urlopen(URL, timeout=600) as r, open(path, 'wb') as f:
                while chunk := r.read(1 << 20):
                    f.write(chunk)
            return
        except Exception:  # pragma: no cover - network
            if k == attempts-1:
                raise


def run(out):
    import auricle
    import extract
    from breathlens_modulation import neural
    out.mkdir(parents=True, exist_ok=True)
    zpath = out/'dalia.zip'
    _download(zpath)
    h = hashlib.sha256(zpath.read_bytes()).hexdigest()
    meta = dict(source=URL, sha256=h, records=[])
    rows, seated = [], []

    def pickles(z):
        for n in sorted(z.namelist()):
            if n.endswith('.pkl'):
                yield n, z.read(n)
            elif n.endswith('.zip'):      # the UCI archive nests the data in a zip
                with zipfile.ZipFile(__import__('io').BytesIO(z.read(n))) as inner:
                    yield from pickles(inner)

    with zipfile.ZipFile(zpath) as z:
        for name, raw in pickles(z):
            rid = Path(name).stem
            obj = wt.load_pickle(raw)
            ppg, resp = wt.signals(obj)
            rec = auricle.record_from_arrays(rid, ppg, resp, np.zeros(len(ppg)), float(wt.FS))
            r = [] if rec is None else extract.process(rec, wt.WINDOW, wt.STEP)
            for w in r:
                w['neural'] = neural.rate(w['channels'])
                w['session'] = rid
                seated.append(seated_share(obj['activity'], w['t0']))
            meta['records'].append(dict(record=rid, seconds=round(len(ppg)/wt.FS, 1), windows=len(r)))
            rows.extend(r)
            print(rid, len(r), flush=True)
    auricle._save(out/'w60_dalia.npz', rows)
    np.save(out/'seated.npy', np.array(seated))
    (out/'records.json').write_text(json.dumps(meta, indent=1)+'\n')
    zpath.unlink()


def _subset_scores(err, herr, rec, w3, ww, pt):
    import range_v4
    ids = np.unique(rec)
    person_mae = np.array([err[rec == r].mean() for r in ids])
    rng = np.random.default_rng(SEED)
    draws = [person_mae[rng.integers(0, len(ids), len(ids))].mean() for _ in range(DRAWS)]
    ci = [float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))]
    _, covw, _ = range_v4.person_table(err, ww, rec)
    return dict(
        people=int(len(ids)), windows=int(len(err)),
        network_person_mae_mean=float(person_mae.mean()), network_person_mae_ci=ci,
        rank=wt.rank(float(person_mae.mean()), ci, PUBLISHED),
        wrist_coverage=float(np.mean(err <= ww)), wrist_coverage_ci=pt._boot(rec, lambda i: np.mean(err[i] <= ww[i])),
        wrist_mean_half_width=float(ww.mean()),
        v3_coverage=float(np.mean(err <= w3)), v3_coverage_ci=pt._boot(rec, lambda i: np.mean(err[i] <= w3[i])),
        v3_mean_half_width=float(w3.mean()),
        width_ratio_wrist_over_v3=float(ww.mean()/w3.mean()),
        width_ratio_ci=pt._boot(rec, lambda i: float(ww[i].mean()/w3[i].mean())),
        wrist_share_people_at_least_80=float(np.mean(covw >= 0.8)),
        network_vs_hybrid=pt.paired_people(err, herr, rec))


def score(out, write):
    import perform_test as pt
    import range_wrist
    d = pt.load([out/'w60_dalia.npz'])
    if d['excluded_no_neural']:
        raise SystemExit('windows without a network estimate: check before scoring')
    seated = np.load(out/'seated.npy')
    err, herr, rec = d['err'], d['hybrid_err'], d['rec']
    counts = {r: int((rec == r).sum()) for r in np.unique(rec)}
    keep = np.isin(rec, [r for r, n in counts.items() if n >= wt.MIN_WINDOWS])
    s3, q3 = range_wrist.v3_scale(d['X'])
    w3 = q3*s3
    ww = range_wrist.load_model()(d['X'])
    sl = [keep, keep & (seated >= 1.0)]
    all_, seat = (_subset_scores(err[m], herr[m], rec[m], w3[m], ww[m], pt) for m in sl)
    result = dict(protocol='benchmark/learned/PROTOCOL_RANGE_WRIST.md', published=PUBLISHED,
                  people_left_out_few_windows=sorted(r for r, n in counts.items() if n < wt.MIN_WINDOWS),
                  all_windows=all_, seated_windows=seat)
    result['tests'] = dict(
        wrist_coverage_at_least_85=all_['wrist_coverage'] >= COVERAGE_BAR,
        wrist_narrower_than_v3=all_['width_ratio_ci'][1] < WIDTH_BAR,
        passed=bool(all_['wrist_coverage'] >= COVERAGE_BAR and all_['width_ratio_ci'][1] < WIDTH_BAR))
    if write:
        RESULT.write_text(json.dumps(result, indent=1)+'\n')
    print(json.dumps(dict(tests=result['tests'], rank=all_['rank'], mae=all_['network_person_mae_mean'])))
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='action', required=True)
    r = sub.add_parser('run')
    r.add_argument('out', type=Path)
    s = sub.add_parser('score')
    s.add_argument('out', type=Path)
    s.add_argument('--write', action='store_true')
    a = p.parse_args(argv)
    if a.action == 'run':
        run(a.out)
    else:
        score(a.out, a.write)


if __name__ == '__main__':
    main()
