# A range for every reading

A breathing rate from a pulse sensor is sometimes right to within a breath and
sometimes far off, and the number alone does not say which. BreathLens now gives
each one-minute reading from `--estimator hybrid` a range, for example
"20.4, likely 18.3 to 22.5". A narrow range means the signal was clean and the
methods agreed. A wide one means check this minute.

The protocol, written and committed before the test patients were downloaded, is
in [benchmark/learned/PROTOCOL.md](../benchmark/learned/PROTOCOL.md).

## How it works

1. Measure the signal quality of the minute. 30 numbers: how far the six
   rates (three counting, three spectral) agree; heart rate, beat-to-beat
   regularity and the share of implausible beats; how alike the pulse shapes
   are; clipping and skew of the raw signal; how sharp each channel's
   breathing peak is; how the three channels correlate.
2. Predict the likely size of the error. A small gradient-boosted tree model
   (300 trees, 15 leaves each) reads those 30 numbers and returns a scale. It
   was trained on 486 recordings from three public datasets: CapnoBase,
   BIDMC and 150 VitalDB surgical cases.
3. Calibrate. On a quarter of the training recordings that the model was not
   fitted on, the scale is multiplied by the factor that made 90% of ranges
   contain the reference rate (split conformal prediction). The range is the
   reading plus or minus that amount.

The model ships as a 380 KB JSON file and runs with NumPy, in the command-line
tool and in the browser version. No feature uses the reference rate.

## Result on 93 unseen patients

VitalDB test set: the first 100 cases from ID 3001 upward with both a pulse
oximeter and a capnography breathing rate. 93 had usable data (12,255 one-minute
windows, every 3 s). None of these patients were used in training or
calibration. Intervals are 95% bootstrap intervals over patients.

| Pre-set test | Target | Result | Passed |
| --- | --- | --- | --- |
| Share of 90% ranges that contained the reference | at least 85% | 87.2% (82.6 to 91.2) | yes |
| Width against a fixed-width range calibrated the same way | whole interval below 1 | 0.57 (0.52 to 0.62) | yes |
| Error in the half of readings the model trusts most, minus the same for the agreement rule | whole interval below 0 | 0.68 vs 1.47 breaths/min, difference −1.10 to −0.53 | yes |

In plain terms: the ranges held about as often as promised, they were narrower
on average than a one-size range (±3.3 against ±5.8 breaths/min) that covered
more often (90.6%). Compared after the test, the learned 95% range covered more
often than the fixed 90% range (94.8% against 90.6%) and was still about a fifth
narrower (±4.5 against ±5.8); the two coverages differ, so this is not a
matched-coverage comparison. The readings the model trusted most were twice as accurate as those picked by
how well the six rates agreed, which is what BreathLens used before.

The 80% and 95% ranges covered 76.1% and 94.8%. Full numbers:
[confidence_vitaldb_test_w60.json](../benchmark/results/learned/confidence_vitaldb_test_w60.json).

### Does it move between datasets?

A recent preprint (preprints.org 202611.1249) found that a learned confidence
check for this task lost its ranking when moved between BIDMC and CapnoBase.
With each training dataset held out in turn (seen during development, so
secondary evidence):

| Held out | 90% coverage | Width vs fixed | Error, most-trusted half: learned vs agreement rule |
| --- | ---: | ---: | --- |
| CapnoBase | 91.2% | 0.61 | 0.19 vs 0.34 |
| BIDMC | 78.8% | 0.71 | 1.06 vs 2.35 |
| VitalDB development | 90.9% | 0.60 | 0.94 vs 1.51 |

The ranking carried over every time. Coverage did not on BIDMC (78.8%), where
errors were larger overall; a fixed-width range under-covered there too (80%).
Training on several datasets at once, including a large surgical one, is the
most likely reason this works where single-dataset training did not, but this
was not tested separately.

### Where it does not hold: phone cameras

On the same 93 patients with the signal degraded to look like a phone camera
(the simulation in [benchmark/camera/](../benchmark/camera/PROTOCOL.md)), errors
roughly doubled and the range did not keep its promise: 81.4% coverage in the
typical condition and 72.1% in the hard one, and its ranking was no better than
the agreement rule. The model never saw camera signals. Use it for clinical
pulse oximeter recordings only.
[Typical](../benchmark/results/learned/confidence_vitaldb_test_camera_typical_w60.json),
[hard](../benchmark/results/learned/confidence_vitaldb_test_camera_hard_w60.json).

## Second test: 441 more cases, half breathing on their own

The first test was mostly ventilated patients with a steady rate. A second
held-out test was set before any of it was run
([PROTOCOL_TEST2.md](../benchmark/learned/PROTOCOL_TEST2.md)): every VitalDB
case under spinal anaesthesia or sedation (patients breathing on their own) and
150 random general-anaesthesia cases, none used before. 292 cases (279 patients)
and 149 cases (149 patients) had usable data: 441 cases from 427 patients, 2 of
whom also had a case used in training. Nothing was retrained or recalibrated.
Only windows with a consistent reference were scored: 51% of one-minute windows
for patients breathing on their own and 99% under general anaesthesia.

Middle of each recording (pre-set tests; 95% intervals over cases, as the
protocol resampled them):

| Pre-set test | Breathing on their own (292 cases) | General anaesthesia (149) |
| --- | --- | --- |
| 90% range contained the reference (target at least 85%) | 73.3% (69.5 to 76.8): failed | 88.7% (85.5 to 91.4): passed |
| Width against a fixed-width range (whole interval below 1) | 0.66 (0.63 to 0.70): passed | 0.56: passed |
| Most-trusted half more accurate than the agreement rule | 1.90 vs 2.50: passed | 0.47 vs 1.36: passed |
| Network minus hybrid, per-patient error (whole interval below 0) | −0.66 (−0.85 to −0.46): passed | −0.87 (−1.09 to −0.78): passed |

In plain terms:

- The range does not keep its promise for people breathing on their own. It
  contained the true rate 73% of the time, not 90%. A fixed-width range missed
  too (81%), so these patients are harder overall, but the learned range is
  narrower and misses more. The end of each recording was worse (67.8%).
- The ranking still works: The readings the model trusts most were more
  accurate than those the old agreement rule picked, in every group.
- The network is still more accurate than the hybrid, for 216 of 292
  spontaneously breathing cases (median error 1.65 against 2.76) and 143 of
  149 ventilated ones (0.18 against 1.28).
- In the form device makers state accuracy, the network's root-mean-square error
  on spontaneous breathing was 3.77 breaths/min (3.28 to 4.24), above the 3
  breaths/min a cleared pulse oximeter states.

This failed a pre-set target. As the protocol fixed in advance, the range is
not refitted on these patients. The next step is range v2
([PROTOCOL_RANGE_V2.md](../benchmark/learned/PROTOCOL_RANGE_V2.md)): the same
scale with multipliers calibrated separately for each breathing mode, fitted on
these windows and tested on patients nobody has used, from MIMIC-III-Ext-PPG.

Patients, not cases (post hoc, 22 December 2026, not a test). The two patients
who also had a training case (VitalDB subjects 3131 and 4306; training cases 163
and 99) have 4 cases, all breathing on their own: 104 of 21,012 middle windows
(0.49%). Rescoring the saved test windows with the frozen models first
reproduced the pre-set result exactly, then pooled each patient's cases and
resampled patients, then dropped those two patients
([posthoc_test2_patients.py](../benchmark/learned/posthoc_test2_patients.py),
windows from run 49427772061,
[test2_patient_sensitivity.json](../benchmark/results/learned/test2_patient_sensitivity.json)).
For patients breathing on their own the range held 73.3% (69.6 to 76.9) by
patient and 73.5% (69.9 to 77.3) on the 277 patients with no training case;
every pre-set outcome kept its verdict in both groups and both segments. The
pre-set result above stays the primary one.

The v2 multipliers are fitted ([range_v2_calibration.json](../benchmark/results/learned/range_v2_calibration.json)).
For patients breathing on their own the 90% multiplier is 2.75, against 1.50 in
v1 and 1.65 under general anaesthesia, so their ranges are about 80% wider. A
split-half check inside these same windows (development evidence, not a test)
gave 93.3% coverage for spontaneous breathing and 89.8% under general anaesthesia. The
real test is still the fresh one. Full numbers:
[test2_summary.json](../benchmark/results/learned/test2_summary.json), case
list [test2_selection.json](../benchmark/results/learned/test2_selection.json).

## Fresh test on Auricle: 67 adults at rest

An interim fresh test ([PROTOCOL_AURICLE.md](../benchmark/learned/PROTOCOL_AURICLE.md)),
fixed before any of its data was downloaded: Auricle 1.0.1 (PhysioNet, open
access), finger PPG and a breathing belt, rest periods only. 103 of 107 sessions
were usable (4 lacked a signal): 67 people, 8,081 one-minute windows. The
reference is the belt, counted by two breath detectors that had to agree within
2 breaths/min; it is automatic, not annotated by people. Nobody here was
ventilated, so both ranges used their `spontaneous` settings.

| 90% level, 95% intervals over people | Range v2 (hybrid centre) | Range v3 (network centre) |
| --- | --- | --- |
| Contained the reference (target at least 85%) | 93.9% (90.8 to 96.5): passed | 87.6% (83.6 to 90.9): passed |
| Interval reaches 90% | passed | passed |
| Width test | wider than a fixed-width range (ratio 1.59): failed | narrower than v2 (ratio 0.45, 0.41 to 0.50): passed |
| Mean half-width | ±13.5 breaths/min | ±6.1 breaths/min |

Per-person error (median over people): network 1.93, hybrid 4.52 breaths/min.

In plain terms: v2 kept its promise but by being so wide that a one-size range
would have done better, so it fails the test fixed in advance. v3, centred on the
network, passed all three tests with ranges less than half as wide. This is one
open dataset of healthy and heart-failure adults at rest with an automatic belt
reference; the MIMIC-III-Ext-PPG test stays the main fresh test
([PROTOCOL_RANGE_V3.md](../benchmark/learned/PROTOCOL_RANGE_V3.md)), and
nothing was refitted. Full numbers:
[auricle_summary.json](../benchmark/results/learned/auricle_summary.json).

Review note (15 December 2026, added after an independent review; numbers
unchanged). "A one-size range would have done better" overstates it: the
fixed-width range calibrated on the second test was narrower (±8.5 against
±13.5 breaths/min) but held only 79.0%, below the 85% target. The width test
compares widths only, which is what v2 failed. Against that same fixed-width
range, v3 was narrower (±6.1) and held more often (87.6%). v3 sits a little
under its nominal level at every level checked: 76.8% at 80% (interval 71.3 to
81.7), 87.6% at 90% and 94.3% at 95%.

## Atrial fibrillation: the range does not hold

A test fixed before any data was downloaded
([PROTOCOL_AF.md](../benchmark/learned/PROTOCOL_AF.md)): MIMIC PERform AF
(Charlton et al., open), 20 minutes of bedside-monitor PPG and impedance
breathing for critically ill adults, 19 in atrial fibrillation and 16 not.
5 and 4 of them had no breathing signal, leaving 14 people in AF (3,461 windows)
and 12 not (2,287). Nothing was fitted. Ventilation is not recorded, so the
spontaneous-breathing range is primary.

| Range v3, 90% level, 95% intervals over people | In AF | Not in AF |
| --- | --- | --- |
| Contained the reference (target at least 85%) | 73.1% (56.8 to 88.2): failed | 91.5% (85.2 to 97.8) |
| Mean half-width | ±16.3 breaths/min | ±5.9 breaths/min |
| People covered at least 80% of the time (v3 / v4) | 57% / 64% | 83% / 92% |
| Per-person error, network / hybrid | 5.94 / 5.31 | 1.29 / 2.66 |

AF minus non-AF coverage: −18.4 points (−36.4 to −1.7), so the second test
(no worse by more than 10 points) also failed, and the whole interval is below
zero. The ranges did widen in AF, nearly threefold, but not enough. The
network's error was more than four times larger in AF, and in AF it lost its
edge over the hybrid.

In plain terms: when the heartbeat is irregular, BreathLens's breathing-rate
estimate gets much worse and its range does not widen enough to stay honest.
The groups also differ in more than heart rhythm (all are ICU patients, chosen
by the source study), and with 14 and 12 people the intervals are wide. A first
run kept no windows because the files write signal names with a trailing comma;
that reader fix ([#46](https://github.com/Kushrishi/breathlens/pull/46)) changed
no scoring. Full numbers:
[af_summary.json](../benchmark/results/learned/af_summary.json).

## ICU adults (MIMIC PERform): the network holds, the range does not

An interim fresh test, fixed before any data was downloaded
([PROTOCOL_PERFORM.md](../benchmark/learned/PROTOCOL_PERFORM.md)): the MIMIC
PERform training and testing sets (Charlton et al., open, ODbL 1.0), 10 minutes
of bedside-monitor PPG and impedance breathing for 100 critically ill adults
each, never used here before. Four recordings gave no usable window and one
duplicated another; none matched the AF set. That left 194 people (19,570
windows). Nothing was fitted. Ventilation is not recorded, so the
spontaneous-breathing range is primary.

| 194 ICU adults, 95% intervals over people | Result |
| --- | --- |
| Range v3 90% contained the reference (target at least 85%) | 79.8% (75.1 to 83.9): failed |
| Mean half-width | ±8.6 breaths/min |
| People covered at least 80% of the time (v3 / v4) | 71% / 74% |
| Per-person error, network minus hybrid | −0.94 (−1.19 to −0.68): network better, 142 of 194 people |
| Median per-person error, network / hybrid | 3.10 / 4.47 breaths/min |
| Network root-mean-square error (device form, bar 3) | 6.5 (5.8 to 7.3): above |

The network beat the hybrid again, on a fifth set of people. The range
under-covered even though it was wide: the whole interval sits below 85%, and
the ventilated-mode range, applied to all windows (breathing mode is not
recorded in this set), covered only 53%; that is not a test on ventilated
patients. Each set alone told the same story
(training adults 77.6%, testing adults 82.1%). In plain terms: in ICU patients
the estimate is still better than the simpler method, but its error is larger
than in any earlier test and the range does not widen enough to stay honest.
The reference is counted automatically from impedance breathing, which is
itself noisy in the ICU, so part of the error may be the reference's. No
published breathing-rate result on these sets was found, so there is no
comparator rank. The first run asked the wrong Zenodo record and downloaded
nothing; only the address changed
([PROTOCOL_PERFORM.md](../benchmark/learned/PROTOCOL_PERFORM.md)). Full numbers:
[perform_summary.json](../benchmark/results/learned/perform_summary.json).

## ICU adults (MIMIC-IV): a wider experimental range holds

Range v6 is v3 with wider ranges, fixed before the test
([PROTOCOL_RANGE_V6.md](../benchmark/learned/PROTOCOL_RANGE_V6.md)). On 171 ICU
adults (14,690 one-minute windows) it contained the reference 89.9% of the time
(86.8 to 92.5), meeting the 85% target. It did so by being wide: ±15.0
breaths/min on average, too wide to use. Range v3 held 83.4% (79.8 to 86.8) on
the same windows at ±11.6. The package still ships range v1.

Checked afterwards (1 January 2027): a range that uses no sensor does better here.
One range for everyone, 18.7 ± 8.2 breaths/min, set on the MIMIC PERform adults,
held 90.6% of the same windows at about half the width. Both sets come from the
same hospital. So v6's coverage here is not evidence that the pulse helps.

## Against using no sensor

Post hoc, 1 January 2027. Every comparison above is between two estimates that both
use the pulse. None asked whether either beats an answer that ignores it. This does,
with "always 16 breaths/min", the middle of the normal adult range (12 to 20). The
data had all been scored before, so this describes them and changes no verdict above.

Mean over people of each person's mean absolute error, and the difference from
always 16 with its 95% interval over people (negative is better):

| People | n | Always 16 | Network | Hybrid |
| --- | ---: | ---: | --- | --- |
| General anaesthesia, mid-operation | 149 | 2.11 | 0.64; −1.47 (−1.77 to −1.16), better | 1.96; −0.15 (−0.52 to +0.23), not separated |
| General anaesthesia, end of operation | 136 | 2.89 | 1.91; −0.98 (−1.34 to −0.63), better | 3.32; +0.43 (−0.03 to +0.86), not separated |
| Surgery, breathing on their own, middle | 272 | 4.24 | 2.96; −1.27 (−1.56 to −0.97), better | 3.71; −0.53 (−0.87 to −0.19), better |
| Surgery, breathing on their own, end | 252 | 3.85 | 3.27; −0.59 (−0.91 to −0.26), better | 4.30; +0.45 (+0.04 to +0.84), worse |
| Adults at rest (Auricle) | 67 | 3.10 | 2.74; −0.36 (−0.83 to +0.10), not separated | 4.78; +1.68 (+0.96 to +2.36), worse |
| ICU adults (MIMIC PERform) | 194 | 4.61 | 4.23; −0.37 (−0.76 to +0.00), not separated | 5.17; +0.56 (+0.13 to +0.98), worse |
| ICU adults (MIMIC-IV) | 171 | 4.45 | 4.65; +0.20 (−0.15 to +0.55), not separated | 5.76; +1.31 (+0.97 to +1.66), worse |
| ICU, atrial fibrillation | 14 | 6.04 | 6.92; +0.89 (+0.41 to +1.30), worse | 5.78; −0.26 (−1.04 to +0.45), not separated |
| ICU, no atrial fibrillation | 12 | 3.24 | 2.02; −1.23 (−2.35 to −0.36), better | 3.02; −0.23 (−1.23 to +0.60), not separated |
| CapnoBase, 64 s (chose the method) | 42 | 6.05 | not saved | 1.65; −4.40 (−5.76 to −3.19), better |
| BIDMC, 64 s | 53 | 2.60 | not saved | 2.63; +0.03 (−0.67 to +0.75), not separated |
| VitalDB, 64 s | 35 | 3.26 | not saved | 2.20; −1.06 (−1.99 to −0.13), better |

In plain terms: the network is better than a fixed guess in surgery, where most
of its training data came from, and in the 12 ICU patients without atrial
fibrillation. For adults at rest and in the two large ICU sets it is not shown to
be better, and in atrial fibrillation it is worse. The hybrid, which is the reading
the package and the phone page give, is worse than the guess at rest and in both
large ICU sets.

- Against the usual rate of the other people in the same set, which a new site would
  not know in advance, the network is also worse on MIMIC-IV.
- A constant says nothing about who breathes fast, so a tie in average error does not
  make the two equally useful. But the network also misses most fast breathing (see
  [Limits](#limits)).
- This is a limit of these estimates, not proof that the pulse holds no breathing
  information in the ICU. On a different ICU collection, a 2026 benchmark
  ([arXiv 2603.21832](https://arxiv.org/abs/2603.21832)) reports 2.97 breaths/min for
  its best network against 5.34 for always answering the median.
- Not included: the first 93-patient test and the wrist sets, whose per-window files
  were not available for this check.

Script: [posthoc_no_sensor.py](../benchmark/learned/posthoc_no_sensor.py). Full numbers:
[posthoc_no_sensor.json](../benchmark/results/learned/posthoc_no_sensor.json).

## When there is no breathing signal

Development data, 1 January 2027. Real pulses from BIDMC (53 people, 424 minutes) had
their beats put in a random order, three times each. The beats stay real but their
breathing pattern is gone. This stands in for a missing breathing signal; it is not a
recording of someone who stopped breathing.

| | Beats in order | Beats shuffled |
| --- | ---: | ---: |
| Reading given | 100% | 100% |
| Typical 90% range | ±3.0 | ±4.8 |
| Six rates marked as agreeing | 40% | 17% |
| Range held the reference | 92.3% (87.4 to 96.0) | 77.0% (70.0 to 83.4) |

The shuffled readings look ordinary: the median is 17.2 breaths/min and 73% fall
between 12 and 20. The range widens, but not enough to warn anyone. So BreathLens
cannot tell that breathing has stopped, and must not be used for that.

A repair was tried and dropped: say "no breathing rhythm found" when a minute's rhythm
is no stronger than that of its own shuffled beats. It failed all three rules set before
it was run. Only 66% of real minutes passed (70% needed), failed minutes were 1.6 times
as often wrong (2 needed), and it made the range width worse at spotting large errors
(AUROC 0.83 against 0.93).

Script: [posthoc_no_breathing.py](../benchmark/learned/posthoc_no_breathing.py). Full
numbers: [posthoc_no_breathing.json](../benchmark/results/learned/posthoc_no_breathing.json).

## Wrist PPG (WESAD): ranked against published networks

A fresh test, fixed before WESAD was downloaded
([PROTOCOL_WESAD.md](../benchmark/learned/PROTOCOL_WESAD.md)): 15 young adults,
about 1.5 to 2 hours each, wrist PPG from a consumer wearable (Empatica E4) and a
chest respiration belt, while they sat, stood, read, gave a talk and did mental
arithmetic (Schmidt et al., ICMI 2018; scientific, non-commercial use). BreathLens
had never used WESAD or any wrist PPG. Nothing was fitted. All 15 people were
scored (23,222 windows).

| 15 people, 95% intervals over people | Result |
| --- | --- |
| Network per-person error, mean | 2.88 breaths/min (2.52 to 3.35) |
| Rank among 7 published results on WESAD | 5th of 8 |
| Range v3 90% contained the reference (target at least 85%) | 91.8% (86.5 to 95.9): passed |
| Mean half-width | ±9.9 breaths/min |
| People covered at least 80% of the time (v3 / v4) | 93% / 93% |
| Per-person error, network minus hybrid | −1.19 (−1.44 to −0.95): network better for all 15 |

Published networks on WESAD, per-person mean absolute error, all trained on
WESAD: RRWaveNet with transfer from BIDMC 1.52 and RRWaveNet 1.92, RespWatch 2.26
and Bian et al. 2.45 (64-second windows; Osathitporn et al. 2023); Kazemi et al.'s
transfer model 3.09, RRWaveNet as reproduced by them 3.38 and a multi-scale CNN
3.46 (32-second windows; Kazemi et al. 2025). By the rule fixed in advance,
BreathLens is worse than the four 64-second results, better than the last two,
and not separated from Kazemi et al.'s 3.09.

In plain terms: networks trained on WESAD people are about 1 breath/min more
accurate than BreathLens, which has never seen wrist PPG. The range held on the
wrist, but only by being wide. The comparison is the same data and metric, not
the same windows: the published methods used their own reference and windows,
and this test keeps only minutes where two breath detectors agree. Full numbers:
[wesad_summary.json](../benchmark/results/learned/wesad_summary.json).

## Narrowing the wrist range: the fix failed on PPG-DaLiA

Range v3 held on WESAD but at ±9.9 breaths/min. A narrower wrist range was
built on WESAD only, with targets fixed before any work
([PROTOCOL_RANGE_WRIST.md](../benchmark/learned/PROTOCOL_RANGE_WRIST.md)): keep
coverage at least 85% and be clearly narrower than v3 (upper end of the width
ratio interval below 0.90). Of two candidates, a quality model refitted on WESAD
won on WESAD (88.2% at ±7.3), was frozen with its file hash recorded, and was
then tested once on PPG-DaLiA (Reiss et al., Sensors 2019; CC BY 4.0): 15
adults, about 2.5 hours each of daily life (sitting, stairs, cycling, driving,
lunch, walking, work) with an Empatica E4 on the wrist and a chest belt. Neither
BreathLens nor the new range had seen it. All 15 people were scored (25,748
windows).

| 15 people, 95% intervals over people | All windows (primary) | Seated windows only |
| --- | --- | --- |
| New wrist range contained the reference (target at least 85%) | 59.9% (54.0 to 65.2): failed | 80.7% (73.3 to 87.6) |
| Range v3 contained the reference | 85.9% (82.6 to 88.7) | 86.4% (77.9 to 93.5) |
| Mean half-width, new / v3 | ±5.4 / ±12.7 | ±5.2 / ±6.9 |
| Network per-person error, mean | 5.78 breaths/min (4.83 to 7.01) | 3.16 (2.52 to 3.85) |
| Network minus hybrid | −0.56 (−0.89 to −0.24), 13 of 15 better | −1.73 (−2.24 to −1.22), 14 of 15 |

The new range was narrower, as planned, but it failed the coverage target by a
wide margin: what it learned about signal quality on 15 mostly seated lab
people did not carry over to people moving through a normal day. It is not
used. Range v3 passed on PPG-DaLiA too, but only at ±12.7 breaths/min across all
activities. Wide is the honest answer on the wrist for now.

Published results on PPG-DaLiA (per-person mean absolute error, 32-second
windows, all trained on PPG-DaLiA; Kazemi et al. 2025): Kazemi et al. 2.29,
multi-scale CNN 2.68, CNN 2.94, RRWaveNet 3.12, Smart Fusion 3.68, CycleGAN 4.65,
A-P Synthetise 8.20. Over all windows BreathLens ranks 7th of 8: worse than six,
better than only A-P Synthetise. Limited to seated minutes it reaches 3.16, but
that is not the published task and gives no fair rank. As on WESAD, the same
data and metric, not the same windows or reference. Full numbers:
[dalia_summary.json](../benchmark/results/learned/dalia_summary.json).

## Published comparables: none found for the range

No published method that we found gives a PPG breathing-rate range and reports
how often it contains the reference rate, so the range has no head-to-head
ranking. Search on 16 December 2026 (web search; PubMed Central and arXiv pages
read): "photoplethysmography respiratory rate prediction interval uncertainty
coverage conformal", "PPG respiratory rate estimation uncertainty
quantification Bayesian deep learning confidence interval", and "respiratory
rate estimation uncertainty PPG probabilistic calibration". Closest work found:

* Rathore et al. 2023, Sensors 23(3):1599, doi 10.3390/s23031599: breathing
  rate with Monte Carlo dropout uncertainty, used to reject windows (3.7%
  rejected, error 8% lower). Inputs are ECG and accelerometer signals, not
  PPG, and no coverage is reported.
* Aaron et al. 2026 preprint, doi 10.20944/preprints202611.1249.v1: a
  confidence score for PPG breathing rate, scored by ranking, not coverage.
* Bench et al. 2026, Machine Learning: Health 2(1):015011, doi
  10.1088/3049-477X/ae4c8e, and Bench et al. arXiv 2505.11412: interval
  coverage for PPG blood pressure, not breathing rate.
* arXiv 2612.08719: person-based conformal intervals for wrist-PPG heart rate,
  the nearest method, on a different quantity.

The accuracy of the centre value is ranked against published methods in
[benchmark.md](benchmark.md). If a breathing-rate interval with reported
coverage appears, it is added here and ranked on the same data.

## Limits

- Coverage is an average over windows, not a promise for each patient. On the
  second test (post hoc, [test2_posthoc.json](../benchmark/results/learned/test2_posthoc.json)),
  the shipped 90% range covered a median general-anaesthesia case (assumed
  ventilated) 94% of the time, but 22% of general-anaesthesia and 57% of
  spontaneously breathing cases were covered less than 80% of the time.
- The 90% range covered only 73% for patients breathing on their own (second
  test above).
- The range does not hold in atrial fibrillation: 73.1% coverage in AF against
  91.5% without (section above). Do not use it for people with an irregular
  heart rhythm.
- Training data are mostly anaesthetised hospital patients, and CapnoBase
  includes children. The held-out tests are adults, so children are untested.
- On wrist PPG the range is too wide to act on: range v3 held on WESAD (±9.9
  breaths/min) and PPG-DaLiA (±12.7), and a narrower wrist range built on WESAD
  failed its fresh test (59.9% against 85%). Both open wrist sets with a breathing
  reference are now spent, so wrist range work is parked as a stated limit, not
  continued. It reopens only with an unseen wrist dataset and a new method.
- The network reads abnormal breathing rates as closer to normal: on development
  data its median error was −8.3 breaths/min when the reference rate was 21 to
  24, −12.2 at 25 or more and +6.3 at 8 or less, so fast and slow breathing are
  under-reported; whether the pulse signal or the reference is at fault was not
  separated ([range_width_ceiling.json](../benchmark/results/learned/range_width_ceiling.json),
  VitalDB Test 2 calibration cases breathing on their own).
- It cannot tell that breathing has stopped: it gives an ordinary-looking reading when
  the breathing pattern is removed ([above](#when-there-is-no-breathing-signal)).
- Each heartbeat gives one sample of breathing, so breathing faster than half the pulse
  rate cannot be seen and reads falsely low. In made-up signals at a pulse of 60 a
  minute, breathing at 36 a minute read as 24, with a range of 23 to 25.
- A research output, not a clinical alarm limit.
- Against an established quality index (withhold a reading when the modulation
  estimates disagree by an SD above 4 breaths/min, after Karlen et al. 2013),
  withholding the same share of windows by the learned scale kept readings with
  a lower error (ventilated 1.75 vs 2.25, spontaneous 3.27 vs 3.40 breaths/min;
  post hoc, second test). Bland-Altman limits of the network against
  capnography were −4.3 to +3.8 (ventilated) and −9.0 to +7.0 (spontaneous)
  breaths/min over windows.

## A neural network that reads the signals directly

The hybrid estimate is a median of six hand-built methods. BreathLens now also
runs a small convolutional network on the same three breathing signals of each
minute and shows its estimate beside the others.

- Design: Ten convolution layers and two dense layers (about 800,000
  weights). It outputs a probability for every rate from 4 to 60 breaths/min in
  half-breath steps, and the estimate is the average of that distribution. Three
  copies trained with different seeds are averaged.
- Training: The same 486 recordings as the range model. Half of each batch
  is slowed down by a random factor of 1 to 1.5, with the rate label divided to
  match, so the network sees many more breathing rates than the data contains.
- Shipped as 4.4 MB of half-precision weights run with NumPy (about 80 ms per
  minute of signal). Its estimates differ from the trained PyTorch model by at
  most 0.007 breaths/min.

Result on the 93 unseen patients (pre-set test: the paired difference in
per-patient error, with its whole 95% interval below zero):

| | Network | Hybrid median |
| --- | ---: | ---: |
| Median per-patient error (breaths/min), first test, nearly all ventilated | 0.19 | 1.60 |
| Second test, 149 ventilated | 0.18 | 1.28 |
| Second test, 292 cases breathing on their own | 1.65 | 2.76 |
| Patients where it was more accurate | 90 of 93 | 3 of 93 |

Paired difference −1.13 breaths/min (95% CI −1.40 to −0.89): passed. Before the
test, with each training dataset held out in turn (one seed), it was also better
on CapnoBase (0.25 against 0.53), on BIDMC (0.50 against 1.91, the dataset of
spontaneously breathing ICU patients) and on the VitalDB development cases.
[Result file](../benchmark/results/learned/neural_vitaldb_test_w60.json).

Checks added after the result, because 0.19 looked too good: most test patients
were on a ventilator with a steady rate between 10 and 18. Guessing a constant 12
or 14 for everyone gives a median error of 2.0, so the network is not winning
by guessing the usual setting. On the 2,890 windows with a less common rate
(below 11 or above 16) its mean error was 1.14 against 3.32 for the hybrid.

What this does not show: accuracy for awake, moving or spontaneously breathing
people outside hospital (BIDMC is the only such data here, and only in the
held-out-dataset check), or on phone-camera signals. The learned range is still
centred on the hybrid median; a range for the network's estimate needs its own
calibration and test.


## Reproduce

```sh
python -m pip install . scikit-learn==1.10.0 vitaldb==1.7.2 torch
python benchmark/learned/extract.py capnobase /data/capnobase out/w60_capnobase.npz --window 60
python benchmark/learned/extract.py bidmc /data/bidmc/bidmc_csv out/w60_bidmc.npz --window 60
python benchmark/learned/extract.py vitaldb /data/vitaldb/dev out/w60_vdbdev.npz --window 60 \
    --selection benchmark/learned/vitaldb_dev_selection.json --segments 1800,3600,5400 --step 6
python benchmark/learned/confidence.py train out             # rewrites the shipped model
python benchmark/learned/confidence.py lodo out
python benchmark/learned/extract.py vitaldb /data/vitaldb/test out/w60_vdbtest.npz --window 60 \
    --selection benchmark/learned/vitaldb_test_selection.json --segments 3600
python benchmark/learned/confidence.py test out/w60_vdbtest.npz
python benchmark/learned/neural.py lodo out
python benchmark/learned/neural.py train out --out net.pt
python benchmark/learned/neural.py test out/w60_vdbtest.npz --model net.pt
python benchmark/learned/neural.py export out --model net.pt --out src/breathlens_modulation/assets/neural_rate.npz
```

VitalDB files come from the PhysioNet open-data bucket and are checked against
its SHA256SUMS.txt (see [benchmark/README.md](../benchmark/README.md)).
