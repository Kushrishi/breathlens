# Input format and interpretation

| Field | Contract |
| --- | --- |
| `seconds` | Nonnegative recording time on a common 4 Hz clock. Fractional origins are allowed. Each complete minute contains 240 rows. |
| `floor,amplitude,interval` | Precomputed pulse-floor, pulse-amplitude and pulse-interval modulation values in their native input units. An empty cell marks a missing sample. |
| Estimate | RRest-derived Count Advanced applied to each channel. The median requires three finite rates. The agreement mean also requires a sample SD ≤4 breaths/min. With `--estimator hybrid`, each channel also gets an autoregressive spectral rate; the median then uses all six rates and the agreement median requires their SD ≤4. |
| Raw PPG | `ppg` detects pulses, measures each pulse's floor, amplitude and interval, interpolates them onto the 4 Hz clock and band-passes them to 4–60 breaths/min. The method is fixed and documented in [`ppg.py`](../src/breathlens_modulation/ppg.py). |
| Time support | An estimate is drawn at the end of its completed minute. Lines guide the eye between adjacent observed intervals. Gaps and withheld outputs break the line. |
| Reference | Only the generated example has programmed truth. Imported channels support inspection of method agreement and availability. A checksum detects changed content. |

CSV headers must be exactly `seconds,floor,amplitude,interval`. An interrupted CSV clock, incomplete minute or nonfinite text produces an explicit error. Preserve missing samples with empty cells on the original clock. Fitted or trained estimators fall outside this edition. Agreement between optical channels alone cannot establish respiration or clinical accuracy.

## Known limitation

 Like RRest's `CtA.m`, Count Advanced detects a peak or trough only where samples strictly rise then fall (or the reverse). A turning point spread over two equal samples is missed, and on regular signals the amplitude threshold can then remove the remaining extrema until the minute is withheld. Integer-valued or coarsely quantized channels, such as pulse intervals in whole milliseconds, are affected most: rounding test sinusoids to ±4 levels withheld 28 of 40 minutes. `inspect` warns when a channel repeats a value on adjacent samples. The default estimator stays identical to the RRest adaptation. The opt-in `--merge-plateaus` flag (for `demo` or `inspect`) instead treats each run of equal samples as one point at its centre. It returns exactly the default result on input without equal adjacent samples, and recovered all 120 quantized test minutes within 0.5 breaths/min. It is not part of RRest, so the saved recording and the lab name the estimator when it is used.
