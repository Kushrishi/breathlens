# SPDX-License-Identifier: GPL-3.0-or-later
"""A learned range for each breathing-rate reading.

The hybrid estimate is the median of six rates (three Count Advanced, three
autoregressive). How far it is likely to be from the truth depends on how
clean the pulse is and how well the six rates agree. A small gradient-boosted
tree model, trained on three public datasets, reads 30 signal-quality features
of a window and returns a scale s; the reading's range is the estimate plus or
minus q * s, where q was set by split conformal calibration on recordings the
model was not fitted on, so that about 90% of ranges contained the reference
rate there. Wider ranges mean "check this reading".

The model ships as JSON (assets/confidence_model.json) and is evaluated here
with NumPy only. Training and evaluation: benchmark/learned/. The range is a
research output, not a clinical alarm limit.
"""
import json
from importlib.resources import files

import numpy as np
from scipy import signal

FEATURE_NAMES = [
    'rate_median', 'rate_sd', 'rate_mad', 'rate_range', 'cta_ar_gap', 'n_agree_2bpm',
    'cta_sd', 'ar_sd',
    'hr_bpm', 'ibi_cv', 'ibi_bad_frac', 'amp_cv', 'template_corr', 'template_corr_min', 'beats_per_expected',
    'ppg_skew', 'ppg_kurt', 'ppg_clip_frac',
    'floor_peak_frac', 'amp_peak_frac', 'ibi_peak_frac',
    'floor_ar_cta_gap', 'amp_ar_cta_gap', 'ibi_ar_cta_gap',
    'chan_corr_fa', 'chan_corr_fi', 'chan_corr_ai',
    'resp_hr_ratio', 'rate_over_hr_half', 'spec_entropy_mean',
]


def _peak_fraction(x, fs, rate):
    f, pxx = signal.periodogram(x - x.mean(), fs=fs, nfft=1024)
    band = (f >= 4/60) & (f <= 60/60)
    total = pxx[band].sum()
    if total <= 0:
        return 0.0, 1.0
    near = band & (np.abs(f*60 - rate) <= 2)
    p = pxx[band]/total
    entropy = float(-(p[p > 0]*np.log(p[p > 0])).sum()/np.log(band.sum()))
    return float(pxx[near].sum()/total), entropy


def window_features(raw, fs, peaks, onsets, channels, rates):
    rates = np.asarray(rates, float)
    cta, ar = rates[:3], rates[3:]
    med = float(np.median(rates))
    feats = [med, rates.std(ddof=1), float(np.median(np.abs(rates-med))), float(np.ptp(rates)),
             abs(float(np.median(cta)-np.median(ar))), float(np.sum(np.abs(rates-med) <= 2)),
             cta.std(ddof=1), ar.std(ddof=1)]
    dur = len(raw)/fs
    if len(peaks) >= 3:
        ibi = np.diff(peaks)/fs
        hr = 60/np.median(ibi)
        amp = raw[peaks]-raw[onsets]
        ibi_cv = float(np.std(ibi)/np.mean(ibi))
        bad = float(np.mean((ibi < 0.33) | (ibi > 1.5)))
        amp_cv = float(np.std(amp)/(abs(np.mean(amp))+1e-12))
        w = int(0.6*fs)
        beats = [raw[p-w//3:p+2*w//3] for p in peaks if p-w//3 >= 0 and p+2*w//3 <= len(raw)]
        if len(beats) >= 3:
            b = np.array(beats)
            b = (b-b.mean(1, keepdims=True))/(b.std(1, keepdims=True)+1e-12)
            tpl = np.median(b, 0)
            tpl = (tpl-tpl.mean())/(tpl.std()+1e-12)
            c = (b*tpl).mean(1)
            tc, tcmin = float(np.mean(c)), float(np.min(c))
        else:
            tc, tcmin = 0.0, 0.0
        expected = dur*hr/60
        bpe = len(peaks)/expected if expected > 0 else 0.0
    else:
        hr, ibi_cv, bad, amp_cv, tc, tcmin, bpe = 0.0, 1.0, 1.0, 1.0, 0.0, 0.0, 0.0
    z = (raw-raw.mean())/(raw.std()+1e-12)
    skew, kurt = float(np.mean(z**3)), float(np.mean(z**4))
    clip = float(np.mean((raw >= raw.max()-1e-9) | (raw <= raw.min()+1e-9)))
    fracs, ents = [], []
    for k in range(3):
        fr, en = _peak_fraction(channels[k], 4, med)
        fracs.append(fr)
        ents.append(en)
    gaps = [abs(cta[k]-ar[k]) for k in range(3)]
    cc = np.corrcoef(channels)
    corr = [abs(cc[0, 1]), abs(cc[0, 2]), abs(cc[1, 2])]
    corr = [0.0 if not np.isfinite(v) else float(v) for v in corr]
    ratio = med/hr if hr > 0 else 0.0
    feats += [hr, ibi_cv, bad, amp_cv, tc, tcmin, bpe, skew, kurt, clip, *fracs, *gaps, *corr,
              ratio, float(med > hr/2) if hr > 0 else 1.0, float(np.mean(ents))]
    return np.array(feats, float)


class TreeEnsemble:
    """Evaluate a gradient-boosted regression tree ensemble exported to JSON.

    Each tree is a list of nodes [feature, threshold, left, right, value, missing_left]; a
    node with feature -1 is a leaf. Prediction = baseline + sum of reached leaf values.
    """

    def __init__(self, spec):
        self.spec = spec
        self.baseline = float(spec['baseline'])
        self.trees = [np.array(t, dtype=float) for t in spec['trees']]
        self.feature_names = list(spec['feature_names'])
        self.quantiles = {str(k): float(v) for k, v in spec['conformal_quantiles'].items()}

    def raw(self, x):
        x = np.atleast_2d(np.asarray(x, dtype=float))
        out = np.full(len(x), self.baseline)
        for tree in self.trees:
            for i, row in enumerate(x):
                node = 0
                while tree[node, 0] >= 0:
                    f, thr = int(tree[node, 0]), tree[node, 1]
                    v = row[f]
                    go_left = bool(tree[node, 5]) if np.isnan(v) else v <= thr
                    node = int(tree[node, 2] if go_left else tree[node, 3])
                out[i] += tree[node, 4]
        return out

    def scale(self, x):
        """The model predicts log(|error| + offset); return exp of it."""
        return np.exp(self.raw(x))

    def half_width(self, x, level='0.9'):
        return self.quantiles[str(level)] * self.scale(x)


def load_model():
    text = (files('breathlens_modulation') / 'assets' / 'confidence_model.json').read_text(encoding='utf-8')
    return TreeEnsemble(json.loads(text))


def reading_ranges(traces, beats, fs, minutes, samples=240, level='0.9', model=None):
    """Per minute: the hybrid median and its learned range, or None when a rate is missing.

    traces: (3, n) channels on the 4 Hz clock; beats: dict from ppg.modulation_channels.
    """
    from .spectral import hybrid_rates
    model = model or load_model()
    raw, peaks, onsets = beats['raw'], beats['peaks'], beats['onsets']
    out = []
    for i in range(minutes):
        seg = traces[:, i*samples:(i+1)*samples]
        rates = np.array(hybrid_rates(seg), float)
        if not np.isfinite(rates).all():
            out.append(None)
            continue
        a, b = int(round(i*60*fs)), int(round((i+1)*60*fs))
        inside = (peaks >= a) & (peaks < b)
        feats = window_features(raw[a:b], fs, peaks[inside]-a, onsets[inside]-a, seg, rates)
        median = float(np.median(rates))
        half = float(model.half_width(feats, level)[0])
        out.append(dict(kind='prediction range', level=float(level), value=median,
                        low=max(0.0, median-half), high=median+half,
                        method='learned signal-quality scale with split-conformal calibration '
                               '(breathlens.confidence.v1)'))
    return out
