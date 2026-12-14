"""Tests A to C of PROTOCOL.md: range coverage on VitalDB, clean and under simulated camera conditions.

    python benchmark/camera/run_camera.py /data/vitaldb --sums /data/vitaldb/SHA256SUMS.txt

Writes benchmark/results/camera_vitaldb.json. Needs Node.js for the port check.
camera_typical_realtime (added after the protocol was written) repeats the typical
condition the way the page computes it: channels from only the last 120 s, with the
64 s window ending at the newest sample.
"""
import argparse
import gzip
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT/"benchmark"))
import datasets  # noqa: E402
import metrics  # noqa: E402
from conformal import apply, load_model, six_rates  # noqa: E402
from simulate import CONDITIONS, FPS, camera_signal  # noqa: E402

from breathlens_modulation.ppg import modulation_channels  # noqa: E402
from breathlens_modulation.spectral import hybrid_rates  # noqa: E402

WINDOW, STEP = 64.0, 3.0


def score(per_record, bins):
    """per_record: {id: [(ref, six or None)]} -> summary dict."""
    maes, inside, widths, case_cov, n_est, n_all = [], [], [], [], 0, 0
    for rows in per_record.values():
        errs, cov = [], []
        for ref, six in rows:
            n_all += 1
            if six is None:
                continue
            n_est += 1
            d, sd = float(np.median(six)), float(np.std(six, ddof=1))
            lo, hi = apply(bins, d, sd)
            errs.append(abs(d-ref))
            cov.append(lo <= ref <= hi)
            widths.append(hi-lo)
        if errs:
            maes.append(np.mean(errs))
            case_cov.append(np.mean(cov))
            inside.extend(cov)
    return dict(records=len(maes), windows=n_all, windows_with_estimate=n_est,
                mae_median=float(np.median(maes)), mae_q1=float(np.percentile(maes, 25)),
                mae_q3=float(np.percentile(maes, 75)),
                coverage=float(np.mean(inside)), coverage_per_case_median=float(np.median(case_cov)),
                coverage_per_case_min=float(np.min(case_cov)),
                cases_below_80pct=int(np.sum(np.array(case_cov) < 0.8)),
                width_median=float(np.median(widths)))


def js_rates(cases):
    node = shutil.which("node")
    if not node:
        return None
    payload = {"cases": [dict(ppg=list(map(float, x)), fs=FPS, window=WINDOW, step=STEP) for x in cases]}
    run = subprocess.run([node, str(ROOT/"tests"/"js"/"port_harness.mjs")], input=json.dumps(payload),
                         capture_output=True, text=True, check=True)
    return json.loads(run.stdout)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("folder", type=Path)
    p.add_argument("--sums", type=Path)
    args = p.parse_args(argv)
    bins = load_model()

    clean = json.loads(gzip.open(ROOT/"benchmark"/"results"/"vitaldb_w64_s3.json.gz").read())
    clean_rows = {rid: [(row["ref"], six_rates(row)) for row in rows] for rid, rows in clean["records"].items()}
    out = dict(window=WINDOW, step=STEP, range_model="web/camera/range-model.json",
               clean=score(clean_rows, bins))

    sims = {c: {} for c in CONDITIONS}
    realtime = {}
    port = dict(windows=0, max_abs_diff=0.0, null_mismatch=0)
    for k, rec in enumerate(datasets.vitaldb(args.folder, ROOT/"benchmark"/"vitaldb_selection.json", args.sums)):
        refs = []
        t0 = 0.0
        duration = len(rec["ppg"])/rec["fs"]
        while t0+WINDOW <= duration+1e-9:
            refs.append((t0, metrics.reference(rec, t0, t0+WINDOW)))
            t0 += STEP
        signals = {}
        for j, cond in enumerate(CONDITIONS):
            x = camera_signal(rec["ppg"], rec["fs"], cond, seed=1000*int(rec["id"])+j)
            signals[cond] = x
            _, ch, _ = modulation_channels(x, FPS)
            rows = []
            for t0, ref in refs:
                if not np.isfinite(ref):
                    continue
                seg = ch[:, int(round(t0*4)):int(round((t0+WINDOW)*4))]
                six = np.array(hybrid_rates(seg), float)
                rows.append((ref, six if np.isfinite(six).all() else None, t0))
            sims[cond][rec["id"]] = rows
            if cond == "typical":
                # As the page runs: channels from at most the last 120 s, window at the buffer's end.
                live = []
                for t0, ref in refs:
                    if not np.isfinite(ref):
                        continue
                    end = int(round((t0+WINDOW)*FPS))
                    buf = x[max(0, end-int(120*FPS)):end]
                    _, lch, _ = modulation_channels(buf, FPS)
                    a = int(np.floor((len(buf)/FPS-WINDOW)*4))
                    six = np.array(hybrid_rates(lch[:, a:a+int(WINDOW*4)]), float)
                    live.append((ref, six if np.isfinite(six).all() else None))
                realtime[rec["id"]] = live
        js = js_rates([signals[c] for c in CONDITIONS])
        if js is not None:
            for cond, res in zip(CONDITIONS, js):
                by_t0 = {round(w["t0"], 6): w for w in res["windows"]}
                for ref, six, t0 in sims[cond][rec["id"]]:
                    w = by_t0[round(t0, 6)]
                    js_six = w["cta"]+w["ar"]
                    port["windows"] += 1
                    if six is None:
                        port["null_mismatch"] += int(all(v is not None for v in js_six))
                        continue
                    if any(v is None for v in js_six):
                        port["null_mismatch"] += 1
                        continue
                    port["max_abs_diff"] = max(port["max_abs_diff"], float(np.max(np.abs(np.array(js_six)-six))))
        print(rec["id"], flush=True)
    for cond in CONDITIONS:
        out[f"camera_{cond}"] = score({rid: [(r, s) for r, s, _ in rows] for rid, rows in sims[cond].items()}, bins)
    out["camera_typical_realtime"] = score(realtime, bins)
    out["port_check"] = port
    (ROOT/"benchmark"/"results"/"camera_vitaldb.json").write_text(json.dumps(out, indent=2)+"\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
