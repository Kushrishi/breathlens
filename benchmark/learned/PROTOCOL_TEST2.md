# Second held-out test: protocol

Written on 2026-12-14, after the first test (93 VitalDB patients, `PROTOCOL.md`)
and before any recording named below was downloaded or scored. Nothing in the
shipped models changes. The results are reported whatever they are.

## Why a second test

The first test set was 93 consecutive surgical patients, nearly all under general
anaesthesia on a ventilator with a steady rate between 10 and 18 breaths/min. That
is the easiest case for a breathing-rate method and does not show how the learned
range and the neural network behave when people breathe on their own. VitalDB
also holds 345 operations under spinal anaesthesia or sedation, where the patient
breathes spontaneously and the capnograph still records the rate. This test uses
them, plus a larger random sample of general anaesthesia cases, and a second
segment near the end of each recording.

## Fixed before the data

* **Models.** The shipped files, unchanged:
  `src/breathlens_modulation/assets/confidence_model.json` (learned range) and
  `src/breathlens_modulation/assets/neural_rate.npz` (neural rate, NumPy runtime,
  as users run it). Their SHA-256 are recorded in the result file.
* **Never used before, so excluded:** VitalDB case IDs 1 to 201 (earlier benchmark
  and development set) and 3001 to 3106 (first test).
* **Spontaneous stratum:** every remaining case whose `ane_type` in VitalDB's
  `clinical_data.csv` is `Spinal` or `Sedationalgesia`, in ascending ID.
* **General stratum:** the remaining `General` cases in the order of
  `numpy.random.default_rng(20261215).permutation`, taking the first 150 usable.
* **Usable case:** the file matches VitalDB's `SHA256SUMS.txt`, contains
  `SNUADC/PLETH` and `Primus/RR_CO2`, and the span from the later of the first
  finite sample of each track to the earlier of their last finite samples is at
  least 480 s. This uses only which samples exist, not their values.
* **Segments (480 s each):** *middle*, starting at the middle of the span minus
  240 s; *end*, the last 480 s of the span, only when the span is at least 960 s.
* **Windows and reference:** 60 s windows every 3 s, the reference rule of
  `benchmark/PROTOCOL.md` section 2 (median capnography rate, at least 3 samples,
  range at most 2 breaths/min, no missing PLETH sample in the window), and a
  window is scored only when all six hybrid rates exist, as in the first test.
  Extraction is `benchmark/learned/extract.py`'s `process`, unchanged.

## Primary outcomes

On the middle segment, separately for the spontaneous and the general stratum,
with the same rules as the first test (record bootstrap 2,000 draws for the
range, 5,000 for the network):

1. Coverage of the 90% range. Success: at least 85%.
2. Mean width of the learned 90% range divided by the fixed-width range. Success:
   the whole 95% interval below 1.
3. Mean error of the half of windows the model trusts most, minus the same for
   the agreement rule. Success: the whole 95% interval below 0.
4. Median over patients of (network per-patient error minus hybrid per-patient
   error). Success: the whole 95% interval below 0.

## Secondary

* The same four numbers on the end segment.
* Accuracy in the form device makers state it (`benchmark/device_metrics.py`
  rules: A_RMS and mean error over references of 4 to 70 breaths/min, record
  bootstrap) for the hybrid median and the network, middle segment.
* Mean error of the network and the hybrid by reference band: below 10, 10 to
  18, above 18 breaths/min. Descriptive only.
* Counts: candidates checked, usable cases, cases with at least one scored window,
  and the reasons cases were not usable.

## What will not be done

No retraining, no recalibration and no threshold change on this data. If a test
fails, the failure is reported in `docs/learned.md` and the trust report, and any
fix needs a new protocol and new patients.

Run: `python benchmark/learned/heldout2.py run /data/vitaldb2 out/test2` then
`python benchmark/learned/heldout2.py score out/test2 --write`.
