# SPDX-License-Identifier: GPL-3.0-or-later
"""Autoregressive (AR) spectral rates and the opt-in hybrid estimator.

`channel_ar_rate` follows the spectral step of Pimentel and colleagues (IEEE
TBME 2017): Burg AR models of orders 2 to 19 are fitted to a mean-removed
window; their amplitude spectra on 4-65 breaths/min (0.1 steps) are each
normalised to a peak of one, and the peak of the median spectrum is the rate.
`pimentel_style_rate` takes the median over all three channels and all
orders, as that paper does. Both are reimplementations from the paper's
description, not the authors' code.

`estimates_hybrid` is the estimator selected by the pre-declared screen in
benchmark/PROTOCOL.md: the median of six rates, the three Count Advanced
channel rates and the three per-channel AR rates. Its fused output is that
median when the six rates have a sample SD of at most 4 breaths/min, and is
withheld otherwise. It is not part of RRest and is off by default.
"""
import numpy as np

from .count_advanced import count_advanced

NAME = 'hybrid-median6-v1'
ORDERS = range(2, 20)
RANGE_BPM = (4.0, 65.0)


def burg(x, max_order):
    """Burg recursion. Returns [(a, e)] for orders 1..max_order, with a[0] == 1."""
    x = np.asarray(x, dtype=float)
    x = x-np.mean(x)
    f, b = x[1:].copy(), x[:-1].copy()
    a, e = np.array([1.0]), float(np.dot(x, x)/len(x))
    fits = []
    for _ in range(max_order):
        den = np.dot(f, f)+np.dot(b, b)
        k = -2*np.dot(f, b)/den if den > 0 else 0.0
        a = np.r_[a, 0.0]+k*np.r_[a, 0.0][::-1]
        e *= 1-k*k
        fits.append((a.copy(), e))
        f, b = (f+k*b)[1:], (b+k*f)[:-1]
    return fits


def _spectra(x, fs):
    freqs = np.arange(RANGE_BPM[0], RANGE_BPM[1]+0.01, 0.1)/60
    fits = burg(x, max(ORDERS))
    z = np.exp(-2j*np.pi*np.outer(freqs/fs, np.arange(max(ORDERS)+1)))
    spectra = []
    for p in ORDERS:
        a, e = fits[p-1]
        s = np.sqrt(e/np.abs(z[:, :len(a)]@a)**2)
        spectra.append(s/np.max(s))
    return freqs, spectra


def channel_ar_rate(trace, fs=4):
    x = np.asarray(trace, dtype=float)
    if x.ndim != 1 or len(x) < 2*max(ORDERS) or not np.isfinite(x).all() or np.ptp(x) == 0:
        return np.nan
    freqs, spectra = _spectra(x, fs)
    return float(60*freqs[int(np.argmax(np.median(spectra, axis=0)))])


def pimentel_style_rate(envelopes, fs=4):
    """Peak of the median normalised AR spectrum over all channels and orders (comparator)."""
    all_spectra = []
    for x in envelopes:
        x = np.asarray(x, dtype=float)
        if len(x) < 2*max(ORDERS) or not np.isfinite(x).all() or np.ptp(x) == 0:
            return np.nan
        freqs, spectra = _spectra(x, fs)
        all_spectra.extend(spectra)
    return float(60*freqs[int(np.argmax(np.median(all_spectra, axis=0)))])


def hybrid_rates(envelopes, fs=4):
    """The six input rates: Count Advanced then AR, each in floor, amplitude, interval order."""
    return [count_advanced(x, fs) for x in envelopes]+[channel_ar_rate(x, fs) for x in envelopes]


def estimates_hybrid(envelopes):
    """[three Count Advanced rates, six-rate median, agreement median], like estimates()."""
    six = np.array(hybrid_rates(envelopes))
    if not np.isfinite(six).all():
        return [*six[:3], np.nan, np.nan]
    median = float(np.median(six))
    return [*six[:3], median, median if np.std(six, ddof=1) <= 4 else np.nan]
