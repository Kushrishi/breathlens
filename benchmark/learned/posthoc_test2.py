# SPDX-License-Identifier: GPL-3.0-or-later
"""Post hoc analyses of the second held-out test's windows (seen data, not a test).

    python benchmark/learned/posthoc_test2.py TEST2_DIR --out benchmark/results/learned/test2_posthoc.json

1. Per-person coverage of the shipped (v1) 90% range: median, 10th percentile and
   share of people under 80%, because the headline coverage is a window average.
2. Bland-Altman agreement of the hybrid and neural estimates with capnography:
   bias and 95% limits of agreement over windows, and over per-person means.
3. An established quality index for comparison: Karlen et al. (2013) withhold a
   reading when the respiratory-modulation estimates disagree (SD of the three
   above 4 breaths/min). The same share of windows is then withheld by the
   learned scale (largest first), and the error of the kept windows compared.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent/'src'))
import range_v2  # noqa: E402

KARLEN_SD = 4.0


def bland_altman(est, ref, person):
    d = est-ref
    ok = np.isfinite(d)
    d, person = d[ok], person[ok]
    means = np.array([d[person == p].mean() for p in np.unique(person)])
    return dict(windows=dict(bias=float(d.mean()), loa=[float(d.mean()-1.96*d.std(ddof=1)),
                                                        float(d.mean()+1.96*d.std(ddof=1))]),
                person_means=dict(people=int(len(means)), bias=float(means.mean()),
                                  loa=[float(means.mean()-1.96*means.std(ddof=1)),
                                       float(means.mean()+1.96*means.std(ddof=1))]))


def part(paths):
    model = range_v2._model()
    q90 = model.quantiles['0.9']
    ds = [np.load(p) for p in paths]
    ref = np.concatenate([d['ref'] for d in ds])
    rates = np.concatenate([d['rates'] for d in ds])
    feats = np.concatenate([d['feats'] for d in ds])
    neural = np.concatenate([d['neural'] for d in ds])
    person = np.array([str(r).split('@')[0] for d in ds for r in d['record']])
    hybrid = np.median(rates, 1)
    scale = model.scale(feats)
    covered = np.abs(hybrid-ref) <= q90*scale
    per = np.array([covered[person == p].mean() for p in np.unique(person)])
    karlen_keep = np.std(rates[:, :3], axis=1) <= KARLEN_SD
    share = float(karlen_keep.mean())
    learned_keep = scale <= np.quantile(scale, share)
    err = np.abs(hybrid-ref)

    def mae(keep):
        return float(err[keep].mean()) if keep.any() else None
    return dict(
        people=int(len(per)), windows=int(len(ref)),
        per_person_coverage_90=dict(median=float(np.median(per)), p10=float(np.percentile(per, 10)),
                                    share_under_80=float(np.mean(per < 0.8)),
                                    window_average=float(covered.mean())),
        bland_altman=dict(hybrid=bland_altman(hybrid, ref, person),
                          neural=bland_altman(neural, ref, person)),
        quality_index=dict(karlen_kept_share=share, mae_all=mae(np.ones(len(err), bool)),
                           mae_kept_karlen=mae(karlen_keep), mae_kept_learned_same_share=mae(learned_keep),
                           mae_withheld_karlen=mae(~karlen_keep),
                           mae_withheld_learned=mae(~learned_keep)))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('test2_dir', type=Path)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args(argv)
    out = dict(note='Post hoc analysis of seen data (second held-out test windows); not a test.',
               source='artifact test2-windows of run 49427772061')
    for stratum in ('spontaneous', 'general'):
        out[stratum] = part([a.test2_dir/f'w60_test2_{stratum}_{seg}.npz' for seg in range_v2.SEGMENTS])
    a.out.write_text(json.dumps(out, indent=1)+'\n')
    print('POSTHOC '+json.dumps(out))


if __name__ == '__main__':
    main()
