# SPDX-License-Identifier: GPL-3.0-or-later
"""Run BreathLens estimators and comparators on public PPG datasets.

Example (paths are where you downloaded the data; see benchmark/README.md):
  python benchmark/run.py capnobase /data/capnobase/dataverse_csv --window 64
  python benchmark/run.py bidmc /data/bidmc/bidmc_csv --sums /data/bidmc/SHA256SUMS.txt --window 64
  python benchmark/run.py vitaldb /data/vitaldb --sums /data/vitaldb/SHA256SUMS.txt --window 64

Writes benchmark/results/<dataset>_w<window>_s<step>.json.gz with every window's outputs.
"""
import argparse
import gzip
import json
import platform
import sys
from pathlib import Path

import numpy as np
import scipy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import datasets  # noqa: E402
import metrics  # noqa: E402
from breathlens_modulation import __name__ as package_name  # noqa: E402,F401
from breathlens_modulation.count_advanced import count_advanced  # noqa: E402
from breathlens_modulation.ppg import modulation_channels  # noqa: E402
from breathlens_modulation.spectral import channel_ar_rate, pimentel_style_rate  # noqa: E402
from importlib.metadata import version  # noqa: E402

METHODS = ('A_count_advanced_median', 'A_count_advanced_fusion', 'B_pimentel_style_ar', 'C_median4',
           'D_hybrid_median6', 'D_hybrid_agreement')


def outputs(seg):
    cta = [count_advanced(x) for x in seg]
    ar = [channel_ar_rate(x) for x in seg]
    pim = pimentel_style_rate(seg)
    def med(v):
        v = np.asarray(v, float)
        return float(np.median(v)) if np.isfinite(v).all() else None
    def sd(v):
        v = np.asarray(v, float)
        return float(np.std(v, ddof=1)) if np.isfinite(v).all() else None
    a, d = med(cta), med(cta+ar)
    return dict(cta=[None if not np.isfinite(v) else float(v) for v in cta],
                ar=[None if not np.isfinite(v) else float(v) for v in ar],
                A_count_advanced_median=a,
                A_count_advanced_fusion=float(np.mean(cta)) if sd(cta) is not None and sd(cta) <= 4 else None,
                B_pimentel_style_ar=None if not np.isfinite(pim) else pim,
                C_median4=med(cta+[pim]),
                D_hybrid_median6=d,
                D_hybrid_agreement=d if sd(cta+ar) is not None and sd(cta+ar) <= 4 else None)


def heartpy_rate(ppg, fs):
    import warnings
    import heartpy as hp
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            _, m = hp.process(hp.filter_signal(ppg, [0.5, 8], fs, order=3, filtertype='bandpass'), fs, calc_freq=False)
        br = m.get('breathingrate', np.nan)
        return float(br*60) if np.isfinite(br) else None
    except Exception:
        return None


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('dataset', choices=('capnobase', 'bidmc', 'vitaldb'))
    p.add_argument('folder', type=Path)
    p.add_argument('--sums', type=Path, help='PhysioNet SHA256SUMS.txt to verify BIDMC or VitalDB files')
    p.add_argument('--selection', type=Path, default=HERE/'vitaldb_selection.json')
    p.add_argument('--window', type=float, default=64)
    p.add_argument('--step', type=float, default=3)
    p.add_argument('--heartpy', action='store_true', help='Also run HeartPy breathing rate (slow)')
    p.add_argument('--out', type=Path, default=HERE/'results')
    args = p.parse_args(argv)
    if args.dataset == 'capnobase':
        recs = datasets.capnobase(args.folder)
    elif args.dataset == 'bidmc':
        recs = datasets.bidmc(args.folder, args.sums)
    else:
        recs = datasets.vitaldb(args.folder, args.selection, args.sums)
    records = {}
    for rec in recs:
        t, ch, beats = modulation_channels(rec['ppg'], rec['fs'])
        rows = []
        t0 = 0.0
        duration = len(rec['ppg'])/rec['fs']
        while t0+args.window <= duration+1e-9:
            t1 = t0+args.window
            ref = metrics.reference(rec, t0, t1)
            if np.isfinite(ref):
                seg = ch[:, int(round(t0*4)):int(round(t1*4))]
                row = dict(t0=t0, ref=ref, **outputs(seg))
                if args.heartpy:
                    fs = rec['fs']
                    row['heartpy'] = heartpy_rate(rec['ppg'][int(t0*fs):int(t1*fs)], fs)
                rows.append(row)
            t0 += args.step
        records[rec['id']] = rows
    methods = list(METHODS)+(['heartpy'] if args.heartpy else [])
    result = dict(dataset=args.dataset, window=args.window, step=args.step,
                  environment=dict(python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__,
                                   breathlens=version('breathlens-modulation')),
                  summary={m: metrics.summarise(records, m) for m in methods},
                  paired={f'D_hybrid_median6-{m}': metrics.paired(records, 'D_hybrid_median6', m)
                          for m in ('A_count_advanced_median', 'B_pimentel_style_ar', 'C_median4')},
                  records=records)
    args.out.mkdir(parents=True, exist_ok=True)
    name = args.out/f'{args.dataset}_w{int(args.window)}_s{int(args.step)}{"_heartpy" if args.heartpy else ""}.json.gz'
    body = json.dumps(result, allow_nan=False, separators=(',', ':'), sort_keys=True)+'\n'
    with gzip.GzipFile(name, 'wb', mtime=0) as f:  # fixed mtime: identical runs give identical bytes
        f.write(body.encode())
    for m in methods:
        s = result['summary'][m]
        print(f"{m:26s} MAE median {s['mae_median']:.2f} ({s['mae_q1']:.2f}-{s['mae_q3']:.2f}) "
              f"mean {s['mae_mean']:.2f}±{s['mae_sd']:.2f} kept {s['kept_mean']:.1f}% bias {s['bias']:+.2f}")
    print(name)


if __name__ == '__main__':
    main()
