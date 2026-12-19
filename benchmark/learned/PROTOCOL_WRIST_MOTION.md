# Wrist motion: a movement-aware wrist range that can decline to answer

**Part A fixed on 19 December 2026, before any development result was seen.
EmoWear has not been downloaded.** Plan: the reopen note of 18 December
(wrist width parked after one failed fix; [PROTOCOL_RANGE_WRIST.md](PROTOCOL_RANGE_WRIST.md)).

## Why

The narrower wrist range built on WESAD failed on PPG-DaLiA: 59.9% coverage at
±5.4 over all activities, 80.7% in seated minutes. BreathLens reads the pulse
signal only, and arm movement puts slow waves in the breathing band (about 0.1
to 0.7 Hz) that the pulse signal alone cannot tell apart from breathing. The
three best published PPG-DaLiA results use the wrist accelerometer. This test
asks a narrower question than before: with the accelerometer, can BreathLens
give an honest range while the wearer is still or moving lightly, and say "no
reading" otherwise?

## Method (`wrist_motion.py`)

Input: 60-second windows every 3 seconds of wrist pulse (64 Hz) and 3-axis
accelerometer (32 Hz), Empatica E4.

1. **Centre:** the shipped network's estimate, unchanged.
2. **Movement inputs** (fixed list), from the accelerometer in g:
   spread (SD) of the acceleration magnitude; share of 1-second epochs whose
   magnitude SD exceeds 0.02 g; log10 of the largest per-axis power in
   0.1 to 0.7 Hz (Welch, 16-second segments); and the largest per-axis mean
   magnitude-squared coherence between the pulse signal and the accelerometer
   in 0.1 to 0.7 Hz.
3. **Scale model:** range v3's 34 inputs plus the four movement inputs, same
   model and settings as v3, fitted on 60% of the people (seed 20261219).
4. **Calibration by movement level and person:** three movement levels by the
   accelerometer spread. Cut points: the 1/3 and 2/3 quantiles of the spread
   over all development windows (WESAD and PPG-DaLiA pooled), computed once and
   written into Part B. Within each level, the 90% multiplier is the
   split-conformal quantile on the other 40% of people with every person
   weighted equally (each person's windows share one unit of weight; Lee,
   Barber and Willett 2023). Multipliers for 80% and 95% are set the same way
   and only reported.
5. **No reading:** if a window's 90% half-width is wider than ±6 breaths/min,
   BreathLens returns no rate for that window.

## Development: WESAD and PPG-DaLiA only

Both were spent as fresh tests, so everything here is development evidence.
Windows, reference (two frozen breath detectors on the chest respiration,
kept when they agree within 2 breaths/min) and the 10-window minimum per person
are those of [PROTOCOL_WESAD.md](PROTOCOL_WESAD.md).

The check repeats the transfer that broke the last fix, in both directions:
build on all WESAD people and score on PPG-DaLiA, then the reverse.

**Development gate**, in both directions, on answered windows:

* coverage at least 85%;
* at least 80% in every movement level that gets answers;
* at least 40% of all windows answered.

If the gate is not met, the work stops, EmoWear is not downloaded and stays
unseen, and the next move is the one below ("Development gate fails"). Passing
only earns the fresh test: PPG-DaLiA results were seen before, so it is weak
evidence. If the gate is met, the range is rebuilt on all 30 people, saved as
`benchmark/results/learned/wrist_motion.json`, and its SHA-256 written into
Part B before EmoWear is downloaded. No settings change between the gate and
the freeze.

## Part B: fresh test on EmoWear, run once

Written after the development gate, before EmoWear is downloaded. **Not
reached: the development gate failed (below). EmoWear has not been
downloaded and stays unseen.** `emowear_test.py` (reader checked on synthetic
files only) is kept for the next attempt.

## What happens next, decided now

* **Development gate fails:** EmoWear stays unseen. Next move: replace the
  centre with a network trained on wrist pulse plus accelerometer (WESAD and
  PPG-DaLiA as training data), then the same gate and the same EmoWear test.
  If that also fails the gate, the question moves to wrist readings during
  sleep (DREAMT on PhysioNet is the lead; its terms and signals are unchecked).
* **EmoWear test fails:** EmoWear is spent and the result is published as it
  falls. WEEE (17 people, clocks checked by eye) is too small and too loosely
  timed to carry a retry. Next move: the sleep route, under its own protocol.
* **EmoWear test not established:** reported with the reason; EmoWear is
  still spent. Next move as for a fail.
* **EmoWear test passes:** the claim is "wrist, seated or lightly active, with
  no reading during movement, tested on unseen people". It is a wrist-only
  option; fingertip and bedside ranges are untouched. WEEE is then used once,
  under its own protocol, to check that BreathLens declines during cycling
  and running.
* No changes after a freeze. Any deviation is recorded and the result is then
  labelled exploratory. Each dataset is tested once.

## Development result (19 December 2026, local run, WESAD and PPG-DaLiA only)

**Gate not met.** The range almost never answers: under ±6 it gives a reading
for 1.7% of PPG-DaLiA windows (built on WESAD) and 0.5% of WESAD windows
(built on PPG-DaLiA), against the 40% needed. Coverage on those few windows is
high (99.8% and 98.4%), but that is not a usable range.

| Direction | Windows | Answered | Coverage when answered | Mean half-width | Gate |
| --- | ---: | ---: | ---: | ---: | --- |
| WESAD to PPG-DaLiA | 25,748 | 1.7% | 99.8% | ±5.0 | fail (answered share; level 2 coverage on 1 window) |
| PPG-DaLiA to WESAD | 23,222 | 0.5% | 98.4% | ±4.9 | fail (answered share) |

Movement level cut points (pooled tertiles of accelerometer spread): 0.029 and
0.085 g. Per-level 90% multipliers 6.9 to 9.1 times the scale. Full numbers:
`benchmark/results/learned/wrist_motion_dev.json`.

**Why: the centre, not the movement gate.** The network's own error is too
large for a ±6 range even when the wrist is still. 90th percentile of the
network's absolute error (breaths/min), by movement level:

| Data | Still | Light | Moving | Seated minutes |
| --- | ---: | ---: | ---: | ---: |
| WESAD | 6.5 | 6.5 | 7.1 | |
| PPG-DaLiA | 7.3 | 7.4 | 14.8 | 7.5 |

Weighted by person, the still-level 90th percentile is 8.3 (WESAD) and 8.6
(PPG-DaLiA). Movement doubles the error on PPG-DaLiA, so the accelerometer
does separate bad minutes, but at rest a 90% range around this centre needs
about ±8, wider than the ±6 cap. The scale model can still find a small set of
very good windows (range v3's narrowest 1.7% cover 91% at ±1.7), which is
why the few answered windows are covered.

**Recorded deviation (development only).** The first development run read
PPG-DaLiA's accelerometer in the wrong unit (its pickles store g, WESAD's
store 1/64 g counts), so the movement inputs were not comparable between the
two datasets and that run's gate result (also a fail) is void. The protocol
already said "in g"; the reader was fixed to match it, PPG-DaLiA's movement
inputs were recomputed and the gate was run again with no other change. The
numbers above are from the corrected run.

**Next move (decided in advance, above):** replace the centre with a network
trained on wrist pulse plus accelerometer, using WESAD and PPG-DaLiA as
training data, under its own protocol, then the same gate and the same
EmoWear test. EmoWear is still unseen and remains the fresh test for that.

## Files

`wrist_motion.py`, `emowear_test.py`, `tests/test_wrist_motion.py`,
`.github/workflows/emowear-test.yml` (added only after Part B is frozen).
