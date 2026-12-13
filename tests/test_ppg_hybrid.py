# SPDX-License-Identifier: GPL-3.0-or-later
"""Raw-PPG extraction, AR spectral rates and the opt-in hybrid estimator."""
import contextlib
import csv
import io
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from breathlens_modulation.cli import main
from breathlens_modulation.count_advanced import count_advanced, estimates
from breathlens_modulation.ppg import beat_features, detect_beats, modulation_channels
from breathlens_modulation.spectral import (NAME, _spectra, burg, channel_ar_rate, estimates_hybrid,
                                            hybrid_rates, pimentel_style_rate)


def synthetic_ppg(rr, hr, seconds=180, fs=125.0, am=0.0, bw=0.0, fm=0.0, seed=0):
    """Pulse train whose beat amplitude (am), baseline (bw) and beat timing (fm) follow a breath sinusoid."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds*fs))/fs
    breath = np.sin(2*np.pi*rr/60*t)
    inst_hr = hr/60*(1+fm*breath)
    phase = np.cumsum(inst_hr)/fs
    pulse = np.sin(2*np.pi*phase)+0.4*np.sin(4*np.pi*phase-0.8)
    x = (1+am*breath)*pulse+bw*breath+0.01*rng.normal(size=len(t))
    return x, fs


def band_power_ratio(x, rate, fs=4.0):
    f = np.fft.rfftfreq(len(x), 1/fs)*60
    p = np.abs(np.fft.rfft(x-np.mean(x)))**2
    near = p[np.abs(f-rate) <= 1.5].sum()
    return near/p[(f >= 4) & (f <= 60)].sum()


class Extraction(unittest.TestCase):
    def test_beats_match_programmed_heart_rate(self):
        for hr in (55, 80, 130):
            x, fs = synthetic_ppg(15, hr, seconds=60, am=0.2)
            peaks, onsets, _ = detect_beats(x, fs)
            with self.subTest(hr=hr):
                self.assertAlmostEqual(60*fs/np.median(np.diff(peaks)), hr, delta=2)
                self.assertTrue((onsets < peaks).all())

    def test_each_modulation_lands_in_its_channel(self):
        # Failure control for the channel mapping: a single modulation type must
        # dominate its own channel and not the channel of another type.
        cases = {'bw': 0, 'am': 1, 'fm': 2}
        for kind, index in cases.items():
            x, fs = synthetic_ppg(12, 75, **{kind: 0.3 if kind != 'fm' else 0.08})
            _, ch, _ = modulation_channels(x, fs)
            ratios = [band_power_ratio(c, 12) for c in ch]
            with self.subTest(kind=kind):
                self.assertGreater(ratios[index], 0.8)
                self.assertEqual(int(np.argmax(ratios)), index)

    def test_recovers_breathing_rate_from_modulated_ppg(self):
        for rr, hr in ((8, 60), (15, 75), (24, 95), (40, 140)):
            x, fs = synthetic_ppg(rr, hr, am=0.25, bw=0.2, fm=0.05)
            _, ch, _ = modulation_channels(x, fs)
            minute = ch[:, 240:480]
            with self.subTest(rr=rr):
                rates = estimates(minute)
                self.assertLessEqual(abs(rates[3]-rr), 1.0)
                self.assertLessEqual(abs(estimates_hybrid(minute)[3]-rr), 1.0)

    def test_feature_values_and_times(self):
        raw = np.array([0., 5, 1, 7, 2, 9, 0, 0])
        floor, amp, interval = beat_features(raw, np.array([1, 3, 5]), np.array([0, 2, 4]), 2.0)
        np.testing.assert_array_equal(floor[0], [0, 1, 2]); np.testing.assert_array_equal(floor[1], [0, 1, 2])
        np.testing.assert_array_equal(amp[0], [5, 6, 7]); np.testing.assert_array_equal(amp[1], [.5, 1.5, 2.5])
        np.testing.assert_array_equal(interval[0], [1, 1]); np.testing.assert_array_equal(interval[1], [1.5, 2.5])

    def test_rejects_unusable_input(self):
        with self.assertRaisesRegex(ValueError, 'finite'):
            modulation_channels(np.r_[np.ones(2000), np.nan], 125)
        with self.assertRaisesRegex(ValueError, '10 seconds'):
            modulation_channels(np.ones(500), 125)
        with self.assertRaisesRegex(ValueError, '20 Hz'):
            modulation_channels(np.ones(500), 10)


class Spectral(unittest.TestCase):
    def test_burg_recovers_known_ar2_process(self):
        rng = np.random.default_rng(1)
        e = rng.normal(size=40000)
        x = np.zeros_like(e)
        for i in range(2, len(x)):
            x[i] = 1.5*x[i-1]-0.75*x[i-2]+e[i]
        a, var = burg(x, 2)[1]
        np.testing.assert_allclose(a, [1, -1.5, 0.75], atol=0.01)
        self.assertAlmostEqual(var, 1.0, delta=0.03)

    def test_ar_rate_on_sinusoids(self):
        t = np.arange(240)/4
        for rate in (6, 12, 18, 30, 45, 60):
            x = np.sin(2*np.pi*rate/60*t)+0.05*np.random.default_rng(rate).normal(size=240)
            with self.subTest(rate=rate):
                self.assertLessEqual(abs(channel_ar_rate(x)-rate), 0.3)
                self.assertLessEqual(abs(pimentel_style_rate([x, x, x])-rate), 0.3)

    def test_ar_rate_resolves_fractional_rates_and_normalises_each_spectrum(self):
        t = np.arange(240)/4
        for rate in (12.5, 17.3, 33.7):
            x = np.sin(2*np.pi*rate/60*t)+0.05*np.random.default_rng(1).normal(size=240)
            with self.subTest(rate=rate):
                self.assertLessEqual(abs(channel_ar_rate(x)-rate), 0.3)
        freqs, spectra = _spectra(1000*np.sin(2*np.pi*0.2*t)+np.cos(t), 4)
        self.assertEqual((freqs[0]*60, round(freqs[-1]*60, 6), len(spectra)), (4.0, 65.0, 18))
        np.testing.assert_allclose([s.max() for s in spectra], 1.0)

    def test_ar_rate_withholds_degenerate_windows(self):
        self.assertTrue(np.isnan(channel_ar_rate(np.ones(240))))
        self.assertTrue(np.isnan(channel_ar_rate(np.r_[np.zeros(239), np.nan])))
        self.assertTrue(np.isnan(channel_ar_rate(np.arange(20.))))

    def test_hybrid_is_median_of_six_and_gates_on_spread(self):
        t = np.arange(240)/4
        agree = [np.sin(2*np.pi*r/60*t+k) for k, r in enumerate((15, 15, 16))]
        six = hybrid_rates(agree)
        self.assertEqual(six, [count_advanced(x) for x in agree]+[channel_ar_rate(x) for x in agree])
        self.assertNotEqual(six[:3], six[3:])  # the two families give distinct values here
        out = estimates_hybrid(agree)
        self.assertEqual(out[:3], [count_advanced(x) for x in agree])
        self.assertEqual(out[3], float(np.median(six)))
        self.assertEqual(out[4], out[3])
        spread = [np.sin(2*np.pi*r/60*t) for r in (10, 20, 30)]
        self.assertTrue(np.isnan(estimates_hybrid(spread)[4]))
        self.assertTrue(np.isfinite(estimates_hybrid(spread)[3]))
        self.assertTrue(np.isnan(estimates_hybrid([agree[0], agree[1], np.ones(240)])[3]))


class Command(unittest.TestCase):
    def write_ppg(self, path, rr=18, hr=80, fs=125.0, seconds=150):
        x, fs = synthetic_ppg(rr, hr, seconds=seconds, fs=fs, am=0.25, bw=0.2, fm=0.05)
        with path.open('w', newline='') as f:
            w = csv.writer(f)
            w.writerow(['Time [s]', ' PLETH', 'ECG'])
            for i, v in enumerate(x):
                w.writerow([i/fs, f'{v:.6f}', 0])

    def run_main(self, args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            main(args)
        return err.getvalue()

    def test_ppg_command_with_hybrid_estimator_round_trips(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            self.write_ppg(tmp/'raw.csv')
            self.run_main(['ppg', str(tmp/'raw.csv'), '--fs', '125', '--column', 'PLETH',
                           '--estimator', 'hybrid', '--out', str(tmp/'view')])
            envelope = json.loads((tmp/'view/recording.json').read_text())
            record = json.loads(envelope['body'])
            self.assertEqual(record['source']['estimator'], NAME)
            self.assertEqual(record['source']['column'], 'PLETH')
            self.assertEqual(len(record['intervals']), 2)  # 150 s holds two complete minutes
            for block in record['intervals']:
                self.assertEqual(len(block['spectral']), 3)
                self.assertLessEqual(abs(block['rates'][3]-18), 1.0)
            # The saved channels reproduce the same Count Advanced rates through inspect.
            self.run_main(['inspect', str(tmp/'view/channels.csv'), '--out', str(tmp/'again')])
            again = json.loads(json.loads((tmp/'again/recording.json').read_text())['body'])
            for a, b in zip(record['intervals'], again['intervals']):
                self.assertEqual(a['rates'][:3], b['rates'][:3])
            self.assertIn('hybrid-median6-v1', (tmp/'view/index.html').read_text())

    def test_hybrid_still_warns_on_tied_channels(self):
        # Three of the six hybrid rates come from Count Advanced, which misses plateaus.
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            t = np.arange(240)/4
            with (tmp/'int.csv').open('w', newline='') as f:
                w = csv.writer(f); w.writerow(['seconds', 'floor', 'amplitude', 'interval'])
                for i, s in enumerate(t):
                    v = round(4*np.sin(2*np.pi*12/60*s))
                    w.writerow([s, v, v, v])
            self.assertIn('Warning', self.run_main(['inspect', str(tmp/'int.csv'), '--estimator', 'hybrid', '--out', str(tmp/'a')]))
            self.assertNotIn('Warning', self.run_main(['inspect', str(tmp/'int.csv'), '--estimator', 'plateau', '--out', str(tmp/'b')]))

    def test_ppg_command_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            self.write_ppg(tmp/'raw.csv', seconds=30)
            for args, message in ((['--fs', '125'], 'Name the PPG column'),
                                  (['--fs', '125', '--column', 'SpO2'], 'not found'),
                                  (['--fs', '125', '--column', 'PLETH'], 'complete minute'),
                                  (['--fs', '125', '--column', 'PLETH', '--merge-plateaus', '--estimator', 'hybrid'], 'either')):
                with self.subTest(message=message), self.assertRaises(SystemExit):
                    err = self.run_main(['ppg', str(tmp/'raw.csv'), *args, '--out', str(tmp/message[:4])])
                    self.fail(err)
            lines = (tmp/'raw.csv').read_text().splitlines()
            lines[50] = '0.4,,0'
            (tmp/'gap.csv').write_text('\n'.join(lines))
            err = io.StringIO()
            with contextlib.redirect_stderr(err), self.assertRaises(SystemExit):
                main(['ppg', str(tmp/'gap.csv'), '--fs', '125', '--column', 'PLETH', '--out', str(tmp/'gap')])
            self.assertIn('data row 50', err.getvalue())


if __name__ == '__main__':
    unittest.main()
