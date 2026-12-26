"""Command-line ergonomics: --version, help with no subcommand, the fs check and the summary."""
import contextlib
import csv
import io
import tempfile
import unittest
from pathlib import Path

import numpy as np

from breathlens_modulation.cli import main, sampling_rate_from_time


def run(args):
    out, err = io.StringIO(), io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            main(args)
        except SystemExit as stop:
            code = stop.code
    return code, out.getvalue(), err.getvalue()


def write_ppg(path, fs=125.0, seconds=130):
    t = np.arange(int(seconds*fs))/fs
    x = np.sin(2*np.pi*1.2*t)*(1+0.2*np.sin(2*np.pi*0.3*t))
    with path.open('w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['Time [s]', 'PLETH'])
        for a, b in zip(t, x):
            w.writerow([f'{a:.6f}', f'{b:.6f}'])


class CommandLine(unittest.TestCase):
    def test_version(self):
        code, out, _ = run(['--version'])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith('breathlens-modulation '))

    def test_no_subcommand_prints_help(self):
        code, _, err = run([])
        self.assertEqual(code, 2)
        self.assertIn('usage:', err)
        self.assertIn('ppg', err)

    def test_sampling_rate_from_time_column(self):
        blob = b'Time [s],PLETH\n' + b''.join(f'{i/125:.6f},{i % 7}\n'.encode() for i in range(300))
        self.assertAlmostEqual(sampling_rate_from_time(blob), 125, places=3)
        self.assertIsNone(sampling_rate_from_time(b'PLETH\n1\n2\n'))

    def test_wrong_fs_warns_and_right_fs_does_not(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            write_ppg(tmp/'raw.csv')
            code, out, err = run(['ppg', str(tmp/'raw.csv'), '--fs', '125', '--column', 'PLETH', '--out', str(tmp/'a')])
            self.assertEqual(code, 0)
            self.assertNotIn('Warning', err)
            self.assertIn('Minute', out)
            self.assertIn('Agreement given in', out)
            code, _, err = run(['ppg', str(tmp/'raw.csv'), '--fs', '30', '--column', 'PLETH', '--out', str(tmp/'b')])
            self.assertEqual(code, 0)
            self.assertIn('time column steps at about 125 Hz', err)

    def test_noise_is_flagged_and_a_pulse_is_not(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            write_ppg(tmp/'pulse.csv')
            _, _, err = run(['ppg', str(tmp/'pulse.csv'), '--fs', '125', '--column', 'PLETH', '--out', str(tmp/'a')])
            self.assertNotIn('no clear pulse', err)
            noise = np.random.default_rng(0).standard_normal(130*50)
            (tmp/'noise.csv').write_text('PLETH\n'+'\n'.join(f'{v:.5f}' for v in noise)+'\n')
            code, _, err = run(['ppg', str(tmp/'noise.csv'), '--fs', '50', '--estimator', 'hybrid', '--out', str(tmp/'b')])
            self.assertEqual(code, 0)
            self.assertIn('no clear pulse in all 2 minutes', err)

    def test_public_recording_has_a_clear_pulse(self):
        from breathlens_modulation import ppg, pulse_check
        from breathlens_modulation.cli import read_ppg
        path = Path(__file__).resolve().parents[1]/'web'/'example-bidmc_01.csv'
        signal, _ = read_ppg(path.read_bytes(), 'PLETH')
        _, _, beats = ppg.modulation_channels(signal, 125)
        self.assertEqual(pulse_check.unclear_minutes(beats, 125, 8), [])

    def test_wrong_files_say_what_to_do(self):
        cases = {
            'photo.csv': (bytes(range(256)), 'not a plain-text CSV'),
            'empty.csv': (b'', 'The file is empty'),
            'semicolons.csv': (b'time;ppg\n0,00;1\n', 'separated by semicolons'),
            'no-header.csv': (b'0.0,1.5\n0.1,1.6\n', 'must be column names'),
        }
        with tempfile.TemporaryDirectory() as tmp:
            for name, (blob, message) in cases.items():
                with self.subTest(name):
                    path = Path(tmp)/name
                    path.write_bytes(blob)
                    code, _, err = run(['ppg', str(path), '--fs', '50', '--column', 'ppg', '--out', str(Path(tmp)/'o')])
                    self.assertEqual(code, 2)
                    self.assertIn(message, err)
            _, _, err = run(['ppg', str(Path(tmp)/'none.csv'), '--fs', '50', '--out', str(Path(tmp)/'o')])
            self.assertIn('File not found', err)


if __name__ == '__main__':
    unittest.main()
