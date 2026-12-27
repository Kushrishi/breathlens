# SPDX-License-Identifier: GPL-3.0-or-later
"""One retraining on hospital and wrist data together (PROTOCOL_WRIST_RETRAIN.md).

    python benchmark/learned/wrist_retrain.py out --out out/wrist_retrain.json

Reads w60_capnobase, w60_bidmc, w60_vdbdev (extract.py) and w60c_wesad, w60c_dalia
(chest_motion.py). Development data only. Requires PyTorch.
"""
import argparse
import json
from pathlib import Path

import numpy as np

import chest_motion as cm
import neural as nn_ref

DROP, HOSPITAL_LIMIT, DRAWS = 0.15, 0.25, 4000
HOSPITAL, WRIST = nn_ref.TRAIN_SETS, ('wesad', 'dalia')


def person_mae(err, rec):
    return np.array([err[rec == r].mean() for r in np.unique(rec)])


def compare(new, old, ref, rec):
    a, b = person_mae(np.abs(new-ref), rec), person_mae(np.abs(old-ref), rec)
    diff = a-b
    rng = np.random.default_rng(cm.SEED)
    ci = np.percentile(diff[rng.integers(0, len(diff), (DRAWS, len(diff)))].mean(1), [2.5, 97.5])
    bands = {}
    for name, lo, hi in cm.BANDS:
        s = (ref > lo) & (ref <= hi)
        bands[name] = dict(windows=int(s.sum()), new=float(np.median((new-ref)[s])) if s.any() else None,
                           old=float(np.median((old-ref)[s])) if s.any() else None)
    return dict(people=len(a), windows=len(ref), new_mae=float(a.mean()), old_mae=float(b.mean()),
                difference=float(diff.mean()), difference_95=[float(v) for v in ci],
                relative_change=float(a.mean()/b.mean()-1), median_signed_error=bands)


def verdict(res):
    """The rule fixed in the protocol."""
    wrist = {k: res[k]['relative_change'] <= -DROP and res[k]['difference_95'][1] < 0 for k in WRIST}
    hospital = res['bidmc']['difference_95'][1] <= HOSPITAL_LIMIT
    return dict(wrist=wrist, hospital=bool(hospital), passes=bool(all(wrist.values()) and hospital))


def fit_predict(parts, train, C):
    X = np.concatenate([parts[n]['C'] for n in train])
    y = np.concatenate([parts[n]['ref'] for n in train])
    print('train', train, len(y), flush=True)
    return nn_ref.predict([nn_ref.train_one(X, y, s) for s in nn_ref.SEEDS], C)


def main(argv=None):
    import torch
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('folder', type=Path)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args(argv)
    torch.set_num_threads(4)
    parts = {n: nn_ref.load(a.folder/f'w60_{n}.npz', n) for n in HOSPITAL}
    for n in WRIST:
        d = cm.load(a.folder/f'w60c_{n}.npz')
        parts[n] = dict(C=d['C'][:, :3].astype(np.float32), ref=d['ref'], rec=d['rec'], shipped=d['D0'])
    res = {}
    for target, other in (('dalia', 'wesad'), ('wesad', 'dalia')):
        t = parts[target]
        res[target] = compare(fit_predict(parts, (*HOSPITAL, other), t['C']), t['shipped'], t['ref'], t['rec'])
        print(target, json.dumps(res[target]), flush=True)
    t, rest = parts['bidmc'], ('capnobase', 'vdbdev')
    res['bidmc'] = compare(fit_predict(parts, (*rest, *WRIST), t['C']), fit_predict(parts, rest, t['C']), t['ref'], t['rec'])
    out = dict(protocol='benchmark/learned/PROTOCOL_WRIST_RETRAIN.md', note='Development data only.',
               windows={n: len(d['ref']) for n, d in parts.items()}, results=res, verdict=verdict(res))
    a.out.write_text(json.dumps(out, indent=1)+'\n')
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
