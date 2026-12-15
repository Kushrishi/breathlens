# Interim fresh test of range v2: Auricle

Written on 2026-12-15, after range v2 was calibrated and merged
(`range_v2_calibration.json`, PR 30) and before any Auricle signal sample was
downloaded or looked at. Only the dataset's file list, licence, README,
activity labels and one header (channel names) were read. This test does not
replace the MIMIC-III-Ext-PPG test in `PROTOCOL_RANGE_V2.md`; it is reported as
an interim test and MIMIC-III-Ext-PPG stays the planned fresh test.

## Why this dataset

Range v2 needs a test on adults breathing on their own that no BreathLens model
or calibration has seen. BreathLens has used CapnoBase, BIDMC, VitalDB and BUT
PPG. A search of open datasets on 2026-12-15 found one that fits and needs no
credentialing:

* **Auricle 1.0.1** (PhysioNet, open access, ODC-By;
  `physionet-open` S3 mirror). 70 adults, 28 with heart failure and 42 without,
  107 sessions of about 30 minutes. Finger PPG and a respiratory belt, recorded
  together at 1000 Hz, with an activity channel (rest, breath hold, Valsalva,
  exercise, cold pressor). Nobody is ventilated.

Not used: PPG-DaLiA and WESAD (wrist PPG during daily activity, a different
problem), M3PD (on request), MIMIC-III and MIMIC-IV waveforms (may overlap the
MIMIC-III-Ext-PPG test, and ventilation status is not open).

## What is scored

* **All 107 sessions**, in `RECORDS` order. Files are checked against
  `SHA256SUMS.txt`. No session is chosen by looking at errors; a session is
  skipped only if a file fails its check or a signal is missing.
* **Rest only.** A sample is scored when the activity channel reads rest (0).
  Every other label and the 30 s after it are excluded, so breath holds,
  Valsalva, exercise and recovery are never scored.
* **PPG:** `PPG_Finger`, decimated to 125 Hz (zero-phase FIR). Missing samples
  are interpolated for extraction and every window that touches one is
  excluded.
* **Windows:** 60 s every 3 s, as the second held-out test; the same
  `extract.process`, shipped scale model, hybrid estimate and neural network.
* **Mode:** `spontaneous` for everyone.
* **Bootstrap unit:** the person (sessions of one person are pooled).

## Reference

The belt is decimated to 25 Hz and band-passed at 0.1 to 0.75 Hz (6 to 45
breaths/min, 2nd-order Butterworth, zero phase). Two breath detectors, fixed
here and not tuned on Auricle:

1. **Zero crossing:** an upward crossing of zero counts as a breath once the
   signal has gone below −h, where h is 0.15 × the SD of the filtered belt over
   rest samples.
2. **Peak and trough count** in the style of Schäfer and Kratky's count-orig:
   peaks above 0.2 × the third quartile of maxima, troughs below 0.2 × the first
   quartile of minima; a breath is a pair of valid peaks with exactly one valid
   trough between them.

Each detector gives a rate for a window as for annotated breaths
(`metrics.breath_rate`). The window is excluded when they differ by more than
2 breaths/min, otherwise their mean is the reference (the BIDMC agreement rule).
The belt reference is automatic, not annotated by people; this is a limit of
the test and is stated with the result.

## Pre-set tests (90% level, spontaneous mode)

The three tests of `PROTOCOL_RANGE_V2.md`, unchanged:

1. Coverage of the 90% range at least 85%.
2. The person-bootstrap 95% interval for coverage reaches 90%.
3. Mean width divided by a fixed-width range calibrated on the same windows:
   whole 95% interval below 1.

**Reported alongside, not tested:** 80% and 95% coverage; the neural-centred
range; per-record MAE of the hybrid and neural estimates; 90% coverage in the
heart-failure and non-clinical cohorts separately.

## What follows from the result

* Whatever the result, nothing is refitted on Auricle, and it is reported in
  `docs/learned.md` and the trust report as an interim test.
* Range v2 replaces v1 in the package only after the MIMIC-III-Ext-PPG test, as
  already fixed. A pass here is supporting evidence; a fail here is reported as
  a fail and is not overturned by a later pass.
* A pass says the range held for adults at rest in a lab, with a finger sensor.
  It says nothing about phone cameras, movement or children.

Code: `benchmark/learned/auricle.py` (`run`, `score`), tests in
`tests/test_auricle.py`, workflow `.github/workflows/auricle-test.yml`.

## Addition before the run (2026-12-15)

Before any Auricle signal was downloaded, range v3 (`PROTOCOL_RANGE_V3.md`) was
added to the same run: the same windows are also scored by `range_v3.py test`
with its own pre-set tests. The range v2 tests above are unchanged and remain
the primary result of this protocol.
