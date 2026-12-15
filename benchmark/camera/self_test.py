# SPDX-License-Identifier: GPL-3.0-or-later
"""Score a phone self-test (docs/camera_self_test.md).

    python benchmark/camera/self_test.py breathlens-checks.json --out summary.json

Reads the file the camera page's "Download my checks" link saves. Each check is
one session: the guided breathing rate (the reference) and the page's last
reading and 90% range. Writes only summary numbers, no timestamps or device text.
"""
import argparse
import json
import math
from pathlib import Path

RATES = (6, 10, 15, 20)
MIN_SESSIONS = 40


def wilson(k, n, z=1.96):
    if n == 0:
        return [None, None]
    p = k/n
    d = 1+z*z/n
    c = (p+z*z/(2*n))/d
    h = z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return [round(c-h, 4), round(c+h, 4)]


def score(checks, exclude=()):
    """exclude: 1-based session numbers (order in the file) whose reference count
    differed from the guide by more than 1 breath (docs/camera_self_test.md)."""
    dropped = set(exclude)
    rows = [c for i, c in enumerate(checks, start=1)
            if i not in dropped and c.get('guided') in RATES and c.get('value') is not None]
    with_range = [c for c in rows if c.get('low') is not None and c.get('high') is not None]
    inside = sum(c['low'] <= c['guided'] <= c['high'] for c in with_range)
    errors = sorted(abs(c['value']-c['guided']) for c in rows)

    def median(v):
        return None if not v else (v[len(v)//2] if len(v) % 2 else (v[len(v)//2-1]+v[len(v)//2])/2)
    per_rate = {}
    for r in RATES:
        e = sorted(abs(c['value']-c['guided']) for c in rows if c['guided'] == r)
        rr = [c for c in with_range if c['guided'] == r]
        per_rate[str(r)] = dict(sessions=len(e), median_abs_error=median(e),
                                inside_range=sum(c['low'] <= r <= c['high'] for c in rr), with_range=len(rr))
    out = dict(protocol='docs/camera_self_test.md', sessions=len(rows), excluded=len(dropped),
               enough_sessions=len(rows) >= MIN_SESSIONS,
               median_abs_error=median(errors),
               mean_abs_error=round(sum(errors)/len(errors), 3) if errors else None,
               coverage=round(inside/len(with_range), 4) if with_range else None,
               coverage_ci95=wilson(inside, len(with_range)), per_rate=per_rate)
    out['checks'] = dict(
        coverage_at_least_80=out['coverage'] is not None and out['coverage'] >= 0.80,
        median_error_at_most_2=out['median_abs_error'] is not None and out['median_abs_error'] <= 2.0)
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('checks', type=Path)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--exclude', type=int, nargs='*', default=[],
                   help='session numbers whose own breath count was off by more than 1')
    a = p.parse_args(argv)
    out = score(json.loads(a.checks.read_text()), a.exclude)
    a.out.write_text(json.dumps(out, indent=1)+'\n')
    print(json.dumps({k: out[k] for k in ('sessions', 'coverage', 'median_abs_error', 'checks')}))


if __name__ == '__main__':
    main()
