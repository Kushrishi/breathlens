# Range width: why v6 is wide, and whether a narrower range can keep coverage

Written on 2026-12-22, after range v6 passed its MIMIC-IV test (171 people,
89.9% coverage) at a mean half-width of ±15.0 breaths/min, and before any width
decomposition or design below was run. Range v6 stays as recorded; the package
keeps range v1. Nothing here changes either.

## Data (development only)

* VitalDB second held-out test (`test2`), spontaneous stratum: v3 fitted its
  scale model on 60% of these cases and calibrated on the other 40%, so it is
  development data.
* MIMIC PERform `train_a` adults (v6 calibration data).
* Not used for any fitting, choice or threshold: PERform `test_a` (used in the
  v6 development check), Auricle, MIMIC-IV, VitalDB test 1, WESAD, DaLiA. The
  MIMIC-IV coverage and width already on record may be quoted; no new number is
  computed from it.

## Width target, fixed before any design is tried

A range is useful at the bedside only if it can tell the NEWS2 respiratory-rate
bands apart (Royal College of Physicians, NEWS2, 2017: ≤8, 9–11, 12–20, 21–24,
≥25 breaths/min). The widest band, 12–20, is 9 breaths/min wide. **Target: a
90% range no wider than that band, a half-width of at most ±4.5 breaths/min.**
For scale, point-estimate validations of monitor-derived breathing rate treat
agreement within about ±2 to ±3 breaths/min as acceptable (Bergese et al.,
Anesth Analg 2017, ±3 against capnography; Can J Anesth 2018,
doi:10.1007/s12630-018-1214-z, ±2 limits of agreement). ±3 is reported as a
stretch reference only; the gate uses ±4.5.

## Part 1: where the v6 width comes from (descriptive)

On the development data, spontaneous model:

1. **Centre error.** Percentiles of the network's |error|; the 90th percentile
   is the half-width a constant range would need even with a perfect multiplier.
2. **Calibration step.** The multiplier from each calibration source alone
   (test2 calibration people; PERform `train_a`) against v3 (3.58) and v6 (4.62).
3. **Unknown breathing mode.** Coverage and width when the spontaneous range is
   applied to ventilated (`general`) test2 windows and the reverse, and the
   multiplier needed if one range must serve both.
4. **A few hard people.** Share of windows outside ±4.5 contributed by the worst
   5% and 10% of people, and the multiplier with those people left out.

## Part 2: designs, each with "no reading"

Every design answers a window only when its 90% half-width is at most ±4.5;
otherwise it gives no reading. Reported for each: share of windows answered,
coverage of answered windows, people with at least one answer, and the share
answered among windows whose reference rate scores in NEWS2 (≤11 or ≥21).

* **A. v6 with abstention.** v6 unchanged; answer when its half-width ≤ 4.5.
* **B. Selective conformal on the v3 scale.** For a scale cut-off t, the
  multiplier is the split-conformal 90% quantile of |error|/scale over
  calibration windows with scale ≤ t; answer when scale ≤ t and
  multiplier × scale ≤ 4.5. t is the value on a grid of 50 calibration-scale
  percentiles that answers the most calibration windows.
* **C. As B, with the scale model refitted** (v3 inputs and settings) on the
  calibration side's data, people split 60/40 between fitting and calibration
  (seed 20261215).

## Development gate (cross-source, both directions)

Direction 1: calibrate (and for C, fit) on test2; evaluate on PERform `train_a`.
Direction 2: calibrate (and fit) on PERform `train_a`; evaluate on the test2
calibration people (for C, all test2 people). A design passes only if, in both
directions, all hold:

* coverage of answered windows ≥ 85%;
* at least 40% of windows answered;
* at least 25% of NEWS2-scoring windows (reference ≤11 or ≥21) answered;
* at least 20 people with an answer.

Person-bootstrap 95% intervals (2,000 draws) are reported for coverage and
share answered; the gate uses point values, as the v6 development check did.

## Branches

* **Pass:** freeze the passing design and a fresh test on data BreathLens has
  never read, named in a dated amendment before any download. Unseen data are
  needed; `test_a`, Auricle and MIMIC-IV are spent.
* **Fail:** no fresh test. Report why with the Part 1 numbers, and state the
  next move that changes the centre or the data, not the calibration.
* **Not established:** fewer than 20 people answered in a direction.

Code: `benchmark/learned/range_width.py`; results
`benchmark/results/learned/range_width_dev.json`.

## Result (2026-12-22, run after the plan above was pushed as 199c4b2)

`range_width_dev.json`. **No design passed the gate; no fresh test is frozen.**

Where the width comes from (spontaneous model, v6 multiplier 4.62):

| | test2 calibration people (118) | PERform `train_a` (96) |
|---|---|---|
| Centre \|error\| median / 90th percentile | 1.2 / 8.1 | 3.4 / 13.1 |
| Windows with centre error within ±4.5 | 79% | 56% |
| v6 mean / median half-width | ±9.6 / ±7.3 | ±12.2 / ±8.2 |
| Windows where v6 is within ±4.5 | 22% | 16% |
| Multiplier from this source alone | 3.58 | 6.01 |

* **Centre error is the main cause.** Even a constant range with a perfect
  multiplier needs ±8.1 (VitalDB) and ±13.1 (ICU) to cover 90%: the network's
  error tail in spontaneous breathing is wider than the target before any
  calibration.
* **Calibration step:** adding the ICU people raised the multiplier from 3.58 to
  4.62, so 29% of the v6 width over v3. ICU windows alone would need 6.01.
* **Unknown breathing mode:** ventilated windows are easy (centre p90 2.9; the
  ventilated range covers 90.0% at ±2.0). The spontaneous range on them covers
  99.4% at ±8.6, so not knowing the mode costs about four times the width on
  ventilated windows; the ventilated range on spontaneous windows covers only
  63%. Mode matters for ventilated people, not for the spontaneous width.
* **A few hard people:** the worst 10% of people (21 of 214) hold 8% of windows
  and 26% of the errors beyond ±4.5. Leaving them out lowers the pooled
  multiplier to 3.35 and the mean half-width to ±7.7, still above ±4.5.

Designs with "no reading" at ±4.5 (share answered, coverage of answered windows,
share of NEWS2-scoring windows answered):

| Design | test2 → PERform | PERform → test2 |
|---|---|---|
| A. v6, abstain | 15.5%, 93.0%, 17.8% | 22.4%, 96.2%, 9.7% |
| B. selective conformal | 36.0%, **75.9%**, 36.4% | 25.6%, 95.4%, 11.4% |
| C. refitted scale + B | same as B (refit reproduces v3) | 11.5%, 95.2%, 13.2% |

Gate: ≥85% coverage, ≥40% answered, ≥25% of NEWS2 windows answered. Every
design answers too few windows, and the abnormal-rate windows that NEWS2 scores
are answered least. B under-covers when moved from VitalDB to the ICU (75.9%,
person interval 66.3–83.3%). At the ±3 stretch, no design answers more than 23%.
In direction 1, C's refit uses the same people, seed and settings as v3, so it
reproduces the v3 scale model exactly; only direction 2 tests a new fit.

**Why it can't pass with calibration alone:** the scale model cannot pick out
enough windows where the centre is reliably within ±4.5, because most
spontaneous-breathing error comes from a long tail that the quality inputs do not
predict well, and that tail is larger in the ICU. A narrower range needs a better
centre (for example, one trained with ICU spontaneous-breathing data), not a
different multiplier or abstention rule. **Next move:** a centre change, checked
first on these development sets with the same target and gate, and a fresh ICU
set with an independent breathing reference that BreathLens has never read
before any fresh test is frozen.

**Data used for every number above:** VitalDB test 2 and MIMIC PERform
`train_a` only (the "ICU" figures are PERform `train_a`). No MIMIC-IV, Auricle,
PERform `test_a` or other test result was read or used for any design choice,
threshold or target; the only MIMIC-IV figures quoted (±15.0, 89.9%) are the ones
already on record.

## Ceiling check for a better centre (2026-12-22, after the result; descriptive)

Before any training of a new centre, `range_width_ceiling.py`
(`range_width_ceiling.json`) asks whether ±4.5 is reachable at all. It splits the
error by NEWS2 band and compares the network with an **oracle** that, in each
window, takes whichever of the eight saved estimates (network, six channel rates,
Pimentel-style rate) is closest to the reference. The oracle cannot be built; it
is a generous bound on what recombining today's signals could reach.

| 90th pct \|error\| (network / oracle) | ≤8 | 9–11 | 12–20 | 21–24 | ≥25 |
|---|---|---|---|---|---|
| test2 calibration people | 11.5 / 6.0 | 4.2 / 1.0 | 4.5 / 1.6 | 11.1 / 6.8 | 15.5 / 12.2 |
| PERform `train_a` | (1 window) | 4.8 / 1.3 | 6.3 / 3.1 | 10.3 / 6.8 | 17.4 / 10.9 |

* **Signal:** in the normal band the network is already near ±4.5. The misses are
  at abnormal rates, where it is pulled towards normal (median error −8 to −12 at
  21 and above, +6 at 8 and below), and where even the oracle needs ±6 to ±12. In
  those windows none of the eight estimates sits near the reference. Two causes
  are possible and are not separated here: the breathing rhythm may be weak in
  the pulse modulations BreathLens reads, or the reference may be wrong at those
  rates.
* **Reference:** no second reference exists, so the reference's own error cannot
  be measured. Its 60 s change is small (median 1.0, 90th pct 3.0 to 3.9). In
  PERform, when all eight estimates agree, the network still misses with a 90th
  percentile of 12.0, against 3.2 in VitalDB; impedance reference error in ICU
  patients is a plausible part of that gap, not shown.
* **Published methods on comparable people:** the best PPG algorithm in Charlton
  et al. (Physiol Meas 2016, healthy adults 18–40) had 95% limits of agreement of
  −5.1 to +7.2; a surgical-ICU deep network (Hwang et al., Bioengineering 2023,
  100 patients, manual counts) had a mean absolute error of 3.1, and its authors
  report the worst results outside the normal band. Neither reaches ±4.5 at 90%
  in ICU adults.

**Decision: no-go.** ±4.5 at 90% was not reached by any estimate we tested
outside the normal band, where a range adds little to NEWS2, and there is no
evidence that a better network would reach it: in the bands NEWS2 scores it would
have to beat a best-of-eight oracle by 1.5 to 2.5 times from the same pulse
modulations, in the rarest training windows. This does not show that no network
could. Weak breathing signal in the pulse and reference error at abnormal rates
are both possible causes. No network is trained and no GPU time is requested.
Documented limit: the BreathLens range can be honest (v6) but has not been made
narrow at abnormal rates.
Reopen only with a new signal that carries breathing directly (for example
impedance, airflow or chest movement) or with a dataset with two independent
references that can separate reference error from PPG error.
