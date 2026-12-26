# Results

The results in full, as listed in the README until 26 December 2026. The README keeps the short version. Every result with its limits is also in the [trust report](../trust/README.md).

## Benchmark

On three public datasets with an independent breathing reference, the hybrid estimator's median error per recording on 64-second windows was:

| Dataset | Recordings | Median error (breaths/min) | Role |
| --- | ---: | ---: | --- |
| CapnoBase | 42 | 0.51 | Used to choose the method |
| BIDMC | 53 | 1.83 | Seen before the method was fixed |
| VitalDB (surgical) | 35 | 1.88 | Held out, opened after the method was fixed |

It gave an estimate in every window. For context, Pimentel et al. (IEEE TBME 2017) report 1.9 and 2.7 breaths/min on CapnoBase and BIDMC for their own autoregressive method with a quality index. They processed the reference differently, so this is a rough comparison, not a head-to-head one. On BIDMC the hybrid was not better than BreathLens's default estimator, and on CapnoBase it tied a reimplementation of Pimentel et al.'s autoregressive method (0.51 each), so it does not beat that method there. Against published networks trained on BIDMC, the hybrid ranks last of six, and BreathLens's own network, never trained on BIDMC, ranks first by mean per-patient error (1.23 against 1.66 breaths/min for RRWaveNet), with limits listed in the [benchmark](benchmark.md).

In the form cleared pulse oximeters state accuracy, the held-out root-mean-square error was 2.74 breaths/min (95% interval 2.22 to 3.31), with a mean error of −0.25. A cleared hospital device states 3 and 1, so meeting that figure is not yet shown ([details](benchmark.md#against-a-cleared-devices-accuracy-figures)).

Paired comparisons, all methods, and limits: [docs/benchmark.md](benchmark.md). This is a research benchmark, not a clinical validation.

## Learned components, tested on 93 new patients

Two learned parts were tested once, on 93 VitalDB surgical patients that no model had seen. The protocol was committed before the data was downloaded ([details](learned.md)).

- Every hybrid reading gets a 90% range from a small tree model that reads 30 signal-quality measures of each minute. The ranges contained the reference 87.2% of the time (95% interval 82.6 to 91.2) and were narrower on average than a fixed-width range (±3.3 against ±5.8 breaths/min), which covered more often (90.6%). After the test, the learned 95% range covered more often than the fixed 90% range (94.8% against 90.6%) and was still about a fifth narrower (±4.5 against ±5.8). On a second test of 292 cases (279 patients) breathing on their own they held only 73.3% of the time. That failed the pre-set target of 85%, so the range is not reliable for spontaneous breathing yet. A new range centred on the neural network's estimate ([range v3](../benchmark/learned/PROTOCOL_RANGE_V3.md)) then passed all its pre-set tests on 67 adults at rest from an open dataset BreathLens had not used before (Auricle): it held 87.6% of the time (83.6 to 90.9), a little under its 90% target, with ranges less than half as wide as range v2. That is an interim test with an automatic belt reference; the main test, on MIMIC-III-Ext-PPG, is still to come, and the package still ships range v1. On 194 ICU adults from another open set (MIMIC PERform) it held only 79.8% of the time (75.1 to 83.9), failing the same 85% target, though the network again beat the hybrid ([details](learned.md)). On wrist PPG from 15 people in WESAD, which it had never seen, the range held (91.8%) but was wide, and the network ranked 5th of 8 against published networks that were trained on WESAD ([details](learned.md)). A narrower wrist range built on WESAD then failed its one fresh test on PPG-DaLiA (59.9% against the 85% target), and on that daily-life data the network ranked 7th of 8. The half of readings it trusted most had half the error of those picked by the old agreement rule (0.68 against 1.47 breaths/min). It does not carry over to simulated phone-camera signals. Only readings with a consistent reference were scored: 93% to 99% of one-minute windows in ventilated surgical patients, but 25% to 58% in every other set (VitalDB breathing on their own 51%, Auricle 25%, PERform AF 58%, PERform adults 56%, MIMIC-IV 47%), so coverage figures describe the clearer readings.
- A small convolutional network estimates the rate from the three breathing signals directly. Its accuracy depends on how the patient breathes. Median per-patient error, network against hybrid: 0.18 against 1.28 for 149 cases under general anaesthesia (assumed ventilated; ventilation is not recorded) and 1.65 against 2.76 for 292 cases (279 patients) breathing on their own (second held-out test). It was more accurate for 143 of 149 and 216 of 292 cases. The first test's 0.19 against 1.60 (93 patients) was mostly ventilated patients. At abnormal rates the network's estimate is pulled toward normal (median error −8 to −12 breaths/min at 21 or more on development data), so it under-reports fast breathing ([details](learned.md#limits)).
