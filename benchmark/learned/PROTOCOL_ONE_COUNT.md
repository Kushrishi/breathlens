# One manual count: does one hand count per person help the range?

Written on 2026-12-23, before any number in this check was computed. Exploratory
development work. It changes nothing about how BreathLens is used. If it passes,
Kush decides whether a use that needs a hand count fits, before anything goes in
the paper, the package or public text. Earlier protocols and results stay as they
are. The 171 MIMIC-IV people are not used.

## Why

`mimic4_people.json` (post hoc) shows that range v6 covers the median person well
(98.2%) but serves a tail badly (10th percentile 70.5%). Signal-only routes to
recognising those people have failed on development data: the scale model
(`PROTOCOL_RANGE_WIDTH.md`), estimator disagreement (v5) and rhythm irregularity
(both AF guards). Person-level calibration without labels is published
(Lee, Barber and Willett, arXiv 2306.06342; Jarboui, arXiv 2612.08719) and is
already frozen here as range v4. A hand count is new information from outside the
PPG, and nurses already take one at each observation round.

Prior art: one-point calibration is the standard scheme in cuffless blood pressure
(Mousavi et al., IEEE TBME 71(2):477-483, 2024, which says most work uses it).
Change-point recalibration of PPG blood pressure (Tae et al., PMLR 2026,
arXiv 2608.18639) uses repeated reference readings and has no carry-forward
baseline. No search found one-count recalibration of a PPG breathing-rate range,
but only the searches listed in the result note were run, so no novelty is
claimed. Some cuffless blood-pressure critiques make the point that much of the
apparent accuracy comes from the calibration reading itself. Those papers were
not opened, which is why the carry-forward baseline below is required.

## Data (development only, all already seen)

* VitalDB test 2, v3's own calibration people, spontaneous breathing
  (`range_v5.cal_rows`), segments `middle` then `end`.
* MIMIC PERform `train_a` adults.

Both were used to fit the v6 multiplier, so v6 is scored in-sample here. That
favours v6, the comparator.

## The count

* **Count window:** each person's earliest scored window (first segment in
  `middle`, `end` order, then smallest `t0`).
* **Count value:** the reference rate of that window plus hand-count error,
  rounded to a whole number. The error is Gaussian with SD 2.8 breaths/min. That
  is half of the 5.4 breaths/min inter-observer limits of agreement (Edmonds et
  al. 2002, as quoted by Drummond et al., ERJ Open Res 6:00023-2020). Noise
  seed 20261223.
* **Left out of scoring:** every window of the same record whose start is within
  60 s of the count window's start (it shares signal with the count). People with
  fewer than 10 windows left are dropped from every arm.

## Arms (each calibrated on one source, scored on the other)

* **v6:** frozen centre, scale model and multiplier, as shipped experimental.
* **v6 recalibrated:** same centre and scale; multiplier is the split-conformal
  90% quantile on the calibration source only. Reported, not a pass arm.
* **Carry-forward (no pulse):** centre = the count; half-width = the
  split-conformal 90% quantile of |reference - count| on the calibration source.
* **One-count corrected:** centre = network + lambda * (count - network at the count
  window). lambda is on a grid from 0 to 1 in steps of 0.1 and is chosen on the
  calibration source to minimise mean |error|. Half-width = v3 scale times the
  split-conformal 90% quantile of |error| / scale on the calibration source.

## Pass rule (both directions, count SD 2.8)

The corrected arm passes only if all of the following hold in both directions:

1. Its share of people with own coverage 80% or more is at least 8 points above
   v6. The lower end of the paired person-bootstrap 95% interval (2,000 draws) of
   that difference is above 0.
2. Window coverage is 85% or more.
3. Mean half-width is at most v6's on the same windows.
4. It beats carry-forward: the share of people at 80% or more is no lower than
   carry-forward's, and the mean half-width is lower, with the upper end of the
   paired person-bootstrap 95% interval of the width ratio below 1.
5. At least 20 people are scored.

## Reported, not pass rules

* Count SD 0 and 4 breaths/min.
* Spread over 20 noise seeds.
* VitalDB `end`-segment windows only, where the count is from an earlier segment
  (a longer gap).
* lambda chosen.

## Branches

* **Fail:** stop. The stated limit becomes "the people the range serves badly
  cannot be recognised from the PPG, and one hand count does not fix this on
  development data". No further per-person variant is tried before new data
  arrive.
* **Pass:** a fresh test is frozen as a new section of `PROTOCOL_MIMIC.md` before
  MIMIC-III-Ext-PPG is opened. That section uses the same arms and rules, the
  PERform-overlap exclusion, at least 200 people (fewer gives "not established"),
  4,000 bootstrap draws, and counts at least 30 minutes before scoring where
  records allow. Kush decides whether the use fits before anything is public.

Code: `benchmark/learned/one_count.py`. Result:
`benchmark/results/learned/one_count_dev.json`.

## Result (2026-12-23, run after 967feee)
Fails in both directions; stopped as the Fail branch requires. Against v6 the share of people at 80% or more changed by -6.4 points (-11.7 to -2.1) and -3.5 (-9.6 to +2.6). The simulated hand count (reference rate plus random error, SD 2.8) carried forward with no pulse signal was narrower than the corrected range (width ratio 1.21 [1.06, 1.37] and 1.53 [1.37, 1.70]) and narrower than v6 (±7.0 and ±6.6 against ±11.8 and ±9.6), at 91.2% and 89.7% coverage. On these short development recordings one recent simulated count carries more information than the PPG range. Records are about 10 minutes, so this says nothing about counts taken hours earlier.
