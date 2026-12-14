"""Learn the camera page's signal-quality check from real phone recordings (BUT PPG).

    python benchmark/camera/train_quality.py /data/butppg

The folder holds BUT PPG 2.0.0 from PhysioNet (doi:10.13026/tn53-8153; CC BY 4.0):
quality-hr-ann.csv, subject-info.csv, SHA256SUMS.txt and <id>/<id>_PPG.{hea,dat}.
Each record is 10 s of fingertip or earlobe video PPG from a smartphone camera at 30 Hz
(red and, where recorded, green frame means; each colour is one training example),
labelled good when at least three of five experts read heart rate from it within
5 beats/min of an ECG reference.

The model is a logistic regression on the seven features in sqi.py. It is scored by
5-fold cross-validation with every subject's recordings in one fold, then refit on all
recordings and written to web/camera/quality-model.json. The cross-validated
predictions set the threshold: the lowest probability that rejects 90% of poor
recordings. Scores go to benchmark/results/camera_quality.json.
"""
import argparse
import csv
import hashlib
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import wfdb
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from sqi import NAMES, features, heart_rate  # noqa: E402

SPECIFICITY = 0.90


def read_ppg(folder, rid):
    """Camera brightness per colour channel, as {"red": x, "green": x}.

    BUT PPG has two layouts. Early records hold one red series stored negated (about
    -254); it is negated back. Later records hold the red, green and blue frame means.
    The camera page also works on brightness (more blood is darker), not on the
    pulse-oximeter sign, because beat timing matched the ECG better that way here.
    """
    rec = wfdb.rdrecord(str(folder/rid/f"{rid}_PPG"))
    x = rec.p_signal
    if x.shape == (300, 3) and rec.sig_name[:2] == ["PPG_R", "PPG_G"]:
        return {"red": x[:, 0], "green": x[:, 1]}
    if x.shape == (1, 300):
        return {"red": -x[0]}
    raise ValueError(f"{rid}: unexpected layout {x.shape}")


def load(folder, sums):
    expected = {}
    for line in sums.read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        expected[name] = digest
    with open(folder/"quality-hr-ann.csv", encoding="utf-8-sig") as f:
        ann = list(csv.DictReader(f))
    with open(folder/"subject-info.csv", encoding="utf-8-sig") as f:
        info = {r["ID"]: r for r in csv.DictReader(f)}
    records = []
    for row in ann:
        rid = row["ID"]
        for suffix in ("_PPG.hea", "_PPG.dat"):
            name = f"{rid}/{rid}{suffix}"
            if hashlib.sha256((folder/name).read_bytes()).hexdigest() != expected[name]:
                raise SystemExit(f"checksum mismatch: {name}")
        for colour, ppg in read_ppg(folder, rid).items():
            records.append(dict(id=rid, subject=rid[:3], quality=int(row["Quality"]), colour=colour,
                                hr=float(row["HR"]) if row["HR"] else None,
                                site="earlobe" if info[rid]["Ear/finger"] == "0" else "finger", ppg=ppg))
    return records


def model():
    return LogisticRegression(max_iter=2000)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("folder", type=Path)
    p.add_argument("--sums", type=Path)
    args = p.parse_args(argv)
    warnings.simplefilter("ignore")
    recs = load(args.folder, args.sums or args.folder/"SHA256SUMS.txt")
    X = np.array([[features(r["ppg"])[k] for k in NAMES] for r in recs])
    y = np.array([r["quality"] for r in recs])
    groups = np.array([r["subject"] for r in recs])
    cv_prob = np.zeros(len(y))
    for train, test in GroupKFold(5).split(X, y, groups):
        scaler = StandardScaler().fit(X[train])
        m = model().fit(scaler.transform(X[train]), y[train])
        cv_prob[test] = m.predict_proba(scaler.transform(X[test]))[:, 1]
    auc = roc_auc_score(y, cv_prob)
    colours = np.array([r["colour"] for r in recs])
    auc_by_colour = {c: float(roc_auc_score(y[colours == c], cv_prob[colours == c])) for c in ("red", "green")}
    rng = np.random.default_rng(0)
    subjects = np.unique(groups)
    boot = []
    for _ in range(2000):
        pick = rng.choice(subjects, len(subjects))
        idx = np.concatenate([np.flatnonzero(groups == s) for s in pick])
        if len(np.unique(y[idx])) == 2:
            boot.append(roc_auc_score(y[idx], cv_prob[idx]))
    threshold = float(np.quantile(cv_prob[y == 0], SPECIFICITY))
    accept = cv_prob > threshold
    single = {k: float(roc_auc_score(y, X[:, i])) for i, k in enumerate(NAMES)}

    hr_rows = []
    for r, ok in zip(recs, accept):
        if r["hr"] is None:
            continue
        try:
            est = heart_rate(r["ppg"])
        except ValueError:
            est = np.nan
        hr_rows.append((r["quality"], ok, r["colour"], abs(est-r["hr"]) if np.isfinite(est) else np.inf))

    def hr_summary(sel):
        e = np.array([row[3] for row in hr_rows if sel(row)])
        return dict(n=int(len(e)), median_abs_error=float(np.median(e)), within_5=float(np.mean(e <= 5)))

    scaler = StandardScaler().fit(X)
    final = model().fit(scaler.transform(X), y)
    out = dict(
        dataset="BUT PPG 2.0.0", records=len({r["id"] for r in recs}), examples=len(y), subjects=int(len(subjects)), good_examples=int(y.sum()),
        features=list(NAMES), single_feature_auc=single,
        cv=dict(scheme="5-fold, grouped by subject", auc=float(auc), auc_by_colour=auc_by_colour,
                auc_95ci_subject_bootstrap=[float(np.quantile(boot, 0.025)), float(np.quantile(boot, 0.975))],
                threshold=threshold, target_specificity=SPECIFICITY,
                sensitivity=float(np.mean(accept[y == 1])), specificity=float(np.mean(~accept[y == 0])),
                accepted_share_good=float(np.mean(y[accept]))),
        heart_rate=dict(
            good_label_red=hr_summary(lambda row: row[0] == 1 and row[2] == "red"),
            good_label_green=hr_summary(lambda row: row[0] == 1 and row[2] == "green"),
            accepted_by_check=hr_summary(lambda row: row[1]),
            rejected_by_check=hr_summary(lambda row: not row[1]),
            all=hr_summary(lambda row: True)),
    )
    (ROOT/"benchmark"/"results"/"camera_quality.json").write_text(json.dumps(out, indent=2)+"\n")
    model_json = dict(
        name="camera-quality-logreg-v1", trained_on="BUT PPG 2.0.0, all 3,888 records, red and green",
        features=list(NAMES), mean=scaler.mean_.tolist(), scale=scaler.scale_.tolist(),
        coef=final.coef_[0].tolist(), intercept=float(final.intercept_[0]), threshold=threshold,
        cv_auc=float(auc))
    (ROOT/"web"/"camera"/"quality-model.json").write_text(json.dumps(model_json, indent=1)+"\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
