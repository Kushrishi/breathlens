# Wrist range: a narrower 90% range for wrist PPG

**Fixed on 18 December 2026, before the development run and before PPG-DaLiA
was downloaded.** Development uses WESAD only, which is already spent
([PROTOCOL_WESAD.md](PROTOCOL_WESAD.md)). PPG-DaLiA has never been used here.

## Why

On WESAD, range v3 held (91.8%) but at a mean half-width of ±9.9 breaths/min,
too wide to act on. The range is centred on the network's estimate, so its
width follows the scale model; that model was fitted on fingertip PPG during
surgery and does not know wrist signals.

## Development, WESAD only

`range_wrist.py dev`. Two candidates, both centred on the network estimate:

* **recal:** v3's scale model, with the 90% multiplier re-set by split
  conformal on wrist windows.
* **refit:** a new scale model with v3's 34 inputs and settings, fitted on 60%
  of the training people and calibrated on the other 40%, as v3 was.

Each is scored by leave-one-person-out over the 15 WESAD people: for each
person, the candidate is built from the other 14 only. The winner is the one
with the smaller mean half-width among those with pooled coverage of at least
88% and a width at most 0.90 times v3's. If neither qualifies, nothing is
frozen and the result is reported as "no fix found". The winner is then rebuilt
on all 15 people and saved as `range_wrist_spontaneous.json`, with its SHA-256
recorded here before DaLiA is downloaded.

## Fresh test, PPG-DaLiA

PPG-DaLiA (Reiss et al., Sensors 2019, doi 10.3390/s19143079; UCI, CC BY 4.0):
15 people, about 2.5 hours each of daily life (sitting, stairs, table soccer,
cycling, driving, lunch, walking, desk work), wrist PPG (Empatica E4, 64 Hz) and
chest respiration (RespiBAN, 700 Hz). Signals, reference, windows and the
10-window minimum are exactly as for WESAD. Nothing is fitted. Same lab and
devices as WESAD; whether any person took part in both is not published.

Pre-set tests, all windows (the published methods used all activities):

1. **Coverage:** the wrist range's 90% range covers at least 85% of windows.
2. **Width:** mean half-width of the wrist range over that of range v3 on the
   same windows; the whole 95% person-bootstrap interval is below 0.90.

The fix passes only if both hold. Intervals: person bootstrap, 4,000 draws,
seed 20261219.

Secondary, reported whatever the result: the same on seated windows only
(every activity label in the minute is sitting or desk work); share of people
covered at least 80% of the time; v3 coverage; network against hybrid; and the
network's rank.

## Published comparable

Per-subject mean absolute error on PPG-DaLiA, 32-second windows, all trained on
DaLiA (Kazemi et al. 2025, Proc. ACM IMWUT 9(1):7, Table 1): Kazemi et al.'s
transfer model 2.29, multi-scale CNN 2.68, CNN 2.94, RRWaveNet 3.12, Smart
Fusion 3.68, CycleGAN 4.65, A-P Synthetise 8.20. The network's place is set by
its point estimate; "better" or "worse" than a method only when the whole 95%
interval is on one side of its value (as for WESAD). No published result gives
a coverage or width for breathing-rate ranges on DaLiA.

## Limits

* Activity makes wrist PPG much harder; the network was never trained on it.
* The two-detector agreement rule keeps minutes with clear chest breathing.
* If the wrist range passes, it is a wrist-only option; fingertip and ICU use
  keep their own ranges.

## Files

`range_wrist.py`, `dalia_test.py`, `tests/test_range_wrist.py`,
`.github/workflows/range-wrist-dev.yml` (WESAD development) and
`.github/workflows/dalia-test.yml` (added only after the winner is saved).

## Development result (18 December 2026, run 50347160922, WESAD only)

Leave-one-person-out over 15 people, 23,222 windows. Range v3: 91.8% at ±9.9.

| Candidate | Coverage | Mean half-width | Width / v3 (95% interval) |
| --- | ---: | ---: | --- |
| recal | 89.4% | ±9.1 | 0.91 (0.89 to 0.92): not narrow enough |
| refit | 88.2% | ±7.3 | 0.73 (0.60 to 0.88) |

Winner: **refit**, rebuilt on all 15 people. Frozen model
`benchmark/results/learned/range_wrist_spontaneous.json`, SHA-256
`051381d48c18d2efbed926a40f4968e72d2e348021604ecf99b45a5c8294205f`. PPG-DaLiA has not been downloaded.
