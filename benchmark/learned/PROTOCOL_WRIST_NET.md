# Wrist net: a wrist-trained pulse and accelerometer centre for the wrist range

**Part A fixed on 19 December 2026, before any wrist network was trained.
EmoWear has not been downloaded.** This is the next move written in advance
in [PROTOCOL_WRIST_MOTION.md](PROTOCOL_WRIST_MOTION.md): that range failed its
development gate because the shipped network's error at rest is too large for
a ±6 breaths/min range (90th percentile 6.5 to 7.3, about ±8 needed).

## Why

The best published wrist results on PPG-DaLiA (2.15 to 2.29 breaths/min) come
from networks trained on wrist pulse with the accelerometer. BreathLens's
network never saw a wrist signal. This test asks whether a network of the same
design, trained on wrist pulse plus accelerometer, makes the movement-aware
range usable.

## Method (`wrist_net.py`)

* **Network:** the shipped network's design and training recipe
  ([PROTOCOL.md](PROTOCOL.md), `neural.py`: ten convolutions, soft labels over
  4 to 60 breaths/min, time-stretch on half of each batch, random sign per
  channel, AdamW with a one-cycle schedule, 8 epochs, batch 256), with seven
  input channels instead of three: the three 4 Hz pulse modulation channels
  and the wrist accelerometer's x, y, z and magnitude resampled to 4 Hz. The
  estimate is the mean over three seeds (0, 1, 2).
* **Range:** exactly as in PROTOCOL_WRIST_MOTION.md (range v3's 34 inputs with
  this network's estimate in place of the shipped one, plus the four movement
  inputs; fitted on 60% of the people, seed 20261219; 90% multiplier per
  movement level with every person weighted equally; movement cut points
  0.029 and 0.085 g as fixed there; no reading above ±6), fitted on
  **out-of-fold** errors: five person folds (seed 20261219), one network
  (seed 0) per fold, so no error comes from a network that saw that person.

## Development: WESAD and PPG-DaLiA only

Both are spent as fresh tests; this is development evidence. Windows,
reference and the 10-window minimum as in PROTOCOL_WESAD.md.

In each direction (train on all WESAD people, score on PPG-DaLiA; then the
reverse) the network and range are built on the source dataset only.

**Development gate**, unchanged from PROTOCOL_WRIST_MOTION.md, in both
directions, on answered windows: coverage at least 85%; at least 80% in every
movement level that gets answers; at least 40% of all windows answered.

Reported whatever happens: per-person error of the new centre against the
shipped network on the target (paired, person bootstrap, 4,000 draws), the
90th-percentile error by movement level, coverage and share answered while
seated (PPG-DaLiA). Published PPG-DaLiA and WESAD errors come from networks
trained and tested on the same dataset, so they are context, not a rank.

* **Gate met:** the network and range are rebuilt on all 30 people (five-fold
  out-of-fold errors for the range, three seeds for the final network), their
  SHA-256 written into Part B, and the EmoWear test of PROTOCOL_WRIST_MOTION.md
  (its four pass tests, not-established rule and comparisons, including Smart
  Fusion) is frozen and run once with this centre.
* **Gate not met:** EmoWear stays unseen. Next move, decided now: wrist
  readings during sleep, where movement is rare. That needs a dataset check
  first (DREAMT on PhysioNet is the lead; access terms and signals unchecked).

No changes after this point. Any deviation is recorded and the result is then
labelled exploratory.

## Part B

Written only if the gate is met, before EmoWear is downloaded.

## Files

`wrist_net.py`, `wrist_motion.py` (signals now kept for the network),
`tests/test_wrist_net.py`.
