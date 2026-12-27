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
