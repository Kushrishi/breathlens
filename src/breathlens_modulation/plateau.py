# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in Count Advanced variant that treats a flat run of equal samples as one point.

RRest CtA.m, and the byte-identical adaptation in count_advanced.py, finds a
turning point only where samples strictly rise then strictly fall (or the
reverse). A peak or trough spread over two or more equal samples is missed,
and on regular signals the amplitude threshold can then remove the remaining
extrema until the minute is withheld. Integer-valued or quantized channels are
affected most.

This variant first collapses each run of equal consecutive samples to one point
at the run's centre, then applies the same threshold, truncation and rate rule.
On input without adjacent equal samples it returns exactly the RRest-faithful
result. It is not part of RRest and is off by default.
"""
import numpy as np

NAME = 'count-advanced-plateau-merge-v1'


def count_advanced_plateau(trace, fs=4):
    x = np.asarray(trace, dtype=float)
    if x.ndim != 1 or len(x) < 3 or not np.isfinite(x).all():
        return np.nan
    starts = np.r_[0, np.flatnonzero(np.diff(x) != 0) + 1]
    ends = np.r_[starts[1:], len(x)] - 1
    values = x[starts]
    positions = (starts + ends) / 2
    if len(values) < 3:
        return np.nan
    slope = np.diff(values)
    turns = np.flatnonzero(((slope[:-1] > 0) & (slope[1:] < 0)) | ((slope[:-1] < 0) & (slope[1:] > 0))) + 1
    if len(turns) < 3:
        return np.nan
    threshold = .3*np.percentile(abs(np.diff(values[turns])), 75, method='hazen')
    while len(turns) >= 3:
        amplitudes = abs(np.diff(values[turns]))
        smallest = int(np.argmin(amplitudes))
        if amplitudes[smallest] > threshold:
            break
        turns = np.delete(turns, [smallest, smallest+1])
    if len(turns) < 3:
        return np.nan
    if values[turns[0]] < values[turns[1]]:
        turns = turns[1:]
    if values[turns[-1]] < values[turns[-2]]:
        turns = turns[:-1]
    if len(turns) < 3:
        return np.nan
    cycles = (len(turns)-1)/2
    return float(60*fs*cycles/(positions[turns[-1]]-positions[turns[0]]))


def estimates_plateau(envelopes):
    """Same fusion rule as count_advanced.estimates, using the plateau-merging estimator."""
    channels = np.array([count_advanced_plateau(x) for x in envelopes])
    if not np.isfinite(channels).all():
        return [*channels, np.nan, np.nan]
    fused = np.mean(channels) if channels.std(ddof=1) <= 4 else np.nan
    return [*channels, np.median(channels), fused]
