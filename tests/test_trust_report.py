# SPDX-License-Identifier: GPL-3.0-or-later
"""The trust report's numbers must match the result files they cite."""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TrustReportTest(unittest.TestCase):
    def test_trust_report_matches_results(self):
        proc = subprocess.run([sys.executable, str(ROOT / 'trust' / 'check.py')], cwd=ROOT,
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == '__main__':
    unittest.main()
