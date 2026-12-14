# BreathLens Modulation Lab

Inspect a respiratory-rate estimate all the way back to the three optical modulation channels that produced it. This offline research tool starts from a raw photoplethysmogram (PPG) or from precomputed channels, shows what each channel reported, when fusion withheld a rate, and the samples behind that decision.

On three public datasets with independent respiratory references (CapnoBase, BIDMC and VitalDB), the opt-in hybrid estimator gave a median per-record error of 0.51, 1.83 and 1.88 breaths/min on 64-second windows, with an estimate in every window. In Pimentel and colleagues' published 64-second comparison of five classical methods, medians ranged from 0.8 to 10.2 on CapnoBase and from 2.3 to 5.7 on BIDMC, with different reference processing. The hybrid was selected on CapnoBase and BIDMC had already been seen, so only VitalDB is a clean held-out test; on BIDMC the hybrid did not beat the default estimator. Details, paired comparisons and limits are in [docs/benchmark.md](docs/benchmark.md).

![Generated fourth minute with a doubled pulse-amplitude rhythm, the three synchronized traces and withheld agreement mean](docs/modulation-lab.png)

## Try the fourth minute

**[Open the example in your browser](https://kushrishi.com/examples/breathlens/modulation-lab.html)**, or open [examples/Modulation_Lab.html](examples/Modulation_Lab.html) from a downloaded copy. It works offline without an installation or a server.

1. Select **Next exception** to reach the interval ending at **04:00**. The pulse floor and pulse interval yield 20/min. Pulse amplitude yields 40/min.
2. Compare the median, 20/min, with the withheld agreement mean. The spread exceeds the method's fixed limit. Click a trace or use the sample slider's arrow keys to compare all three signals at one instant.
3. Write a note and **Export investigation**. Reopen the JSON using **Open recording or investigation**. The selected minute, cursor, note and source fingerprint travel together.

## Run a recording

Use Python 3.11 or newer in a virtual environment. The runtime dependencies are NumPy and SciPy. From this source folder run the following commands. Windows PowerShell users can substitute `.venv\Scripts\Activate.ps1` for the activation line.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install .
breathlens-modulation demo --minutes 8 --out example-run
breathlens-modulation inspect examples/triangle.csv --out triangle-review
```

To start from a raw PPG, give a CSV with a header row, the sampling rate, and the PPG column name. Incomplete final minutes are dropped.

```sh
breathlens-modulation ppg recording.csv --fs 125 --column PLETH --estimator hybrid --out ppg-review
```

Open `index.html` in any new output folder. A `ppg` run also writes `channels.csv`, which `inspect` accepts. The companion `recording.json` reopens in any copy of the lab. Each command requires a new output folder. The triangle fixture produces 30/min in each channel and carries no reference. For the locally qualified numerical environment use Python 3.12 and `numpy==2.3.5`.

## Input and interpretation

| Field | Contract |
| --- | --- |
| `seconds` | Nonnegative recording time on a common 4 Hz clock. Fractional origins are allowed. Each complete minute contains 240 rows. |
| `floor,amplitude,interval` | Precomputed pulse-floor, pulse-amplitude and pulse-interval modulation values in their native input units. An empty cell marks a missing sample. |
| Estimate | RRest-derived Count Advanced applied to each channel. The median requires three finite rates. The agreement mean also requires a sample SD ≤4 breaths/min. With `--estimator hybrid`, each channel also gets an autoregressive spectral rate; the median then uses all six rates and the agreement median requires their SD ≤4. |
| Raw PPG | `ppg` detects pulses, measures each pulse's floor, amplitude and interval, interpolates them onto the 4 Hz clock and band-passes them to 4–60 breaths/min. The method is fixed and documented in `ppg.py`. |
| Time support | An estimate is drawn at the end of its completed minute. Lines guide the eye between adjacent observed intervals. Gaps and withheld outputs break the line. |
| Reference | Only the generated example has programmed truth. Imported channels support inspection of method agreement and availability. A checksum detects changed content. |

CSV headers must be exactly `seconds,floor,amplitude,interval`. An interrupted CSV clock, incomplete minute or nonfinite text produces an explicit error. Preserve missing samples with empty cells on the original clock. Fitted or trained estimators fall outside this edition. Agreement between optical channels alone cannot establish respiration or clinical accuracy.

**Known limitation.** Like RRest's `CtA.m`, Count Advanced detects a peak or trough only where samples strictly rise then fall (or the reverse). A turning point spread over two equal samples is missed, and on regular signals the amplitude threshold can then remove the remaining extrema until the minute is withheld. Integer-valued or coarsely quantized channels, such as pulse intervals in whole milliseconds, are affected most: rounding test sinusoids to ±4 levels withheld 28 of 40 minutes. `inspect` warns when a channel repeats a value on adjacent samples. The default estimator stays identical to the RRest adaptation. The opt-in `--merge-plateaus` flag (for `demo` or `inspect`) instead treats each run of equal samples as one point at its centre. It returns exactly the default result on input without equal adjacent samples, and recovered all 120 quantized test minutes within 0.5 breaths/min. It is not part of RRest, so the saved recording and the lab name the estimator when it is used.

## Reproduce, cite and contribute

Run `python -m unittest discover -s tests -v` after installation. One of the tests compares Count Advanced and the agreement mean with RRest's own `CtA.m` and `SFu.m`, run in GNU Octave 8.4.0 on 237 fixed windows; all finite rates agree within 1e-9 breaths/min (details in [tests/fixtures/rrest_v3](tests/fixtures/rrest_v3/README.md)). The public benchmark is reproducible with the scripts in [benchmark/](benchmark/README.md); the data is not redistributed. Build, browser and contribution instructions are in [CONTRIBUTING.md](CONTRIBUTING.md). Cite the software version in [CITATION.cff](CITATION.cff) and acknowledge Charlton and colleagues' RRest method. Source origins and dependency terms are in [PROVENANCE.md](PROVENANCE.md). This unpublished release candidate is prepared under [GPL-3.0-or-later](LICENSE).
