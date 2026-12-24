# Range v3: centred on the neural estimate

Written on 2026-12-15, before any fresh-test data (Auricle, MIMIC-III-Ext-PPG)
was downloaded. Range v1 and v2 and their results stay as they are.

## Why

In the second held-out test the neural network's estimate had a smaller error
than the hybrid median in both breathing modes, but every range so far is
centred on the hybrid median and scaled by a model trained for hybrid errors.

## Development (seen data only)

`range_v3_dev.py` on the second held-out test's windows, five folds by record
inside each mode, scale model fitted on 60% of the training records and
multiplier set on the other 40%. Folds split by recording segment, so one
person's two segments could fall in different folds; development only.

| Design | Spontaneous: 90% coverage, mean half-width, centre MAE | Ventilated: same |
|---|---|---|
| v2 (hybrid centre, shipped scale) | 89.7%, ±7.24, 3.04 | 88.0%, ±3.80, 2.19 |
| neural centre, shipped scale | 90.4%, ±7.01, 1.82 | 88.7%, ±2.17, 0.50 |
| **neural centre, new scale (v3)** | **90.4%, ±6.54, 1.82** | **89.0%, ±1.92, 0.50** |
| mean of both, new scale | 90.3%, ±6.54, 2.33 | 87.9%, ±2.36, 1.36 |

So v3 kept coverage and was about 10% narrower than v2 for spontaneous
breathing and half as wide for ventilated patients, with a centre that is
closer to the reference. Ranges for spontaneous breathing stay wide.

## Frozen design

* **Centre:** the neural estimate. A window with no neural estimate gets no v3
  range and is counted.
* **Scale:** a gradient-boosted model of log(|neural error| + 0.25) on 34
  inputs: the 30 signal-quality features, |neural − hybrid|, the IQR of the six
  hybrid rates, and the two estimates. Settings in `range_v3.py`.
* **Per mode** (`spontaneous`, `ventilated`), fitted on the second test's
  windows only: people split 60/40 (seed 20261215, by person), 60% fit the
  scale model, 40% set the split-conformal multiplier at 80/90/95% with the
  (n + 1) correction. Model files `benchmark/results/learned/range_v3_<mode>.json`
  are written by `.github/workflows/range-v3-fit.yml` and merged with this
  protocol.

## Fitted models (run 49488583258)

| Mode | Fit people / windows | Calibration people / windows | 90% multiplier |
|---|---|---|---|
| spontaneous | 177 / 22,427 | 118 / 15,983 | 3.576 |
| ventilated | 90 / 18,327 | 60 / 11,973 | 2.358 |

## Pre-set tests on a fresh test (90% level)

1. Coverage at least 85%.
2. The person-bootstrap 95% interval for coverage reaches 90%.
3. Narrower than v2 on the same windows: the whole 95% interval of the mean
   width ratio v3 / v2 below 1.

Fresh tests: Auricle (interim, `PROTOCOL_AURICLE.md`) and MIMIC-III-Ext-PPG
(when access is granted). Nothing is refitted on either. v3 replaces v2 in the
package only if it passes all three on MIMIC-III-Ext-PPG; Auricle results are
reported either way and a fail there is not overturned.

## Amendment, 24 December 2026: windows and test set on MIMIC-III-Ext-PPG

Made before any MIMIC-III-Ext-PPG file was downloaded, in the same commit as
`PROTOCOL_EXT_PPG_RATE.md`. Ext-PPG is distributed as 30 s segments, not
continuous records, so its windows are 60 s pairs of contiguous segments without
overlap, not windows every 3 s. The test set is the patients of `strat_fold` 8
and 9 (0-to-9 numbering) after whole-subject removal of patients already seen
(`PROTOCOL_EXT_PPG_RATE.md`). Each outcome's rule is otherwise unchanged.
