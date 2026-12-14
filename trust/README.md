# How far to trust BreathLens

**Breathing rate from a fingertip pulse sensor, with the reason behind each reading.**

Each result below says what was measured, the number, how uncertain it is, what data it was checked on and what it does not show. Every number is read from the result file that produced it by [`check.py`](check.py), which runs with the tests, so this page cannot drift from the results. Machine-readable version: [`report.json`](report.json). The same format is used in all of Kush Rishi's projects: [kushrishi.com/trust](https://kushrishi.com/trust).

| Question | Answer | Checked on |
| --- | --- | --- |
| [How close is it to a breathing reference on unseen surgical patients?](#held-out-error) | Shown | Level 4, independent data |
| [Does it reach the accuracy a cleared pulse oximeter states?](#device-figures) | Unclear | Level 4, independent data |
| [How close is it on intensive-care patients?](#bidmc-error) | Shown | Level 2, development data |
| [Is the hybrid estimator better than the default one?](#hybrid-vs-default) | Unclear | Level 4, independent data |
| [Does each reading's 90% range contain the true rate about 90% of the time on unseen patients?](#reading-range-coverage) | Shown | Level 3, held-out data |
| [Is the neural network's estimate more accurate than the hybrid on unseen patients?](#neural-error) | Shown | Level 3, held-out data |

**Next check:** Test the range and the neural network on phone-camera recordings with a breathing reference, and on people breathing on their own.

<a id="held-out-error"></a>

## How close is it to a breathing reference on unseen surgical patients?

**Shown.** Within about 2 breaths per minute for a typical recording, on a dataset opened only after the method was fixed.

| | |
| --- | --- |
| Number | 1.88 breaths/min: median, across recordings, of each recording's mean absolute error on 64-second windows (hybrid estimator) |
| Uncertainty | Middle half of recordings: 1.20 to 2.63 breaths/min (interquartile range of per-recording errors) |
| Checked on | Level 4 of 5, independent data (real data from a different source, kept aside until the method was fixed): VitalDB, 35 surgical recordings with a capnography breathing reference. Plan fixed before the result was seen. |
| Does not show | Anaesthetised adults lying still; not people moving, children or phone cameras. A typical error, not a range for any single reading. A research benchmark, not a clinical validation. |
| Details | [docs/benchmark.md](../docs/benchmark.md) |

<a id="device-figures"></a>

## Does it reach the accuracy a cleared pulse oximeter states?

**Unclear.** Close, but not shown. On unseen surgical patients its root-mean-square error was 2.74 breaths/min, under the 3 breaths/min a cleared device states, but the interval reaches 3.31.

| | |
| --- | --- |
| Number | 2.74 breaths/min: root-mean-square error over all 64-second windows with a reference of 4 to 70 breaths/min (hybrid estimator), the form used in device clearances such as Masimo RRp (FDA K193242) |
| Uncertainty | 95% interval: 2.22 to 3.31 breaths/min (bootstrap over recordings, 4,000 resamples) |
| Checked on | Level 4 of 5, independent data (real data from a different source, kept aside until the method was fixed): VitalDB, 35 surgical recordings with a capnography reference, opened after the method was fixed. Plan not fixed in advance. |
| Does not show | The device figure comes from the maker's own testing on its own subjects; this compares numbers, not devices. This way of scoring was chosen after the held-out errors were known. 35 recordings; more would narrow the interval. |
| Details | [docs/benchmark.md](../docs/benchmark.md) |

<a id="bidmc-error"></a>

## How close is it on intensive-care patients?

**Shown.** About as close as on surgical patients. These recordings had been used to score earlier estimators, so they are not fully unseen.

| | |
| --- | --- |
| Number | 1.83 breaths/min: median, across recordings, of each recording's mean absolute error on 64-second windows (hybrid estimator) |
| Uncertainty | Middle half of recordings: 1.05 to 3.80 breaths/min (interquartile range of per-recording errors) |
| Checked on | Level 2 of 5, development data (real data used while building or tuning the method): BIDMC, 53 intensive-care recordings with breaths marked by two annotators. Plan fixed before the result was seen. |
| Does not show | Other estimators were scored on these recordings before the hybrid was defined, so this is not a clean test. |
| Details | [docs/benchmark.md](../docs/benchmark.md) |

<a id="hybrid-vs-default"></a>

## Is the hybrid estimator better than the default one?

**Unclear.** Not established. On the held-out surgical data the hybrid was slightly better in 22 of 35 recordings, but the interval includes no difference, and on BIDMC it was not better.

| | |
| --- | --- |
| Number | −0.11 breaths/min: median per-recording difference in error, hybrid minus default |
| Uncertainty | 95% interval: −0.99 to 0.08 breaths/min (percentile bootstrap over recordings, 5,000 resamples) |
| Checked on | Level 4 of 5, independent data (real data from a different source, kept aside until the method was fixed): VitalDB, the same 35 surgical recordings. Plan fixed before the result was seen. |
| Does not show | 35 recordings cannot rule out a difference of up to about 1 breath per minute. |
| Details | [docs/benchmark.md](../docs/benchmark.md) |

<a id="reading-range-coverage"></a>

## Does each reading's 90% range contain the true rate about 90% of the time on unseen patients?

**Shown.** Close to it: 87.2% on 93 surgical patients no model had seen, and the ranges were 43% narrower than a fixed-width range.

| | |
| --- | --- |
| Number | 87.2 %: share of one-minute windows whose learned 90% range contained the capnography reference |
| Uncertainty | 95% interval: 82.6 to 91.2 % (percentile bootstrap over patients, 2,000 draws) |
| Checked on | Level 3 of 5, held-out data (real data from the same source, kept aside until the method was fixed): VitalDB, 93 surgical patients (IDs 3001 to 3106) kept aside until the model and protocol were committed; other VitalDB patients were used in development. Plan fixed before the result was seen. |
| Does not show | Average over windows; some patients' ranges miss more often. Does not hold on simulated phone-camera signals (81% and 72%). Anaesthetised adults in hospital. |
| Details | [docs/learned.md](../docs/learned.md) |

<a id="neural-error"></a>

## Is the neural network's estimate more accurate than the hybrid on unseen patients?

**Shown.** Yes, on these patients: a typical error of 0.19 breaths per minute against 1.60, better for 90 of 93.

| | |
| --- | --- |
| Number | −1.13 breaths/min: median over patients of (network minus hybrid) mean absolute error, 60-second windows |
| Uncertainty | 95% interval: −1.40 to −0.89 breaths/min (percentile bootstrap over patients, 5,000 draws) |
| Checked on | Level 3 of 5, held-out data (real data from the same source, kept aside until the method was fixed): the same 93 VitalDB patients, opened once after the network design was committed; other VitalDB patients were used in development. Plan fixed before the result was seen. |
| Does not show | Most test patients were on a ventilator with a steady rate. Spontaneous breathing only checked on BIDMC with that dataset held out (0.50 against 1.91). No range is calibrated for the network's estimate yet. |
| Details | [docs/learned.md](../docs/learned.md) |

## Evidence levels

Every project uses these five levels. Higher levels are harder to reach.

1. **Simulated:** the right answer was made by a program.
2. **Development data:** real data used while building or tuning the method.
3. **Held-out data:** real data from the same source, kept aside until the method was fixed.
4. **Independent data:** real data from a different source, kept aside until the method was fixed.
5. **Outside use:** someone else ran it on their own data.
