"""Signal-quality features for a 10-second fingertip camera PPG at 30 Hz.

The same features are computed in web/camera/quality.js; tests/test_camera_port.py
checks that the two agree. Every feature is cheap enough to run on a phone each second.
"""
import numpy as np

from breathlens_modulation.ppg import _bandpass, detect_beats

FS = 30
GRID = 0.5+0.05*np.arange(151)                # Hz, spectrum grid, 0.5 to 8 in 0.05 steps
NAMES = ("concentration", "template_r", "ibi_cv", "hr_mismatch", "drift_ratio", "kurtosis", "perfusion")


def spectrum(x, fs=FS):
    """Power of the Hann-windowed signal at GRID by direct DFT."""
    n = len(x)
    w = 0.5-0.5*np.cos(2*np.pi*np.arange(n)/(n-1))
    xw = (x-np.mean(x))*w
    k = np.arange(n)
    z = np.exp(-2j*np.pi*np.outer(GRID/fs, k))
    return np.abs(z@xw)**2


def features(ppg, fs=FS):
    """Seven quality features, all finite."""
    ppg = np.asarray(ppg, float)
    x = _bandpass(ppg, fs, 0.5, 8.0)
    p = spectrum(x, fs)
    i0 = 2+int(np.argmax(p[2:57]))                # pulse peak in 0.6 to 3.3 Hz
    f0 = GRID[i0]
    idx = np.arange(len(GRID))
    near = (np.abs(idx-i0) <= 2) | (np.abs(idx-(2*i0+10)) <= 2)   # within 0.1 Hz of f0 or 2 f0
    total = p.sum()
    concentration = float(p[near].sum()/total) if total > 0 else 0.0
    peaks, _, _ = detect_beats(ppg, fs)
    template_r, ibi_cv, hr_mismatch = 0.0, 1.0, 1.0
    if len(peaks) >= 3:
        ibi = np.diff(peaks)
        ibi_cv = float(np.std(ibi)/np.mean(ibi))
        hr_mismatch = float(abs(60*fs/np.median(ibi)-60*f0)/(60*f0))
        w = int(np.median(ibi))
        a, b = w//3, w-w//3
        segs = np.array([x[q-a:q+b] for q in peaks if q-a >= 0 and q+b <= len(x)])
        if len(segs) >= 2:
            t = segs.mean(axis=0)
            rs = [np.corrcoef(s, t)[0, 1] for s in segs]
            template_r = float(np.mean(np.nan_to_num(rs)))
    drift_ratio = float(np.std(ppg-x)/(np.std(x)+1e-12))
    c = x-np.mean(x)
    m2 = np.mean(c**2)
    kurtosis = float(np.mean(c**4)/m2**2-3) if m2 > 0 else 0.0
    perfusion = float(np.std(x)/(abs(np.mean(ppg))+1e-9))
    return dict(concentration=concentration, template_r=template_r, ibi_cv=min(ibi_cv, 1.0),
                hr_mismatch=min(hr_mismatch, 1.0), drift_ratio=float(np.log10(drift_ratio+1e-6)),
                kurtosis=min(kurtosis, 20.0), perfusion=float(np.log10(perfusion+1e-9)))


def heart_rate(ppg, fs=FS):
    peaks, _, _ = detect_beats(np.asarray(ppg, float), fs)
    return 60*fs/np.median(np.diff(peaks)) if len(peaks) >= 3 else np.nan
