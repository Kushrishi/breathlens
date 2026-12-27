# One retraining with hospital and wrist data together

**Written on 27 December 2026, before anything below was run.** Development data only. The
package does not change, and EmoWear and WEEE stay unseen.

## Why

The shipped network learned from hospital fingertip pulse only and reads the wrist
badly: error 5.78 on PPG-DaLiA and 2.88 on WESAD. Published networks do better, trained
on the same wrist data they are tested on. [PROTOCOL_RANGE_PEOPLE.md](PROTOCOL_RANGE_PEOPLE.md)
showed the estimate is the limit for the pulse-only range. Does more varied training data
improve the estimate on wrists it has never seen, without hurting hospital readings?

## One design

The shipped network and recipe (`neural.py`, three pulse channels, three seeds),
unchanged. Only the training data grows: CapnoBase, BIDMC and the VitalDB development
set as before, plus one wrist dataset. No weighting and no movement input.

| Trained on | Scored on | Compared with |
| --- | --- | --- |
| Hospital sets + WESAD | PPG-DaLiA | Shipped network |
| Hospital sets + PPG-DaLiA | WESAD | Shipped network |
| CapnoBase, VitalDB, WESAD, PPG-DaLiA | BIDMC | Same recipe without the wrist sets, trained in the same run |

Windows, references and the 10-window minimum are those of the earlier protocols.

## Pass rule

Mean absolute error per person, paired, with a person bootstrap (4,000 draws). All must
hold:

* on both wrist datasets the error falls by at least 15%, and the 95% interval of the
  difference is below zero;
* on BIDMC the upper end of the 95% interval of the difference is at most +0.25
  breaths/min.

**Pass:** a candidate estimate. It needs its own fresh-test plan, and it does not by itself
narrow the range. **Fail:** stop. No second retraining on these data, no other mix, weight
or architecture.

Also reported, deciding nothing: signed error by reference rate (NEWS2 bands).

## Limits known now

* All these datasets have been used before.
* WESAD and PPG-DaLiA use the same wristband and healthy volunteers.
* Hospital training data hold few fast-breathing windows from people breathing on their own.

## Result (27 December 2026, Actions run 52100951977)

**Fail, so this stops as written.** No second retraining on these data.

| Scored on | People | Retrained | Compared with | Difference (95% interval) | Change | Needed |
| --- | ---: | ---: | ---: | --- | ---: | --- |
| PPG-DaLiA | 15 | 5.10 | 5.78 | -0.68 (-0.83 to -0.54) | -12% | -15% or better: missed |
| WESAD | 15 | 3.28 | 2.88 | +0.39 (-0.17 to 0.96) | +14% | -15% or better: missed |
| BIDMC | 53 | 1.24 | 1.14 | +0.10 (-0.04 to 0.24) | +9% | upper end at most +0.25: met |

Adding WESAD to the training data helped somewhat on PPG-DaLiA. Adding PPG-DaLiA did not
help on WESAD: slow and normal rates were read too high there (median +7.0 at 9 to 11
breaths/min, against +2.2 for the shipped network).

Fast breathing on PPG-DaLiA is still read about 13 breaths/min too low.

Fifteen more people of wrist data are not enough for this network to read a wrist it has
never seen. Numbers: `benchmark/results/learned/wrist_retrain_dev.json`.
