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


if __name__ == '__main__':
    unittest.main()
