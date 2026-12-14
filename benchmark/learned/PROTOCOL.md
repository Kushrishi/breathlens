# Learned components: protocol

Written on 2026-12-14 before any of the test recordings below were downloaded.
It fixes the data, the models, the comparisons and what counts as success. The
results are reported whatever they are.

## Question

1. **Confidence range.** Can a small learned model, reading the signal quality of
   a window, give each breathing-rate reading a range that holds about 90% of the
   time on patients it has never seen, and that is narrower than a range of fixed
   width? Does it rank readings by trustworthiness better than the spread of the
   six rates (the agreement rule BreathLens already uses)?
2. **Neural estimator.** Does a small convolutional network that reads the three
   modulation channels estimate the rate more accurately than the hybrid median?

A preprint from November 2026 (preprints.org 202611.1249) found that a learned
confidence gate for this task did not keep its ranking when moved between BIDMC
and CapnoBase. That is the failure this protocol is built to detect.

## Data

| Role | Data | Records |
| --- | --- | --- |
| Training and calibration | CapnoBase (42 x 8 min), BIDMC (53 x 8 min), VitalDB development set | 95 + 391 segments |
| Final test, opened once | VitalDB test set | up to 100 cases |

* **VitalDB development set**: the first 150 case IDs from 42 upward whose file has
  both `SNUADC/PLETH` and `Primus/RR_CO2` (IDs 42 to 201; selection file kept in
  `results/`), three 8-minute segments each starting at 1800, 3600 and 5400 s,
  windows every 6 s. Cases 1 to 41 (the earlier benchmark) are not used.
* **VitalDB test set**: the first 100 case IDs from 3001 upward with both tracks,
  one segment from 3600 to 4080 s, as in the earlier benchmark. Same reference
  rule as `benchmark/PROTOCOL.md` section 2, windows every 3 s.
* **Windows**: 60 s (the lab's unit, one reading per minute), reference rules
  unchanged from the earlier benchmark. A window is used only when all six hybrid
  rates exist.

## Confidence range (fixed)

* Inputs: the 30 features in `src/breathlens_modulation/confidence.py`, computed
  from the raw PPG of the window, the detected beats, the three channels and the
  six rates. No feature uses the reference or the dataset name.
* Target: log(|hybrid median error| + 0.5).
* Model: scikit-learn HistGradientBoostingRegressor, quantile loss at 0.5, 300
  iterations, learning rate 0.05, 15 leaves, at least 50 windows per leaf, seed 0.
* Calibration: 25% of training records (seed 20261214) are held out of fitting.
  On them, q = the split-conformal quantile of |error| / scale at 80%, 90% and 95%.
  Range = hybrid median plus or minus q * scale.
* Comparators, calibrated on the same records: a fixed-width range (conformal
  quantile of |error|) and a spread-scaled range (scale = SD of the six rates +
  0.5).

**Primary outcomes on the VitalDB test set** (record-level bootstrap 95% CIs,
2,000 draws):

1. Coverage of the 90% range. Success: at least 85%.
2. Mean width of the learned 90% range divided by the fixed-width range. Success:
   the whole CI below 1.
3. Mean error of the 50% of windows the model trusts most, minus the same for the
   spread ranking. Success: the whole CI below 0.

Secondary, already seen during development: the same three numbers with each of
CapnoBase, BIDMC and the VitalDB development set held out in turn.

Secondary, on the same test set: the same model trained on 64 s windows
(`confidence_model_w64.json`, for the phone-camera page, which uses 64 s windows),
scored on 64 s windows of the test cases. Both models were trained and saved
before the test set was downloaded.

## Neural estimator (fixed after the development check below)

Design in `neural.py`: five convolutional blocks over the three channels of a
60 s window, output a probability over 4 to 60 breaths/min in 0.5 steps, estimate
= its mean. Soft labels (Gaussian, SD 1), random time-stretch (rate divided by 1
to 1.5) on half of each batch, random channel sign, AdamW and a one-cycle
schedule, 8 epochs, batch 256. Three seeds (0, 1, 2), estimates averaged. The
final network is trained on all three training sets.

Development check (single seed, before this section was written; each dataset
held out in turn, per-record MAE median in breaths/min):

| Held out | Network | Hybrid median | Network better |
| --- | ---: | ---: | ---: |
| CapnoBase | 0.25 | 0.53 | 26 of 42 records |
| BIDMC | 0.50 | 1.91 | 48 of 53 |
| VitalDB development | 0.69 | 1.61 | 324 of 391 |

**Primary outcome on the VitalDB test set:** median over records of (network
per-record MAE minus hybrid per-record MAE), percentile bootstrap 95% CI over
records (`metrics.paired`, 5,000 draws). Success: the whole CI below 0. Also
reported: both per-record MAE medians and how many records each wins.

The network is only an estimator. It does not replace the learned range, which
stays defined around the hybrid median, unless a later protocol says otherwise.

## Notes added after the test set was scored

- The two VitalDB selection files are in this folder
  (`vitaldb_dev_selection.json`, `vitaldb_test_selection.json`), not in
  `results/`. The test selection is IDs 3001 to 3106; 93 of the 100 cases had a
  usable segment and reference.
- The phone-camera check (the same test patients passed through
  `benchmark/camera/simulate.py`, typical and hard conditions) was added after
  the primary results were seen. It is a sensitivity check, not a pre-set test.
