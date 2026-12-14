"""Write web/camera/example-signal.json: the page's stored example for visitors without a phone.

    python benchmark/camera/make_example.py

The first 150 s of the public BIDMC record 01 (web/example-bidmc_01.csv) made to look
like a phone camera with simulate.py ("typical" condition, seed 1), and the reference
breathing rate per minute from web/example-reference.json.
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
WEB = HERE.parents[1]/"web"
sys.path.insert(0, str(HERE))
from simulate import camera_signal  # noqa: E402

SECONDS = 150


def main():
    with open(WEB/"example-bidmc_01.csv", newline="") as f:
        rows = list(csv.reader(f))[1:]
    ppg = np.array([float(r[1]) for r in rows[:125*SECONDS]])
    x = camera_signal(ppg, 125.0, "typical", seed=1)
    ref = json.loads((WEB/"example-reference.json").read_text())["per_minute"]
    out = dict(source="BIDMC PPG and Respiration Dataset 1.0.0, record 01 (ODC-BY 1.0), first 150 s",
               made_by="benchmark/camera/simulate.py, typical condition, seed 1", fs=30,
               reference_per_minute=ref[:3], brightness=[round(float(v), 3) for v in x])
    (WEB/"camera"/"example-signal.json").write_text(json.dumps(out, separators=(",", ":"))+"\n")


if __name__ == "__main__":
    main()
