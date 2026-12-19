# Range v5: widen the range when the two estimators disagree

Written on 2026-12-16, after the MIMIC PERform result (`docs/learned.md`, ICU
adults) and before any MIMIC-III-Ext-PPG data was downloaded. Range v1 to v4 and
their results stay as they are.

## Why

On 194 ICU adults from MIMIC PERform, range v3 covered 79.8% [75.1, 83.9] of
spontaneous-breathing windows, short of its pre-set 85%. The network's error
there (RMS 6.5) was far larger than on the surgical patients v3 was calibrated
on, and nothing in v3's scale model sees that shift. The device does not know
whether a person is in intensive care, so the fix has to use something it can
compute from the signal.

The candidate is the gap between the two estimators the package already runs:
`d = |network - hybrid|` in breaths per minute. When they disagree, at least one
is wrong, so the range should widen.

## Frozen design

v5 keeps the v3 centre (network estimate) and scale model
(`range_v3_<mode>.json`) and changes only the multiplier.

* **Bins, fixed now and not fitted:** inside each breathing mode, three
  disagreement bins, `d < 2`, `2 <= d < 5` and `d >= 5` breaths per minute.
* **Multiplier per bin:** the split-conformal 90% quantile of `|error| / scale`
  over calibration windows in that bin, with the (n + 1) correction. A bin with
  fewer than 200 calibration windows falls back to the mode's v3 multiplier
  times the largest multiplier ratio of the mode's other bins.
* **Calibration data (all already seen):** v3's own calibration people from the
  second held-out VitalDB test (40%, seed 20261215) and the MIMIC PERform
  `train_a` adults.
* **Development check (seen data, not a fresh test):** MIMIC PERform `test_a`
  adults and BIDMC. v5 goes to the fresh test only if, on these, window coverage
  is at least 85% in every mode with at least 20 people, and the mean width is at
  most 1.6 times v3's. If it fails, v5 is dropped and the result is reported.

Nothing else about v5 is tuned after the development check.

## Fresh test

MIMIC-III-Ext-PPG under `PROTOCOL_MIMIC.md`, with the people already listed in
`perform_records.json` excluded. v5 is scored on the same windows as v3 and v4.

* **Primary:** v5 window coverage of at least 85% in spontaneous breathing, and
  the person-bootstrap 95% interval reaching 85%.
* **Width:** v5 mean width at most 1.6 times v3's on the same windows.
* **Secondary:** share of people whose own coverage is at least 80% (v3, v4, v5);
  coverage in ventilated windows; coverage by disagreement bin.

v5 replaces v3 in the package only if it passes both the primary and the width
test. If v3 also passes, v3 stays (it is narrower).

## Limits known in advance

The disagreement bins are a guess at where the error grows, made from the PERform
result, not from a search over bins. MIMIC-III-Ext-PPG and MIMIC PERform both come
from the same hospital's intensive care units, so a pass shows the fix works in
that setting, not everywhere.

## Amendment 1 (2026-12-17, before any v5 number was computed)

BIDMC is in the shipped network's training data (`src/breathlens_modulation/neural.py`),
so a coverage check there would flatter v5. The development check uses the Auricle
rest windows instead (already seen in the Auricle test; the network never trained on
them), together with MIMIC PERform `test_a`. Auricle has spontaneous breathing only,
so it is scored with the spontaneous model. Every other rule is unchanged. In the
check, "every mode" means every data set and model pair with at least 20 people.
The fallback rule reads: the mode's v3 90% multiplier times the largest ratio
(bin multiplier over v3 multiplier) among the mode's bins with enough windows.

## Development check result (run 50043124021, 2026-12-17)

v5 is dropped, as the rule above requires. It passed in spontaneous breathing
(PERform `test_a` 88.5% [83.5, 92.7] at 1.29 times v3's width, against v3's
82.1%; Auricle 92.3% at 1.30 times) but failed with the ventilated model on PERform
`test_a`: 87.4% coverage needed 3.58 times v3's width.

What it shows: the spontaneous multipliers barely differ between bins (4.47, 4.72,
4.78 against v3's 3.58), so the gain came from calibrating on ICU people, not from
the estimator gap. Coverage rose by about the same amount in every bin.

## Next (not yet frozen)

Range v6 will be written as its own protocol before MIMIC-III-Ext-PPG is opened:
one spontaneous multiplier calibrated on the v3 calibration people plus PERform
`train_a`, with no bins, and the ventilated range left as v3. This idea comes from
the development data above, so only the fresh test can confirm it.
