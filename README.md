# BreathLens Modulation Lab

Inspect a respiratory-rate estimate all the way back to the three optical modulation channels that produced it. This offline research tool shows what each channel reported, when fusion withheld a rate, and the samples behind that decision.

![Generated fourth minute with a doubled pulse-amplitude rhythm, the three synchronized traces and withheld agreement mean](docs/modulation-lab.png)

## Try the fourth minute

**[Open the example in your browser](https://kushrishi.com/examples/breathlens/modulation-lab.html)**, or open [examples/Modulation_Lab.html](examples/Modulation_Lab.html) from a downloaded copy. It works offline without an installation or a server.

1. Select **Next exception** to reach the interval ending at **04:00**. The pulse floor and pulse interval yield 20/min. Pulse amplitude yields 40/min.
2. Compare the median, 20/min, with the withheld agreement mean. The spread exceeds the method's fixed limit. Click a trace or use the sample slider's arrow keys to compare all three signals at one instant.
3. Write a note and **Export investigation**. Reopen the JSON using **Open recording or investigation**. The selected minute, cursor, note and source fingerprint travel together.

## Run a recording

Use Python 3.11 or newer in a virtual environment. The only runtime dependency is NumPy. From this source folder run the following commands. Windows PowerShell users can substitute `.venv\Scripts\Activate.ps1` for the activation line.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install .
breathlens-modulation demo --minutes 8 --out example-run
breathlens-modulation inspect examples/triangle.csv --out triangle-review
```

Open `index.html` in either new output folder. The companion `recording.json` reopens in any copy of the lab. Each command requires a new output folder. The triangle fixture produces 30/min in each channel and carries no reference. For the locally qualified numerical environment use Python 3.12 and `numpy==2.3.5`.

## Input and interpretation

| Field | Contract |
| --- | --- |
| `seconds` | Nonnegative recording time on a common 4 Hz clock. Fractional origins are allowed. Each complete minute contains 240 rows. |
| `floor,amplitude,interval` | Precomputed pulse-floor, pulse-amplitude and pulse-interval modulation values in their native input units. An empty cell marks a missing sample. |
| Estimate | RRest-derived Count Advanced applied to each channel. The median requires three finite rates. The agreement mean also requires a sample SD ≤4 breaths/min. |
| Time support | An estimate is drawn at the end of its completed minute. Lines guide the eye between adjacent observed intervals. Gaps and withheld outputs break the line. |
| Reference | Only the generated example has programmed truth. Imported channels support inspection of method agreement and availability. A checksum detects changed content. |

CSV headers must be exactly `seconds,floor,amplitude,interval`. An interrupted CSV clock, incomplete minute or nonfinite text produces an explicit error. Preserve missing samples with empty cells on the original clock. Importing raw PPG, extracting optical modulation and running fitted private estimators fall outside this edition. Agreement between optical channels alone cannot establish respiration or clinical accuracy.

**Known limitation.** Like RRest's `CtA.m`, Count Advanced detects a peak or trough only where samples strictly rise then fall (or the reverse). A turning point spread over two equal samples is missed, and on regular signals the amplitude threshold can then remove the remaining extrema until the minute is withheld. Integer-valued or coarsely quantized channels, such as pulse intervals in whole milliseconds, are affected most: rounding test sinusoids to ±4 levels withheld 28 of 40 minutes. `inspect` warns when a channel repeats a value on adjacent samples. The default estimator stays identical to the RRest adaptation. The opt-in `--merge-plateaus` flag (for `demo` or `inspect`) instead treats each run of equal samples as one point at its centre. It returns exactly the default result on input without equal adjacent samples, and recovered all 120 quantized test minutes within 0.5 breaths/min. It is not part of RRest, so the saved recording and the lab name the estimator when it is used.

## Reproduce, cite and contribute

Run `python -m unittest discover -s tests -v` after installation. Build, browser and contribution instructions are in [CONTRIBUTING.md](CONTRIBUTING.md). Cite the software version in [CITATION.cff](CITATION.cff) and acknowledge Charlton and colleagues' RRest method. Source origins and dependency terms are in [PROVENANCE.md](PROVENANCE.md). This unpublished release candidate is prepared under [GPL-3.0-or-later](LICENSE).
