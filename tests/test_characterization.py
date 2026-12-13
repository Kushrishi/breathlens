# SPDX-License-Identifier: GPL-3.0-or-later
"""Behavioural checks of Count Advanced, fusion and the CSV contract.

These tests pin properties that a change to the estimator or reader must keep:
rate recovery on clean sinusoids, invariance to channel units, the fusion
withholding rule at its boundary, and explicit rejection of malformed input.
"""
from pathlib import Path
import tempfile
import unittest

import numpy as np
import contextlib
import io

from breathlens_modulation.cli import generate, main, read_channels, tied_minutes
from breathlens_modulation.count_advanced import count_advanced, estimates

SECONDS = np.arange(240) / 4


def sine(rate, phase=0.0):
    return np.sin(2*np.pi*rate/60*SECONDS + phase)


class CountAdvancedProperties(unittest.TestCase):
    def test_recovers_clean_sinusoids_within_two_breaths_per_minute(self):
        # Peaks sit on a 0.25 s grid, so one-minute estimates are quantized.
        # 4 to 60 breaths/min in half steps, 16 phases each, all within 2/min
        # unless two adjacent samples are exactly equal (see the plateau test).
        for rate in np.arange(4, 60.5, 0.5):
            for phase in np.linspace(0, 2*np.pi, 17)[:-1]:
                trace = sine(rate, phase)
                estimate = count_advanced(trace)
                with self.subTest(rate=rate, phase=phase):
                    if np.isnan(estimate):
                        self.assertTrue((np.diff(trace) == 0).any())
                    else:
                        self.assertLessEqual(abs(estimate-rate), 2.0)

    def test_known_limitation_plateaus_hide_extrema(self):
        # Like RRest CtA.m, a turning point needs strictly rising then strictly
        # falling samples (or the reverse), so a peak spread over two equal
        # samples is missed. The two troughs around it then differ by less than
        # the threshold and are removed as a pair, and on a regular signal the
        # removal cascades until fewer than three extrema remain: one tie can
        # withhold the whole minute. Quantized or integer-valued channels are
        # affected most. This pins upstream-faithful behaviour; a deliberate
        # change to it must update this test.
        trace = sine(12, 3*np.pi/4)
        self.assertEqual(trace[137], trace[138])
        self.assertTrue(np.isnan(count_advanced(trace)))
        quantized = [np.round(4*sine(rate, phase)) for rate in (8, 12, 15, 20, 30)
                     for phase in np.linspace(0, 2*np.pi, 9)[:-1]]
        withheld = sum(bool(np.isnan(count_advanced(trace))) for trace in quantized)
        self.assertGreater(withheld, len(quantized)//2)

    def test_whole_cycle_sinusoids_are_exact_at_common_rates(self):
        for rate in (6, 10, 12, 15, 20, 30):
            with self.subTest(rate=rate):
                self.assertAlmostEqual(count_advanced(sine(rate, 0.3)), rate, places=9)

    def test_invariant_to_channel_units(self):
        # Channels arrive in native units; a positive gain and offset must not change the rate.
        rng = np.random.default_rng(7)
        for rate in (8, 15, 27):
            trace = sine(rate) + 0.1*rng.standard_normal(240)
            for gain, offset in ((0.001, 0.0), (3.0, 7.0), (250.0, -40.0)):
                with self.subTest(rate=rate, gain=gain, offset=offset):
                    self.assertAlmostEqual(count_advanced(gain*trace+offset), count_advanced(trace), places=9)

    def test_small_ripples_below_threshold_do_not_add_breaths(self):
        ripple = 0.02*np.sin(2*np.pi*90/60*SECONDS)
        self.assertAlmostEqual(count_advanced(sine(12, 0.3)+ripple), 12, delta=0.5)

    def test_returns_nan_without_enough_structure(self):
        for name, trace in {
            'constant': np.ones(240),
            'ramp': np.arange(240.0),
            'single bump': np.exp(-((SECONDS-30)**2)/20),
            'too short': [1.0, 2.0],
            'two dimensional': np.ones((2, 240)),
            'missing sample': np.r_[sine(12)[:-1], np.nan],
            'infinite sample': np.r_[sine(12)[:-1], np.inf],
        }.items():
            with self.subTest(name):
                self.assertTrue(np.isnan(count_advanced(trace)))


class FusionRule(unittest.TestCase):
    def test_agreement_mean_is_withheld_above_four_breaths_sd(self):
        rates = [12, 15, 20]
        channels = [sine(rate, 0.3) for rate in rates]
        result = estimates(channels)
        self.assertEqual(result[:4], [12, 15, 20, 15])
        self.assertGreater(np.std(rates, ddof=1), 4)
        self.assertTrue(np.isnan(result[4]))

    def test_agreement_mean_reported_at_or_below_limit(self):
        # Sample SD of (12, 12, 18) is 2*sqrt(3) < 4; (10, 12, 18) is ~4.16 > 4.
        self.assertAlmostEqual(estimates([sine(r, 0.3) for r in (12, 12, 18)])[4], 14, delta=0.1)
        self.assertTrue(np.isnan(estimates([sine(r, 0.3) for r in (10, 12, 18)])[4]))

    def test_one_missing_channel_withholds_both_fused_outputs(self):
        result = estimates([sine(12, 0.3), np.ones(240), sine(12, 0.3)])
        self.assertTrue(np.isnan(result[1]))
        self.assertTrue(np.isnan(result[3]) and np.isnan(result[4]))
        self.assertEqual(result[0], 12)

    def test_generated_fixture_matches_programmed_rates_where_channels_agree(self):
        _, traces, references = generate(8)
        for minute, reference in enumerate(references):
            result = estimates(traces[:, minute*240:(minute+1)*240])
            if np.isfinite(result[4]):
                with self.subTest(minute=minute):
                    self.assertAlmostEqual(result[3], reference, delta=0.5)


class CsvContract(unittest.TestCase):
    def read(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'channels.csv'
            path.write_bytes(text.encode('utf-8'))
            return read_channels(path)

    def minute(self, header='seconds,floor,amplitude,interval', row=lambda i: f'{i/4},1,2,3', prefix=''):
        return prefix + header + '\n' + ''.join(row(i)+'\n' for i in range(240))

    def test_accepts_byte_order_mark_and_empty_cells(self):
        times, values, references = self.read(self.minute(prefix='﻿', row=lambda i: f'{i/4},,2,3'))
        self.assertEqual(len(times), 240)
        self.assertTrue(np.isnan(values[0]).all())
        self.assertEqual(references, [None])

    def test_rejects_malformed_input(self):
        cases = {
            'columns': (self.minute(header='seconds,amplitude,floor,interval'), 'Expected columns'),
            'extra cell': (self.minute(row=lambda i: f'{i/4},1,2,3,4'), 'column count'),
            'missing cell': (self.minute(row=lambda i: f'{i/4},1,2'), 'column count'),
            'infinite': (self.minute(row=lambda i: f'{i/4},inf,2,3'), 'Non-finite'),
            'not a number': (self.minute(row=lambda i: f'{i/4},nan,2,3'), 'Non-finite'),
            'negative time': (self.minute(row=lambda i: f'{i/4-1},1,2,3'), '4 Hz clock'),
            'wrong rate': (self.minute(row=lambda i: f'{i/2},1,2,3'), '4 Hz clock'),
            'empty': ('seconds,floor,amplitude,interval\n', 'complete'),
        }
        for name, (text, message) in cases.items():
            with self.subTest(name):
                with self.assertRaisesRegex(ValueError, message):
                    self.read(text)


class TiedSampleWarning(unittest.TestCase):
    def test_flags_only_minutes_with_adjacent_equal_finite_samples(self):
        clean = np.vstack([sine(12, 0.3)]*3)
        tied = clean.copy(); tied[2, 10] = tied[2, 11]
        gap = clean.copy(); gap[0, 10:12] = np.nan
        self.assertEqual(tied_minutes(np.hstack([clean, tied, gap])), [1])

    def test_inspect_warns_on_integer_channels(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'integer.csv'
            rows = [f'{i/4},{round(4*s)},{round(4*s)},{round(4*s)}' for i, s in enumerate(sine(12))]
            path.write_text('seconds,floor,amplitude,interval\n'+'\n'.join(rows)+'\n')
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr), contextlib.redirect_stdout(io.StringIO()):
                main(['inspect', str(path), '--out', str(Path(tmp)/'view')])
            self.assertIn('1 of 1 minutes repeat a value', stderr.getvalue())


if __name__ == '__main__':
    unittest.main()
