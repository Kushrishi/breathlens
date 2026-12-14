"""The camera page's 90% range: split conformal, binned by how much the six rates disagree.

    python benchmark/camera/conformal.py

Calibrates on every 64 s window of CapnoBase and BIDMC in benchmark/results and writes
web/camera/range-model.json. Rules are fixed in PROTOCOL.md.
"""
import gzip
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT/"benchmark"/"results"
EDGES = [0.0, 1.0, 2.0, 3.0, 4.0, 6.0, math.inf]
LEVEL = 0.90


def six_rates(row):
    six = row["cta"]+row["ar"]
    return None if any(v is None for v in six) else np.array(six, float)


def windows(dataset):
    data = json.loads(gzip.open(RESULTS/f"{dataset}_w64_s3.json.gz").read())
    for rid, rows in data["records"].items():
        for row in rows:
            six = six_rates(row)
            if six is not None:
                yield rid, float(np.median(six)), float(np.std(six, ddof=1)), row["ref"]


def bin_of(sd, edges=EDGES):
    for i in range(len(edges)-1):
        if edges[i] <= sd < edges[i+1]:
            return i
    raise ValueError(sd)


def calibrate(rows, level=LEVEL):
    alpha = 1-level
    bins = []
    for i in range(len(EDGES)-1):
        r = np.sort([ref-d for _, d, sd, ref in rows if bin_of(sd) == i])
        n = len(r)
        lo_k = math.floor(alpha/2*(n+1))
        hi_k = math.ceil((1-alpha/2)*(n+1))
        if lo_k < 1 or hi_k > n:
            raise SystemExit(f"bin {i} has too few windows ({n})")
        bins.append(dict(sd_from=EDGES[i], sd_to=None if math.isinf(EDGES[i+1]) else EDGES[i+1],
                         n=n, low=float(r[lo_k-1]), high=float(r[hi_k-1])))
    return bins


def apply(bins, d, sd):
    b = bins[bin_of(sd)]
    return d+b["low"], d+b["high"]


def load_model():
    return json.loads((ROOT/"web"/"camera"/"range-model.json").read_text())["bins"]


def main():
    rows = list(windows("capnobase"))+list(windows("bidmc"))
    bins = calibrate(rows)
    model = dict(name="spread-binned-split-conformal-v1", level=LEVEL,
                 calibration="CapnoBase (42) and BIDMC (53), every 64 s window with all six rates",
                 residual="reference minus hybrid median", windows=len(rows), bins=bins)
    (ROOT/"web"/"camera"/"range-model.json").write_text(json.dumps(model, indent=1)+"\n")
    print(json.dumps(model, indent=1))


if __name__ == "__main__":
    main()
