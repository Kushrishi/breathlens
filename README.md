# BreathLens

[![CI](https://github.com/Kushrishi/breathlens/actions/workflows/ci.yml/badge.svg)](https://github.com/Kushrishi/breathlens/actions/workflows/ci.yml)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/license-GPL--3.0--or--later-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25675639.svg)](https://doi.org/10.5281/zenodo.25675639)

**When do breathing rates from a fingertip pulse sensor fail?**

BreathLens is a research study, with open code, of when breathing-rate estimates from a pulse sensor (photoplethysmography, PPG) fail. On new patients its 90% range missed its target in four of nine tests. At rest and in the two large intensive-care sets it was not shown to beat always answering 16 breaths/min. With the breathing pattern removed, it still gave a reading every time. It is not a measurement tool and not for clinical use.

[Try it](https://kushrishi.com/examples/breathlens/) · [Write-up](https://kushrishi.com/research/breathlens) · [How far to trust this](trust/README.md) · [Benchmark](docs/benchmark.md)

![A drawing of a fingertip pulse sensor: a white clip with a cable.](docs/assets/overview.png)

*A drawing of a typical fingertip sensor, not one I made.*

## What it found

![Dot chart of nine held-out tests against a dashed 85% target. Five met it: 87.2% and 88.7% under anaesthesia, 87.6% at rest with a second version of the range, 89.9% in intensive care with a wider range of ±15 breaths a minute, and 91.8% on the wrist in a lab study with the second version. Four missed it, in orange: 73.3% breathing on their own, 79.8% in intensive care and 73.1% with an irregular heart rhythm, both with the second version, and 59.9% on the wrist in daily life. Lines show 95% intervals.](docs/assets/result-chart.png)

*How often the 90% range held the reference rate, in unseen patients. Lines: 95% intervals. Orange: missed the target.*

Median error per recording on 64-second windows, against an independent breathing reference:

| Dataset | Recordings | Median error (breaths/min) | Role |
| --- | ---: | ---: | --- |
| CapnoBase | 42 | 0.51 | Used to choose the method |
| BIDMC | 53 | 1.83 | Seen before the method was fixed |
| VitalDB (surgical) | 35 | 1.88 | Held out, opened after the method was fixed |

How often the 90% range held the reference rate, against a target of 85% set before each test:

| Held-out test | Range held | Target met |
| --- | ---: | --- |
| 93 surgical patients, mostly ventilated | 87.2% | Yes |
| 149 cases under general anaesthesia (assumed ventilated) | 88.7% | Yes |
| 292 cases (279 patients) breathing on their own | 73.3% | No |
| 67 adults at rest, range rebuilt around the neural network | 87.6% | Yes |
| 194 ICU adults, same rebuilt range | 79.8% | No |
| 14 ICU adults with an irregular heart rhythm (atrial fibrillation), same rebuilt range | 73.1% | No |
| 171 ICU adults, a wider experimental range (±15 breaths/min) | 89.9% | Yes |
| 15 people wearing a wrist sensor in a lab study (WESAD), same rebuilt range, about ±9.9 breaths/min | 91.8% | Yes |
| 15 people wearing a wrist sensor in daily life (PPG-DaLiA), a separate wrist range | 59.9% | No |

**Against using no sensor.** Always answering 16 breaths/min, the middle of the normal adult range, is a fair minimum to beat. Checked afterwards on the same data (1 January 2027), BreathLens often does not beat it:

| People | Always 16 | Neural network | Hybrid (the package's reading) |
| --- | ---: | ---: | ---: |
| 149 cases under general anaesthesia | 2.11 | **0.64, better** | 1.96, no clear difference |
| 272 cases breathing on their own in surgery | 4.24 | **2.96, better** | **3.71, better** |
| 67 adults at rest | 3.10 | 2.74, no clear difference | 4.78, worse |
| 194 ICU adults (MIMIC PERform) | 4.61 | 4.23, no clear difference | 5.17, worse |
| 171 ICU adults (MIMIC-IV) | 4.45 | 4.65, no clear difference | 5.76, worse |

*Mean over people of each person's mean error, in breaths/min. "Better" and "worse" mean the whole 95% interval is on one side. [All sets and intervals](docs/learned.md#against-using-no-sensor).*

- **It cannot tell that breathing has stopped.** With the breathing pattern removed from real pulses, it still gave a reading every time, typically 17 breaths/min. [Details](docs/learned.md#when-there-is-no-breathing-signal).
- Breathing faster than half the pulse rate reads falsely low, because each heartbeat gives one sample.
- A fixed-width range, 1.5 to 1.8 times as wide, held the reference rate more often in the first three tests: 90.6%, 91.5% and 81.2%.
- The range is not reliable for spontaneous breathing yet. The package ships the first version of the range, not the second or experimental ones.
- In the irregular heart rhythm test, the same range held 91.5% of the time for 12 patients without the condition.
- The neural network under-reports fast breathing: its median error is 8 to 12 breaths/min too low at 21 or more, on development data.
- Only readings with a consistent reference were scored, 25% to 99% of windows depending on the dataset, so these figures describe the clearer readings.
- Against published networks trained on BIDMC, the hybrid method ranks last of six and BreathLens's own network ranks first, with limits.

Every result: [docs/results.md](docs/results.md). Methods and paired comparisons: [docs/benchmark.md](docs/benchmark.md) and [docs/learned.md](docs/learned.md). This is a research benchmark, not a clinical validation.

## Try it

### From the command line

Python 3.11 or newer, and Git:

```sh
git clone https://github.com/Kushrishi/breathlens
cd breathlens
python3 -m venv .venv         # Windows: py -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
python -m pip install .
breathlens-modulation demo --minutes 8 --out example-run
breathlens-modulation ppg web/example-bidmc_01.csv --fs 125 --column PLETH --estimator hybrid --out ppg-review
```

Open `index.html` in the output folder. With `--estimator hybrid` each minute also gets its learned 90% range and the neural network's estimate. The second command runs on the BIDMC hospital recording included in the repository. `ppg` takes any CSV with a header row, the sampling rate and the PPG column name, and warns about minutes without a clear pulse. To start from signals you already extracted, use `breathlens-modulation inspect channels.csv --out review` ([format](docs/input-format.md)).

![The report at the fourth minute: three breathing signals, the rate from each, and the strict estimate withheld](docs/modulation-lab.png)

### The phone-camera page (paused)

Since 1 January 2027 the live camera reading is paused: nobody can take a reading of their own breathing from it. BreathLens is now studied as research into when these estimates fail, and the phone range was never tested on real phones against a known rate. [The page](https://kushrishi.com/breathe) runs only a stored hospital recording made to look like a camera. The camera code is kept in [web/camera](web/camera/) and switched off by `LIVE_PAUSED`. How it was built and tested, including where the range falls short: [docs/camera.md](docs/camera.md).

### On your own recording, in your browser

[Open BreathLens](https://kushrishi.com/examples/breathlens/), choose a CSV of fingertip pulse (PPG) samples and get the breathing rate for each minute, with the lab below for every minute. Or press **Try a public recording** to run it on a BIDMC hospital recording next to its reference. The file is read in your browser and not uploaded ([source](web/)).

### The lab on a worked example

Open the [example](https://kushrishi.com/examples/breathlens/modulation-lab.html) (or [examples/Modulation_Lab.html](examples/Modulation_Lab.html) from a download, which works offline). Select **Next minute to check** to jump to the minute ending at 04:00: two signals say 20 breaths/min and one says 40, so the strict estimate (the agreement estimate in the code and docs) is withheld. Click a trace to compare all three at one instant, add a note and select **Save this minute**.

## How it works

1. Find each pulse in the raw PPG and measure its floor, height and the time since the previous pulse.
2. Resample the three series to a common 4 Hz clock and band-pass them to 4 to 60 breaths/min.
3. Estimate a rate per signal each minute by counting breaths (Count Advanced, adapted from Charlton's RRest), and with `--estimator hybrid` also from an autoregressive spectrum.
4. Report the median, and an agreement estimate only when the rates' standard deviation is at most 4 breaths/min. Otherwise the estimate is held back and the lab shows why.
5. With `--estimator hybrid`, a tree model turns 30 signal-quality measures into a 90% range for the reading, and a small neural network gives its own estimate from the three signals. Both ship as data files and run with NumPy ([how they were trained and tested](docs/learned.md)).

The counting method is checked against RRest's own code: run in GNU Octave on 237 fixed windows, every rate agrees within 1e-9 breaths/min ([details](tests/fixtures/rrest_v3/README.md)). Signals with repeated equal samples, such as whole-millisecond pulse intervals, can make the counter miss breaths; `inspect` warns about this and `--merge-plateaus` handles it ([known limitation](docs/input-format.md#known-limitation)).

## Repository layout

| Folder | Contents |
| --- | --- |
| `src/breathlens_modulation/` | Pulse detection, rate estimators and the command-line tool |
| `examples/` | The offline browser lab and a small test recording |
| `benchmark/` | Dataset loaders, the benchmark protocol and saved results (data not redistributed) |
| `benchmark/learned/` | Plans, training and tests for the learned range and the network ([list](benchmark/learned/README.md)) |
| `tests/` | Unit tests and the RRest cross-check fixtures |
| `tools/` | Browser and release checks |
| `docs/` | Results, benchmark report and input format |

## How I work

I set the question for each project, for most results fix the test plan and the held-out data in the repository before the main results are run, and decide what the results show, including when a method fails. AI tools were used to assist with software development and technical implementation, including code generation, debugging and refinement. I decide which changes are kept, and I am responsible for every result. Reporting each measurement with its uncertainty is a habit from my training in geomatics.

## Cite and license

Run `python -m unittest discover -s tests -v` after installing. The benchmark is reproducible with the scripts in [benchmark/](benchmark/README.md). Browser and release checks are in [CONTRIBUTING.md](CONTRIBUTING.md).

Cite the archived release, DOI [10.5281/zenodo.25675639](https://doi.org/10.5281/zenodo.25675639) (all versions; the page lists the DOI of each), or use [CITATION.cff](CITATION.cff), and acknowledge Charlton and colleagues' RRest method. Source origins are in [PROVENANCE.md](PROVENANCE.md). Released under [GPL-3.0-or-later](LICENSE) because its breath counter adapts code from RRest, which is GPL. This is release candidate 0.2.0rc1.

Questions, a bug, or used it in your own work? [Open an issue](https://github.com/Kushrishi/breathlens/issues/new/choose).
