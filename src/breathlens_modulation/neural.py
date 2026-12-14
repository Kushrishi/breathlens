# SPDX-License-Identifier: GPL-3.0-or-later
"""A small convolutional network that reads the three 4 Hz modulation channels of one
minute (240 samples) and returns a breathing rate.

Trained on CapnoBase, BIDMC and 150 VitalDB surgical cases (benchmark/learned/neural.py,
protocol in benchmark/learned/PROTOCOL.md). Three networks trained with different seeds
are averaged. Weights ship in assets/neural_rate.npz (float16) and run here with NumPy
and SciPy only. Each network outputs a probability over 4 to 60 breaths/min in 0.5
steps; its estimate is the mean of that distribution.
"""
from functools import lru_cache
from importlib.resources import files

import numpy as np
from scipy.special import erf

NAME = 'neural-cnn-v1'
BINS = np.arange(4, 60.01, 0.5)
SAMPLES = 240


@lru_cache(maxsize=1)
def load_weights():
    with (files('breathlens_modulation')/'assets'/'neural_rate.npz').open('rb') as handle:
        data = np.load(handle)
        return {k: data[k].astype(np.float64) for k in data.files}


def _conv(x, w, b):
    """x (c, n), w (o, c, 7), same padding."""
    k = w.shape[2]
    pad = np.pad(x, ((0, 0), (k//2, k//2)))
    cols = np.stack([pad[:, i:i+x.shape[1]] for i in range(k)], axis=2)  # (c, n, k)
    return np.einsum('cnk,ock->on', cols, w)+b[:, None]


def _gelu(x):
    return 0.5*x*(1+erf(x/np.sqrt(2)))


def _adaptive_avg(x, size):
    n = x.shape[1]
    out = np.empty((x.shape[0], size))
    for i in range(size):
        a, b = (i*n)//size, -((-(i+1)*n)//size)
        out[:, i] = x[:, a:b].mean(axis=1)
    return out


def _forward(x, w, net):
    for layer in range(10):
        p = f'{net}.conv{layer}'
        x = _gelu(_conv(x, w[p+'.w'], w[p+'.b']))
        if layer % 2 == 1:
            n = x.shape[1]//2*2
            x = x[:, :n].reshape(x.shape[0], -1, 2).max(axis=2)
    x = _adaptive_avg(x, 8).reshape(-1)
    x = _gelu(w[f'{net}.fc1.w']@x+w[f'{net}.fc1.b'])
    z = w[f'{net}.fc2.w']@x+w[f'{net}.fc2.b']
    z = np.exp(z-z.max())
    return float((z/z.sum())@BINS)


def rate(channels):
    """Breathing rate (breaths/min) for one minute of the three channels, or nan."""
    x = np.asarray(channels, dtype=float)
    if x.shape != (3, SAMPLES) or not np.isfinite(x).all() or (x.std(axis=1) == 0).any():
        return np.nan
    x = (x-x.mean(axis=1, keepdims=True))/(x.std(axis=1, keepdims=True)+1e-6)
    w = load_weights()
    nets = sorted({k.split('.')[0] for k in w})
    return float(np.mean([_forward(x, w, n) for n in nets]))
