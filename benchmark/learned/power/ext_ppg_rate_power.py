# SPDX-License-Identifier: GPL-3.0-or-later
"""Power of PROTOCOL_EXT_PPG_RATE.md's primaries under stated assumptions.

Synthetic only: no MIMIC-III-Ext-PPG value is used. Every assumption below is a
guess written before the data were opened; the simulation shows which designs
can end "not established" because of size, not to predict the result.

    python benchmark/learned/power/ext_ppg_rate_power.py [--sims 200] [--draws 1000]
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ext_ppg_rate as e  # noqa: E402

SEED = 20261225
PEOPLE = (150, 300, 600, 900)


def cohort(rng, people, windows, fast_bias, persist=0.8, ref_error_share=0.10):
    """Each patient has a mean rate (N(19.9, 5)); windows follow an AR(1) around it
    (SD 3, lag-1 correlation `persist`), so the preceding window carries the
    breathing state. A share of windows has a gross reference error (±8). Network
    error = fast_bias above 24.5 true breaths/min, -0.3 per breath above 20 below
    that, plus a patient offset (SD 2) and noise (SD 2.5)."""
    person, ref, prev, net, hyb = [], [], [], [], []
    for p in range(people):
        mu = rng.normal(19.9, 5.0)
        x = np.empty(windows)
        x[0] = mu + rng.normal(0, 3)
        for t in range(1, windows):
            x[t] = mu + persist*(x[t-1]-mu) + rng.normal(0, 3*np.sqrt(1-persist**2))
        true = np.clip(x, 4, 60)
        bad = rng.random(windows) < ref_error_share
        r = true + np.where(bad, rng.choice([-8, 8], windows), rng.normal(0, 0.7, windows))
        bias = np.where(true > 24.5, fast_bias, -0.3*np.maximum(true-20, 0))
        n = true + bias + rng.normal(0, 2.0) + rng.normal(0, 2.5, windows)
        person += [str(p)]*windows
        ref.append(r)
        prev.append(np.r_[np.nan, r[:-1]])
        net.append(n)
        hyb.append(true + 0.8*bias + rng.normal(0, 3.5, windows))
    return dict(person=np.array(person), ref=np.concatenate(ref), prev_ref=np.concatenate(prev),
                net=np.concatenate(net), hyb=np.concatenate(hyb))


def p3_cohort(rng, people, windows, ratio, tracking):
    """Absolute errors with patient-varying spread; the learned half-width tracks the
    spread with exponent `tracking` (below 0 = wide where errors are small; 0 = width says nothing about error, as Tests 5
    and 6 suggested post hoc; 1 = proportional), has mean `ratio` x 8.057, and
    covers 85% overall. The
    constant is the saved ±8.057; its coverage follows from the error spread."""
    person, err, w = [], [], []
    for p in range(people):
        s = np.exp(rng.normal(0, 0.45))
        err.append(np.abs(rng.normal(0, s, windows)))
        w.append(np.full(windows, s**tracking*np.exp(rng.normal(0, 0.25))))
        person += [str(p)]*windows
    err, w = np.concatenate(err), np.concatenate(w)
    w *= ratio*8.057/w.mean()
    lo, hi = 0.01, 100.0
    for _ in range(60):
        k = (lo+hi)/2
        lo, hi = (k, hi) if np.mean(err*k <= w) > 0.85 else (lo, k)
    return np.array(person), err*lo, w, 8.057


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument('--sims', type=int, default=200)
    a.add_argument('--draws', type=int, default=1000)
    a.add_argument('--out', type=Path)
    a.add_argument('--people', type=int, nargs='*')
    args = a.parse_args(argv)
    e.DRAWS = args.draws
    global PEOPLE
    PEOPLE = tuple(args.people) if args.people else PEOPLE
    rng = np.random.default_rng(SEED)
    res = dict(note='synthetic assumptions only; sims and bootstrap draws reduced for speed',
               sims=args.sims, draws=args.draws, p1_p2=[], p3=[])
    for people in PEOPLE:
        for fast_bias in (-12.0, -5.0, -1.0):
            tally = {}
            for _ in range(args.sims):
                d = cohort(rng, people, 40, fast_bias)
                s = d['net'] - d['ref']
                v1 = e.under_reading(s, d['person'], d['ref'] > e.FAST, 'P1')
                v2 = e.under_reading(s, d['person'], np.isfinite(d['prev_ref']) & (d['prev_ref'] > e.FAST), 'P2')
                k = (v1['verdict'], v2['verdict'])
                tally[k] = tally.get(k, 0) + 1
                fastpeople = v1['people_with_10']
            res['p1_p2'].append(dict(people=people, windows_each=40, fast_bias=fast_bias,
                                     last_people_with_10_fast=fastpeople,
                                     share={f'{a}|{b}': n/args.sims for (a, b), n in sorted(tally.items())}))
            print(res['p1_p2'][-1], flush=True)
    for people in PEOPLE:
        for tracking, ratio in ((0.0, 1.06), (-0.5, 1.43), (0.0, 1.43), (1.0, 1.0), (1.0, 1.43)):
            tally, gaps = {}, []
            for _ in range(args.sims):
                person, err, w, c = p3_cohort(rng, people, 40, ratio, tracking)
                r = e.fixed_width(err, w, c, person, e.ALPHA)
                tally[r['verdict']] = tally.get(r['verdict'], 0) + 1
                gaps.append(r['constant_coverage'] - r['learned_coverage'])
            res['p3'].append(dict(people=people, tracking=tracking, ratio=ratio, mean_coverage_gap=float(np.mean(gaps)),
                                  share={k: n/args.sims for k, n in sorted(tally.items())}))
            print(res['p3'][-1], flush=True)
    if args.out:
        args.out.write_text(json.dumps(res, indent=1)+'\n')


if __name__ == '__main__':
    main()
