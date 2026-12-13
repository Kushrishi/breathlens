# SPDX-License-Identifier: GPL-3.0-or-later
"""Window references and per-record summaries for benchmark/run.py."""
import numpy as np


def breath_rate(breaths, t0, t1):
    """Mean rate from consecutive annotated breaths inside [t0, t1]; nan with fewer than two."""
    b = breaths[(breaths >= t0) & (breaths <= t1)]
    return 60*(len(b)-1)/(b[-1]-b[0]) if len(b) >= 2 else np.nan


def reference(rec, t0, t1, agreement=2.0):
    """Reference rate for one window, or nan when the window is excluded."""
    if any(a < t1 and b > t0 for a, b in rec['ref_artefacts']):
        return np.nan
    if rec.get('breaths') is None:
        fs = rec['fs']
        if rec['missing'][int(t0*fs):int(t1*fs)].any():
            return np.nan
        v = rec['rr_numeric'][int(t0):int(t1)]
        v = v[np.isfinite(v)]
        if len(v) < 3 or v.max()-v.min() > 2:
            return np.nan
        return float(np.median(v))
    rates = [breath_rate(b, t0, t1) for b in rec['breaths']]
    if not np.all(np.isfinite(rates)):
        return np.nan
    if agreement is not None and len(rates) == 2 and abs(rates[0]-rates[1]) > agreement:
        return np.nan
    return float(np.mean(rates))


def summarise(records, method, min_reference=None):
    """records: {id: [row]}, each row has 'ref' and method outputs.

    Returns the per-record MAE median and quartiles (as in Pimentel et al. 2017, Table I),
    the per-record MAE mean and SD, mean % of windows with an estimate, and pooled statistics."""
    maes, kept, errors = [], [], []
    for rows in records.values():
        rows = [r for r in rows if min_reference is None or r['ref'] >= min_reference]
        if not rows:
            continue
        est = np.array([np.nan if r[method] is None else r[method] for r in rows], dtype=float)
        ref = np.array([r['ref'] for r in rows], dtype=float)
        ok = np.isfinite(est)
        kept.append(100*ok.mean())
        if ok.any():
            maes.append(float(np.mean(np.abs(est[ok]-ref[ok]))))
            errors.extend(est[ok]-ref[ok])
    maes, errors = np.array(maes), np.array(errors)
    if not len(maes):
        return dict(records=len(kept), records_with_estimates=0, windows=0, kept_mean=float(np.mean(kept)) if kept else 0.0)
    return dict(records=len(kept), records_with_estimates=len(maes), windows=len(errors),
                mae_median=float(np.median(maes)), mae_q1=float(np.percentile(maes, 25)),
                mae_q3=float(np.percentile(maes, 75)), mae_mean=float(np.mean(maes)), mae_sd=float(np.std(maes)),
                kept_mean=float(np.mean(kept)), kept_sd=float(np.std(kept)),
                pooled_mae=float(np.mean(np.abs(errors))), bias=float(np.mean(errors)),
                loa_low=float(np.mean(errors)-1.96*np.std(errors, ddof=1)),
                loa_high=float(np.mean(errors)+1.96*np.std(errors, ddof=1)),
                within_2=float(100*np.mean(np.abs(errors) <= 2)))


def per_record_mae(records, method):
    out = {}
    for rid, rows in records.items():
        est = np.array([np.nan if r[method] is None else r[method] for r in rows], dtype=float)
        ref = np.array([r['ref'] for r in rows], dtype=float)
        ok = np.isfinite(est)
        if ok.any():
            out[rid] = float(np.mean(np.abs(est[ok]-ref[ok])))
    return out


def paired(records, a, b, seed=20261213, draws=5000):
    """Median per-record MAE difference a-b with a percentile bootstrap 95% CI over records."""
    ma, mb = per_record_mae(records, a), per_record_mae(records, b)
    ids = sorted(set(ma) & set(mb))
    d = np.array([ma[i]-mb[i] for i in ids])
    rng = np.random.default_rng(seed)
    boots = [np.median(d[rng.integers(0, len(d), len(d))]) for _ in range(draws)]
    return dict(records=len(d), median_difference=float(np.median(d)), ci_low=float(np.percentile(boots, 2.5)),
                ci_high=float(np.percentile(boots, 97.5)), a_better=int(np.sum(d < 0)), b_better=int(np.sum(d > 0)))
