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
