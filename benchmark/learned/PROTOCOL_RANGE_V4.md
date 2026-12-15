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
with multipliers calibrated on the other four. Filled in from the fit run below
before this protocol is merged.

## Pre-set tests on MIMIC-III-Ext-PPG

People with at least 10 windows, per breathing mode present in the data.

1. **Primary:** the share of people whose own coverage is 80% or more is at
   least 75%.
2. Its person-bootstrap 95% interval reaches 80%.
3. Width: the upper end of the person-bootstrap 95% interval of mean half-width,
   v4 over v3 on the same windows, is at most 1.6.

v4 is reported next to v3 on the same windows. Nothing is refitted on MIMIC.
MIMIC-III-Ext-PPG needs credentialed PhysioNet access, so this test waits for
it. Auricle was seen before this protocol, so its v4 score is post hoc and
labelled as such.

## Not in this version

Retraining the network on every development set is a separate change. It will
be frozen in its own protocol before MIMIC, and v4's scale model would then be
refitted under that protocol, not this one.
