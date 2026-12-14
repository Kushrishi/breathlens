# SPDX-License-Identifier: GPL-3.0-or-later
"""Accuracy in the form pulse oximeter makers state it, from the committed results.

Cleared devices state breathing-rate accuracy as a root-mean-square error over
all readings (A_RMS) and a mean error, over a stated range. Masimo's RRp, for
example, is cleared at 3 breaths/min A_RMS and 1 breath/min mean error over
4 to 70 breaths/min (FDA 510(k) K193242). This script computes the same two
numbers for BreathLens's estimators on the saved benchmark windows, keeping
only windows whose reference is between 4 and 70 breaths/min.

Windows overlap (3 s step) and records differ in length, so the 95% intervals
come from a bootstrap over records, not over windows.

  python benchmark/device_metrics.py           # print the table
  python benchmark/device_metrics.py --write   # also write results/device_metrics.json
"""
import argparse
import gzip
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DATASETS = ('capnobase', 'bidmc', 'vitaldb')
ROLES = {'capnobase': 'development', 'bidmc': 'seen before the method was fixed',
         'vitaldb': 'held out'}
METHODS = ('D_hybrid_median6', 'A_count_advanced_median', 'B_pimentel_style_ar',
           'D_hybrid_agreement')
WINDOW = 'w64_s3'
LOW, HIGH = 4.0, 70.0
DEVICE = {'name': 'Masimo RRp (FDA 510(k) K193242)', 'arms': 3.0, 'mean_error': 1.0}
SEED, DRAWS = 20261214, 4000
LABELS = {'D_hybrid_median6': 'D. Hybrid', 'A_count_advanced_median': 'A. Count Advanced (default)',
          'B_pimentel_style_ar': 'B. AR spectrum', 'D_hybrid_agreement': 'D. Hybrid, withholding'}


def arms(errors):
    errors = np.asarray(errors, dtype=float)
    return float(np.sqrt(np.mean(errors ** 2)))


def record_errors(result, method):
    out, total = {}, 0
    for rid, rows in sorted(result['records'].items()):
        rows = [r for r in rows if r['ref'] is not None and LOW <= r['ref'] <= HIGH]
        total += len(rows)
        err = [r[method] - r['ref'] for r in rows if r[method] is not None]
        if err:
            out[rid] = np.array(err)
    return out, total


def summarise(result, method):
    recs, total = record_errors(result, method)
    ids = sorted(recs)
    pooled = np.concatenate([recs[i] for i in ids])
    rng = np.random.default_rng(SEED)
    boot_arms, boot_bias = [], []
    for _ in range(DRAWS):
        sample = np.concatenate([recs[ids[i]] for i in rng.integers(0, len(ids), len(ids))])
        boot_arms.append(arms(sample))
        boot_bias.append(float(np.mean(sample)))
    return {
        'records': len(ids),
        'windows': int(pooled.size),
        'windows_reported_percent': 100.0 * pooled.size / total,
        'arms': arms(pooled),
        'arms_95': [float(v) for v in np.percentile(boot_arms, [2.5, 97.5])],
        'mean_error': float(np.mean(pooled)),
        'mean_error_95': [float(v) for v in np.percentile(boot_bias, [2.5, 97.5])],
    }


def verdict(s):
    """Against the device figures: met only if the whole interval is inside them."""
    lo, hi = s['arms_95']
    blo, bhi = s['mean_error_95']
    if hi <= DEVICE['arms'] and -DEVICE['mean_error'] <= blo and bhi <= DEVICE['mean_error']:
        return 'met'
    if lo > DEVICE['arms'] or blo > DEVICE['mean_error'] or bhi < -DEVICE['mean_error']:
        return 'not met'
    return 'unclear'


def analyze():
    out = {'device': DEVICE, 'window': WINDOW, 'reference_range': [LOW, HIGH],
           'bootstrap': {'seed': SEED, 'draws': DRAWS, 'unit': 'record'}, 'datasets': {}}
    for ds in DATASETS:
        with gzip.open(HERE / 'results' / f'{ds}_{WINDOW}.json.gz') as f:
            result = json.load(f)
        block = {'role': ROLES[ds], 'methods': {}}
        for m in METHODS:
            s = summarise(result, m)
            s['verdict'] = verdict(s)
            block['methods'][m] = s
        out['datasets'][ds] = block
    return out


def render(out):
    lines = ['| Dataset | Method | Records | Windows reported | A_RMS (95% CI) | Mean error (95% CI) | Against 3 and 1 breaths/min |',
             '| --- | --- | ---: | ---: | --- | --- | --- |']
    for ds, block in out['datasets'].items():
        for m, s in block['methods'].items():
            lines.append(
                f"| {ds} ({block['role']}) | {LABELS[m]} | {s['records']} | {s['windows_reported_percent']:.0f}% | "
                f"{s['arms']:.2f} ({s['arms_95'][0]:.2f} to {s['arms_95'][1]:.2f}) | "
                f"{s['mean_error']:+.2f} ({s['mean_error_95'][0]:+.2f} to {s['mean_error_95'][1]:+.2f}) | "
                f"{s['verdict']} |")
    return '\n'.join(lines)


def table_in(text):
    """The table between the device markers of docs/benchmark.md."""
    start = text.index('<!-- device:begin -->') + len('<!-- device:begin -->')
    return text[start:text.index('<!-- device:end -->')].strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    out = analyze()
    if args.write:
        (HERE / 'results' / 'device_metrics.json').write_text(json.dumps(out, indent=1, sort_keys=True) + '\n')
    print(render(out))


if __name__ == '__main__':
    main()
