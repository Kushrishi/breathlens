# SPDX-License-Identifier: GPL-3.0-or-later
"""Range v6: one recalibrated multiplier for spontaneous breathing (PROTOCOL_RANGE_V6.md).

    python benchmark/learned/range_v6.py fit TEST2_DIR PERFORM_DIR --write
    python benchmark/learned/range_v6.py develop PERFORM_DIR AURICLE_NPZ --out dev.json

v6 keeps the v3 centre (network) and scale model. The spontaneous multiplier is
the split-conformal 90% quantile of |error| / scale over v3's own calibration
people plus the MIMIC PERform train_a adults, with no bins. The ventilated range
is v3, unchanged.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT/'src'))
import range_v2  # noqa: E402
import range_v3  # noqa: E402
import range_v5  # noqa: E402

LEVEL = 0.90
MODE = 'spontaneous'
DEV_COVERAGE = 0.85
DEV_WIDTH_RATIO = 1.6
DEV_MIN_PEOPLE = 20
PROTOCOL = 'benchmark/learned/PROTOCOL_RANGE_V6.md'
MODEL = ROOT/'benchmark'/'results'/'learned'/'range_v6_spontaneous.json'
DEV_RESULT = ROOT/'benchmark'/'results'/'learned'/'range_v6_dev.json'


def calibrate(score, v3_mult):
    """One split-conformal multiplier over every calibration window."""
    m = float(range_v2.conformal(np.asarray(score, float), LEVEL))
    return dict(multiplier=m, v3_multiplier=float(v3_mult), width_ratio_vs_v3=m/float(v3_mult))


def multipliers(mode, spec=None):
    """(v6 multiplier, v3 multiplier) for a breathing mode. Ventilated v6 is v3."""
    from breathlens_modulation.confidence import TreeEnsemble
    q = float(TreeEnsemble(json.loads(range_v3.model_path(mode).read_text())).quantiles['0.9'])
    if mode != MODE:
        return q, q
    spec = spec or json.loads(MODEL.read_text())
    return float(spec['multiplier']), q


def fit(test2_dir, perform_dir, write):
    stratum = range_v2.MODES[MODE]
    t2 = range_v5.cat([range_v5.load(Path(test2_dir)/f'w60_test2_{stratum}_{seg}.npz')
                       for seg in range_v2.SEGMENTS])
    t2 = {k: v[range_v5.cal_rows(t2['rec'])] for k, v in t2.items()}
    data = range_v5.cat([t2] + [range_v5.load(Path(perform_dir)/f'w60_{g}.npz') for g in range_v5.PERFORM_CAL])
    scale, q = range_v5._scale(data['X'], MODE)
    spec = calibrate(data['err']/scale, q)
    spec.update(mode=MODE, level=LEVEL, protocol=PROTOCOL, scale_model=f'range_v3_{MODE}.json',
                scale_model_sha256=hashlib.sha256(range_v3.model_path(MODE).read_bytes()).hexdigest(),
                calibration_people=int(len(np.unique(data['rec']))), calibration_windows=int(len(scale)),
                calibration_sources=['test2 v3 calibration people'] +
                [f'MIMIC PERform {g}' for g in range_v5.PERFORM_CAL],
                ventilated='range v3, unchanged')
    if write:
        MODEL.write_text(json.dumps(spec, indent=1)+'\n')
    print(json.dumps(spec))
    return spec


def score(w, mode, spec=None):
    """Coverage and width of v6 against v3 on the same windows."""
    m6, m3 = multipliers(mode, spec)
    from breathlens_modulation.confidence import TreeEnsemble
    scale = TreeEnsemble(json.loads(range_v3.model_path(mode).read_text())).scale(w['X'])
    w3, w6 = m3*scale, m6*scale
    err, rec = w['err'], w['rec']
    return dict(
        people=int(len(np.unique(rec))), windows=int(len(err)),
        coverage=dict(v6=float(np.mean(err <= w6)), v3=float(np.mean(err <= w3))),
        coverage_ci_v6=range_v2.record_bootstrap(rec, lambda i: np.mean(err[i] <= w6[i])),
        coverage_ci_v3=range_v2.record_bootstrap(rec, lambda i: np.mean(err[i] <= w3[i])),
        mean_half_width=dict(v6=float(w6.mean()), v3=float(w3.mean())),
        width_ratio_v6_over_v3=float(m6/m3))


def develop(perform_dir, auricle):
    sets = [(f'perform_{g}', [Path(perform_dir)/f'w60_{g}.npz']) for g in range_v5.PERFORM_DEV]
    sets.append(('auricle_rest', [Path(auricle)]))
    out = dict(protocol=PROTOCOL, mode=MODE, rule=dict(coverage_at_least=DEV_COVERAGE,
               width_ratio_at_most=DEV_WIDTH_RATIO, min_people=DEV_MIN_PEOPLE), sets={})
    ok = True
    for name, paths in sets:
        r = score(range_v5.cat([range_v5.load(p) for p in paths]), MODE)
        r['counted'] = r['people'] >= DEV_MIN_PEOPLE
        r['passes'] = bool(r['coverage']['v6'] >= DEV_COVERAGE and r['width_ratio_v6_over_v3'] <= DEV_WIDTH_RATIO)
        if r['counted']:
            ok &= r['passes']
        out['sets'][name] = r
    out['goes_to_fresh_test'] = bool(ok)
    print(json.dumps({k: (v['coverage'], v['width_ratio_v6_over_v3'], v['passes']) for k, v in out['sets'].items()}),
          'fresh test:', ok)
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='action', required=True)
    f = sub.add_parser('fit')
    f.add_argument('test2_dir', type=Path)
    f.add_argument('perform_dir', type=Path)
    f.add_argument('--write', action='store_true')
    d = sub.add_parser('develop')
    d.add_argument('perform_dir', type=Path)
    d.add_argument('auricle', type=Path)
    d.add_argument('--out', type=Path, default=DEV_RESULT)
    a = p.parse_args(argv)
    if a.action == 'fit':
        fit(a.test2_dir, a.perform_dir, a.write)
    else:
        a.out.write_text(json.dumps(develop(a.perform_dir, a.auricle), indent=1)+'\n')


if __name__ == '__main__':
    main()
