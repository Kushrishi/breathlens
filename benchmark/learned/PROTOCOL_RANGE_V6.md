# Range v6: one recalibrated range for people breathing on their own

Written on 2026-12-18, after the range v5 development check
(`PROTOCOL_RANGE_V5.md`) and before the v6 multiplier was computed. No signal
from the fresh test sets below has been downloaded. To check the file layout,
the MIMIC-IV Waveform Database record list and the headers of one record were
read (signal names, rates, lengths; no signal values).

## Why

Range v3 covered 79.8% of spontaneous-breathing windows in 194 ICU adults from
MIMIC PERform, short of its pre-set 85%. Range v5 tried to fix this with
multipliers that grow with the gap between the two estimators. Its development
check showed the bins barely mattered (4.47, 4.72 and 4.78 against v3's 3.58):
the gain came from calibrating on ICU people. v5 was dropped because its
ventilated model needed 3.58 times v3's width.

v6 keeps only the part that helped, for the mode where it helped.

## Frozen design

* **Centre and scale:** the v3 centre (network estimate) and v3 scale model
  (`range_v3_spontaneous.json`), unchanged.
* **Spontaneous multiplier:** one split-conformal 90% quantile of
  `|error| / scale`, with the (n + 1) correction, over all calibration windows.
  No bins, no other inputs.
* **Calibration data (all already seen):** v3's own calibration people from the
  second held-out VitalDB test (40%, seed 20261215) and the MIMIC PERform
  `train_a` adults. These are the v5 calibration windows.
* **Ventilated:** range v3, unchanged.
* Code: `benchmark/learned/range_v6.py`; model file
  `benchmark/results/learned/range_v6_spontaneous.json`, written by the workflow
  `range-v6-fit.yml` on this branch.

## Development check (seen data, not a fresh test)

MIMIC PERform `test_a` adults and the Auricle rest windows, spontaneous model.
v6 goes to the fresh tests only if, on each set with at least 20 people, window
coverage is at least 85% and the width is at most 1.6 times v3's. Because v6
scales every v3 range by one number, its width ratio against v3 is the same on
every window: the ratio of the two multipliers. These sets shaped the v6 idea
(through the v5 check), so passing here is a sanity check only. If it fails, v6
is dropped and the result is reported. Nothing about v6 is tuned after this check.

## Fresh test 1 (now): MIMIC-IV Waveform Database v0.1.0

Open access on PhysioNet (Moody et al., ODbL 1.0): bedside-monitor signals of
198 adult intensive care patients. BreathLens has never used it, and the network
was not trained on it (CapnoBase, BIDMC, VitalDB only).

* **Selection, fixed now:** for each patient, the first record in the patient's
  `RECORDS` file; in it, the first segment (in record order) that holds both
  `Pleth` and `Resp` for at least ten minutes; its first ten minutes. One
  segment per patient. Pleth (about 125 Hz) and Resp (about 62.5 Hz, impedance)
  are linearly resampled to 125 Hz; missing samples stay missing.
* **Windows and reference:** as the MIMIC PERform test (60 s windows, 3 s step,
  impedance reference through the same code); people with fewer than 10 scored
  windows are left out and listed.
* **Breathing mode:** the data have no ventilation labels, so, as in the MIMIC
  PERform test, every window is scored with the spontaneous model (primary) and
  with the ventilated model (secondary, v3 only, since v6 does not change it).
* **Primary:** v6 window coverage of at least 85% with the person-bootstrap 95%
  interval reaching 85% (seed 20261218, 4,000 draws).
* **Width:** v6 width at most 1.6 times v3's (fixed by the calibration, checked
  again here).
* **Too few people:** if fewer than 60 people are scored, the result is "not
  established".
* **Secondary:** v6 minus v3 coverage with its interval; share of people whose
  own coverage is at least 80% (v6, v3); v3 coverage on the same windows; network
  against hybrid per person.
* Code: `benchmark/learned/mimic4_test.py`, workflow `mimic4-test.yml`, started
  by hand from `main` after this protocol merges. Results arrive through a pull
  request.

## Fresh test 2 (main, later): MIMIC-III-Ext-PPG

Scored under `PROTOCOL_MIMIC.md` once credentialed access is granted, with the
same primary and width rules as fresh test 1, on the spontaneous windows.

## What happens after

* v6 replaces v3's spontaneous multiplier in the package only if it passes the
  primary and width rules on fresh test 1. If v3 also passes there, v3 stays
  (it is narrower).
* If v6 then fails on MIMIC-III-Ext-PPG, the package goes back to v3 and both
  results are reported.

## Limits known in advance

* Both fresh sets and the calibration ICU people come from one hospital's
  intensive care units (Beth Israel Deaconess). A pass shows the fix in that
  setting, not everywhere.
* MIMIC-IV and MIMIC-III use different patient identifiers, so a patient who
  appears in both MIMIC PERform and MIMIC-IV cannot be removed. The two cover
  different years (MIMIC-III 2001 to 2012; MIMIC-IV waveforms later), so overlap
  should be small, but it cannot be ruled out.
* No ventilation labels: "spontaneous" is the model scored, not a verified
  breathing mode. Ventilated ICU windows are mixed in, as in the PERform test.
* Ten minutes per person, so per-person coverage is coarse.
* v6 is wider than v3 by design. On the surgical (VitalDB) patients v3 was built
  for, that width is a cost, which the development check reports but does not
  test.
* Range coverage has no published comparator (search recorded in
  `docs/learned.md`).

## Development check result (run 50238361801, 2026-12-18)

The fit gave one spontaneous multiplier of 4.62 (v3: 3.58), so v6 is 1.29 times
as wide as v3 everywhere. On seen data it passed:

| Set | People | v6 coverage (95% CI) | v3 coverage |
|---|---|---|---|
| MIMIC PERform `test_a` | 99 | 88.5% (83.5 to 92.8) | 82.1% |
| Auricle rest | 67 | 92.4% (89.6 to 94.7) | 87.6% |

v6 goes to the fresh tests unchanged. Files:
`benchmark/results/learned/range_v6_spontaneous.json`, `range_v6_dev.json`.

## Deviation note (20 December 2026, written before any rescoring)

The first MIMIC-IV run (Actions run 50488272646, results on branch
`mimic4-results-50488272646`, not merged) scored 123 of the 198 patients. Of
the 75 not scored, 24 follow this protocol's rules (20 with no ten-minute
segment holding Pleth and Resp, 3 with no scored window, 1 with fewer than 10
windows). The other **51 were dropped by a reader error**: their segment
stores several signals in one FLAC file, and `mimic4_test.py` read only
one-signal files ("expected one signal per file"). That is a code limit, not a
rule of this protocol, so the first run is **not** the protocol as written.

Change: the reader now takes each signal from its own channel of a
multi-signal FLAC file, in the order the header lists the signals stored in
that file (`tests/test_mimic4.py`). Nothing else changes: the same selection
rules, windows, reference, range v6 model (SHA-256 unchanged), pass rule and
intervals.

Rescoring: the run step is repeated over all 198 patients with the fixed
reader (it is deterministic, so the 127 patients read before must give the
same windows; this is checked and reported). Reported side by side:

1. the first run's 123 scored patients, as already scored (unchanged); and
2. the full cohort with the fixed reader, which is the result of this
   protocol as written.

Only the full-cohort result may be called a pass or a fail of this test. The
first-run numbers are reported as a partial result. This is protocol
completion on the same frozen selection, not a second test.

## Result on MIMIC-IV (20 December 2026, after the deviation note above)

Run in a cloud container with the fixed reader, because the test workflow
only starts from `main`; code at this branch, range v6 SHA-256 unchanged
(`b9757309...`). One patient (p15649186) hit a PhysioNet "502 Bad Gateway"
in the first pass and was fetched again; no other patient was retried. The 147
patients the first run read without error gave the same segment and window
count again, and the first run's 123 scored patients reproduce its numbers
exactly.

| | People | Windows | v6 coverage (95% CI) | v6 mean half-width | v3 coverage (95% CI) | v3 mean half-width |
|---|---:|---:|---|---:|---|---:|
| **Full cohort (protocol as written)** | 171 | 14,690 | **89.9% (86.8 to 92.5)** | ±15.0 | 83.4% (79.8 to 86.8) | ±11.6 |
| First run's patients only (partial) | 123 | 10,812 | 89.0% (85.2 to 92.3) | ±16.4 | 82.1% (77.6 to 86.1) | ±12.7 |

Of 198 patients, 20 had no ten-minute segment with Pleth and Resp, 4 gave no
scored window and 3 had fewer than 10 windows; 171 were scored. Of the 51 the
first run lost to the reader, 50 now give windows.

**Primary outcome: pass** (v6 coverage at least 85%), on the full cohort.
v6 covered more than v3 (difference interval above 0), at 1.29 times v3's
width. The network beat the hybrid (137 of 171 people). The ventilated-mode
range applied to all windows (breathing mode is not recorded) covered 50.3%;
that is not a test on ventilated patients.

Limits: a ±15 breaths/min range is wider than any NEWS2 band, so this pass
shows honest coverage, not a range narrow enough to act on. MIMIC-IV patients
cannot be checked against PERform calibration patients (different
identifiers), so this is new recordings, with patient overlap not excluded.
Files: `mimic4_summary.json` (full cohort),
`mimic4_summary_first_run_patients.json`, `mimic4_records.json`.

## Amendment, 24 December 2026: windows and test set on MIMIC-III-Ext-PPG

Made before any MIMIC-III-Ext-PPG file was downloaded, in the same commit as
`PROTOCOL_EXT_PPG_RATE.md`. Ext-PPG is distributed as 30 s segments, not
continuous records, so its windows are 60 s pairs of contiguous segments without
overlap, not windows every 3 s. The test set is the patients of `strat_fold` 8
and 9 (0-to-9 numbering) after whole-subject removal of patients already seen
(`PROTOCOL_EXT_PPG_RATE.md`). Each outcome's rule is otherwise unchanged.
