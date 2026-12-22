# SPDX-License-Identifier: GPL-3.0-or-later
"""Ceiling check for a better centre (PROTOCOL_RANGE_WIDTH.md, "Ceiling").

    python benchmark/learned/range_width_ceiling.py TEST2_DIR PERFORM_DIR --out range_width_ceiling.json

Development data only. For each reference-rate band it reports the network's error
and the error of an oracle that picks, per window, whichever of the eight saved
estimates (network, six channel rates, Pimentel-style rate) is closest to the
reference. No estimate here is fitted or tuned.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
import range_v3  # noqa: E402
import range_v5  # noqa: E402

RESULT = ROOT/'benchmark'/'results'/'learned'/'range_width_ceiling.json'
TARGET = 4.5
BANDS = (('<=8', 0, 8.5), ('9-11', 8.5, 11.5), ('12-20', 11.5, 20.5), ('21-24', 20.5, 24.5), ('>=25', 24.5, 99))


def load(path):
    z = np.load(path)
    ok = np.isfinite(z['neural'])
    return dict(ref=z['ref'][ok], neural=z['neural'][ok], rates=z['rates'][ok], pim=z['pim'][ok],
                t0=z['t0'][ok], rec=np.array([range_v3.person(r) for r in np.asarray(z['record'])[ok]]))


def p(x, q):
    return float(np.percentile(x, q)) if len(x) else None


def summary(w):
    est = np.column_stack([w['neural'], w['rates'], w['pim']])
    e = np.abs(w['neural']-w['ref'])
    oracle = np.nanmin(np.abs(est-w['ref'][:, None]), 1)
    iqr = np.nanpercentile(est, 75, 1)-np.nanpercentile(est, 25, 1)
    agree = (np.abs(w['neural']-np.nanmedian(est, 1)) <= 2) & (iqr <= 2)
    miss = e > TARGET
    step = []
    for r in np.unique(w['rec']):
        i = np.flatnonzero(w['rec'] == r)
        ref = dict(zip(np.round(w['t0'][i], 1), w['ref'][i]))
        step += [abs(ref[t+60]-v) for t, v in ref.items() if t+60 in ref]
    out = dict(windows=int(len(e)), people=int(len(np.unique(w['rec']))),
               network_abs_error_p90=p(e, 90), oracle_best_of_8_p90=p(oracle, 90),
               share_beyond_target=float(miss.mean()),
               estimators_agree_share=float(agree.mean()), network_p90_when_estimators_agree=p(e[agree], 90),
               misses_with_estimators_agreeing=float((miss & agree).sum()/max(miss.sum(), 1)),
               reference_change_over_60s_p50_p90=[p(step, 50), p(step, 90)], bands={})
    for name, lo, hi in BANDS:
        m = (w['ref'] > lo) & (w['ref'] <= hi)
        out['bands'][name] = dict(windows=int(m.sum()), people=int(len(np.unique(w['rec'][m]))),
                                  network_median_signed_error=p(w['neural'][m]-w['ref'][m], 50),
                                  network_abs_error_p90=p(e[m], 90), oracle_best_of_8_p90=p(oracle[m], 90))
    return out


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('test2_dir', type=Path)
    a.add_argument('perform_dir', type=Path)
    a.add_argument('--out', type=Path, default=RESULT)
    a = a.parse_args(argv)
    parts = [load(a.test2_dir/f'w60_test2_spontaneous_{s}.npz') for s in ('middle', 'end')]
    t2 = {k: np.concatenate([q[k] for q in parts]) for k in parts[0]}
    t2 = {k: v[range_v5.cal_rows(t2['rec'])] for k, v in t2.items()}
    out = dict(protocol='benchmark/learned/PROTOCOL_RANGE_WIDTH.md', target_half_width=TARGET,
               test2_cal=summary(t2), perform_train_a=summary(load(a.perform_dir/'w60_train_a.npz')))
    a.out.write_text(json.dumps(out, indent=1)+'\n')


if __name__ == '__main__':
    main()
