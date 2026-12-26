# SPDX-License-Identifier: GPL-3.0-or-later
"""Does a recording look like a pulse at all? A warning for users, not part of any estimate.

The estimators always answer, so random noise also gets a rate and a range. This check
looks at each 10-second piece, using BreathLens's own beats. The four rules and their
limits are those of Orphanidou et al. (IEEE J. Biomed. Health Inform. 2015,
doi:10.1109/JBHI.2014.2338351), who used a different beat detector:

1. mean pulse rate 40 to 180 beats/min;
2. no gap between beats over 3 s;
3. longest over shortest beat interval below 2.2;
4. beats look alike: their mean correlation with the average beat is at least 0.86.

A minute is unclear when fewer than half of its pieces pass; that step is a choice made
here. This version is a guard against unusable input and has not been validated: its
sensitivity and false-alarm rate are unknown. An irregular heartbeat can fail rule 3 with
a good sensor signal, so the result is a reason to look, not a verdict.
Rates, ranges and saved results do not depend on it.
"""
import numpy as np

PIECE = 10
MIN_CORRELATION = 0.86


def clear_piece(raw, peaks, fs):
    """True when the beats at ``peaks`` (indices into the 10 s piece ``raw``) pass all four rules."""
    if len(peaks) < 3:
        return False
    intervals = np.diff(peaks)/fs
    if not 40 <= 60/np.mean(intervals) <= 180 or intervals.max() > 3 or intervals.max() >= 2.2*intervals.min():
        return False
    half = int(np.median(intervals)*fs/2)
    beats = np.array([raw[p-half:p+half+1] for p in peaks if p >= half and p+half < len(raw)])
    if len(beats) < 2 or (np.ptp(beats, axis=1) == 0).any():
        return False
    average = beats.mean(axis=0)
    if np.ptp(average) == 0:
        return False
    return bool(np.mean([np.corrcoef(b, average)[0, 1] for b in beats]) >= MIN_CORRELATION)


def unclear_minutes(beats, fs, minutes):
    """Zero-based indices of the minutes without a clear pulse."""
    raw, peaks = beats['raw'], beats['peaks']
    out = []
    for m in range(minutes):
        passed = 0
        starts = range(60*m, 60*(m+1), PIECE)
        for s in starts:
            a, b = int(s*fs), int((s+PIECE)*fs)
            passed += clear_piece(raw[a:b], peaks[(peaks >= a) & (peaks < b)]-a, fs)
        if 2*passed < len(starts):
            out.append(m)
    return out
