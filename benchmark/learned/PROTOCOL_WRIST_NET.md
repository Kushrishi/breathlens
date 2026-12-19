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

Written only if the gate is met, before EmoWear is downloaded. **Not reached:
the gate was not met (below). EmoWear has not been downloaded and stays
unseen.**

## Development result (19 December 2026, local CPU run, WESAD and PPG-DaLiA only)

**Gate not met.** The range still almost never answers under ±6:

| Direction | Windows | Answered | Coverage when answered | Gate |
| --- | ---: | ---: | ---: | --- |
| WESAD to PPG-DaLiA | 25,748 | 0.004% (1 window) | 100% | fail (answered share) |
| PPG-DaLiA to WESAD | 23,222 | 0.6% | 97.9% | fail (answered share) |

90% multipliers per movement level: 13.6, 9.8, 8.9 (built on WESAD) and 6.1,
6.0, 7.1 (built on PPG-DaLiA). Full numbers:
`benchmark/results/learned/wrist_net_dev.json`.

**The centre did get better** (development evidence only). Per-person mean
absolute error on the target, breaths/min:

| Direction | Wrist net | Shipped network | Difference (95% interval) | 90th percentile error, still / light / moving (wrist net; shipped) |
| --- | ---: | ---: | --- | --- |
| WESAD to PPG-DaLiA | 5.01 | 5.78 | -0.77 (-1.00 to -0.54) | 4.8 / 5.5 / 14.0; 7.3 / 7.4 / 14.8 |
| PPG-DaLiA to WESAD | 2.64 | 2.88 | -0.24 (-0.66 to 0.16), not shown different | 6.4 / 5.3 / 6.3; 6.5 / 6.5 / 7.1 |

Trained on 15 people of one dataset and scored on the other, so these are not
comparable with the published same-dataset results (2.15 to 2.29 on
PPG-DaLiA; 1.52 to 3.46 on WESAD).

**Why the range still fails.** The range is calibrated on the source
dataset's out-of-fold errors, person by person. With 15 people, a few people
with large errors set the 90% multiplier, and the scale model does not pick
out the low-error minutes well enough to bring the half-width under ±6 for
more than a handful of windows. On PPG-DaLiA at rest the new centre's 90th
percentile error is 4.8, so the centre is no longer the only limit; the
calibration from 15 people of a different lab is.

**Next move (decided above):** wrist readings during sleep, where movement is
rare, starting with a dataset check (DREAMT on PhysioNet: access terms and
signals unchecked). EmoWear stays the unseen fresh test for any wrist method
that passes a development gate.

## Files

`wrist_net.py`, `wrist_motion.py` (signals now kept for the network),
`tests/test_wrist_net.py`.
