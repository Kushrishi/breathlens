# SPDX-License-Identifier: GPL-3.0-or-later
"""Post hoc patient-level sensitivity of the second held-out test (not a test).

    python benchmark/learned/posthoc_test2_patients.py TEST2_DIR VITALDB_CASES_CSV \
        --out benchmark/results/learned/test2_patient_sensitivity.json

TEST2_DIR holds the saved windows (w60_test2_<stratum>_<segment>.npz, the
test2-windows artifact). VITALDB_CASES_CSV is VitalDB's case table
(https://api.vitaldb.net/cases), which gives each case's subjectid.

The pre-set result (test2_summary.json) resamples cases, and 441 cases come from
427 patients; 2 of those patients also had a case in the training set (VitalDB
cases 99 and 163). Two post hoc variants are scored with the frozen models and the
unchanged scoring code (heldout2.score_part):
  by_patient       windows of all cases of one patient are pooled into one record,
                   so per-patient errors and every bootstrap resample patients;
  patient_exclusive  as by_patient, with every patient who had a training case removed.
The pre-set result stays the reported primary.
"""
import argparse
import csv
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent/'src'))
import heldout2  # noqa: E402

DEV = HERE/'vitaldb_dev_selection.json'


def case_of(record):
    return int(str(record).split('@')[0].split(':')[-1])


def remap(path, subject, drop, out):
    d = np.load(path)
    cases = np.array([case_of(r) for r in d['record']])
    keep = np.array([subject[c] not in drop for c in cases])
    arrays = {k: d[k] for k in d.files}
    for k, v in arrays.items():
        if v.ndim and len(v) == len(cases):
            arrays[k] = v[keep]
    arrays['record'] = np.array([f'p{subject[c]}' for c in cases[keep]])
    np.savez_compressed(out, **arrays)
    return dict(cases=int(len(np.unique(cases[keep]))), patients=int(len(np.unique(arrays['record']))),
                windows=int(keep.sum()), windows_dropped=int((~keep).sum()))


def summary(part):
    if not part.get('windows'):
        return part
    lv = part['level_0.9']
    nn = part['neural']['paired_neural_minus_hybrid']
    return dict(windows=part['windows'], patients=part['records'],
                coverage=lv['learned']['coverage'], coverage_ci=lv['learned']['coverage_ci'],
                mean_half_width=lv['learned']['mean_half_width'],
                width_ratio=lv['width_ratio_learned_to_constant'], width_ratio_ci=lv['width_ratio_ci'],
                trusted_half=dict(learned_mae=part['keep_0.5']['learned_mae'], spread_mae=part['keep_0.5']['spread_mae'],
                                  difference_ci=part['keep_0.5']['difference_ci']),
                network_minus_hybrid=nn, checks=heldout2.checks(part))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('test2_dir', type=Path)
    p.add_argument('cases_csv', type=Path)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args(argv)
    rows = list(csv.DictReader(open(a.cases_csv, encoding='utf-8-sig')))
    subject = {int(r['caseid']): r['subjectid'] for r in rows}
    dev = json.loads(DEV.read_text())['chosen']
    drop = {subject[c] for c in dev}
    saved_path = heldout2.RESULT
    saved = json.loads(saved_path.read_text()) if saved_path.exists() else None
    spec = json.loads((heldout2.ROOT/'src'/'breathlens_modulation'/'assets'/'confidence_model.json').read_text())
    out = dict(note='Post hoc sensitivity on seen data (second held-out test windows); not a test. '
                    'The pre-set result in test2_summary.json stays primary.',
               training_patients_removed=sorted(drop & {subject[c] for c in subject}), parts={})
    with tempfile.TemporaryDirectory() as tmp:
        for stratum in heldout2.STRATA:
            for seg in heldout2.SEGMENTS:
                src = a.test2_dir/f'w60_test2_{stratum}_{seg}.npz'
                key = f'{stratum}_{seg}'
                out['parts'][key] = {}
                # Control: the unchanged file must reproduce the pre-set summary exactly.
                orig = summary(heldout2.score_part(src, spec))
                if saved and saved['parts'][key].get('windows'):
                    want = saved['parts'][key]['level_0.9']['learned']['coverage']
                    if abs(orig['coverage']-want) > 1e-12 or orig['windows'] != saved['parts'][key]['windows']:
                        sys.exit(f'{key}: does not reproduce test2_summary.json ({orig["coverage"]} vs {want})')
                out['parts'][key]['by_case_reproduced'] = orig
                for variant, dropset in (('by_patient', set()), ('patient_exclusive', drop)):
                    tmp_path = Path(tmp)/f'{key}_{variant}.npz'
                    counts = remap(src, subject, dropset, tmp_path)
                    out['parts'][key][variant] = dict(counts, **summary(heldout2.score_part(tmp_path, spec)))
    out['training_patients_removed'] = sorted(
        {s for s in drop} & {subject[case_of(r)] for f in a.test2_dir.glob('w60_test2_*.npz')
                             for r in np.load(f)['record']})
    a.out.write_text(json.dumps(out, indent=1, default=float)+'\n')
    for key, v in out['parts'].items():
        for variant, s in v.items():
            if s.get('windows'):
                print(f"{key} {variant}: {s['patients']} patients, {s['windows']} windows, "
                      f"cover90 {s['coverage']:.3f} {s['coverage_ci']}, checks {s['checks']}")


if __name__ == '__main__':
    main()
