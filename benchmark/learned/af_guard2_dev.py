# SPDX-License-Identifier: GPL-3.0-or-later
"""Irregular-rhythm guard v2, development check only (not frozen; see PROTOCOL_MIMIC.md).

    python benchmark/learned/af_guard2_dev.py AF_DIR [--test2 TEST2_DIR] --out benchmark/results/learned/af_guard2_dev.json

AF_DIR holds w60_af.npz and w60_non_af.npz from af_test.py run (MIMIC PERform AF,
spent as a test, used here as development data). TEST2_DIR (optional) holds the
second held-out test's windows, used only to measure how often the guard fires in
VitalDB spontaneous breathing, where rhythm is not labelled.

Guard score: the median of the per-window beat-interval coefficient of variation
(feature ibi_cv) over the trailing 300 s of the same recording, the current window
included. The range is withheld when the score exceeds T. The first guard (af_guard.py)
used one window's ibi_cv and failed; one window is too noisy, five minutes is not.
Nothing else is fitted. The range is v3 (spontaneous mode), unchanged.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent/'src'))
import af_guard  # noqa: E402
import range_v3  # noqa: E402

SPAN = 300.0
THRESHOLDS = (0.10, 0.12, 0.14, 0.15, 0.16, 0.18, 0.20, 0.25, 0.30)
MIN_WINDOWS = 10


def load(path):
    raw = np.load(path)
    d = range_v3.load_windows(path)
    ok = np.isfinite(raw['neural'])
    d['t0'] = raw['t0'][ok]
    d['w3'] = af_guard.v3_half_width(d, 'spontaneous')
    d['cv'] = np.asarray(d['feats'], float)[:, af_guard.IBI_CV]
    counts = {r: int((d['rec'] == r).sum()) for r in np.unique(d['rec'])}
    keep = np.isin(d['rec'], [r for r, n in counts.items() if n >= MIN_WINDOWS])
    d = {k: (v[keep] if isinstance(v, np.ndarray) and len(v) == len(keep) else v) for k, v in d.items()}
    d['score'] = trailing_median(d['cv'], d['rec'], d['t0'])
    return d


def trailing_median(cv, rec, t0, span=SPAN):
    out = np.empty(len(cv))
    for r in np.unique(rec):
        i = np.flatnonzero(rec == r)
        i = i[np.argsort(t0[i], kind='stable')]
        for j in i:
            m = (t0[i] >= t0[j]-span) & (t0[i] <= t0[j])
            out[j] = np.median(cv[i][m])
    return out


def group(d, T):
    flag = d['score'] > T
    shown = ~flag
    per = {r: float(np.mean(flag[d['rec'] == r])) for r in np.unique(d['rec'])}
    return dict(people=len(per), windows=int(len(flag)), withheld_share=float(flag.mean()),
                people_mostly_withheld=int(sum(v > 0.5 for v in per.values())),
                coverage_unguarded=float(np.mean(d['err'] <= d['w3'])),
                coverage_shown=float(np.mean(d['err'][shown] <= d['w3'][shown])) if shown.any() else None,
                shown_windows=int(shown.sum()))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('af_dir', type=Path)
    p.add_argument('--test2', type=Path)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args(argv)
    af, non = load(a.af_dir/'w60_af.npz'), load(a.af_dir/'w60_non_af.npz')
    # Control: the unguarded windows must match the saved AF test.
    saved = json.loads((HERE.parent/'results'/'learned'/'af_summary.json').read_text())['modes']['spontaneous']
    for d, key in ((af, 'af'), (non, 'non_af')):
        if len(d['err']) != saved[key]['windows'] or abs(np.mean(d['err'] <= d['w3']) - saved[key]['v3_coverage']) > 1e-9:
            sys.exit(f'{key}: windows do not reproduce af_summary.json')
    person = lambda d: {r: float(np.median(d['cv'][d['rec'] == r])) for r in np.unique(d['rec'])}
    pa, pn = person(af), person(non)
    out = dict(note='Development check on spent data (MIMIC PERform AF); not a test.',
               score='median ibi_cv over the trailing 300 s', span_seconds=SPAN,
               person_median_ibi_cv=dict(af=pa, non_af=pn,
                                         auroc=af_guard.auroc(np.array(list(pa.values())), np.array(list(pn.values())))),
               thresholds={})
    t2 = None
    if a.test2:
        t2 = [load(f) for f in sorted(a.test2.glob('w60_test2_spontaneous_*.npz'))]
    for T in THRESHOLDS:
        row = dict(af=group(af, T), non_af=group(non, T))
        if t2:
            flags = np.concatenate([d['score'] > T for d in t2])
            row['vitaldb_spontaneous_withheld_share'] = float(flags.mean())
        out['thresholds'][str(T)] = row
    a.out.write_text(json.dumps(out, indent=1)+'\n')
    for T, row in out['thresholds'].items():
        print(T, {g: (round(row[g]['withheld_share'], 3), row[g]['coverage_shown']) for g in ('af', 'non_af')},
              row.get('vitaldb_spontaneous_withheld_share'))


if __name__ == '__main__':
    main()
