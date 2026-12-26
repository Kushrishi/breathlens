# BreathLens

[![CI](https://github.com/Kushrishi/breathlens/actions/workflows/ci.yml/badge.svg)](https://github.com/Kushrishi/breathlens/actions/workflows/ci.yml)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/license-GPL--3.0--or--later-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)

**Can a fingertip pulse sensor measure breathing rate and show its work?**

Breathing changes a fingertip pulse signal (PPG) in three ways. BreathLens estimates a rate from each, combines them, shows why each reading was given or held back, and puts a 90% range on it. Research software, not for clinical use.

[Try it](https://kushrishi.com/examples/breathlens/) · [Write-up](https://kushrishi.com/research/breathlens) · [Benchmark](docs/benchmark.md) · [How far to trust this](trust/README.md)

![Eight minutes of a real fingertip pulse recording, then for each minute the breathing rate BreathLens gave with its 90% range and the reference rate counted by two people. The reference was inside the range in 7 of 8 minutes; in minute 2 the estimate was 12 breaths per minute against a reference of 22, outside the range.](docs/assets/overview.png)

*The first BIDMC recording (PhysioNet, ODC-BY 1.0), run through the range the package ships: the 90% range and estimate each minute against the reference rate; minute 2 is missed. BIDMC was used while building the method, so this shows how to read the output, not a test.*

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

![The lab at the fourth minute: three breathing signals, their rates and the held-back agreement estimate](docs/modulation-lab.png)

### With your phone's camera

[Open kushrishi.com/breathe](https://kushrishi.com/breathe) on a phone, rest a fingertip on the back camera and light for about a minute, and get a breathing rate with a 90% range. It runs on the phone and nothing is uploaded. A breathing guide lets you check it against a known rate. How it was built and tested, including where the range falls short: [docs/camera.md](docs/camera.md). A real-phone test is planned: [docs/camera_self_test.md](docs/camera_self_test.md).

### On your own recording, in the browser

[Open BreathLens](https://kushrishi.com/examples/breathlens/), choose a CSV of fingertip pulse (PPG) samples and get the breathing rate for each minute, with the lab below for every minute. Or press **Try a public recording** to run it on a BIDMC hospital recording next to its reference. The file is read in the browser and not uploaded ([source](web/)).

### The lab on a worked example

Open the [example](https://kushrishi.com/examples/breathlens/modulation-lab.html) (or [examples/Modulation_Lab.html](examples/Modulation_Lab.html) from a download, which works offline). Select **Next exception** to jump to the minute ending at 04:00: two signals say 20 breaths/min and one says 40, so the agreement estimate is held back. Click a trace to compare all three at one instant, add a note and **Export investigation**.

## Results

![Dot chart of five held-out results. The learned 90% range held the reference rate 87.2% of the time in the first test (93 patients, mostly ventilated) and 88.7% in a second test of 149 cases under general anaesthesia (assumed ventilated), both above a dashed 85% target. For 292 cases (279 patients) breathing on their own it held 73.3%, below the target. A fixed-width range, 1.5 to 1.8 times as wide, held 90.6%, 91.5% and 81.2%. A fourth row shows the range rebuilt around the neural network on 67 adults at rest from a new dataset: it held 87.6%, above the target, where a wider fixed range held 79.0%. A fifth row shows an experimental range on 171 new ICU recordings breathing on their own: it held 89.9%, but at ±15 breaths/min; no fixed range was scored there.](docs/assets/result-chart.png)

*Share of readings whose 90% range held the reference rate, in unseen patients.*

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
| 171 ICU adults, a wider experimental range (±15 breaths/min) | 89.9% | Yes |
| Wrist signals in daily life (PPG-DaLiA), a separate wrist range | 59.9% | No |

- The range is not reliable for spontaneous breathing yet. The package ships the first version of the range, not the rebuilt or experimental ones.
- The neural network under-reports fast breathing: its median error is 8 to 12 breaths/min too low at 21 or more, on development data.
- Only readings with a consistent reference were scored, 25% to 99% of windows depending on the dataset, so these figures describe the clearer readings.
- Against published networks trained on BIDMC, the hybrid method ranks last of six and BreathLens's own network ranks first, with limits.

Every result, including the other wrist test: [docs/results.md](docs/results.md). Methods and paired comparisons: [docs/benchmark.md](docs/benchmark.md) and [docs/learned.md](docs/learned.md). This is a research benchmark, not a clinical validation.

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
| `benchmark/learned/` | Training, protocol and tests for the learned range and the neural network |
| `tests/` | Unit tests and the RRest cross-check fixtures |
| `tools/` | Browser and release checks |
| `docs/` | Results, benchmark report and input format |

## How I work

I set the question for each project, fix the test plan and the held-out data in the repository before the main results are run, and decide what the results show, including when a method fails. AI tools were used to assist with software development and technical implementation, including code generation, debugging and refinement. I decide which changes are kept, and I am responsible for every result. Reporting each measurement with its uncertainty is a habit from my training in geomatics.

## Cite and license

Run `python -m unittest discover -s tests -v` after installing. The benchmark is reproducible with the scripts in [benchmark/](benchmark/README.md). Browser and release checks are in [CONTRIBUTING.md](CONTRIBUTING.md).

Cite with [CITATION.cff](CITATION.cff) and acknowledge Charlton and colleagues' RRest method. Source origins are in [PROVENANCE.md](PROVENANCE.md). Released under [GPL-3.0-or-later](LICENSE) because its breath counter adapts code from RRest, which is GPL. This is an unpublished release candidate (0.2.0rc1).

Questions, a bug, or used it in your own work? [Open an issue](https://github.com/Kushrishi/breathlens/issues/new/choose).
