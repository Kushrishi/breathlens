# SPDX-License-Identifier: GPL-3.0-or-later
"""Is BreathLens better than not looking at the pulse at all? (post hoc, added 1 January 2027)

    python benchmark/learned/posthoc_no_sensor.py WINDOWS_DIR [--out JSON]

Every earlier comparison was between two estimates that both used the pulse. This
one compares each with two answers that need no sensor:
  * always 16 breaths/min, the middle of the normal adult range (12 to 20);
  * the usual rate of the other people in the same set (median of their medians,
    leaving the person out), which a new site would not know in advance.
Nothing is fitted or retested and no verdict of an earlier test changes. The data had
all been scored before, so this describes them; it is not a fresh test.

WINDOWS_DIR holds the window files the tests' workflows save, one folder per set:
auricle, perform, mimic4, af, test2. They carry rates only and are not redistributed.
The 64-second benchmark sets are read from benchmark/results.

Per person: mean absolute error over scored windows, people with at least 10.
Difference = estimate minus sensor-free, mean over people, 95% percentile interval from
4,000 draws over people. 'better' or 'worse' only when the whole interval is on one side.
"""
import argparse
import gzip
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'benchmark'/'results'/'learned'/'posthoc_no_sensor.json'
MIN_WINDOWS, DRAWS, SEED, FIXED = 10, 4000, 0, 16.0
SETS = {  # name: files, and the people count already published for the same 10-window rule
    'auricle_rest': (['auricle/w60_auricle_rest.npz'], 67),
    'icu_perform': (['perform/w60_train_a.npz', 'perform/w60_test_a.npz'], 194),
    'icu_mimic4': (['mimic4/*.npz'], 171),
    'icu_af': (['af/w60_af.npz'], 14),
    'icu_non_af': (['af/w60_non_af.npz'], 12),
    'surgery_general_middle': (['test2/w60_test2_general_middle.npz'], None),
    'surgery_general_end': (['test2/w60_test2_general_end.npz'], None),
    'surgery_spontaneous_middle': (['test2/w60_test2_spontaneous_middle.npz'], None),
    'surgery_spontaneous_end': (['test2/w60_test2_spontaneous_end.npz'], None),
}


def groups(rec, min_windows=MIN_WINDOWS):
    ids, n = np.unique(rec, return_counts=True)
    return [np.flatnonzero(rec == i) for i in ids[n >= min_windows]]


def compare(est, guess, draws=DRAWS, seed=SEED):
    """est, guess: each person's mean absolute error."""
    d = np.asarray(est, float)-np.asarray(guess, float)
    b = d[np.random.default_rng(seed).integers(0, len(d), (draws, len(d)))].mean(1)
    lo, hi = np.percentile(b, [2.5, 97.5])
    return dict(difference=float(d.mean()), ci=[float(lo), float(hi)], people_better=int((d < 0).sum()),
                verdict='better' if hi < 0 else 'worse' if lo > 0 else 'not separated')


def score(ref, rec, estimates, min_windows=MIN_WINDOWS):
    ix = groups(rec, min_windows)
    med = np.array([np.median(ref[i]) for i in ix])
    usual = np.array([np.median(np.delete(med, k)) for k in range(len(ix))])
    err = lambda e: np.array([np.nanmean(np.abs(e[i]-ref[i])) for i in ix])
    free = dict(always_16=err(np.full(len(ref), FIXED)),
                usual_rate=np.array([np.mean(np.abs(u-ref[i])) for u, i in zip(usual, ix)]))
    out = dict(people=len(ix), windows=int(sum(map(len, ix))), usual_rate=float(np.median(med)),
               mean_error={k: float(v.mean()) for k, v in free.items()},
               median_error={k: float(np.median(v)) for k, v in free.items()}, against={})
    for name, e in estimates.items():
        m = err(e)
        out['mean_error'][name], out['median_error'][name] = float(m.mean()), float(np.median(m))
        out['against'][name] = {k: compare(m, v) for k, v in free.items()}
    return out


def weighted_quantile(x, w, q):
    o = np.argsort(x)
    c = np.cumsum(w[o])
    return float(x[o][np.searchsorted(c, q*c[-1])])


def sensor_free_range(ref, rec):
    """One centre and one half-width for everyone; each person counts once."""
    _, inv, n = np.unique(rec, return_inverse=True, return_counts=True)
    w = 1/n[inv]
    c = weighted_quantile(ref, w, .5)
    return c, weighted_quantile(np.abs(ref-c), w, .9)


def load(root, patterns):
    files = [f for p in patterns for f in sorted(Path(root).glob(p))]
    if not files:
        raise SystemExit(f'missing window files: {patterns}')
    d = [np.load(f, allow_pickle=False) for f in files]
    cat = lambda k: np.concatenate([x[k] for x in d])
    rec = cat('record').astype(str)
    if len(files) > 1:  # the same number in two files is two people
        rec = np.concatenate([np.char.add(f'{k}:', x['record'].astype(str)) for k, x in enumerate(d)])
    return cat('ref').astype(float), rec, np.median(cat('rates'), axis=1), cat('neural').astype(float)


def benchmark_set(name):
    with gzip.open(ROOT/'benchmark'/'results'/f'{name}_w64_s3.json.gz', 'rt') as f:
        rows = [(i, w['ref'], w['D_hybrid_median6']) for i, v in json.load(f)['records'].items() for w in v]
    rec, ref, hyb = zip(*rows)
    return score(np.array(ref, float), np.array(rec), dict(hybrid=np.array(hyb, float)), 1)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('windows', type=Path)
    p.add_argument('--out', type=Path, default=OUT)
    a = p.parse_args(argv)
    out = dict(note='Post hoc, 1 January 2027: pulse estimates against answers that use no sensor. Data scored before.',
               sets={})
    kept = {}
    for name, (files, people) in SETS.items():
        ref, rec, hybrid, neural = load(a.windows, files)
        r = score(ref, rec, dict(network=neural, hybrid=hybrid))
        if people and r['people'] != people:
            raise SystemExit(f"{name}: {r['people']} people, published {people}; nothing written")
        out['sets'][name] = r
        ix = np.concatenate(groups(rec))
        kept[name] = ref[ix], rec[ix]
    for name in ('capnobase', 'bidmc', 'vitaldb'):
        out['sets'][f'{name}_64s'] = benchmark_set(name)
    c, h = sensor_free_range(*kept['icu_perform'])
    ref, _ = kept['icu_mimic4']
    out['sensor_free_range'] = dict(
        note='one range for everyone, set on MIMIC PERform and applied to MIMIC-IV (same hospital)',
        centre=c, half_width=h, coverage=float(np.mean(np.abs(ref-c) <= h)), windows=int(len(ref)))
    a.out.write_text(json.dumps(out, indent=1)+'\n')
    for k, r in out['sets'].items():
        for e, v in r['against'].items():
            x = v['always_16']
            print(f"{k:28s} {r['people']:3d} {e:8s} {r['mean_error'][e]:.2f} vs {r['mean_error']['always_16']:.2f}  "
                  f"{x['difference']:+.2f} [{x['ci'][0]:+.2f}, {x['ci'][1]:+.2f}] {x['people_better']:3d} {x['verdict']}"
                  f" | usual: {v['usual_rate']['verdict']}")
    print(out['sensor_free_range'])


if __name__ == '__main__':
    main()
