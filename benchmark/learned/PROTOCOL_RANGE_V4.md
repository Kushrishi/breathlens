# Range v4: a person-level multiplier

Written on 2026-12-15, before any MIMIC-III-Ext-PPG data was downloaded. Range
v1 to v3 and their results stay as they are.

## Why

Range v3 covers about 90% of windows overall, but coverage is uneven between
people. On the second held-out test (range v1), 57% of spontaneously breathing
patients and 22% of ventilated patients had their own coverage under 80%
(`test2_posthoc.json`). A window-level guarantee cannot fix this: one person's
windows are not independent draws, and a person whose error runs high stays
under-covered however many windows are pooled.

## Frozen design

v4 keeps the v3 centre (neural estimate) and scale model
(`range_v3_<mode>.json`) and changes only the multiplier. It is calibrated over
**people** instead of windows, the hierarchical setting of Lee, Barber and
Willett (2023, arXiv 2306.06342), where groups rather than observations are
exchangeable.

* **Bins:** inside each breathing mode, three signal-quality bins by the v3 scale
  (tercile edges from the calibration windows).
* **Per person:** for each calibration person with at least 10 windows in a bin,
  `m` = the smallest multiplier that covers at least 80% of that person's
  windows in that bin.
* **Per bin:** the multiplier is the split-conformal 80% quantile of `m` over
  people, with the (n + 1) correction. A bin with fewer than 10 such people uses
  the same rule over whole people instead.
* **Calibration people:** v3's own calibration people from the second held-out
  test (40%, seed 20261215), so the scale model never saw them. The first test's
  windows were not saved, so it is not used.

Guarantee, if people are exchangeable: a new person with at least 10 windows in
a bin has at least an 80% chance that their own coverage in that bin is 80% or
more. Width is the cost, so the tests below cap it.

Files: `range_v4.py`, `tests/test_range_v4.py`,
`.github/workflows/range-v4-fit.yml` (writes
`benchmark/results/learned/range_v4_<mode>.json`, `range_v4_dev.json` and
`range_v4_auricle_posthoc.json`).

## Development (seen data only)

Five-fold cross-fit over the calibration people: each fold's people are scored
with multipliers calibrated on the other four (run 49597192925,
`range_v4_dev.json`).

| Mode (people) | Share of people at 80% or more, v4 [95% CI] | Same, v3 | Window coverage v4 / v3 | Mean half-width v4 / v3 |
|---|---|---|---|---|
| spontaneous (117) | 78.6% [70.9, 86.3] | 75.2% | 90.7% / 90.1% | ±7.84 / ±7.45 (1.05×) |
| ventilated (60) | 85.0% [75.0, 93.3] | 83.3% | 88.4% / 90.0% | ±2.09 / ±2.04 (1.03×) |

What this shows: most of the per-person problem was range v1's, not v3's. With
the neural centre and its own scale model, v3 already has 75% of spontaneous
and 83% of ventilated people at 80% or more on these people. v4 adds about 2
to 3 points for 3 to 5% more width. The gain is small and the intervals
overlap; v4 is frozen so that MIMIC can say whether the person-level guarantee
holds on fresh people, not because development shows a large gain.

Fitted multipliers (whole calibration set, run 49597192925), low to high
signal-quality bin: spontaneous 3.00, 5.17, 3.32 (73, 108, 94 people);
ventilated 0.36, 2.52, 2.63 (50, 55, 54 people).

Auricle, post hoc (seen before this protocol, 67 people): 77.6% of people at
80% or more for both v4 and v3; v4 is 1.10× as wide. No gain there.

## Pre-set tests on MIMIC-III-Ext-PPG

People with at least 10 windows, per breathing mode present in the data.

1. **Primary:** the share of people whose own coverage is 80% or more is at
   least 75%.
2. Its person-bootstrap 95% interval reaches 80%.
3. Width: the upper end of the person-bootstrap 95% interval of mean half-width,
   v4 over v3 on the same windows, is at most 1.6.

v4 is reported next to v3 on the same windows, and the same three checks are
reported for v3, so MIMIC can also show whether v3 alone is enough. v4
replaces v3 only if it passes all three and v3 fails test 1. Nothing is
refitted on MIMIC.
MIMIC-III-Ext-PPG needs credentialed PhysioNet access, so this test waits for
it. Auricle was seen before this protocol, so its v4 score is post hoc and
labelled as such.

## Not in this version

Retraining the network on every development set is a separate change. It will
be frozen in its own protocol before MIMIC, and v4's scale model would then be
refitted under that protocol, not this one.

## Power check

Added on 2026-12-18, before any MIMIC-III-Ext-PPG data was downloaded. The
tests above are unchanged except for the minimum below.

Each person's own coverage is either 80% or more or not, so the share of such
people is binomial over people. Simulated chances of passing, 4,000 draws
(`power/range_v4_power.py`, seed 20261218):

| People in a mode | True share 0.70 | 0.75 | 0.786 (development) | 0.85 |
|---|---|---|---|---|
| Test 1 (share at least 75%), 60 people | 24% | 57% | 79% | 98% |
| Test 1, 200 people | 7% | 53% | 90% | 100% |
| Test 1, 1,000 people | 0% | 52% | 100% | 100% |
| Test 2 (interval reaches 80%), 60 people | 67% | 90% | 97% | 100% |
| Test 2, 200 people | 12% | 66% | 95% | 100% |
| Test 2, 1,000 people | 0% | 3% | 80% | 100% |

What this means:

* With few people, test 1 passes too easily: at 60 people a range whose true
  share is only 70% passes one time in four. **Minimum added:** a breathing mode
  with fewer than 200 eligible people (at least 10 windows each) is reported as
  not established, not as passed or failed.
* With many people, test 2 gets strict: at 1,000 people it passes only if the
  true share is close to 78% or more. At the development share (78.6%) power is
  about 80% to 95% across 200 to 1,000 people.
* The width test (upper end of the v4 over v3 ratio at most 1.6) is not
  simulated: development gave 1.03 to 1.05, far from the cap.
* Because test 2 can fail on a large cohort even when v4 is useful, the report
  will also give the share of people at 80% or more for v4 and v3 side by side,
  with the paired difference and its person-bootstrap interval. This is a
  secondary, not a pass rule.

## Amendment, 24 December 2026: windows and test set on MIMIC-III-Ext-PPG

Made before any MIMIC-III-Ext-PPG file was downloaded, in the same commit as
`PROTOCOL_EXT_PPG_RATE.md`. Ext-PPG is distributed as 30 s segments, not
continuous records, so its windows are 60 s pairs of contiguous segments without
overlap, not windows every 3 s. The test set is the patients of `strat_fold` 8
and 9 (0-to-9 numbering) after whole-subject removal of patients already seen
(`PROTOCOL_EXT_PPG_RATE.md`). Each outcome's rule is otherwise unchanged.
