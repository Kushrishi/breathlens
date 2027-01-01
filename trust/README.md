# How far to trust BreathLens

**Can a fingertip pulse sensor measure breathing rate and show its work?**

Each result below says what was measured, the number, how uncertain it is, what data it was checked on and what it does not show. Every number is read from the result file that produced it by [`check.py`](check.py), which runs with the tests, so this page cannot drift from the results. Machine-readable version: [`report.json`](report.json). The same format is used in all of Kush Rishi's projects: [kushrishi.com/trust](https://kushrishi.com/trust).

| Question | Answer | Checked on |
| --- | --- | --- |
| [How close is it to a breathing reference on unseen surgical patients?](#held-out-error) | Reported, no pass mark | Level 4, independent data |
| [Does it reach the accuracy a cleared pulse oximeter states?](#device-figures) | Inconclusive (criterion set afterwards) | Level 3, held-out or reused data |
| [How close is it on intensive-care patients?](#bidmc-error) | Reported, no pass mark | Level 2, development data |
| [Is the hybrid estimator better than the default one?](#hybrid-vs-default) | Inconclusive | Level 3, held-out or reused data |
| [Does each reading's 90% range contain the reference rate about 90% of the time on unseen patients?](#reading-range-coverage) | Criterion met | Level 3, held-out or reused data |
| [Is the neural network's estimate more accurate than the hybrid on unseen patients?](#neural-error) | Criterion met | Level 3, held-out or reused data |
| [Does the 90% range hold for patients breathing on their own?](#range-spontaneous) | Criterion not met | Level 3, held-out or reused data |
| [Does a range centred on the network hold for adults breathing on their own?](#range-v3-fresh) | Criterion met | Level 4, independent data |
| [Is the network still more accurate for patients breathing on their own?](#neural-spontaneous) | Criterion met | Level 3, held-out or reused data |
| [Does the range still hold when the heart rhythm is irregular (atrial fibrillation)?](#range-af) | Criterion not met | Level 4, independent data |
| [How does the network rank against published networks on intensive-care patients?](#bidmc-network-rank) | Reported, no pass mark | Level 2, development data |
| [Does the range hold in critically ill adults on bedside monitors?](#range-icu) | Criterion not met | Level 4, independent data |
| [Does an experimental wider range (v6) hold in ICU adults breathing on their own?](#range-v6-icu) | Criterion met | Level 3, held-out or reused data |
| [Is the network more accurate than the simpler hybrid in ICU adults?](#network-icu) | Criterion met | Level 4, independent data |
| [How does the network rank on wrist PPG against published networks?](#network-wesad-rank) | Reported, no pass mark | Level 4, independent data |
| [Is the network better than using no sensor in ICU adults?](#no-sensor-icu) | Criterion not met (criterion set afterwards) | Level 3, held-out or reused data |
| [Does it notice when there is no breathing signal?](#no-breathing-signal) | Criterion not met (criterion set afterwards) | Level 2, development data |
| [Does the range hold on wrist PPG from a wearable?](#range-wrist) | Criterion met | Level 4, independent data |
| [Does a narrower wrist range, built on WESAD, hold on new wrist data?](#range-wrist-dalia) | Criterion not met | Level 4, independent data |
| [How does the network rank on daily-life wrist PPG against published networks?](#network-dalia-rank) | Reported, no pass mark | Level 4, independent data |

**Next check:** Range v3, experimental range v6 and v4 and device-form accuracy on new MIMIC-III-Ext-PPG patients, tests fixed in advance in the MIMIC protocol, and a 40-session real-phone test of the camera page.

<a id="held-out-error"></a>

## How close is it to a breathing reference on unseen surgical patients?

**Reported, no pass mark.** Within about 2 breaths per minute for a typical recording, on a dataset opened only after the method was fixed.

| | |
| --- | --- |
| Number | 1.88 breaths/min: median, across recordings, of each recording's mean absolute error on 64-second windows (hybrid estimator) |
| Uncertainty | Middle half of recordings: 1.20 to 2.63 breaths/min (interquartile range of per-recording errors) |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): VitalDB, 35 surgical recordings with a capnography breathing reference. Plan fixed before the result was seen. |
| Does not show | Anaesthetized adults lying still; not people moving, children or phone cameras. A typical error, not a range for any single reading. A research benchmark, not a clinical validation. |
| Details | [docs/benchmark.md](../docs/benchmark.md) |

<a id="device-figures"></a>

## Does it reach the accuracy a cleared pulse oximeter states?

**Inconclusive (criterion set afterwards).** Close, but not shown. On unseen surgical patients its root-mean-square error was 2.74 breaths/min, under the 3 breaths/min a cleared device states, but the interval reaches 3.31.

| | |
| --- | --- |
| Number | 2.74 breaths/min: root-mean-square error over all 64-second windows with a reference of 4 to 70 breaths/min (hybrid estimator), the form used in device clearances such as Masimo RRp (FDA K193242) |
| Uncertainty | 95% interval: 2.22 to 3.31 breaths/min (bootstrap over recordings, 4,000 resamples) |
| Checked on | Level 3 of 5, held-out or reused data (real data kept aside until the method was fixed, or data an earlier test had already examined): VitalDB, 35 surgical recordings with a capnography reference, opened after the method was fixed. Plan not fixed in advance. |
| Does not show | The device figure comes from the maker's own testing on its own subjects; this compares numbers, not devices. This way of scoring was chosen after the held-out errors were known. 35 recordings; more would narrow the interval. A retest on MIMIC-III-Ext-PPG, for the network and the hybrid, is fixed in advance in the MIMIC protocol. |
| Details | [docs/benchmark.md](../docs/benchmark.md) |

<a id="bidmc-error"></a>

## How close is it on intensive-care patients?

**Reported, no pass mark.** About as close as on surgical patients. These recordings had been used to score earlier estimators, so they are not fully unseen.

| | |
| --- | --- |
| Number | 1.83 breaths/min: median, across recordings, of each recording's mean absolute error on 64-second windows (hybrid estimator) |
| Uncertainty | Middle half of recordings: 1.05 to 3.80 breaths/min (interquartile range of per-recording errors) |
| Checked on | Level 2 of 5, development data (real data used while building or tuning the method): BIDMC, 53 intensive-care recordings with breaths marked by two annotators. Plan fixed before the result was seen. |
| Does not show | Always answering 16 breaths/min does about as well on these recordings (mean error 2.60 against 2.63). Other estimators were scored on these recordings before the hybrid was defined, so this is not a clean test. The hybrid ranks last of six on BIDMC against published trained networks and BreathLens's own network (RRWaveNet 1.66, network 1.23, hybrid 2.63, mean per patient). |
| Details | [docs/benchmark.md](../docs/benchmark.md) |

<a id="hybrid-vs-default"></a>

## Is the hybrid estimator better than the default one?

**Inconclusive.** Not established. On the held-out surgical data the hybrid was slightly better in 22 of 35 recordings, but the interval includes no difference, and on BIDMC it was not better.

| | |
| --- | --- |
| Number | −0.11 breaths/min: median per-recording difference in error, hybrid minus default |
| Uncertainty | 95% interval: −0.99 to 0.08 breaths/min (percentile bootstrap over recordings, 5,000 resamples) |
| Checked on | Level 3 of 5, held-out or reused data (real data kept aside until the method was fixed, or data an earlier test had already examined): VitalDB, the same 35 surgical recordings. Plan fixed before the result was seen. |
| Does not show | 35 recordings cannot rule out a difference of up to about 1 breath per minute. Not retested: the network estimate had a lower error than both on every test since, so the network replaces this comparison. |
| Details | [docs/benchmark.md](../docs/benchmark.md) |

<a id="reading-range-coverage"></a>

## Does each reading's 90% range contain the reference rate about 90% of the time on unseen patients?

**Criterion met.** Close to it on surgical patients, mostly under general anaesthesia: 87.2% on 93 patients no model had seen (88.7% on 149 more), with ranges narrower than a fixed-width range (±3.3 against ±5.8 breaths/min), which covered more often (90.6%). Not for patients breathing on their own (73%).

| | |
| --- | --- |
| Number | 87.2 %: share of one-minute windows whose learned 90% range contained the capnography reference |
| Uncertainty | 95% interval: 82.6 to 91.2 % (percentile bootstrap over patients, 2,000 draws) |
| Checked on | Level 3 of 5, held-out or reused data (real data kept aside until the method was fixed, or data an earlier test had already examined): VitalDB, 93 surgical patients (IDs 3001 to 3106) kept aside until the model and protocol were committed; other VitalDB patients were used in development. Plan fixed before the result was seen. |
| Does not show | This is range v1, the range the package ships. Average over windows; some patients' ranges miss more often. Only 73% for patients breathing on their own (second test). Does not hold on simulated phone-camera signals (81% and 72%). Anaesthetized adults in hospital. |
| Details | [docs/learned.md](../docs/learned.md) |

<a id="neural-error"></a>

## Is the neural network's estimate more accurate than the hybrid on unseen patients?

**Criterion met.** Yes, on these mostly ventilated patients: a typical error of 0.19 breaths per minute against 1.60, better for 90 of 93. For patients breathing on their own the gap is smaller: 1.65 against 2.76 (second test).

| | |
| --- | --- |
| Number | −1.13 breaths/min: median over patients of (network minus hybrid) mean absolute error, 60-second windows |
| Uncertainty | 95% interval: −1.40 to −0.89 breaths/min (percentile bootstrap over patients, 5,000 draws) |
| Checked on | Level 3 of 5, held-out or reused data (real data kept aside until the method was fixed, or data an earlier test had already examined): the same 93 VitalDB patients, opened once after the network design was committed; other VitalDB patients were used in development. Plan fixed before the result was seen. |
| Does not show | Most test patients were under general anaesthesia, so probably ventilated with a steady rate (ventilation assumed from the anaesthesia type). Smaller gain for patients breathing on their own (1.65 against 2.76). No range is calibrated for the network's estimate yet. |
| Details | [docs/learned.md](../docs/learned.md) |

<a id="range-spontaneous"></a>

## Does the 90% range hold for patients breathing on their own?

**Criterion not met.** No. On 292 unseen cases (279 patients) under spinal anaesthesia or sedation it contained the reference rate 73% of the time. That failed the pre-set target of 85%.

| | |
| --- | --- |
| Number | 73.3 %: share of one-minute windows whose learned 90% range contained the capnography reference, middle segment |
| Uncertainty | 95% interval: 69.5 to 76.8 % (percentile bootstrap over patients, 2,000 draws) |
| Checked on | Level 3 of 5, held-out or reused data (real data kept aside until the method was fixed, or data an earlier test had already examined): VitalDB, 292 spinal or sedation cases never used before (second held-out test, IDs outside 1 to 201 and 3001 to 3106). Plan fixed before the result was seen. |
| Does not show | A fixed-width range also under-covered here (81%). Not refitted on these patients. Next: range v3, centred on the network, passed on 67 Auricle adults (interim); main test MIMIC-III-Ext-PPG. Only 51% of one-minute windows had a consistent reference and were scored, against 93% to 99% in surgical patients under general anaesthesia. 292 cases from 279 patients; 2 of the 427 patients in the second test also had a case used in training. |
| Details | [docs/learned.md](../docs/learned.md) |

<a id="range-v3-fresh"></a>

## Does a range centred on the network hold for adults breathing on their own?

**Criterion met.** Yes, on one open dataset. Range v3 contained the belt-counted rate 87.6% of the time for 67 adults at rest, passing the pre-set target of 85%, with ranges less than half as wide as v2.

| | |
| --- | --- |
| Number | 87.6 %: share of one-minute rest windows whose range v3 90% range contained the respiratory-belt reference |
| Uncertainty | 95% interval: 83.6 to 90.9 % (percentile bootstrap over people, 2,000 draws) |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): Auricle 1.0.1 (PhysioNet, open access): 67 adults, healthy or with heart failure, rest periods, finger PPG. Plan fixed before the result was seen. |
| Does not show | The network itself was not shown to be more accurate here than always answering 16 breaths/min (checked afterwards). Reference counted automatically from a breathing belt, not annotated by people. Adults sitting at rest in a lab; not moving, children or phone cameras. Interim test; the planned main test is MIMIC-III-Ext-PPG. Does not hold in atrial fibrillation (see range-af). Range v3 is a research range, not in the package (which ships v1). Only 25% of one-minute windows had a consistent reference and were scored, against 93% to 99% in surgical patients under general anaesthesia. |
| Details | [docs/learned.md](../docs/learned.md) |

<a id="neural-spontaneous"></a>

## Is the network still more accurate for patients breathing on their own?

**Criterion met.** Yes: a typical error of 1.65 breaths per minute against 2.76 for the hybrid, better for 216 of 292 unseen cases.

| | |
| --- | --- |
| Number | −0.66 breaths/min: median over patients of (network minus hybrid) mean absolute error, 60-second windows, middle segment |
| Uncertainty | 95% interval: −0.85 to −0.46 breaths/min (percentile bootstrap over patients, 5,000 draws) |
| Checked on | Level 3 of 5, held-out or reused data (real data kept aside until the method was fixed, or data an earlier test had already examined): VitalDB, 292 spinal or sedation cases never used before (second held-out test). Plan fixed before the result was seen. |
| Does not show | Root-mean-square error 3.77 breaths/min, above the 3 a cleared device states. Patients in hospital, not awake people at home. |
| Details | [docs/learned.md](../docs/learned.md) |

<a id="range-af"></a>

## Does the range still hold when the heart rhythm is irregular (atrial fibrillation)?

**Criterion not met.** No. Range v3 contained the reference 73.1% of the time for 14 ICU patients in atrial fibrillation, below the pre-set 85%, against 91.5% for 12 patients without it.

| | |
| --- | --- |
| Number | 73.1 %: share of one-minute windows whose range v3 90% range contained the impedance-counted rate, patients in AF |
| Uncertainty | 95% interval: 56.8 to 88.2 % (percentile bootstrap over patients, 4,000 draws) |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): MIMIC PERform AF (open): 14 ICU patients in AF and 12 not, bedside-monitor PPG and impedance breathing. Plan fixed before the result was seen. |
| Does not show | Groups differ in more than heart rhythm; all are ICU patients. Reference counted automatically from impedance breathing. 14 and 12 patients; wide intervals. Only 58% of one-minute windows had a consistent reference and were scored, against 93% to 99% in surgical patients under general anaesthesia. |
| Details | [docs/learned.md](../docs/learned.md) |

<a id="bidmc-network-rank"></a>

## How does the network rank against published networks on intensive-care patients?

**Reported, no pass mark.** First of six on BIDMC by mean per-patient error, without ever training on BIDMC: 1.23 breaths/min against 1.66 for RRWaveNet, the best published network, which was trained on other BIDMC patients and dropped low-quality windows. Not a fresh test: an earlier version of this hold-out shaped the network's design.

| | |
| --- | --- |
| Number | 1.23 breaths/min: mean, across patients, of each patient's mean absolute error on 60-second windows, network trained on CapnoBase and VitalDB only |
| Uncertainty | None given: The published rows give a mean and SD per patient, not an interval; the SD here is 1.58 breaths/min. |
| Checked on | Level 2 of 5, development data (real data used while building or tuning the method): BIDMC, 53 intensive-care recordings, 7,143 windows, all kept; BIDMC never used in training. Plan fixed before the result was seen. |
| Does not show | Development evidence: a single-seed version of this hold-out was used to fix the network design. 60-second windows against the published 64-second rows. The published networks kept only windows with a quality index of 0.9 or more; this run kept all. Its SD (1.58) is wider than RRWaveNet's (1.01): a few patients carry large errors. |
| Details | [docs/benchmark.md](../docs/benchmark.md) |

<a id="range-icu"></a>

## Does the range hold in critically ill adults on bedside monitors?

**Criterion not met.** No. Range v3 contained the reference 79.8% of the time for 194 ICU adults, below the pre-set 85%.

| | |
| --- | --- |
| Number | 79.8 %: share of one-minute windows whose range v3 90% range contained the impedance-counted rate |
| Uncertainty | 95% interval: 75.1 to 83.9 % (percentile bootstrap over people, 4,000 draws) |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): MIMIC PERform training and testing sets (open): 194 ICU adults, bedside-monitor PPG and impedance breathing. Plan fixed before the result was seen. |
| Does not show | Reference counted automatically from impedance breathing, noisy in the ICU. Ventilation not recorded; spontaneous-breathing range used. 10 minutes per person. Range v3 is a research range, not in the package (which ships v1). Only 56% of one-minute windows had a consistent reference and were scored, against 93% to 99% in surgical patients under general anaesthesia. |
| Details | [docs/learned.md](../docs/learned.md) |

<a id="range-v6-icu"></a>

## Does an experimental wider range (v6) hold in ICU adults breathing on their own?

**Criterion met.** Yes, but only by being wide. Experimental range v6 contained the reference rate 89.9% of the time for 171 ICU adults, passing the pre-set 85%, at about ±15 breaths/min. The earlier range v3 reached 83.4% on the same windows. v6 is a research range; the package still ships range v1.

| | |
| --- | --- |
| Number | 89.9 %: share of one-minute windows whose range v6 90% range (spontaneous-breathing model) contained the impedance-counted rate |
| Uncertainty | 95% interval: 86.8 to 92.5 % (percentile bootstrap over people, 4,000 draws) |
| Checked on | Level 3 of 5, held-out or reused data (real data kept aside until the method was fixed, or data an earlier test had already examined): MIMIC-IV Waveform Database v0.1.0 (open): 171 ICU adults scored of 198 selected by the frozen rule, bedside-monitor PPG and impedance breathing. The first run lost 51 patients to a file-reader bug; the same frozen selection was rescored with the reader fixed, under a dated note, with nothing else changed. Plan fixed before the result was seen. |
| Does not show | A range that uses no sensor, 18.7 ± 8.2 breaths/min for everyone, held 90.6% on the same windows at about half the width (checked afterwards). Experimental: range v6 is not in the package, which ships range v1. At about ±15 breaths/min (mean half-width) it is wider than any NEWS2 band, so it shows coverage, not a range narrow enough to act on. Calibrated partly on MIMIC PERform recordings from the same hospital; patient overlap with this set cannot be excluded. Breathing mode is not recorded; the ventilated-mode range applied to all windows covered only 50.3%, which is not a test on ventilated patients. The 123-patient first run (89.0%) is a partial result, not this test. Only 47% of one-minute windows had a consistent reference and were scored, against 93% to 99% in surgical patients under general anaesthesia. |
| Details | [benchmark/learned/PROTOCOL_RANGE_V6.md](../benchmark/learned/PROTOCOL_RANGE_V6.md) |

<a id="network-icu"></a>

## Is the network more accurate than the simpler hybrid in ICU adults?

**Criterion met.** Yes. Per-person error was 0.94 breaths/min lower with the network for 194 ICU adults, and lower for 142 of them.

| | |
| --- | --- |
| Number | −0.94 breaths/min: mean over people of per-person mean absolute error, network minus hybrid |
| Uncertainty | 95% interval: −1.19 to −0.68 breaths/min (percentile bootstrap over people, 4,000 draws) |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): MIMIC PERform training and testing sets (open): 194 ICU adults. Plan fixed before the result was seen. |
| Does not show | Better than the hybrid, but not shown to be better than always answering 16 breaths/min (see no-sensor-icu). Network error is still large here (median per person 3.1 breaths/min). Reference counted automatically from impedance breathing. No published result on these sets to rank against. |
| Details | [docs/learned.md](../docs/learned.md) |

<a id="network-wesad-rank"></a>

## How does the network rank on wrist PPG against published networks?

**Reported, no pass mark.** 5th of 8. Mean per-person error 2.88 breaths/min on 15 WESAD people, against 1.52 to 2.45 for four networks trained on WESAD; not separated from a 2025 transfer model (3.09).

| | |
| --- | --- |
| Number | 2.88 breaths/min: mean over people of per-person mean absolute error, network |
| Uncertainty | 95% interval: 2.52 to 3.35 breaths/min (percentile bootstrap over people, 4,000 draws) |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): WESAD (open for non-commercial research): 15 adults, wrist PPG (Empatica E4), chest respiration belt. Plan fixed before the result was seen. |
| Does not show | Every comparator was trained on WESAD; BreathLens never saw wrist PPG. Same data and metric, not the same windows or reference. 15 young adults in one lab, mostly seated. |
| Details | [docs/learned.md](../docs/learned.md) |

<a id="no-sensor-icu"></a>

## Is the network better than using no sensor in ICU adults?

**Criterion not met (criterion set afterwards).** Not shown. For 171 ICU adults, always answering 16 breaths/min did about as well: mean error 4.45 against 4.65 for the network and 5.76 for the hybrid, which was worse. The same held for 194 other ICU adults and 67 adults at rest. In surgery the network was better than the guess.

| | |
| --- | --- |
| Number | 0.20 breaths/min: mean over people of per-person mean absolute error, network minus always answering 16 |
| Uncertainty | 95% interval: −0.15 to 0.55 breaths/min (percentile bootstrap over people, 4,000 draws) |
| Checked on | Level 3 of 5, held-out or reused data (real data kept aside until the method was fixed, or data an earlier test had already examined): MIMIC-IV Waveform Database v0.1.0 (open): 171 ICU adults, already scored in an earlier test. Plan not fixed in advance. |
| Does not show | Checked on 1 January 2027, after the earlier tests; until then no comparison here included an answer that ignores the sensor. A fixed guess cannot show who breathes fast, so equal average error is not equal use. A limit of these estimates, not proof that the pulse holds no breathing information in the ICU. |
| Details | [docs/learned.md#against-using-no-sensor](../docs/learned.md#against-using-no-sensor) |

<a id="no-breathing-signal"></a>

## Does it notice when there is no breathing signal?

**Criterion not met (criterion set afterwards).** No. With the beats of real pulses put in random order, it still gave a reading every time, typically 17 breaths/min. It cannot tell that breathing has stopped.

| | |
| --- | --- |
| Number | 100 %: share of minutes given a reading after the breathing pattern was removed |
| Uncertainty | None given: every one of the 1,272 shuffled minutes was given a reading |
| Checked on | Level 2 of 5, development data (real data used while building or tuning the method): BIDMC, 53 intensive-care recordings, 424 minutes shuffled three times each. Plan not fixed in advance. |
| Does not show | Shuffled beats stand in for a missing breathing signal; they are not recordings of someone who stopped breathing. A repair was tried and dropped because it failed the rules set for it. |
| Details | [docs/learned.md#when-there-is-no-breathing-signal](../docs/learned.md#when-there-is-no-breathing-signal) |

<a id="range-wrist"></a>

## Does the range hold on wrist PPG from a wearable?

**Criterion met.** Yes, but wide. Range v3 contained the reference 91.8% of the time for 15 WESAD people, above the pre-set 85%, at a mean half-width of 9.9 breaths/min.

| | |
| --- | --- |
| Number | 91.8 %: share of one-minute windows whose range v3 90% range contained the belt-counted rate |
| Uncertainty | 95% interval: 86.5 to 95.9 % (percentile bootstrap over people, 4,000 draws) |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): WESAD (open for non-commercial research): 15 adults, wrist PPG, chest respiration belt. Plan fixed before the result was seen. |
| Does not show | Mean half-width 9.9 breaths/min, too wide to act on. Reference counted automatically from a chest belt. 15 young adults in one lab. Parked as a limit: both open wrist sets are spent; no further wrist range version. |
| Details | [docs/learned.md](../docs/learned.md) |

<a id="range-wrist-dalia"></a>

## Does a narrower wrist range, built on WESAD, hold on new wrist data?

**Criterion not met.** No. On 15 PPG-DaLiA people in daily life it contained the reference 59.9% of the time, far below the pre-set 85%. Range v3 held (85.9%) but at ±12.7 breaths/min.

| | |
| --- | --- |
| Number | 59.9 %: share of one-minute windows whose 90% wrist range contained the belt-counted rate, all windows |
| Uncertainty | 95% interval: 54.0 to 65.2 % (percentile bootstrap over people, 4,000 draws) |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): PPG-DaLiA (CC BY 4.0): 15 adults, about 2.5 hours of daily life each, wrist PPG (Empatica E4), chest respiration belt. Plan fixed before the result was seen. |
| Does not show | Built on 15 mostly seated WESAD people only. Seated minutes alone reached 80.7%, still under target. Reference counted automatically from a chest belt. Parked as a limit: both open wrist sets are spent; no further wrist range version. |
| Details | [docs/learned.md](../docs/learned.md) |

<a id="network-dalia-rank"></a>

## How does the network rank on daily-life wrist PPG against published networks?

**Reported, no pass mark.** 7th of 8. Mean per-person error 5.78 breaths/min on 15 PPG-DaLiA people, against 2.29 to 4.65 for six networks trained on PPG-DaLiA; better only than A-P Synthetise (8.20).

| | |
| --- | --- |
| Number | 5.78 breaths/min: mean over people of per-person mean absolute error, network, all windows |
| Uncertainty | 95% interval: 4.83 to 7.01 breaths/min (percentile bootstrap over people, 4,000 draws) |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): PPG-DaLiA (CC BY 4.0): 15 adults, wrist PPG (Empatica E4), chest respiration belt. Plan fixed before the result was seen. |
| Does not show | Every comparator was trained on PPG-DaLiA; BreathLens never saw it. Same data and metric, not the same windows (60 s against 32 s) or reference. Seated minutes alone: 3.16, not a published task. |
| Details | [docs/learned.md](../docs/learned.md) |

## Evidence levels

Every project uses these five levels. Higher levels are harder to reach.

1. **Simulated:** the right answer was made by a program.
2. **Development data:** real data used while building or tuning the method.
3. **Held-out or reused data:** real data kept aside until the method was fixed, or data an earlier test had already examined.
4. **Independent data:** real data from a different source that no earlier test had examined, kept aside until the method was fixed.
5. **Outside use:** someone else ran it on their own data.
