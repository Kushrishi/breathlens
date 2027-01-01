"""Write web/camera/evidence.json, the page's "Checked on" and "Not checked" lines, from saved results.

    python benchmark/camera/write_evidence.py

Numbers are copied from benchmark/results/camera_vitaldb.json and camera_quality.json,
so the page cannot drift from the runs that produced them.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def pct(v):
    return f"{100*v:.0f}%"


def main():
    vit = json.loads((ROOT/"benchmark"/"results"/"camera_vitaldb.json").read_text())
    q = json.loads((ROOT/"benchmark"/"results"/"camera_quality.json").read_text())
    typ, hard, clean = vit["camera_typical"], vit["camera_hard"], vit["clean"]
    n = typ["records"]
    out = dict(
        level=1, level_label="Simulated known answer",
        data=f"VitalDB, {n} surgical recordings, pulse oximeter signals made to look like a phone camera",
        checked=(f"level 1, simulated. On {n} hospital pulse recordings (VitalDB) made to look like a phone "
                 f"camera, the range held the reference rate in {pct(typ['coverage'])} of readings, not the 90% it "
                 f"aims for ({pct(hard['coverage'])} in a harder version with drift and more noise). On the same "
                 f"recordings without the camera imitation it held {pct(clean['coverage'])}."),
        not_checked=("real phone cameras against a breathing sensor; movement; children; irregular breathing. It cannot tell if breathing has stopped. "
                     "Use the breathing guide to check it on yourself."),
        limits=["no phone-camera recordings with a breathing reference were available",
                "range calibrated on pulse-oximeter data (CapnoBase, BIDMC)",
                "simulated camera coverage below 90%",
                "adults at rest only",
                "gives a rate even when the pulse holds no breathing pattern"],
        numbers=dict(coverage_clean=clean["coverage"], coverage_typical=typ["coverage"],
                     coverage_hard=hard["coverage"], width_median_typical=typ["width_median"],
                     mae_median_typical=typ["mae_median"], quality_auc=q["cv"]["auc"]),
    )
    (ROOT/"web"/"camera"/"evidence.json").write_text(json.dumps(out, indent=1)+"\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
