# SPDX-License-Identifier: GPL-3.0-or-later
"""Post hoc per-person coverage table for the MIMIC-IV test of range v6 (not a test).

    python benchmark/learned/posthoc_mimic4_people.py MIMIC4_DIR \
        --out benchmark/results/learned/mimic4_people.json

MIMIC4_DIR holds w60_mimic4.npz, the mimic4-windows artifact of the full-cohort
scoring run. Nothing is fitted or tuned: the frozen v3 scale model and v6/v3
multipliers are applied exactly as mimic4_test.score does. As a control, the
pooled v6 and v3 coverage, window count, people and share of people at >= 80%
must reproduce mimic4_summary.json exactly, or the script stops.

Output: one row per person (windows, v6 and v3 coverage, v6 mean half-width,
per-person mean absolute error of the network and the hybrid) and the
distribution of per-person v6 coverage (quantiles and shares at >= 50/80/90%).
The pre-set pooled result stays primary.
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
import mimic4_test  # noqa: E402


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('mimic4_dir', type=Path)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args(argv)
    import perform_test
    import range_v3
    import range_v6
    from breathlens_modulation.confidence import TreeEnsemble

    d = perform_test.load([a.mimic4_dir/'w60_mimic4.npz'])
    counts = {r: int((d['rec'] == r).sum()) for r in np.unique(d['rec'])}
    keep = np.isin(d['rec'], [r for r, n in counts.items() if n >= mimic4_test.MIN_WINDOWS])
    d = {k: (v[keep] if isinstance(v, np.ndarray) else v) for k, v in d.items()}
    mode = 'spontaneous'
    m6, m3 = range_v6.multipliers(mode)
    scale = TreeEnsemble(json.loads(range_v3.model_path(mode).read_text())).scale(d['X'])
    w3, w6 = m3*scale, m6*scale
    err, herr, rec = d['err'], d['hybrid_err'], d['rec']

    rows = []
    for r in np.unique(rec):
        i = np.flatnonzero(rec == r)
        rows.append(dict(person=str(r), windows=int(len(i)),
                         v6_coverage=float(np.mean(err[i] <= w6[i])), v3_coverage=float(np.mean(err[i] <= w3[i])),
                         v6_mean_half_width=float(w6[i].mean()),
                         network_mae=float(err[i].mean()), hybrid_mae=float(herr[i].mean())))
    c6 = np.array([x['v6_coverage'] for x in rows])
    c3 = np.array([x['v3_coverage'] for x in rows])

    # Control: reproduce the saved pre-set summary exactly.
    saved = json.loads(mimic4_test.RESULT.read_text())['modes'][mode]
    got = dict(people=len(rows), windows=int(len(err)), v6_coverage=float(np.mean(err <= w6)),
               v3_coverage=float(np.mean(err <= w3)), v6_share_people_at_least_80=float(np.mean(c6 >= 0.8)),
               v3_share_people_at_least_80=float(np.mean(c3 >= 0.8)))
    bad = {k: (v, saved[k]) for k, v in got.items() if abs(v - saved[k]) > 1e-12}
    if bad:
        sys.exit(f'does not reproduce mimic4_summary.json: {bad}')

    q = lambda x: {f'p{k}': float(np.percentile(x, k)) for k in (10, 25, 50, 75, 90)}
    out = dict(
        note='Post hoc, descriptive; not a test. Frozen models, no refit. '
             'The pooled pre-set result in mimic4_summary.json stays primary.',
        protocol=range_v6.PROTOCOL, reproduced=got,
        v6_per_person=dict(quantiles=q(c6), min=float(c6.min()), max=float(c6.max()),
                           share_at_least_50=float(np.mean(c6 >= 0.5)), share_at_least_80=float(np.mean(c6 >= 0.8)),
                           share_at_least_90=float(np.mean(c6 >= 0.9)), mean_of_people=float(c6.mean())),
        v3_per_person=dict(quantiles=q(c3), share_at_least_80=float(np.mean(c3 >= 0.8)),
                           share_at_least_90=float(np.mean(c3 >= 0.9)), mean_of_people=float(c3.mean())),
        windows_per_person=q(np.array([x['windows'] for x in rows])),
        people=sorted(rows, key=lambda x: x['v6_coverage']))
    a.out.write_text(json.dumps(out, indent=1)+'\n')
    v = out['v6_per_person']
    print(f"{len(rows)} people; v6 per-person median {v['quantiles']['p50']:.3f}, "
          f"p10 {v['quantiles']['p10']:.3f}, >=80% {v['share_at_least_80']:.3f}, >=90% {v['share_at_least_90']:.3f}")


if __name__ == '__main__':
    main()
