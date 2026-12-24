# SPDX-License-Identifier: GPL-3.0-or-later
"""Post hoc, descriptive: rerun the Test 4 (AF) scoring with a different
reference-agreement rule (breaths/min) and write the summary to OUT.

    python benchmark/learned/s5_run_rule.py AGREEMENT OUT

At 2.0 (the frozen rule) it must reproduce af_summary.json exactly.
Output used: benchmark/results/learned/s5_reference_rule_test4.json.
"""
import sys, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
B = str(ROOT/'benchmark')
sys.path[:0]=[B+'/learned', B, str(ROOT/'src')]
import numpy as np, metrics
agree=float(sys.argv[1]); out=Path(sys.argv[2])
orig=metrics.reference
def ref(rec,t0,t1,agreement=2.0): return orig(rec,t0,t1,agreement=agree)
metrics.reference=ref
import af_test
af_test.run(out)
