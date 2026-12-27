# Did too few calibration people make the chest range so wide?

**Written on 27 December 2026, before the check was run.** Development data only
(WESAD, PPG-DaLiA). A diagnosis of a recorded failure, not a new design: the result
of [PROTOCOL_CHEST_MOTION.md](PROTOCOL_CHEST_MOTION.md) stands whatever this shows,
and EmoWear stays unseen.

## Question

Chest movement cut the error, yet the range answered under 1% of windows and covered
98% to 99.9% where 90% was asked. The range was calibrated on 6 people per dataset. Is
that the main reason?

One part follows from the arithmetic, before any run. The multiplier is a quantile at
0.9 x (1 + 1/n) over n equally weighted people. With n = 6 that is above 1, so the rule
takes the single largest score of all calibration windows. It needs at least 9 people to be
anything else. The wrist range of
[PROTOCOL_WRIST_MOTION.md](PROTOCOL_WRIST_MOTION.md) has the same property. What the
arithmetic can't say is whether a properly set multiplier would be enough.

## Check

Same windows, estimates (D0, D1, D2), scale models, movement levels and ±4.5 cap. Only
the multiplier changes:

1. **As run:** from the 6 calibration people of the source dataset.
2. **All 15 source people:** scales for each person come from a model fitted without
   them (five person folds), so all 15 calibrate.
3. **Best possible:** the multiplier that gives 90% person-weighted coverage on the
   target people themselves. It uses the answers, so it is a ceiling and never a
   method: no number of calibration people could be expected to do better with this
   scale.
4. **No scale model:** one width per movement level, also set on the target's
   answers. It shows whether the scale model helps at all.

## Reading, fixed now

* **Mainly the people:** for D1 or D2, the ceiling (3) answers at least 40% of windows
  in both directions. Then more calibration people are worth finding.
* **Not mainly the people:** otherwise. Then more people alone cannot reach the 40%
  the gate asks for, and the estimate or the scale is the limit.

Row 2 is reported and decides nothing. No other variant is tried.
