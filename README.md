# BreathLens

[![CI](https://github.com/Kushrishi/breathlens/actions/workflows/ci.yml/badge.svg)](https://github.com/Kushrishi/breathlens/actions/workflows/ci.yml)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/license-GPL--3.0--or--later-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)

**Breathing rate from a fingertip pulse sensor, with the reason behind each reading.**

A pulse oximeter records the pulse at the fingertip (a photoplethysmogram, or PPG). Breathing changes that signal in three small ways: the baseline drifts, the pulse height varies and the beat-to-beat timing shifts. BreathLens estimates breathing rate from each of the three, combines them, and shows every step, so you can see why an estimate was given or withheld.

[Try it on your recording](https://kushrishi.com/examples/breathlens/) · [How far to trust this](trust/README.md) · [Worked example](https://kushrishi.com/examples/breathlens/modulation-lab.html) · [Write-up](https://kushrishi.com/research/breathlens) · [Benchmark](docs/benchmark.md) · [Input format](docs/input-format.md)

![Dot chart of error per patient recording on three public datasets. Most recordings sit below 3 breaths per minute. Medians are 0.51 on CapnoBase, 1.83 on BIDMC and 1.88 on VitalDB.](docs/assets/overview.png)

*Average error for each recording, in breaths per minute, on 64-second windows. Lower is better. The method was tuned on CapnoBase, BIDMC had been seen before, and VitalDB was opened only after the method was fixed.*

## Result

On three public datasets with an independent breathing reference, the hybrid estimator's median error per recording on 64-second windows was:

| Dataset | Recordings | Median error (breaths/min) | Role |
| --- | ---: | ---: | --- |
| CapnoBase | 42 | 0.51 | Used to choose the method |
| BIDMC | 53 | 1.83 | Seen before the method was fixed |
| VitalDB (surgical) | 35 | 1.88 | Held out, opened after the method was fixed |

It gave an estimate in every window. For context, Pimentel et al. (IEEE TBME 2017) report 1.9 and 2.7 breaths/min on CapnoBase and BIDMC for their own autoregressive method with a quality index, using different reference processing, so the comparison is indicative rather than head to head. On BIDMC the hybrid was not better than BreathLens's default estimator.

Paired comparisons, all methods, and limits: [docs/benchmark.md](docs/benchmark.md). This is a research benchmark, not a clinical validation.

## Try it

**With your phone's camera.** [Open kushrishi.com/breathe](https://kushrishi.com/breathe) on a phone, rest a fingertip on the back camera and light for about a minute, and get a breathing rate with a 90% range. It runs on the phone and nothing is uploaded. A breathing guide lets you check it against a known rate. How it was built and tested, including where the range falls short: [docs/camera.md](docs/camera.md).

**On your own recording, in the browser.** [Open BreathLens](https://kushrishi.com/examples/breathlens/), choose a CSV of fingertip pulse (PPG) samples and get the breathing rate for each minute, with the lab below for every minute. Or press **Try a public recording** to run it on a BIDMC hospital recording next to its reference. The file is read in the browser and not uploaded ([source](web/)).

**The lab on a worked example.** Open the [example](https://kushrishi.com/examples/breathlens/modulation-lab.html) (or [examples/Modulation_Lab.html](examples/Modulation_Lab.html) from a download, which works offline). Select **Next exception** to jump to the minute ending at 04:00: two signals say 20 breaths/min and one says 40, so the agreement estimate is withheld. Click a trace to compare all three at one instant, add a note and **Export investigation**.

**On your own recording.** Python 3.11 or newer:

```sh
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
python -m pip install .
breathlens-modulation demo --minutes 8 --out example-run
breathlens-modulation ppg recording.csv --fs 125 --column PLETH --estimator hybrid --out ppg-review
```

Open `index.html` in the output folder. `ppg` takes a CSV with a header row, the sampling rate and the PPG column name. To start from signals you already extracted, use `breathlens-modulation inspect channels.csv --out review` ([format](docs/input-format.md)).

![The lab at the fourth minute: three breathing signals, their rates and the withheld agreement estimate](docs/modulation-lab.png)

## How it works

1. **Find each pulse** in the raw PPG and measure its floor, height and the time since the previous pulse.
2. **Resample** the three series to a common 4 Hz clock and band-pass them to 4 to 60 breaths/min.
3. **Estimate a rate per signal** each minute by counting breaths (Count Advanced, adapted from Charlton's RRest), and with `--estimator hybrid` also from an autoregressive spectrum.
4. **Combine.** Report the median, and an agreement estimate only when the rates' standard deviation is at most 4 breaths/min. Otherwise the estimate is withheld and the lab shows why.

The counting method is checked against RRest's own code: run in GNU Octave on 237 fixed windows, every rate agrees within 1e-9 breaths/min ([details](tests/fixtures/rrest_v3/README.md)). Signals with repeated equal samples, such as whole-millisecond pulse intervals, can make the counter miss breaths; `inspect` warns about this and `--merge-plateaus` handles it ([known limitation](docs/input-format.md#known-limitation)).

## Repository layout

| Folder | Contents |
| --- | --- |
| `src/breathlens_modulation/` | Pulse detection, rate estimators and the command-line tool |
| `examples/` | The offline browser lab and a small test recording |
| `benchmark/` | Dataset loaders, the benchmark protocol and saved results (data not redistributed) |
| `tests/` | Unit tests and the RRest cross-check fixtures |
| `tools/` | Browser and release checks |
| `docs/` | Benchmark report and input format |

## Reproduce, cite and license

Run `python -m unittest discover -s tests -v` after installing. The benchmark is reproducible with the scripts in [benchmark/](benchmark/README.md). Browser and release checks are in [CONTRIBUTING.md](CONTRIBUTING.md).

Cite with [CITATION.cff](CITATION.cff) and acknowledge Charlton and colleagues' RRest method. Source origins are in [PROVENANCE.md](PROVENANCE.md). Released under [GPL-3.0-or-later](LICENSE); this is an unpublished release candidate (0.2.0rc1).
