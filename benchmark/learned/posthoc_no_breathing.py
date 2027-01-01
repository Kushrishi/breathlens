# SPDX-License-Identifier: GPL-3.0-or-later
"""What does BreathLens answer when the pulse holds no breathing rhythm? (development data, 1 January 2027)

    python benchmark/learned/posthoc_no_breathing.py BIDMC_CSV_DIR [--out JSON]

Takes real pulses (BIDMC, used in development) and puts each minute's beats in a random
order. Heights, baselines and beat intervals stay real, but their breathing pattern is gone.
It is a stand-in for no breathing signal, not a recording of someone who stopped breathing.

1. How often is a reading still given, how wide is its range, and does the range still hold?
2. A possible repair: say 'no breathing rhythm found' when a minute's rhythm is no stronger
   than 95% of 99 shuffles of its own beats. Rules set before it was run; drop it if
   fewer than 70% of real minutes pass, or if minutes that fail are not at least twice as
   often wrong (error above 5) as minutes that pass, or if it adds less than 0.03 to the
   range width's AUROC for spotting errors above 5.
"""
import argparse
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'benchmark'), str(ROOT/'src')]
import datasets  # noqa: E402
import metrics  # noqa: E402
from breathlens_modulation import ppg as P  # noqa: E402
from breathlens_modulation.confidence import load_model, window_features  # noqa: E402
from breathlens_modulation.spectral import hybrid_rates  # noqa: E402

OUT = ROOT/'benchmark'/'results'/'learned'/'posthoc_no_breathing.json'
FS, W, MINUTES, SHUFFLES, READ = 4, 60, 8, 99, 3
TAPER, FREQ = np.hanning(W*FS), np.fft.rfftfreq(1024, 1/FS)


def channels(values, times):
    t = np.arange(W*FS)/FS
    rows = [np.interp(t, tt, v) for v, tt in zip(values, times)]
    return np.array([P._bandpass(x-x.mean(), FS, 4/60, 1.0) for x in rows])


def reorder(floor, height, gaps, first, rng):
    """Breathing channels after the beats, and separately the gaps between them, are put in random order."""
    o, q = rng.permutation(len(floor)), rng.permutation(len(gaps))
    tp = np.r_[first, first+np.cumsum(gaps[q])]
    return channels([floor[o], height[o], gaps[q]], [tp-.2, tp, tp[1:]])


def strength(seg, hr):
    """Share of the spectrum in its tallest bin, 5 breaths/min to half the pulse rate."""
    s = np.abs(np.fft.rfft((seg-seg.mean(1, keepdims=True))*TAPER, 1024, axis=1))**2
    s = s[:, (FREQ >= 5/60) & (FREQ <= .75) & (FREQ < hr/120)]
    return (s/s.sum(1, keepdims=True)).mean(0).max()


def reading(model, seg, raw, pk, on, fs):
    r = np.array(hybrid_rates(seg), float)
    if not np.isfinite(r).all():
        return None
    half = model.half_width(window_features(raw, fs, pk, on, seg, r), '0.9')[0]
    return float(np.median(r)), float(half), bool(np.std(r, ddof=1) <= 4)


def record(rec):
    fs, model, rng = rec['fs'], load_model(), np.random.default_rng(int(rec['id']))
    pk, on, raw = P.detect_beats(rec['ppg'], fs)
    pk, on = pk[pk > on], on[pk > on]
    ch, rows = P.modulation_channels(rec['ppg'], fs)[1], []
    for t0 in range(0, MINUTES*W, W):
        i = np.flatnonzero((pk >= t0*fs) & (pk < (t0+W)*fs))
        if len(i) < 30 or ch.shape[1] < (t0+W)*FS:
            continue
        a, b = int(t0*fs), int((t0+W)*fs)
        ref = metrics.reference(rec, t0, t0+W)
        floor, gaps = raw[on[i]], np.diff(pk[i])/fs
        height, first, hr = raw[pk[i]]-floor, pk[i][0]/fs-t0, 60/np.median(gaps)
        beat = np.r_[first, first+np.cumsum(gaps)]
        own = strength(channels([floor, height, gaps], [beat-.2, beat, beat[1:]]), hr)
        null = [reorder(floor, height, gaps, first, rng) for _ in range(SHUFFLES)]
        read = lambda seg: reading(model, seg, raw[a:b], pk[i]-a, on[i]-a, fs)
        rows.append(dict(id=rec['id'], ref=float(ref) if np.isfinite(ref) else None,
                         intact=read(ch[:, t0*FS:(t0+W)*FS]), shuffled=[read(x) for x in null[:READ]],
                         p=float(1+sum(strength(x, hr) >= own for x in null))/(SHUFFLES+1)))
    return rows


def auroc(s, y):
    d = np.asarray(s)[y][:, None]-np.asarray(s)[~y][None]
    return float(((d > 0)+.5*(d == 0)).mean())


def rank(x):
    return np.array([(x < v).sum()+((x == v).sum()+1)/2 for v in x])


def summarise(rows, draws=2000):
    g = np.random.default_rng(0)
    given = [f for r in rows for f in r['shuffled'] if f]
    real = [r['intact'] for r in rows if r['intact']]
    s = [r for r in rows if r['ref'] is not None and r['intact'] and all(r['shuffled'])]
    ids, ref = np.array([r['id'] for r in s]), np.array([r['ref'] for r in s])
    people = [np.flatnonzero(ids == i) for i in np.unique(ids)]

    def held(x):
        m = np.array([x[i].mean() for i in people])
        b = m[g.integers(0, len(m), (4000, len(m)))].mean(1)
        return dict(coverage=float(m.mean()), ci=[float(v) for v in np.percentile(b, [2.5, 97.5])])
    inside = lambda f: np.array([abs(v[0]-t) <= v[1] for v, t in zip(f, ref)], float)
    intact, width = inside([r['intact'] for r in s]), np.array([r['intact'][1] for r in s])
    shuffled = np.mean([inside([r['shuffled'][k] for r in s]) for k in range(READ)], axis=0)
    wider = np.array([np.mean([f[1] for f in r['shuffled']]) for r in s]) > width
    p, bad = np.array([r['p'] for r in s]), np.array([abs(r['intact'][0]-r['ref']) > 5 for r in s])
    both, ok = rank(width)+rank(p), p <= .05
    gains = []
    for _ in range(draws):
        k = np.concatenate([people[i] for i in g.integers(0, len(people), len(people))])
        if 0 < bad[k].sum() < len(k):
            gains.append(auroc(both[k], bad[k])-auroc(width[k], bad[k]))
    fail, passed = float(bad[~ok].mean()), float(bad[ok].mean())
    gain = auroc(both, bad)-auroc(width, bad)
    med = lambda f, j: float(np.median([x[j] for x in f]))
    return dict(
        note='Development data (BIDMC). Beats in random order stand in for no breathing signal; not recorded apnoea.',
        people=len({r['id'] for r in rows}), minutes=len(rows), shuffled_minutes=len(rows)*READ,
        reading_given=len(given)/(len(rows)*READ),
        shuffled=dict(median_rate=med(given, 0), share_12_to_20=float(np.mean([12 <= f[0] <= 20 for f in given])),
                      median_half_width=med(given, 1), marked_agreement=float(np.mean([f[2] for f in given])),
                      **held(shuffled)),
        intact=dict(median_half_width=med(real, 1), marked_agreement=float(np.mean([f[2] for f in real])),
                    **held(intact)),
        shuffled_range_wider=float(wider.mean()),
        repair=dict(scored_minutes=len(s), real_minutes_passing=float(ok.mean()), wrong_if_fail=fail,
                    wrong_if_pass=passed, ratio=fail/passed, auroc_width=auroc(width, bad),
                    auroc_width_and_test=auroc(both, bad), gain=gain,
                    gain_ci=[float(v) for v in np.percentile(gains, [2.5, 97.5])],
                    kept=bool(ok.mean() >= .7 and fail >= 2*passed and gain >= .03)))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('folder', type=Path)
    p.add_argument('--out', type=Path, default=OUT)
    a = p.parse_args(argv)
    with Pool() as pool:
        rows = [r for x in pool.imap(record, list(datasets.bidmc(a.folder))) for r in x]
    out = summarise(rows)
    a.out.write_text(json.dumps(out, indent=1)+'\n')
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
