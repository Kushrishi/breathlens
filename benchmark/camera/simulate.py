"""Make a clinical PPG look like a phone camera's fingertip brightness signal.

Parameters are fixed in PROTOCOL.md and come from BUT PPG good-quality records. The
output is what the camera page analyses: brightness resampled to a uniform 30 Hz
clock from irregular frame times, by the same linear interpolation as
web/camera/capture.js (`resampleUniform`).
"""
import numpy as np
from scipy import signal

FPS = 30.0
DC = 200.0
PERFUSION = 0.0048
CONDITIONS = {
    "typical": dict(drop=0.01, noise=0.08, drift=False),
    "hard": dict(drop=0.03, noise=0.20, drift=True),
}


def resample_uniform(times, values, fs=FPS):
    """Uniform clock from the first frame time, linear interpolation (camera page rule)."""
    n = int(np.floor((times[-1]-times[0])*fs))+1
    grid = times[0]+np.arange(n)/fs
    return np.interp(grid, times, values)


def camera_signal(ppg, fs, condition, seed):
    """Brightness at 30 Hz for the given condition ('typical' or 'hard')."""
    c = CONDITIONS[condition]
    rng = np.random.default_rng(seed)
    ppg = np.asarray(ppg, float)
    sos = signal.butter(2, [0.5, 8.0], btype="band", fs=fs, output="sos")
    unit = (ppg-ppg.mean())/np.std(signal.sosfiltfilt(sos, ppg))
    brightness = DC-PERFUSION*DC*unit            # more blood, less light
    pulse_sd = PERFUSION*DC
    duration = len(ppg)/fs
    times = np.arange(0, duration-1/fs, 1/FPS)
    times = np.sort(np.clip(times+rng.normal(0, 0.003, len(times)), 0, duration-1/fs))
    keep = rng.random(len(times)) >= c["drop"]
    keep[0] = keep[-1] = True
    times = times[keep]
    t_src = np.arange(len(ppg))/fs
    frames = np.interp(times, t_src, brightness)
    frames = frames+rng.normal(0, c["noise"]*pulse_sd, len(frames))
    if c["drift"]:
        walk = np.cumsum(rng.normal(0, 1, len(frames)))
        walk = signal.sosfiltfilt(signal.butter(2, 0.1, fs=FPS, output="sos"), walk)
        walk = (walk-walk.mean())/(walk.std()+1e-12)
        step_at = rng.uniform(times[0], times[-1])
        frames = frames+pulse_sd*walk+3*pulse_sd*(times >= step_at)
    return resample_uniform(times, frames)
