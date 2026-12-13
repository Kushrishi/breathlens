# SPDX-License-Identifier: GPL-3.0-or-later
"""Print the tables of docs/benchmark.md from the committed result files.

  python benchmark/report.py            # print tables
  python benchmark/report.py --check    # exit 1 if docs/benchmark.md disagrees with the results
"""
import argparse
import gzip
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import metrics  # noqa: E402

LABELS = {
    'A_count_advanced_median': 'A. Count Advanced, three-channel median (BreathLens default)',
    'A_count_advanced_fusion': 'A. Count Advanced, agreement mean (RRest/Karlen fusion rule)',
    'B_pimentel_style_ar': 'B. Pimentel-style AR spectrum (reimplementation)',
    'C_median4': 'C. Median of A channels and B',
    'D_hybrid_median6': 'D. Hybrid six-rate median (`--estimator hybrid`)',
    'D_hybrid_agreement': 'D. Hybrid agreement median (withholds if SD > 4)',
    'heartpy': 'HeartPy 1.2.7 `breathingrate`',
}


def load(name):
    with gzip.open(HERE/'results'/name) as f:
        return json.load(f)


def row(label, s):
    return (f"| {label} | {s['mae_median']:.2f} ({s['mae_q1']:.2f}–{s['mae_q3']:.2f}) | "
            f"{s['mae_mean']:.2f} ± {s['mae_sd']:.2f} | {s['kept_mean']:.1f} | {s['bias']:+.2f} | {s['within_2']:.0f} |")


HEAD = ('| Method | Per-record MAE, median (IQR) | Per-record MAE, mean ± SD (population SD) | Windows with an estimate, % | Bias | Errors within 2/min, % |\n'
        '| --- | --- | --- | --- | --- | --- |')


def tables():
    out = []
    for dataset, title in (('capnobase', 'CapnoBase (development set; D selected here)'),
                           ('bidmc', 'BIDMC (validation; A and B were scored here before D was defined)'),
                           ('vitaldb', 'VitalDB (held out; opened after D was fixed)')):
        for w in (64, 32):
            r = load(f'{dataset}_w{w}_s3.json.gz')
            n = r['summary']['D_hybrid_median6']
            out.append(f"#### {title}, {w} s windows, 3 s step ({n['records']} records, {n['windows']} scored windows)\n")
            out.append(HEAD)
            for m in LABELS:
                if m in r['summary']:
                    out.append(row(LABELS[m], r['summary'][m]))
            if w == 64:
                try:
                    hp = load(f'{dataset}_w64_s3_heartpy.json.gz')['summary']['heartpy']
                    out.append(row(LABELS['heartpy'], hp))
                except FileNotFoundError:
                    pass
            out.append('')
            out.append('Paired by record (D minus comparator; negative favours D; 95% percentile bootstrap CI over records, unadjusted for the 18 comparisons):\n')
            for k, p in r['paired'].items():
                other = LABELS[k.split('-', 1)[1]].split(' (')[0]
                out.append(f"- vs {other}: median difference {p['median_difference']:+.2f} "
                           f"[{p['ci_low']:+.3f}, {p['ci_high']:+.3f}], D lower in {p['a_better']} of {p['records']} records")
            out.append('')
    out.append('#### 60 s non-overlapping windows (the lab\'s native unit; secondary)\n')
    out.append('| Dataset | ' + ' | '.join(LABELS[m].split(' (')[0] for m in ('A_count_advanced_median', 'B_pimentel_style_ar', 'D_hybrid_median6')) + ' |')
    out.append('| --- | --- | --- | --- |')
    for dataset in ('capnobase', 'bidmc', 'vitaldb'):
        s = load(f'{dataset}_w60_s60.json.gz')['summary']
        out.append(f'| {dataset} | ' + ' | '.join(f"{s[m]['mae_median']:.2f} ({s[m]['mae_q1']:.2f}–{s[m]['mae_q3']:.2f})"
                                                  for m in ('A_count_advanced_median', 'B_pimentel_style_ar', 'D_hybrid_median6')) + ' |')
    out.append('')
    out.append('#### Post hoc: VitalDB excluding windows whose reference is below 4 breaths/min\n')
    out.append(HEAD)
    r = load('vitaldb_w64_s3.json.gz')
    for m in LABELS:
        if m in r['summary']:
            out.append(row(LABELS[m], metrics.summarise(r['records'], m, min_reference=4)))
    return '\n'.join(out)+'\n'


BEGIN, END = '<!-- tables:begin -->', '<!-- tables:end -->'


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--check', action='store_true')
    p.add_argument('--write', action='store_true', help='Replace the generated block in docs/benchmark.md')
    args = p.parse_args()
    text = tables()
    doc = HERE.parent/'docs'/'benchmark.md'
    if args.check or args.write:
        current = doc.read_text()
        block = re.search(re.escape(BEGIN)+r'\n(.*?)'+re.escape(END), current, re.S)
        if args.write:
            doc.write_text(current.replace(block[0], BEGIN+'\n'+text+END))
        elif block is None or block[1] != text:
            sys.exit('docs/benchmark.md tables differ from benchmark/results. Run report.py --write.')
        else:
            print('docs/benchmark.md tables match benchmark/results.')
    else:
        print(text)
