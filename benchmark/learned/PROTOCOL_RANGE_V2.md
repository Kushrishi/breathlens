# Range v2: a range calibrated for each breathing mode

Written on 2026-12-15, after the second held-out test (`PROTOCOL_TEST2.md`) and
before any data named under "Fresh tests" was requested, downloaded or scored.
The v1 range and its results stay as they are and stay reported.

## Why

In the second test the shipped 90% range held 88.7% of the time for 149
ventilated patients but only 73.3% for 292 patients breathing on their own, short
of the pre-set 85%. A fixed-width range calibrated the same way also fell short
(81%). The ranking of readings by trust still worked in both groups. So the
signal-quality scale is useful, and what failed is one set of multipliers for two
kinds of breathing: spontaneous breathing is less regular, so errors are larger
for the same signal quality.

## What changes

* **Scale model: unchanged.** The shipped tree ensemble
  (`src/breathlens_modulation/assets/confidence_model.json`); its SHA-256 is
  recorded in the calibration file.
* **Multipliers: one set per breathing mode.** For each mode, the split-conformal
  quantile of |hybrid error| / scale at 80%, 90% and 95%, with the (n + 1)
  correction, as in v1 (a "Mondrian" conformal range).
* **Mode is an input, not a guess.** A clinician knows whether a patient is on a
  ventilator, and a person using the phone page is breathing on their own.
  BreathLens does not try to detect the mode from the signal.
* **Calibration data: the second test's windows only** (middle and end
  segments): 292 spontaneous patients for `spontaneous`, 149 general-anaesthesia
  patients for `ventilated`. These are now seen data. Nothing else is fitted.
* **Secondary:** the same construction centred on the neural network's estimate
  instead of the hybrid median, reported next to the primary and not used for any
  pass or fail.

Code: `benchmark/learned/range_v2.py` (`calibrate`, `test`), tests in
`tests/test_range_v2.py`. The calibration is run by the workflow
`.github/workflows/range-v2-calibrate.yml` from the saved windows of run
49427772061 and written to `benchmark/results/learned/range_v2_calibration.json`.
That file is merged before any fresh test data is requested. A split-half check
inside the calibration data is reported as development evidence only.

## Fresh tests

A fresh test uses patients that no BreathLens model or calibration has seen.
VitalDB has none left who breathe on their own: the second test used every spinal
and sedation case, and a probe of ventilated cases found no stretches of
spontaneous breathing of 60 s or more.

1. **MIMIC-III-Ext-PPG** (PhysioNet, credentialed access), the first planned
   test. It starts when access is granted. Before any record is opened, a
   dataset adapter that writes the same window file format as
   `benchmark/learned/extract.py` (60 s windows every 3 s, the reference rule of
   `benchmark/PROTOCOL.md` section 2) is merged, with these rules fixed now:
   * Mode: `spontaneous` for patients the dataset marks as not mechanically
     ventilated. If the dataset has no ventilation field, every patient is scored
     with the `spontaneous` multipliers and the result is labelled "ventilation
     status unknown".
   * All usable patients in the dataset's own test split if it has one, otherwise
     all usable patients. No patient is chosen by looking at errors.
2. **Phone recordings** follow their own protocol (`docs/camera_self_test.md`);
   the v2 range is not the camera page's range, so they are not a test of v2.

## Pre-set tests (90% level, spontaneous mode, on a fresh test)

1. Coverage of the 90% range at least 85%.
2. The record-bootstrap 95% interval for coverage reaches 90%.
3. Mean width divided by a fixed-width range calibrated on the same windows:
   whole 95% interval below 1.

v2 replaces v1 in the package only if all three pass. If any fails, the failure
is reported in `docs/learned.md` and the trust report, as for v1, and nothing is
refitted on that data.

## What will not be claimed

* A pass says the range holds for the patients tested, in hospital. It says
  nothing about phone cameras, children or people moving.
* Coverage is an average over windows, not a promise for each patient.

## Amendment, 24 December 2026: windows and test set on MIMIC-III-Ext-PPG

Made before any MIMIC-III-Ext-PPG file was downloaded, in the same commit as
`PROTOCOL_EXT_PPG_RATE.md`. Ext-PPG is distributed as 30 s segments, not
continuous records, so its windows are 60 s pairs of contiguous segments without
overlap, not windows every 3 s. The test set is the patients of `strat_fold` 8
and 9 (0-to-9 numbering) after whole-subject removal of patients already seen
(`PROTOCOL_EXT_PPG_RATE.md`). Each outcome's rule is otherwise unchanged.
