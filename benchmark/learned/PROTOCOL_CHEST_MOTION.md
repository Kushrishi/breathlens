# Chest motion: does a second signal make the range useful?

**Part A fixed on 27 December 2026, before any chest accelerometer signal was
read.** Development data only. Nothing here changes the package, the shipped
range or any published result.

## Why

[PROTOCOL_RANGE_WIDTH.md](PROTOCOL_RANGE_WIDTH.md) stopped work on narrower
ranges from the pulse alone and named one reason to reopen: a signal that
carries breathing directly, such as chest movement. The wrist work
([PROTOCOL_WRIST_MOTION.md](PROTOCOL_WRIST_MOTION.md),
[PROTOCOL_WRIST_NET.md](PROTOCOL_WRIST_NET.md)) used the accelerometer on the
arm. This plan uses the one on the chest. It is a different device (wristband
plus chest patch), not a repair of the wrist-only range.

Reading breathing from a chest accelerometer is established and is not claimed
as new. The question is whether, together with the pulse, it gives a range
that is narrow, honest and able to decline.

## Data

WESAD and PPG-DaLiA, both already spent as fresh tests. Pulse from the wrist
(64 Hz), three-axis acceleration from the chest unit (RespiBAN, 700 Hz).
Windows, reference (two breath detectors on the chest belt that agree within 2
breaths/min) and the 10-window minimum per person are those of
[PROTOCOL_WESAD.md](PROTOCOL_WESAD.md). EmoWear and WEEE are not downloaded.

## Designs: two, and no more

Chest acceleration is resampled to 4 Hz and band-passed exactly as the pulse
modulation channels are.

* **D1, no training:** the shipped network, weights unchanged, is given the
  three chest axes in place of its three pulse channels.
* **D2, trained:** the shipped design and recipe with six input channels (three
  pulse, three chest), trained on the source dataset as in
  PROTOCOL_WRIST_NET.md (five person folds, seed 0, for calibration errors;
  seeds 0, 1, 2 averaged for the target).

**Range:** as in PROTOCOL_WRIST_MOTION.md, with the design's estimate as the
centre. Its inputs already include how far the centre is from the pulse
(hybrid) estimate, so chest and pulse check each other. The four movement
inputs come from the chest unit. The movement cut points are the pooled
tertiles of chest acceleration spread, computed without the reference.

**No reading** when the 90% half-width is wider than **±4.5 breaths/min**, the
target fixed in PROTOCOL_RANGE_WIDTH.md. Results at ±6 are reported only.

D0, the shipped pulse network with the same range method, is the comparison.

## Development gate

Build on all of one dataset, score on the other, both ways. A design passes
only if, in both directions, on answered windows:

* coverage is at least 85%;
* coverage is at least 80% in every movement level that gets answers;
* at least 40% of windows are answered.

Also reported, deciding nothing: error per person against D0 with a
person-bootstrap interval, 90th percentile error by movement level, signed
error and coverage by reference rate (NEWS2 bands), and seated windows.

## What happens next, decided now

* **D1 passes:** D1 is the candidate, even if D2 also passes (nothing fitted in
  its centre).
* **Only D2 passes:** D2 is the candidate.
* **A candidate exists:** a separate fresh-test plan is written and frozen before
  EmoWear is downloaded. That spends EmoWear for wrist work too, so it is a
  decision of its own.
* **Neither passes:** stop. No third chest design on these data, EmoWear stays
  unseen, and the result is recorded as a failure.

## Limits known now

* The belt and the accelerometer sit in the same chest unit, so a shift of the
  unit can reach both. That may flatter the result. EmoWear has separate units.
* The agreement rule drops minutes where the belt itself is unclear.
* 15 healthy people per dataset. Nothing here speaks for patients.

## Development result (27 December 2026, Actions run 52052108012, commit `b78dbf8`)

**Neither design passes, so this stops as written.** No third chest design on
these data. EmoWear stays unseen.

| Design | Direction | Answered at ±4.5 | Answered at ±6 | Error per person | Change against the pulse (95% interval) |
| --- | --- | ---: | ---: | ---: | --- |
| D0, pulse only | WESAD to PPG-DaLiA | 0.1% | 0.7% | 5.78 | |
| D0, pulse only | PPG-DaLiA to WESAD | 0.3% | 0.6% | 2.88 | |
| D1, chest, no training | WESAD to PPG-DaLiA | 0.0% | 0.2% | 3.89 | -1.89 (-2.23 to -1.58) |
| D1, chest, no training | PPG-DaLiA to WESAD | 0.1% | 0.8% | 1.74 | -1.14 (-1.48 to -0.85) |
| D2, pulse and chest | WESAD to PPG-DaLiA | 0.0% | 0.3% | 3.42 | -2.36 (-2.72 to -2.01) |
| D2, pulse and chest | PPG-DaLiA to WESAD | 0.0% | 0.1% | 1.90 | -0.98 (-1.49 to -0.56) |

The gate needs 40% answered. All 15 people of each dataset were scored.

**What improved:** the estimate. Chest movement cut the error in both
directions and with both designs. The error does not decide the gate.

**What did not:** the range. It stays about as wide as before (median
half-width 15.6 to 18.9 over all windows for D1 and D2) and is far too
cautious, covering 98% to 99.9% of all windows where 90% was asked.

**Likely reason, seen after the result:** the range is calibrated on 6 of the 15
people in each source dataset, with every person weighted equally, so one or two
hard people set it. The multipliers came out at 6.9 to 17.0 times the scale. The
estimate itself is closer than the range says: in the stillest third, 90% of
errors are within 2.1 (D1) and 1.6 (D2) on PPG-DaLiA, and 3.1 and 4.4 on WESAD.
This is an observation, not a test. A range method that needs fewer people, or
more people to calibrate on, would be a new question with its own plan.

**Fast breathing is still read low:** at 25 breaths/min or more, by a median of
4.8 to 8.9 with the chest signal, against 11.5 to 13.6 from the pulse alone.

Numbers: `benchmark/results/learned/chest_motion_dev.json`.
