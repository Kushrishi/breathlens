# SPDX-License-Identifier: GPL-3.0-or-later
"""Device-form accuracy on a fresh test (PROTOCOL_MIMIC.md, pre-set secondary).

    python benchmark/learned/device_rms.py WINDOWS.npz --out result.json

Root-mean-square error over every window with a reference of 4 to 70
breaths/min, the form used in pulse-oximeter respiration-rate clearances such
as Masimo RRp (FDA K193242, 3 breaths/min), for the network and for the hybrid
median of six rates, with person-bootstrap 95% intervals. "Within 3" is claimed
for an estimator only if the whole interval is below 3.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import range_v2  # noqa: E402
import range_v3  # noqa: E402

LOW, HIGH = 4.0, 70.0
LIMIT = 3.0
DRAWS = 4000


def rms(err):
    return float(np.sqrt(np.mean(np.square(err))))


def score(path):
    d = np.load(path)
    ref = d['ref']
    rec = np.array([range_v3.person(r) for r in np.asarray(d['record']).astype(str)])
    keep = (ref >= LOW) & (ref <= HIGH)
    out = dict(protocol='benchmark/learned/PROTOCOL_MIMIC.md', windows_file=str(path), limit=LIMIT)
    estimates = dict(network=d['neural'], hybrid=np.median(d['rates'], 1))
    for name, est in estimates.items():
        ok = keep & np.isfinite(est)
        err, r = (est - ref)[ok], rec[ok]
        ci = range_v2.record_bootstrap(r, lambda i: rms(err[i]), draws=DRAWS)
        out[name] = dict(windows=int(ok.sum()), people=int(len(np.unique(r))), rms=rms(err), rms_95=ci,
                         excluded_no_estimate=int((keep & ~np.isfinite(est)).sum()),
                         verdict='within_limit' if ci[1] < LIMIT else
                         'above_limit' if ci[0] > LIMIT else 'not_established')
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('windows', type=Path)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args(argv)
    result = score(a.windows)
    a.out.write_text(json.dumps(result, indent=1)+'\n')
    print(json.dumps({k: v['verdict'] for k, v in result.items() if isinstance(v, dict)}))


if __name__ == '__main__':
    main()
