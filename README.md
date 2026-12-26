# BreathLens

[![CI](https://github.com/Kushrishi/breathlens/actions/workflows/ci.yml/badge.svg)](https://github.com/Kushrishi/breathlens/actions/workflows/ci.yml)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/license-GPL--3.0--or--later-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)

**Can a fingertip pulse sensor measure breathing rate and show its work?**

Breathing changes a fingertip pulse signal (PPG) in three ways. BreathLens estimates a rate from each, combines them, shows why each reading was given or held back, and puts a 90% range on it. Research software, not for clinical use.

[Try it](https://kushrishi.com/examples/breathlens/) · [Write-up](https://kushrishi.com/research/breathlens) · [Benchmark](docs/benchmark.md) · [How far to trust this](trust/README.md)

![Dot chart of four held-out tests. The learned 90% range held the reference rate 87.2% of the time in the first test (93 patients, mostly ventilated) and 88.7% in a second test of 149 cases under general anaesthesia (assumed ventilated), both above a dashed 85% target. For 292 cases (279 patients) breathing on their own it held 73.3%, below the target. A fixed-width range, 1.5 to 1.8 times as wide, held 90.6%, 91.5% and 81.2%. A fourth row shows the range rebuilt around the neural network on 67 adults at rest from a new dataset: it held 87.6%, above the target, where a wider fixed range held 79.0%.](docs/assets/overview.png)

*Share of readings whose 90% range held the reference rate, in unseen patients.*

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

## Result

On three public datasets with an independent breathing reference, the hybrid estimator's median error per recording on 64-second windows was:

| Dataset | Recordings | Median error (breaths/min) | Role |
| --- | ---: | ---: | --- |
| CapnoBase | 42 | 0.51 | Used to choose the method |
| BIDMC | 53 | 1.83 | Seen before the method was fixed |
| VitalDB (surgical) | 35 | 1.88 | Held out, opened after the method was fixed |

It gave an estimate in every window. For context, Pimentel et al. (IEEE TBME 2017) report 1.9 and 2.7 breaths/min on CapnoBase and BIDMC for their own autoregressive method with a quality index. They processed the reference differently, so this is a rough comparison, not a head-to-head one. On BIDMC the hybrid was not better than BreathLens's default estimator, and on CapnoBase it tied a reimplementation of Pimentel et al.'s autoregressive method (0.51 each), so it does not beat that method there. Against published networks trained on BIDMC, the hybrid ranks last of six, and BreathLens's own network, never trained on BIDMC, ranks first by mean per-patient error (1.23 against 1.66 breaths/min for RRWaveNet), with limits listed in the [benchmark](docs/benchmark.md).

In the form cleared pulse oximeters state accuracy, the held-out root-mean-square error was 2.74 breaths/min (95% interval 2.22 to 3.31), with a mean error of −0.25. A cleared hospital device states 3 and 1, so meeting that figure is not yet shown ([details](docs/benchmark.md#against-a-cleared-devices-accuracy-figures)).

Paired comparisons, all methods, and limits: [docs/benchmark.md](docs/benchmark.md). This is a research benchmark, not a clinical validation.

### Learned components, tested on 93 new patients

Two learned parts were tested once, on 93 VitalDB surgical patients that no model had seen. The protocol was committed before the data was downloaded ([details](docs/learned.md)).

- Every hybrid reading gets a 90% range from a small tree model that reads 30 signal-quality measures of each minute. The ranges contained the reference 87.2% of the time (95% interval 82.6 to 91.2) and were narrower on average than a fixed-width range (±3.3 against ±5.8 breaths/min), which covered more often (90.6%). After the test, the learned 95% range covered more often than the fixed 90% range (94.8% against 90.6%) and was still about a fifth narrower (±4.5 against ±5.8). On a second test of 292 cases (279 patients) breathing on their own they held only 73.3% of the time. That failed the pre-set target of 85%, so the range is not reliable for spontaneous breathing yet. A new range centred on the neural network's estimate ([range v3](benchmark/learned/PROTOCOL_RANGE_V3.md)) then passed all its pre-set tests on 67 adults at rest from an open dataset BreathLens had not used before (Auricle): it held 87.6% of the time (83.6 to 90.9), a little under its 90% target, with ranges less than half as wide as range v2. That is an interim test with an automatic belt reference; the main test, on MIMIC-III-Ext-PPG, is still to come, and the package still ships range v1. On 194 ICU adults from another open set (MIMIC PERform) it held only 79.8% of the time (75.1 to 83.9), failing the same 85% target, though the network again beat the hybrid ([details](docs/learned.md)). On wrist PPG from 15 people in WESAD, which it had never seen, the range held (91.8%) but was wide, and the network ranked 5th of 8 against published networks that were trained on WESAD ([details](docs/learned.md)). A narrower wrist range built on WESAD then failed its one fresh test on PPG-DaLiA (59.9% against the 85% target), and on that daily-life data the network ranked 7th of 8. The half of readings it trusted most had half the error of those picked by the old agreement rule (0.68 against 1.47 breaths/min). It does not carry over to simulated phone-camera signals. Only readings with a consistent reference were scored: 93% to 99% of one-minute windows in ventilated surgical patients, but 25% to 58% in every other set (VitalDB breathing on their own 51%, Auricle 25%, PERform AF 58%, PERform adults 56%, MIMIC-IV 47%), so coverage figures describe the clearer readings.
- A small convolutional network estimates the rate from the three breathing signals directly. Its accuracy depends on how the patient breathes. Median per-patient error, network against hybrid: 0.18 against 1.28 for 149 cases under general anaesthesia (assumed ventilated; ventilation is not recorded) and 1.65 against 2.76 for 292 cases (279 patients) breathing on their own (second held-out test). It was more accurate for 143 of 149 and 216 of 292 cases. The first test's 0.19 against 1.60 (93 patients) was mostly ventilated patients. At abnormal rates the network's estimate is pulled toward normal (median error −8 to −12 breaths/min at 21 or more on development data), so it under-reports fast breathing ([details](docs/learned.md#limits)).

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
| `docs/` | Benchmark report and input format |

## How I work

I set the question for each project, fix the test plan and the held-out data in the repository before the main results are run, and decide what the results show, including when a method fails. AI tools were used to assist with software development and technical implementation, including code generation, debugging and refinement. I decide which changes are kept, and I am responsible for every result. Reporting each measurement with its uncertainty is a habit from my training in geomatics.

## Reproduce, cite and license

Run `python -m unittest discover -s tests -v` after installing. The benchmark is reproducible with the scripts in [benchmark/](benchmark/README.md). Browser and release checks are in [CONTRIBUTING.md](CONTRIBUTING.md).

Cite with [CITATION.cff](CITATION.cff) and acknowledge Charlton and colleagues' RRest method. Source origins are in [PROVENANCE.md](PROVENANCE.md). Released under [GPL-3.0-or-later](LICENSE) because its breath counter adapts code from RRest, which is GPL. This is an unpublished release candidate (0.2.0rc1).

Questions, a bug, or used it in your own work? [Open an issue](https://github.com/Kushrishi/breathlens/issues/new/choose).
