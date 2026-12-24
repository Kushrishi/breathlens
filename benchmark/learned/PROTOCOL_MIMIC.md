# MIMIC-III-Ext-PPG: what the fresh test will score

Written on 2026-12-15, before any MIMIC-III-Ext-PPG data was downloaded (the
data needs credentialed PhysioNet access, which is pending). This file lists
every pre-set test that MIMIC will settle, so that none is chosen after the
results are seen. Each range test keeps its own protocol; this file adds two
secondaries.

## Range tests (pre-set in their own protocols)

* Range v2: `PROTOCOL_RANGE_V2.md`.
* Range v3: `PROTOCOL_RANGE_V3.md` (three tests at the 90% level).
* Range v4: `PROTOCOL_RANGE_V4.md` (share of people at 80% coverage or more,
  with a width cap against v3).
* Range v6: `PROTOCOL_RANGE_V6.md` (one recalibrated spontaneous multiplier;
  scored with the same primary and width rules as its MIMIC-IV test).

## Secondary: device-form accuracy

The question: does the estimate reach the accuracy a cleared pulse oximeter
states? On the 35 VitalDB recordings the hybrid estimator's root-mean-square
error was 2.74 breaths/min, but the interval reached 3.31 against the 3
breaths/min that Masimo RRp states (FDA K193242). That scoring form was chosen
after the VitalDB errors were known. MIMIC gives a pre-set, larger test.

* **Measure:** root-mean-square error over every window with a reference of 4
  to 70 breaths/min, for the network estimate and for the hybrid median of six
  rates, each on its own (a window with no estimate is counted, not scored).
* **Interval:** person bootstrap, 4,000 resamples.
* **Verdict per estimator:** "within 3 breaths/min" only if the whole 95%
  interval is below 3; "above" if the whole interval is above 3; otherwise not
  established.
* **Windows:** the same 60-second windows the range tests use. The VitalDB
  figure used 64-second windows; the two numbers are reported side by side, not
  pooled.
* **Code:** `device_rms.py`, test `tests/test_device_rms.py`. Command:
  `python benchmark/learned/device_rms.py WINDOWS.npz --out device_rms_mimic.json`
  per breathing mode file.

## Secondary: published same-data comparator

Added on 2026-12-16, before any MIMIC-III-Ext-PPG data was downloaded.

Moulaeifard, Aston, Charlton and Strodthoff (2026), "Deriving Health Metrics
from the Photoplethysmogram: Benchmarks and Insights from MIMIC-III-Ext-PPG"
(arXiv 2603.21832; code github.com/AI4HealthUOL/MIMIC-III-Ext-PPG_benchmarking)
report respiratory rate on this dataset from 30-second, 125 Hz PPG segments.
Their best model, XResNet1d101 trained on folds 1 to 7 (fold 8 validation),
reached a mean absolute error of **2.97 breaths/min** on test folds 9 and 10
(LeNet1D 4.53, median baseline 5.34). This is the best published number on the
same data, so it is the bar.

* **Test set:** every segment in the dataset's folds 9 and 10 with a
  respiratory-rate label, the label used as the dataset gives it. Segments
  removed by the AF-overlap rule below are counted.
* **Input:** the network takes 60 seconds. A test segment is scored with the
  60-second window made of it and the next segment of the same record when the
  two are contiguous, else the previous one when contiguous. A segment with
  neither has no estimate; it is counted, not scored. The window's estimate is
  compared with the test segment's own label.
* **Measure:** mean absolute error over scored segments, network estimate.
  Interval: person bootstrap, 4,000 resamples.
* **Primary:** the network beats the published figure only if the upper end of
  its 95% interval is below 2.97, **and** at least 90% of test segments were
  scored. Above 2.97 for the whole interval: behind. Otherwise not established.
  If fewer than 90% of segments can be scored, the comparison is reported as not
  like-for-like and no rank is claimed.
* **Secondary:** the hybrid median of six rates on each 30-second segment
  alone (no neighbour needed), same measure; network error per person.
* **Not like-for-like, stated with the result:** their model was trained on this
  dataset's folds 1 to 7; ours was not trained on MIMIC at all. Their figure is a
  fixed published number, not paired on the same predictions, so the interval
  is ours alone. A 60-second window around a 30-second label can only add error.

## Secondary: irregular-rhythm guard (withdrawn after development check)

**Withdrawn on 2026-12-16, before any MIMIC-III-Ext-PPG data was opened.** The
guard failed both pass conditions on development data (below), so it is not
scored on MIMIC in this form. A redesigned guard (for example a dedicated PPG
AF classifier score, or a width model fitted for AF) must be built and checked
on development data and frozen in a new section before MIMIC is opened. The
text below is kept as the record of what was frozen.

Added on 2026-12-16, still before any MIMIC-III-Ext-PPG data was downloaded,
after the AF test (`PROTOCOL_AF.md`) showed range v3 covering 73.1% in atrial
fibrillation against 91.5% without. The guard is `af_guard.py`; its threshold
and multiplier are fitted on seen data only (second held-out test and the AF
test) and saved in `benchmark/results/learned/af_guard.json` before MIMIC is
downloaded.

* **Guard:** flag a window when ibi_cv (standard deviation of PPG beat
  intervals over their mean) is above the 95th percentile of the second
  held-out test's windows for that breathing mode. Normalised beat-interval
  dispersion is the core feature of PPG AF screening (McManus et al. 2013,
  doi:10.1016/j.hrthm.2012.12.001).
* **Primary arm:** flagged windows show no reading. **Secondary arm:** flagged
  windows show the v3 range times a multiplier, the split-conformal 90%
  quantile of error over v3 half-width in flagged AF-test windows.
* **Labels:** the dataset's per-segment rhythm label (`event_rhythm`, 30-second
  segments). A 60-second window is an AF window when every segment it touches
  is labelled AF; a non-AF person has no AF-labelled segment in the scored
  records. Mixed windows are reported, not scored.
* **Pre-set outcomes (range v3, 90% level, same breathing mode rule as the
  range v3 test):**
  1. In AF windows, coverage of the readings still shown is at least 85%
     (point estimate), with the person-bootstrap 95% interval reported.
  2. Share of AF windows withheld: reported, no pass mark.
  3. Non-AF people: at most 10% of windows withheld, and coverage of shown
     readings no more than 2 points below unguarded v3 coverage on the same
     windows.
  4. Secondary: the guard's AUROC for AF windows against non-AF windows; the
     widened arm's coverage and mean half-width in AF windows.
  "The guard keeps the range honest in AF" only if 1 and 3 pass.
* **Power and minimum:** on the AF test, coverage varied between people with a
  standard deviation of roughly 30 points (14 people, interval 56.8 to 88.2).
  At that spread, 1,000 AF people give an interval of about ±2 points, and 100
  give about ±6. With fewer than 100 AF people who have scored windows, the
  result is reported as not established. No cap on people is applied.
* **Interval:** person bootstrap, 4,000 resamples, seed 20261216.
* **Development check (seen data, run 49685100622, `af_guard.json`):** the
  guard fails outcomes 1 and 3 in both modes. Spontaneous: AF coverage of shown
  readings 71.7% (v3 unguarded 73.1%) with 33.8% of AF windows withheld;
  non-AF people lose 14.7% of windows. Ventilated: AF 31.0% shown coverage,
  non-AF 13.2% withheld. AUROC 0.84 in both modes, so the feature does find AF
  windows, but the AF windows it lets through are as badly covered as before.
  The widened arm reaches 76.9% (spontaneous) at a mean half-width of 20.2
  breaths per minute, too wide to be useful. The guard is therefore withdrawn (see
  above), and the stated limit "not for irregular heart rhythm" stays in place
  whatever MIMIC shows.
* 2026-12-23: guard v2 (5-minute median ibi_cv) also failed the non-AF bar on
  development data (19.7% withheld); not frozen. Reopen only with a guard
  developed on a patient-wise development split of MIMIC-III-Ext-PPG's own AF
  patients. Script and result: `af_guard2_dev.py`,
  `benchmark/results/learned/af_guard2_dev.json`.

## Not retested

The hybrid-versus-default comparison (VitalDB, not established) is not
retested: the network estimate had a lower error than both on every test
since, so the network is what MIMIC tests.

## Limits

A maker's figure comes from its own subjects and reference; this compares
numbers, not devices.

## Overlap with the AF test

MIMIC PERform AF (`PROTOCOL_AF.md`) also comes from MIMIC-III waveforms. Before
MIMIC-III-Ext-PPG is scored, records that match an AF-test record by subject ID
or by 10-second PPG segment hash (`af_records.json`) are removed and counted.
The same rule applies to the MIMIC PERform training and testing adults
(`PROTOCOL_PERFORM.md`, `perform_records.json`), added on 2026-12-16 before
any data of either set was opened.

**Amendment, 20 December 2026, before any MIMIC-III-Ext-PPG data was opened
(access still pending).** The subject-ID half of this rule could not work as
written for MIMIC PERform: its headers give a waveform record number (for
example 3000190) as "Original Subject ID", not a MIMIC-III subject. The AF
test's headers do give subjects (for example p000946). So:

* PERform and AF records are mapped to MIMIC-III subjects through the open
  MIMIC-III Waveform Database Matched Subset file list (`perform_subjects.py`,
  `perform_subjects.json`; no signal read). Result: all 35 AF records map to 35
  subjects; **82 of the 200 PERform records map to 82 subjects, and 118 (58
  training, 60 testing) are not in the matched subset and cannot be mapped.**
* Before scoring, Ext-PPG records of any mapped subject (117 subjects) are
  removed and counted, as are records matching any PERform or AF segment hash.
* Range v6 is calibrated on PERform `train_a`. Because 58 of its 100
  calibration records cannot be mapped, patient overlap between the
  calibration set and Ext-PPG **cannot be excluded**. The Ext-PPG result is
  therefore reported as "new recordings; patient overlap with the calibration
  set not excluded", not as a confirmatory test on new patients. Ranges v1 to
  v3 were not calibrated on PERform, so this limit applies to v6 only.

## Amendment, 24 December 2026: whole-subject removal replaces segment hashes

Made before any MIMIC-III-Ext-PPG file was downloaded (credentialed access still
pending), in the same commit as `PROTOCOL_EXT_PPG_RATE.md`. The same amendment
is made in `PROTOCOL_MIMIC.md`, `PROTOCOL_AF.md` and `PROTOCOL_PERFORM.md`.

The segment-hash half of the overlap rule cannot be applied. The PERform and AF
hashes are of 10 s windows z-scored over each 10-minute record, which cannot
align with Ext-PPG's 30 s segments. It is replaced by whole-subject removal:
every Ext-PPG subject that is mapped (117 subjects, `perform_subjects.json`), or
that has any record whose waveform record number matches one of the 234 PERform
or AF source records, is removed with all its records and counted. If either
match count is zero, `ext_ppg_rate.py` stops until a dated note explains it.

The published comparator's "folds 9 and 10" (and "folds 1 to 7", "fold 8") use
1-to-10 numbering; in the dataset's own 0-to-9 `strat_fold` they are folds 8 and
9 (0 to 6, 7). The test set is `strat_fold` 8 and 9.
