# SPDX-License-Identifier: GPL-3.0-or-later
"""Turn a dataset into per-window training/evaluation rows for the learned components.

For every scored window this stores the reference rate, the six hybrid input rates and
the Pimentel-style rate, 30 signal-quality features computed from the raw PPG and the
three modulation channels, and the three 4 Hz channels themselves (for the neural
estimator). Nothing here uses the reference except to decide which windows are scored.

    OMP_NUM_THREADS=1 python benchmark/learned/extract.py capnobase /data/capnobase out/capnobase.npz
    OMP_NUM_THREADS=1 python benchmark/learned/extract.py vitaldb /data/vitaldb out/vdb.npz \
        --selection sel.json --segments 1800,3600,5400 --step 6
"""
import argparse
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import datasets  # noqa: E402
import metrics  # noqa: E402
from breathlens_modulation.confidence import window_features, FEATURE_NAMES  # noqa: E402
from breathlens_modulation.count_advanced import count_advanced  # noqa: E402
from breathlens_modulation.ppg import modulation_channels, detect_beats  # noqa: E402
from breathlens_modulation.spectral import channel_ar_rate, pimentel_style_rate  # noqa: E402

FS4 = 4


def process(rec, window, step):
    try:
        t, ch, beats = modulation_channels(rec['ppg'], rec['fs'])
    except ValueError:
        return []
    fs = rec['fs']
    _, _, raw = detect_beats(rec['ppg'], fs)
    pk, on = beats['peaks'], beats['onsets']
    rows = []
    t0, duration = 0.0, len(rec['ppg'])/fs
    while t0+window <= duration+1e-9:
        t1 = t0+window
        ref = metrics.reference(rec, t0, t1)
        if np.isfinite(ref):
            seg = ch[:, int(round(t0*FS4)):int(round(t1*FS4))]
            cta = [count_advanced(x) for x in seg]
            ar = [channel_ar_rate(x) for x in seg]
            rates = np.array(cta+ar, float)
            if np.isfinite(rates).all():
                feats = window_features(raw[int(t0*fs):int(t1*fs)], fs, pk[(pk >= t0*fs) & (pk < t1*fs)] - int(t0*fs),
                                        on[(pk >= t0*fs) & (pk < t1*fs)] - int(t0*fs), seg, rates)
                rows.append(dict(record=rec['id'], t0=t0, ref=ref, rates=rates, pim=pimentel_style_rate(seg),
                                 feats=feats, channels=seg.astype(np.float32)))
        t0 += step
    return rows


def _job(args):
    rec, window, step = args
    return process(rec, window, step)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('dataset', choices=('capnobase', 'bidmc', 'vitaldb'))
    p.add_argument('folder', type=Path)
    p.add_argument('out', type=Path)
    p.add_argument('--selection', type=Path)
    p.add_argument('--segments', default='3600', help='VitalDB segment start seconds, comma separated (8 min each)')
    p.add_argument('--sums', type=Path)
    p.add_argument('--window', type=float, default=64)
    p.add_argument('--step', type=float, default=3)
    p.add_argument('--workers', type=int, default=4)
    p.add_argument('--camera', choices=('typical', 'hard'),
                   help='replace each PPG by the simulated 30 Hz phone-camera signal (benchmark/camera/simulate.py)')
    a = p.parse_args(argv)
    if a.dataset == 'capnobase':
        recs = list(datasets.capnobase(a.folder))
    elif a.dataset == 'bidmc':
        recs = list(datasets.bidmc(a.folder, a.sums))
    else:
        recs = []
        for s in (int(v) for v in a.segments.split(',')):
            for r in datasets.vitaldb(a.folder, a.selection, a.sums, t0=s, t1=s+480):
                r['id'] = f"{r['id']}@{s}"
                recs.append(r)
    if a.camera:
        sys.path.insert(0, str(HERE.parent/'camera'))
        from simulate import FPS, camera_signal
        for k, r in enumerate(recs):
            n_src = len(r['ppg'])
            r['ppg'] = camera_signal(r['ppg'], r['fs'], a.camera, seed=k)
            if 'missing' in r:
                src_t = np.arange(n_src)/r['fs']
                r['missing'] = np.interp(np.arange(len(r['ppg']))/FPS, src_t, r['missing'].astype(float)) > 0
            r['fs'] = FPS
    with Pool(a.workers) as pool:
        out = [row for rows in pool.imap(_job, [(r, a.window, a.step) for r in recs]) for row in rows]
    a.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.out, dataset=a.dataset, feature_names=np.array(FEATURE_NAMES),
                        record=np.array([r['record'] for r in out]), t0=np.array([r['t0'] for r in out]),
                        ref=np.array([r['ref'] for r in out]), rates=np.array([r['rates'] for r in out]),
                        pim=np.array([r['pim'] for r in out]), feats=np.array([r['feats'] for r in out]),
                        channels=np.array([r['channels'] for r in out]))
    print(f'{a.out}: {len(out)} windows from {len({r["record"] for r in out})} records')


if __name__ == '__main__':
    main()
