# SPDX-License-Identifier: GPL-3.0-or-later
"""Raw photoplethysmogram (PPG) to the three 4 Hz modulation channels.

Pipeline, fixed before the public benchmark in benchmark/ was run:

1. Beats. A two-moving-average detector in the style of Elgendi et al. (2013)
   runs on the PPG band-passed to 0.5-8 Hz (2nd-order Butterworth, zero phase).
   Peaks closer than 0.25 s keep the larger one. Each peak is refined to the
   maximum of the 35 Hz low-passed PPG within 0.1 s, and its onset is the
   minimum between the previous peak (at most 1.5 s back) and this peak.
2. Features per beat. Pulse floor = PPG at the onset, pulse amplitude = peak
   minus onset, pulse interval = time between consecutive peaks.
3. Channels. Each feature series is linearly interpolated onto a 4 Hz clock
   that starts at the first PPG sample, mean-removed and band-passed to
   4-60 breaths/min (2nd-order Butterworth, zero phase).

This is a reimplementation of the feature-based extraction described by
Charlton and colleagues (Physiol. Meas. 2016) and Karlen and colleagues (IEEE
TBME 2013). It is not their code.
"""
import numpy as np
from scipy import signal

FS_OUT = 4.0
BAND_BPM = (4.0, 60.0)


def _bandpass(x, fs, lo, hi, order=2):
    sos = signal.butter(order, [lo, hi], btype='band', fs=fs, output='sos')
    return signal.sosfiltfilt(sos, x)


def _lowpass(x, fs, hi, order=4):
    sos = signal.butter(order, hi, btype='low', fs=fs, output='sos')
    return signal.sosfiltfilt(sos, x)


def detect_beats(ppg, fs):
    """Return (peaks, onsets) as sample indices of the PPG, and the low-passed PPG."""
    ppg = np.asarray(ppg, dtype=float)
    if ppg.ndim != 1 or not np.isfinite(ppg).all():
        raise ValueError('PPG must be one finite series. Interpolate or trim missing samples first.')
    if fs < 20:
        raise ValueError('PPG sampling rate must be at least 20 Hz.')
    if len(ppg) < 10*fs:
        raise ValueError('PPG must be at least 10 seconds long.')
    x = _bandpass(ppg, fs, 0.5, 8.0)
    y = np.clip(x, 0, None)**2
    w1 = max(1, int(round(0.111*fs)))
    w2 = max(1, int(round(0.667*fs)))
    ma_peak = np.convolve(y, np.ones(w1)/w1, mode='same')
    ma_beat = np.convolve(y, np.ones(w2)/w2, mode='same')
    blocks = ma_peak > ma_beat + 0.02*np.mean(y)
    edges = np.flatnonzero(np.diff(blocks.astype(int)))
    if blocks[0]:
        edges = np.r_[-1, edges]
    if blocks[-1]:
        edges = np.r_[edges, len(blocks)-1]
    peaks = [s+int(np.argmax(x[s:e])) for s, e in zip(edges[::2]+1, edges[1::2]+1) if e-s >= w1]
    keep = []
    for p in peaks:
        if keep and p-keep[-1] < 0.25*fs:
            if x[p] > x[keep[-1]]:
                keep[-1] = p
        else:
            keep.append(p)
    raw = _lowpass(ppg, fs, min(35.0, 0.45*fs))
    r = int(0.1*fs)
    pk = np.array([max(0, p-r)+int(np.argmax(raw[max(0, p-r):p+r+1])) for p in keep], dtype=int)
    onsets = []
    for i, p in enumerate(pk):
        lo = max(pk[i-1] if i else 0, p-int(1.5*fs))
        onsets.append(lo+int(np.argmin(raw[lo:p+1])) if p > lo else p)
    return pk, np.array(onsets, dtype=int), raw


def beat_features(raw, peaks, onsets, fs):
    """((values, times) for floor, amplitude and interval). Floor sits at the onset, amplitude
    at the peak, and each interval at the later of its two peaks."""
    return ((raw[onsets], onsets/fs), (raw[peaks]-raw[onsets], peaks/fs), (np.diff(peaks/fs), peaks[1:]/fs))


def modulation_channels(ppg, fs):
    """Return (seconds, channels, beats): a 4 Hz clock, a (3, n) array of floor, amplitude
    and interval channels, and a dict with the beat peak and onset sample indices and the
    low-passed PPG they were measured on."""
    pk, on, raw = detect_beats(ppg, fs)
    good = pk > on
    pk, on = pk[good], on[good]
    if len(pk) < 4:
        raise ValueError('Fewer than four pulses were detected.')
    t = np.arange(0, len(ppg)/fs, 1/FS_OUT)
    channels = []
    for values, times in beat_features(raw, pk, on, fs):
        v = np.interp(t, times, values)
        channels.append(_bandpass(v-np.mean(v), FS_OUT, BAND_BPM[0]/60, BAND_BPM[1]/60))
    return t, np.array(channels), dict(peaks=pk, onsets=on, raw=raw)
