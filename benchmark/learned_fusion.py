"""Does a learned combiner beat the fixed hybrid median? An exploratory check.

Inputs are the committed 64 s per-window outputs in results/ (six candidate rates
per window: three Count Advanced, three AR), so no data download is needed. A
gradient-boosted model (scikit-learn HistGradientBoostingRegressor, absolute-error
loss) predicts the correction to the six-rate median from the six rates, their
spread, the per-family medians and a causal history of the last 10 window medians
(30 s; only past windows of the same record). Two evaluations:

* across datasets: train on two datasets, test on the third;
* pooled: 10-fold cross-validation grouped by record over all three datasets.

Also scored: the median of the last 10 window medians alone (causal smoothing, no
learning), to separate what learning adds from what history adds.

This was designed after the hybrid's results on all three datasets were known, and
VitalDB is not untouched; read it as exploratory. Requires scikit-learn.

    python benchmark/learned_fusion.py
"""

import gzip
import json
from pathlib import Path

import numpy as np
from metrics import paired, per_record_mae
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.model_selection import GroupKFold

RESULTS = Path(__file__).resolve().parent / "results"
DATASETS = ("capnobase", "bidmc", "vitaldb")
HISTORY = 10


def load(name):
    with gzip.open(RESULTS / f"{name}_w64_s3.json.gz", "rt") as stream:
        records = json.load(stream)["records"]
    return {rid: sorted(rows, key=lambda r: r["t0"]) for rid, rows in records.items()}


def features(rows):
    out, past = [], []
    for row in rows:
        rates = np.array(row["cta"] + row["ar"], dtype=float)
        median = float(np.median(rates))
        past.append(median)
        history = np.array(past[-HISTORY:])
        smooth = float(np.median(history))
        out.append([*(rates - median), median, rates.std(), np.median(row["cta"]),
                    np.median(row["ar"]), smooth, median - smooth, history.std(), len(history)])
    return np.array(out)


def model():
    return HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=15,
                                         loss="absolute_error", random_state=0)


def main():
    data = {name: load(name) for name in DATASETS}
    table = {}
    for name, records in data.items():
        for rows in records.values():
            X = features(rows)
            for row, x in zip(rows, X):
                row["_x"] = x
                row["F_causal_smooth"] = float(x[10])
    rows_of = {name: [r for rows in data[name].values() for r in rows] for name in DATASETS}

    def fit(rows):
        X = np.array([r["_x"] for r in rows])
        y = np.array([r["ref"] for r in rows])
        return model().fit(X, y - X[:, 6])

    for test in DATASETS:
        m = fit([r for name in DATASETS if name != test for r in rows_of[name]])
        X = np.array([r["_x"] for r in rows_of[test]])
        for r, p in zip(rows_of[test], X[:, 6] + m.predict(X)):
            r["E_learned_across"] = float(p)

    everything = [(name, rid, r) for name in DATASETS for rid, rows in data[name].items() for r in rows]
    groups = np.array([f"{name}:{rid}" for name, rid, _ in everything])
    X = np.array([r["_x"] for _, _, r in everything])
    y = np.array([r["ref"] for _, _, r in everything])
    for train, test in GroupKFold(10).split(X, y, groups):
        m = model().fit(X[train], y[train] - X[train, 6])
        for i, p in zip(test, X[test, 6] + m.predict(X[test])):
            everything[i][2]["E_learned_pooled"] = float(p)

    for name, records in data.items():
        table[name] = {}
        for method in ("D_hybrid_median6", "F_causal_smooth", "E_learned_across", "E_learned_pooled"):
            mae = per_record_mae(records, method)
            entry = {"mae_median": float(np.median(list(mae.values())))}
            if method != "D_hybrid_median6":
                entry["vs_D"] = paired(records, method, "D_hybrid_median6")
            table[name][method] = entry
    print(f"{'method':<20}" + "".join(f"{n:>24}" for n in DATASETS))
    for method in table["bidmc"]:
        cells = []
        for name in DATASETS:
            e = table[name][method]
            cell = f"{e['mae_median']:.2f}"
            if "vs_D" in e:
                v = e["vs_D"]
                cell += f" ({v['ci_low']:+.2f},{v['ci_high']:+.2f})"
            cells.append(f"{cell:>24}")
        print(f"{method:<20}" + "".join(cells))
    (RESULTS / "learned_fusion_w64.json").write_text(json.dumps(table, indent=1) + "\n")


if __name__ == "__main__":
    main()
