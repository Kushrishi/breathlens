# How far to trust BreathLens

**Breathing rate from a fingertip pulse sensor, with the reason behind each reading.**

Each result below says what was measured, the number, how uncertain it is, what data it was checked on and what it does not show. Every number is read from the result file that produced it by [`check.py`](check.py), which runs with the tests, so this page cannot drift from the results. Machine-readable version: [`report.json`](report.json). The same format is used in all of Kush Rishi's projects: [kushrishi.com/trust](https://kushrishi.com/trust).

| Question | Answer | Checked on |
| --- | --- | --- |
| [How close is it to a breathing reference on unseen surgical patients?](#held-out-error) | Shown | Level 4, independent data |
| [How close is it on intensive-care patients?](#bidmc-error) | Shown | Level 2, development data |
| [Is the hybrid estimator better than the default one?](#hybrid-vs-default) | Unclear | Level 4, independent data |

**Next check:** Give each reading its own 90% range, calibrated on CapnoBase and BIDMC and tested once on fresh VitalDB cases, then test on phone-camera recordings with a breathing reference.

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

## Evidence levels

Every project uses these five levels. Higher levels are harder to reach.

1. **Simulated:** the right answer was made by a program.
2. **Development data:** real data used while building or tuning the method.
3. **Held-out data:** real data from the same source, kept aside until the method was fixed.
4. **Independent data:** real data from a different source, kept aside until the method was fixed.
5. **Outside use:** someone else ran it on their own data.
