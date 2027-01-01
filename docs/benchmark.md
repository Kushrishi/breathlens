# Public benchmark: respiratory rate from raw PPG

BreathLens 0.2.0rc1 can start from a raw photoplethysmogram (PPG). This report
measures its estimators on three public datasets with independent respiratory
references and compares them with published and reimplemented methods. It is a
research benchmark, not a clinical validation. The protocol, with what was fixed
before each dataset was opened, is in [benchmark/PROTOCOL.md](../benchmark/PROTOCOL.md).

## What the results show

- No single family wins everywhere; the hybrid tracks the better one. The
  opt-in hybrid estimator (`--estimator hybrid`, method D) takes the median of
  six rates: the three Count Advanced channel rates and an autoregressive (AR)
  spectral rate for each channel. Count Advanced (A) was weaker on CapnoBase;
  the AR spectrum (B) was weaker on BIDMC, and on VitalDB by per-record median.
  Paired by record, no 95% bootstrap interval for D minus A or D minus B lies
  wholly above zero on any dataset or window length. D was better than the
  weaker family with intervals excluding zero on CapnoBase (vs A) and BIDMC
  (vs B); on VitalDB the intervals against B end at −0.002 (32 s) and include
  zero (64 s). Intervals are not adjusted for the 18 comparisons.
- On the held-out set (VitalDB, 35 surgical cases, opened after D was
  fixed) D had the lowest per-record MAE median of the methods that estimate
  (nearly) every window: 1.88 (IQR 1.20–2.63) breaths/min at 64 s with an
  estimate in every window, and 2.10 (1.45–2.68) at 32 s with an estimate in
  99.7% of windows. Paired by record, D was lower than A at 32 s (median
  difference −0.34, 95% CI −1.09 to −0.05); at 64 s the interval included zero.
- On BIDMC, D is no better than the existing default. BIDMC is a validation
  set, not a clean held-out set: A and B had been scored on it before D was
  defined. There D did not beat the three-channel median (A) when paired by
  record, and method C (screened, not selected) was better than D at 64 s
  (D minus C +0.24, CI +0.03 to +0.38). D's advantage on BIDMC is over B
  (−1.01, CI −1.50 to −0.64 at 64 s).
- On BIDMC, D does no better than using no sensor. Always answering 16
  breaths/min has a mean per-record error of 2.60 against D's 2.63 at 64 s
  (difference +0.03, 95% CI −0.67 to +0.75). D is better than that guess on
  CapnoBase and VitalDB. Checked post hoc on 1 January 2027
  ([details](learned.md#against-using-no-sensor)).
- On CapnoBase, D ties the AR spectrum (B). Both have a per-record median of
  0.51 at 64 s (paired difference +0.01, 95% CI −0.12 to +0.09). The hybrid does
  not beat this reimplementation of Pimentel et al.'s method there.
- Withholding trades coverage for error. D's agreement output, withheld
  when the six rates have SD above 4/min, had the lowest errors on every dataset
  on the 37–69% of windows where it reported. Those windows are self-selected,
  so this is not a like-for-like comparison with the full-coverage rows.

## How this compares with published methods

These numbers come from the papers, not from runs here. Reference processing,
window exclusions and quality rules differ from ours, so they are indicative,
not head-to-head. The head-to-head comparison is the reimplemented method B in
the tables below, run on the same windows. D was selected on CapnoBase, so its
CapnoBase row is in-sample, and BIDMC had been seen (see Limits).

| Method (source) | Windows | CapnoBase per-record MAE, median (IQR) | % windows | BIDMC per-record MAE, median (IQR) | % windows |
| --- | --- | --- | --- | --- | --- |
| Pimentel et al. 2017, AR with quality index | 64 s | 1.9 (0.3–3.4) | 92 | 2.7 (1.5–5.3) | 94 |
| Karlen et al. 2013 Smart Fusion, as run by Pimentel et al. | 64 s | 0.8 (0.3–2.7) | 64 | 5.7 (1.5–9.7) | 34 |
| Fleming 2007, as run by Pimentel et al. | 64 s | 1.1 (0.4–3.5) | 92 | 5.5 (2.7–8.1) | 94 |
| Shelley 2006, as run by Pimentel et al. | 64 s | 2.2 (0.2–8.3) | 92 | 2.3 (0.9–7.9) | 94 |
| Nilsson 2000, as run by Pimentel et al. | 64 s | 10.2 (4.8–12.4) | 92 | 4.6 (2.5–8.5) | 94 |
| BreathLens D, hybrid median (this run) | 64 s, 3 s step | 0.51 (0.21–2.11), in-sample | 100 | 1.83 (1.05–3.80), validation | 100 |
| Pimentel et al. 2017 | 32 s | 1.5 (0.3–3.3) | 92 | 4.0 (1.8–5.5) | 94 |
| Karlen et al. 2013, as run by Pimentel et al. | 32 s | 1.2 (0.5–3.4) | 61 | 5.8 (1.9–9.7) | 35 |
| BreathLens D (this run) | 32 s, 3 s step | 0.78 (0.24–2.51), in-sample | 99.96 | 1.97 (1.20–3.54), validation | 100 |

Source of the published rows: Pimentel et al., "Toward a Robust Estimation of
Respiratory Rate From Pulse Oximeters", IEEE TBME 64(8):1914–1923, 2017,
doi:10.1109/TBME.2016.2613124, Table I. The table was read through two
extractions of an open-access copy (core.ac.uk), which agreed; the printed
table was not opened. The Pimentel 32 s and 64 s values also match those quoted
in the RRWaveNet paper (Osathitporn et al., arXiv:2208.08672, Table II).

Trained deep-learning models report lower errors with a different statistic.
RRWaveNet reports per-subject mean MAE of 1.66 ± 1.01 (BIDMC) and 1.59 ± 1.08
(CapnoBase) breaths/min at 64 s after leave-one-subject-out training on each
dataset (arXiv:2208.08672, Table II). The comparable column below is the
per-record mean: D gives 2.63 ± 2.16 (BIDMC) and 1.65 ± 2.28 (CapnoBase), with a
population SD; RRWaveNet's SD convention is not stated in the rows we read. D needs
no training data. These rows were read from an HTML rendering of the arXiv paper.

Rank on BIDMC (per-subject mean MAE ± SD, breaths/min; 64 s windows except
the BreathLens network; the trained rows are from RRWaveNet's Table II, read
from a PDF copy on 16 December 2026, leave-one-subject-out training on BIDMC
itself, windows with a signal quality index under 0.9 removed):

| Method | BIDMC | Trained on BIDMC |
| --- | --- | --- |
| BreathLens network, BIDMC held out (60 s, all windows kept) | 1.23 ± 1.58 | no |
| RRWaveNet (Osathitporn et al. 2023) | 1.66 ± 1.01 | yes |
| RespWatch | 1.66 ± 2.80 | yes |
| RespNet | 2.06 ± 1.25 | yes |
| Bian et al. 2020 | 2.16 ± 1.23 | yes |
| BreathLens D, hybrid median (all windows kept) | 2.63 ± 2.16 | no |

The BreathLens network ranks first of these six by mean and the hybrid D ranks
last. The network row comes from a run fixed in advance
([PROTOCOL_BIDMC_NETWORK.md](../benchmark/learned/PROTOCOL_BIDMC_NETWORK.md),
run 49704195906, [result](../benchmark/results/learned/neural_bidmc_heldout_w60.json)):
the shipped recipe trained on CapnoBase and the VitalDB development set only,
scored on all 7,143 BIDMC 60 s windows. Its median per patient is 0.57 against
1.91 for the hybrid on the same windows, better in 48 of 53 patients. Read it
with four limits: its SD is wider than RRWaveNet's (a few patients carry large
errors); it uses 60 s windows against 64 s; the published networks dropped
windows with a quality index under 0.9 and this run kept all; and it is not a
fresh test, because a single-seed version of this hold-out fixed the network's
design.

Other tools checked: NeuroKit2 0.3.0 has no function that estimates respiratory
rate from PPG (it has ECG-derived respiration); HeartPy 1.2.7's `breathingrate`
was run on the same windows and is in the tables. RRest (MATLAB) implements
Count Advanced and Smart Fusion; BreathLens's Count Advanced is a Python
adaptation of it. RRest's own `CtA.m` and `SFu.m`, run in GNU Octave, agree with
the adaptation on 237 fixed test windows (`tests/test_rrest_crosscheck.py`), but
RRest's full pipeline was not run on these datasets.

## Against a cleared device's accuracy figures

Pulse oximeters that report breathing rate state their accuracy as a root-mean-square error over all readings (A_RMS) and a mean error. Masimo's RRp is cleared at 3 breaths/min A_RMS and 1 breath/min mean error over 4 to 70 breaths/min ([FDA 510(k) K193242](https://fda.innolitics.com/device/K193242)). The table restates the 64-second results in that form, using only windows whose reference is in 4 to 70 breaths/min. A figure counts as met only when its whole 95% interval (bootstrap over records) is inside 3 and ±1 breaths/min.

<!-- device:begin -->
| Dataset | Method | Records | Windows reported | A_RMS (95% CI) | Mean error (95% CI) | Against 3 and 1 breaths/min |
| --- | --- | ---: | ---: | --- | --- | --- |
| capnobase (development) | D. Hybrid | 42 | 100% | 3.03 (1.92 to 4.15) | +0.73 (+0.08 to +1.48) | unclear |
| capnobase (development) | A. Count Advanced (default) | 42 | 100% | 3.51 (2.50 to 4.54) | +1.42 (+0.67 to +2.25) | unclear |
| capnobase (development) | B. AR spectrum | 42 | 100% | 4.54 (2.99 to 5.88) | +0.05 (-0.75 to +0.86) | unclear |
| capnobase (development) | D. Hybrid, withholding | 42 | 71% | 1.72 (1.00 to 2.48) | +0.42 (+0.19 to +0.71) | met |
| bidmc (seen before the method was fixed) | D. Hybrid | 53 | 100% | 4.09 (3.18 to 5.00) | -1.00 (-1.83 to -0.08) | not met |
| bidmc (seen before the method was fixed) | A. Count Advanced (default) | 53 | 100% | 3.81 (2.91 to 4.69) | -0.03 (-0.89 to +0.91) | unclear |
| bidmc (seen before the method was fixed) | B. AR spectrum | 53 | 100% | 6.41 (5.28 to 7.55) | -2.59 (-3.71 to -1.42) | not met |
| bidmc (seen before the method was fixed) | D. Hybrid, withholding | 50 | 42% | 3.64 (2.65 to 4.57) | -1.45 (-2.36 to -0.52) | unclear |
| vitaldb (held out) | D. Hybrid | 35 | 100% | 2.74 (2.22 to 3.31) | -0.25 (-1.00 to +0.47) | unclear |
| vitaldb (held out) | A. Count Advanced (default) | 35 | 100% | 2.97 (2.44 to 3.49) | +0.92 (+0.10 to +1.76) | unclear |
| vitaldb (held out) | B. AR spectrum | 35 | 100% | 4.22 (3.37 to 5.01) | -2.00 (-2.82 to -1.21) | not met |
| vitaldb (held out) | D. Hybrid, withholding | 35 | 52% | 2.25 (1.66 to 2.93) | -0.49 (-1.17 to +0.14) | unclear |
<!-- device:end -->

On the held-out surgical set the hybrid's A_RMS is 2.74 breaths/min, under the 3 breaths/min figure, but its interval reaches 3.31, so meeting it is not shown with 35 recordings. Its mean error (−0.25) is inside ±1. The withholding variant is lower (2.25) on the 52% of windows where it reports. On BIDMC the hybrid does not meet the figure.

This is a comparison of numbers, not of devices. The device figure comes from the manufacturer's own clearance testing, on its own subjects and reference, and BreathLens runs on recorded signals, not a cleared monitor. Generated by `python benchmark/device_metrics.py --write`; the test suite fails if the table and the results disagree.

## Results

All numbers below are generated from `benchmark/results/` by
`python benchmark/report.py`. MAE is in breaths/min. Per-record MAE averages
the absolute error over a record's windows that have an estimate; the median and
IQR are then taken over records, as in Pimentel et al. Bias is the mean
estimate minus reference over all scored windows.

<!-- tables:begin -->
#### CapnoBase (development set; D selected here), 64 s windows, 3 s step (42 records, 5279 scored windows)

| Method | Per-record MAE, median (IQR) | Per-record MAE, mean ± SD (population SD) | Windows with an estimate, % | Bias | Errors within 2/min, % |
| --- | --- | --- | --- | --- | --- |
| A. Count Advanced, three-channel median (BreathLens default) | 1.52 (0.67–2.79) | 2.38 ± 2.54 | 100.00 | +1.46 | 61 |
| A. Count Advanced, agreement mean (RRest/Karlen fusion rule) | 2.00 (1.00–3.39) | 2.58 ± 2.32 | 83.76 | +1.51 | 61 |
| B. Pimentel-style AR spectrum (reimplementation) | 0.51 (0.17–2.14) | 1.86 ± 2.76 | 100.00 | +0.06 | 82 |
| C. Median of A channels and B | 1.12 (0.41–2.13) | 1.96 ± 2.36 | 100.00 | +1.15 | 71 |
| D. Hybrid six-rate median (`--estimator hybrid`) | 0.51 (0.21–2.11) | 1.65 ± 2.28 | 100.00 | +0.75 | 77 |
| D. Hybrid agreement median (withholds if SD > 4) | 0.32 (0.17–1.34) | 1.12 ± 2.47 | 69.25 | +0.42 | 90 |
| HeartPy 1.2.7 `breathingrate` | 1.35 (0.86–3.17) | 3.10 ± 4.90 | 100.00 | -1.18 | 75 |

Paired by record (D minus comparator; negative favours D; 95% percentile bootstrap CI over records, unadjusted for the 18 comparisons):

- vs A. Count Advanced, three-channel median: median difference -0.43 [-1.065, -0.268], D lower in 38 of 42 records
- vs B. Pimentel-style AR spectrum: median difference +0.01 [-0.122, +0.093], D lower in 21 of 42 records
- vs C. Median of A channels and B: median difference -0.18 [-0.403, -0.115], D lower in 35 of 42 records

#### CapnoBase (development set; D selected here), 32 s windows, 3 s step (42 records, 5832 scored windows)

| Method | Per-record MAE, median (IQR) | Per-record MAE, mean ± SD (population SD) | Windows with an estimate, % | Bias | Errors within 2/min, % |
| --- | --- | --- | --- | --- | --- |
| A. Count Advanced, three-channel median (BreathLens default) | 1.79 (0.74–3.06) | 2.48 ± 2.50 | 99.96 | +1.54 | 59 |
| A. Count Advanced, agreement mean (RRest/Karlen fusion rule) | 1.85 (1.25–3.41) | 2.62 ± 2.38 | 76.84 | +1.43 | 62 |
| B. Pimentel-style AR spectrum (reimplementation) | 1.09 (0.24–1.89) | 1.83 ± 2.33 | 100.00 | +0.08 | 84 |
| C. Median of A channels and B | 1.36 (0.52–2.42) | 2.03 ± 2.30 | 99.96 | +1.16 | 70 |
| D. Hybrid six-rate median (`--estimator hybrid`) | 0.78 (0.24–2.51) | 1.74 ± 2.27 | 99.96 | +0.78 | 76 |
| D. Hybrid agreement median (withholds if SD > 4) | 0.46 (0.21–1.19) | 1.13 ± 2.36 | 64.83 | +0.26 | 92 |

Paired by record (D minus comparator; negative favours D; 95% percentile bootstrap CI over records, unadjusted for the 18 comparisons):

- vs A. Count Advanced, three-channel median: median difference -0.51 [-1.043, -0.351], D lower in 37 of 42 records
- vs B. Pimentel-style AR spectrum: median difference -0.02 [-0.069, +0.029], D lower in 25 of 42 records
- vs C. Median of A channels and B: median difference -0.23 [-0.354, -0.136], D lower in 36 of 42 records

#### BIDMC (validation; A and B were scored here before D was defined), 64 s windows, 3 s step (53 records, 7099 scored windows)

| Method | Per-record MAE, median (IQR) | Per-record MAE, mean ± SD (population SD) | Windows with an estimate, % | Bias | Errors within 2/min, % |
| --- | --- | --- | --- | --- | --- |
| A. Count Advanced, three-channel median (BreathLens default) | 2.02 (1.30–3.04) | 2.58 ± 2.13 | 100.00 | -0.03 | 54 |
| A. Count Advanced, agreement mean (RRest/Karlen fusion rule) | 1.85 (1.20–3.18) | 2.46 ± 1.84 | 72.21 | -0.14 | 55 |
| B. Pimentel-style AR spectrum (reimplementation) | 2.81 (1.67–5.61) | 3.93 ± 3.26 | 100.00 | -2.59 | 57 |
| C. Median of A channels and B | 1.76 (1.13–2.93) | 2.42 ± 2.05 | 100.00 | -0.48 | 59 |
| D. Hybrid six-rate median (`--estimator hybrid`) | 1.83 (1.05–3.80) | 2.63 ± 2.16 | 100.00 | -1.00 | 58 |
| D. Hybrid agreement median (withholds if SD > 4) | 1.24 (0.62–2.90) | 2.26 ± 2.45 | 42.10 | -1.45 | 66 |
| HeartPy 1.2.7 `breathingrate` | 3.30 (2.28–5.22) | 3.90 ± 2.39 | 100.00 | -2.47 | 52 |

Paired by record (D minus comparator; negative favours D; 95% percentile bootstrap CI over records, unadjusted for the 18 comparisons):

- vs A. Count Advanced, three-channel median: median difference +0.19 [-0.174, +0.533], D lower in 23 of 53 records
- vs B. Pimentel-style AR spectrum: median difference -1.01 [-1.503, -0.638], D lower in 43 of 53 records
- vs C. Median of A channels and B: median difference +0.24 [+0.032, +0.377], D lower in 18 of 53 records

#### BIDMC (validation; A and B were scored here before D was defined), 32 s windows, 3 s step (53 records, 7369 scored windows)

| Method | Per-record MAE, median (IQR) | Per-record MAE, mean ± SD (population SD) | Windows with an estimate, % | Bias | Errors within 2/min, % |
| --- | --- | --- | --- | --- | --- |
| A. Count Advanced, three-channel median (BreathLens default) | 2.16 (1.49–3.34) | 2.74 ± 2.04 | 100.00 | +0.29 | 50 |
| A. Count Advanced, agreement mean (RRest/Karlen fusion rule) | 2.03 (1.51–3.30) | 2.67 ± 1.76 | 62.61 | +0.11 | 52 |
| B. Pimentel-style AR spectrum (reimplementation) | 2.94 (1.63–5.42) | 3.88 ± 2.94 | 100.00 | -2.14 | 58 |
| C. Median of A channels and B | 1.87 (1.25–2.96) | 2.52 ± 1.95 | 100.00 | -0.24 | 58 |
| D. Hybrid six-rate median (`--estimator hybrid`) | 1.97 (1.20–3.54) | 2.66 ± 2.08 | 100.00 | -0.70 | 58 |
| D. Hybrid agreement median (withholds if SD > 4) | 1.77 (0.88–3.04) | 2.37 ± 2.22 | 37.27 | -1.20 | 65 |

Paired by record (D minus comparator; negative favours D; 95% percentile bootstrap CI over records, unadjusted for the 18 comparisons):

- vs A. Count Advanced, three-channel median: median difference -0.01 [-0.162, +0.205], D lower in 28 of 53 records
- vs B. Pimentel-style AR spectrum: median difference -0.98 [-1.439, -0.637], D lower in 46 of 53 records
- vs C. Median of A channels and B: median difference +0.07 [-0.020, +0.249], D lower in 22 of 53 records

#### VitalDB (held out; opened after D was fixed), 64 s windows, 3 s step (35 records, 4478 scored windows)

| Method | Per-record MAE, median (IQR) | Per-record MAE, mean ± SD (population SD) | Windows with an estimate, % | Bias | Errors within 2/min, % |
| --- | --- | --- | --- | --- | --- |
| A. Count Advanced, three-channel median (BreathLens default) | 1.99 (1.36–3.33) | 2.66 ± 2.32 | 100.00 | +1.02 | 52 |
| A. Count Advanced, agreement mean (RRest/Karlen fusion rule) | 1.90 (1.51–3.14) | 2.60 ± 2.29 | 75.82 | +1.17 | 50 |
| B. Pimentel-style AR spectrum (reimplementation) | 2.54 (0.88–4.19) | 2.86 ± 2.25 | 100.00 | -1.91 | 60 |
| C. Median of A channels and B | 2.02 (1.11–2.67) | 2.33 ± 2.17 | 100.00 | +0.35 | 59 |
| D. Hybrid six-rate median (`--estimator hybrid`) | 1.88 (1.20–2.63) | 2.20 ± 1.99 | 100.00 | -0.16 | 63 |
| D. Hybrid agreement median (withholds if SD > 4) | 1.68 (0.58–2.28) | 2.02 ± 2.07 | 53.70 | -0.40 | 72 |
| HeartPy 1.2.7 `breathingrate` | 2.50 (1.12–3.57) | 2.72 ± 2.08 | 96.99 | -1.03 | 70 |

Paired by record (D minus comparator; negative favours D; 95% percentile bootstrap CI over records, unadjusted for the 18 comparisons):

- vs A. Count Advanced, three-channel median: median difference -0.11 [-0.990, +0.079], D lower in 22 of 35 records
- vs B. Pimentel-style AR spectrum: median difference -0.90 [-1.355, +0.101], D lower in 22 of 35 records
- vs C. Median of A channels and B: median difference -0.07 [-0.240, +0.125], D lower in 19 of 35 records

#### VitalDB (held out; opened after D was fixed), 32 s windows, 3 s step (35 records, 4865 scored windows)

| Method | Per-record MAE, median (IQR) | Per-record MAE, mean ± SD (population SD) | Windows with an estimate, % | Bias | Errors within 2/min, % |
| --- | --- | --- | --- | --- | --- |
| A. Count Advanced, three-channel median (BreathLens default) | 2.19 (1.63–3.88) | 3.04 ± 2.58 | 99.71 | +1.39 | 48 |
| A. Count Advanced, agreement mean (RRest/Karlen fusion rule) | 2.22 (1.71–3.41) | 3.06 ± 2.49 | 69.21 | +1.41 | 49 |
| B. Pimentel-style AR spectrum (reimplementation) | 2.91 (1.35–4.43) | 2.99 ± 2.00 | 100.00 | -1.52 | 60 |
| C. Median of A channels and B | 2.18 (1.45–2.82) | 2.64 ± 2.37 | 99.71 | +0.67 | 57 |
| D. Hybrid six-rate median (`--estimator hybrid`) | 2.10 (1.45–2.68) | 2.46 ± 2.09 | 99.71 | +0.24 | 61 |
| D. Hybrid agreement median (withholds if SD > 4) | 1.78 (1.07–2.16) | 2.03 ± 1.67 | 47.35 | -0.21 | 72 |

Paired by record (D minus comparator; negative favours D; 95% percentile bootstrap CI over records, unadjusted for the 18 comparisons):

- vs A. Count Advanced, three-channel median: median difference -0.34 [-1.094, -0.046], D lower in 25 of 35 records
- vs B. Pimentel-style AR spectrum: median difference -0.65 [-1.278, -0.002], D lower in 24 of 35 records
- vs C. Median of A channels and B: median difference -0.10 [-0.280, -0.018], D lower in 24 of 35 records

#### 60 s non-overlapping windows (the lab's native unit; secondary)

| Dataset | A. Count Advanced, three-channel median | B. Pimentel-style AR spectrum | D. Hybrid six-rate median |
| --- | --- | --- | --- |
| capnobase | 1.89 (0.60–2.73) | 0.66 (0.20–2.13) | 0.63 (0.21–2.22) |
| bidmc | 2.08 (1.14–2.93) | 2.96 (1.56–5.60) | 1.85 (1.07–3.95) |
| vitaldb | 2.07 (1.34–3.36) | 2.58 (1.10–3.85) | 1.67 (1.18–2.60) |

#### Post hoc: VitalDB excluding windows whose reference is below 4 breaths/min

| Method | Per-record MAE, median (IQR) | Per-record MAE, mean ± SD (population SD) | Windows with an estimate, % | Bias | Errors within 2/min, % |
| --- | --- | --- | --- | --- | --- |
| A. Count Advanced, three-channel median (BreathLens default) | 1.99 (1.36–3.33) | 2.40 ± 1.42 | 100.00 | +0.92 | 52 |
| A. Count Advanced, agreement mean (RRest/Karlen fusion rule) | 1.90 (1.51–3.14) | 2.35 ± 1.39 | 75.82 | +1.04 | 51 |
| B. Pimentel-style AR spectrum (reimplementation) | 2.44 (0.63–4.15) | 2.64 ± 2.09 | 100.00 | -2.00 | 60 |
| C. Median of A channels and B | 2.02 (1.11–2.67) | 2.08 ± 1.23 | 100.00 | +0.25 | 59 |
| D. Hybrid six-rate median (`--estimator hybrid`) | 1.88 (1.20–2.63) | 1.98 ± 1.28 | 100.00 | -0.25 | 64 |
| D. Hybrid agreement median (withholds if SD > 4) | 1.68 (0.58–2.28) | 1.87 ± 1.75 | 54.70 | -0.49 | 73 |
<!-- tables:end -->

## Does a learned combiner help? (exploratory)

The hybrid combines its six rates with a fixed median. [benchmark/learned_fusion.py](../benchmark/learned_fusion.py)
asks whether a trained model combines them better. A gradient-boosted model sees the
six rates, their spread and the last 30 s of window medians from the same record,
and predicts a correction to the median. It runs on the committed 64 s outputs, so it
needs no download. This check was designed after the hybrid's results on all three
datasets were known.

Per-record MAE median in breaths/min, with the 95% bootstrap interval for the
paired difference from the hybrid (negative means better):

| Method | CapnoBase | BIDMC | VitalDB |
| --- | --- | --- | --- |
| Hybrid median (D) | 0.51 | 1.83 | 1.88 |
| Learned, trained on the other two datasets | 2.68 (+0.35 to +1.78) | 2.38 (−0.05 to +0.66) | 1.76 (−0.43 to +0.22) |
| Learned, 10-fold by record over all three | 0.97 (−0.01 to +0.40) | 1.56 (−0.63 to −0.25) | 1.52 (−0.52 to +0.07) |
| Median of the last 30 s, no learning | 0.47 (−0.04 to −0.00) | 1.84 (−0.06 to +0.00) | 1.70 (−0.09 to −0.03) |

A learned combiner did not transfer: trained on two datasets, it was worse than the
fixed median on the third in two of three cases, by up to 2 breaths/min on
CapnoBase. When the training data included recordings like the test recording it
helped on BIDMC and hurt on CapnoBase. Smoothing over the last 30 s was slightly
better than the hybrid on every dataset, by under 0.2 breaths/min. BreathLens keeps
the fixed median. A learned model would need training data from the setting it will
be used in, which these three datasets cannot stand in for.

## Limits

- Data access: physionet.org and borealisdata.ca were not reachable from
  the environment that ran this benchmark. BIDMC was taken from a public GitHub
  mirror; every file used matched PhysioNet's `SHA256SUMS.txt`, and three
  independent mirrors carried byte-identical copies of that checksum file.
  VitalDB came from PhysioNet's open-data bucket on S3 and was checked against
  its own `SHA256SUMS.txt`. CapnoBase came from a single public GitHub mirror of
  the Borealis CSV edition and could not be checked against a published
  checksum; its Smart Fusion columns were empty, so Karlen's method appears only
  as a cited result.
- Development, validation and held-out sets: D was chosen on CapnoBase, so
  its CapnoBase numbers are in-sample. A and B had been scored on BIDMC before
  D was defined, and D combines them, so BIDMC is a validation set rather than a
  clean held-out set. Only VitalDB was opened after D was fixed. The front end
  was not tuned, but the repository history cannot confirm that order.
- References: CapnoBase and BIDMC references are counted from annotated
  breaths; BIDMC windows where the two annotators differ by more than 2/min are
  excluded. VitalDB's reference is the anaesthesia machine's capnography rate,
  and most of those patients were mechanically ventilated at a steady rate.
  Some VitalDB references fall below 4/min while the PPG continues: 35 of the
  37 windows of case 0009 at 64 s (values 0–2/min), and at 32 s 40 windows from
  cases 0009 and 0018. A post hoc table excludes them at 64 s.
- Reimplementations: methods B, D's AR step and the PPG front end are
  reimplemented from published descriptions, not the authors' code.
- Beat gaps: when a detected pulse has no valid onset it is dropped, and the
  interval channel then spans two beats. How often this happened was not
  measured; it was left unchanged because the method was fixed before scoring.
- Edge transients: band-pass filtering and interpolation can distort the
  first seconds of each channel. Windows at the start of a record include them.
- Scope: adults and children at rest or under anaesthesia, finger PPG. No
  motion, wearable or neonatal data were tested. Nothing here establishes
  clinical accuracy.

This benchmark, the front end and the hybrid estimator were written with
Claude (Anthropic's Opus 5.5) in a Claude Code session, which also ran the
literature search and the runs. No person outside the project has reviewed it.
