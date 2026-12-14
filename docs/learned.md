# A range for every reading

A breathing rate from a pulse sensor is sometimes right to within a breath and
sometimes far off, and the number alone does not say which. BreathLens now gives
each one-minute reading from `--estimator hybrid` a range, for example
"20.4, likely 18.3 to 22.5". A narrow range means the signal was clean and the
methods agreed. A wide one means check this minute.

The protocol, written and committed before the test patients were downloaded, is
in [benchmark/learned/PROTOCOL.md](../benchmark/learned/PROTOCOL.md).

## How it works

1. **Measure the signal quality of the minute.** 30 numbers: how far the six
   rates (three counting, three spectral) agree; heart rate, beat-to-beat
   regularity and the share of implausible beats; how alike the pulse shapes
   are; clipping and skew of the raw signal; how sharp each channel's
   breathing peak is; how the three channels correlate.
2. **Predict the likely size of the error.** A small gradient-boosted tree model
   (300 trees, 15 leaves each) reads those 30 numbers and returns a scale. It
   was trained on 486 recordings from three public datasets: CapnoBase,
   BIDMC and 150 VitalDB surgical cases.
3. **Calibrate.** On a quarter of the training recordings that the model was not
   fitted on, the scale is multiplied by the factor that made 90% of ranges
   contain the reference rate (split conformal prediction). The range is the
   reading plus or minus that amount.

The model ships as a 380 KB JSON file and runs with NumPy, in the command-line
tool and in the browser version. No feature uses the reference rate.

## Result on 93 unseen patients

VitalDB test set: the first 100 cases from ID 3001 upward with both a pulse
oximeter and a capnography breathing rate. 93 had usable data (12,255 one-minute
windows, every 3 s). None of these patients were used in training or
calibration. Intervals are 95% bootstrap intervals over patients.

| Pre-set test | Target | Result | Passed |
| --- | --- | --- | --- |
| Share of 90% ranges that contained the reference | at least 85% | **87.2%** (82.6 to 91.2) | yes |
| Width against a fixed-width range calibrated the same way | whole interval below 1 | **0.57** (0.52 to 0.62) | yes |
| Error in the half of readings the model trusts most, minus the same for the agreement rule | whole interval below 0 | **0.68 vs 1.47** breaths/min, difference −1.10 to −0.53 | yes |

In plain terms: the ranges held about as often as promised, they were 43%
narrower on average than a one-size range (±3.3 against ±5.8 breaths/min), and
the readings the model trusted most were twice as accurate as those picked by
how well the six rates agreed, which is what BreathLens used before.

The 80% and 95% ranges covered 76.1% and 94.8%. Full numbers:
[confidence_vitaldb_test_w60.json](../benchmark/results/learned/confidence_vitaldb_test_w60.json).

### Does it move between datasets?

A recent preprint (preprints.org 202611.1249) found that a learned confidence
check for this task lost its ranking when moved between BIDMC and CapnoBase.
With each training dataset held out in turn (seen during development, so
secondary evidence):

| Held out | 90% coverage | Width vs fixed | Error, most-trusted half: learned vs agreement rule |
| --- | ---: | ---: | --- |
| CapnoBase | 91.2% | 0.61 | 0.19 vs 0.34 |
| BIDMC | 78.8% | 0.71 | 1.06 vs 2.35 |
| VitalDB development | 90.9% | 0.60 | 0.94 vs 1.51 |

The ranking carried over every time. Coverage did not on BIDMC (78.8%), where
errors were larger overall; a fixed-width range under-covered there too (80%).
Training on several datasets at once, including a large surgical one, is the
most likely reason this works where single-dataset training did not, but this
was not tested separately.

### Where it does not hold: phone cameras

On the same 93 patients with the signal degraded to look like a phone camera
(the simulation in [benchmark/camera/](../benchmark/camera/PROTOCOL.md)), errors
roughly doubled and the range did not keep its promise: 81.4% coverage in the
typical condition and 72.1% in the hard one, and its ranking was no better than
the agreement rule. The model never saw camera signals. Use it for clinical
pulse oximeter recordings only.
[Typical](../benchmark/results/learned/confidence_vitaldb_test_camera_typical_w60.json),
[hard](../benchmark/results/learned/confidence_vitaldb_test_camera_hard_w60.json).

## Limits

- Coverage is on average over windows, not for every patient: some patients'
  ranges miss more often than 10%.
- Training and test data are adults in hospital, mostly anaesthetised. Moving,
  awake people, children and wearables are untested.
- A research output, not a clinical alarm limit.

## A neural network that reads the signals directly

The hybrid estimate is a median of six hand-built methods. BreathLens now also
runs a small convolutional network on the same three breathing signals of each
minute and shows its estimate beside the others.

- **Design.** Ten convolution layers and two dense layers (about 800,000
  weights). It outputs a probability for every rate from 4 to 60 breaths/min in
  half-breath steps, and the estimate is the average of that distribution. Three
  copies trained with different seeds are averaged.
- **Training.** The same 486 recordings as the range model. Half of each batch
  is slowed down by a random factor of 1 to 1.5, with the rate label divided to
  match, so the network sees many more breathing rates than the data contains.
- **Shipped** as 4.4 MB of half-precision weights run with NumPy (about 80 ms per
  minute of signal). Its estimates differ from the trained PyTorch model by at
  most 0.007 breaths/min.

**Result on the 93 unseen patients** (pre-set test: the paired difference in
per-patient error, with its whole 95% interval below zero):

| | Network | Hybrid median |
| --- | ---: | ---: |
| Median per-patient error (breaths/min) | **0.19** | 1.60 |
| Patients where it was more accurate | 90 of 93 | 3 of 93 |

Paired difference −1.13 breaths/min (95% CI −1.40 to −0.89): passed. Before the
test, with each training dataset held out in turn (one seed), it was also better
on CapnoBase (0.25 against 0.53), on BIDMC (0.50 against 1.91, the dataset of
spontaneously breathing ICU patients) and on the VitalDB development cases.
[Result file](../benchmark/results/learned/neural_vitaldb_test_w60.json).

Checks added after the result, because 0.19 looked too good: most test patients
were on a ventilator with a steady rate between 10 and 18. Guessing a constant 12
or 14 for everyone gives a median error of 2.0, so the network is not winning
by guessing the usual setting. On the 2,890 windows with a less common rate
(below 11 or above 16) its mean error was 1.14 against 3.32 for the hybrid.

What this does not show: accuracy for awake, moving or spontaneously breathing
people outside hospital (BIDMC is the only such data here, and only in the
held-out-dataset check), or on phone-camera signals. The learned range is still
centred on the hybrid median; a range for the network's estimate needs its own
calibration and test.


## Reproduce

```sh
python -m pip install . scikit-learn==1.10.0 vitaldb==1.7.2 torch
python benchmark/learned/extract.py capnobase /data/capnobase out/w60_capnobase.npz --window 60
python benchmark/learned/extract.py bidmc /data/bidmc/bidmc_csv out/w60_bidmc.npz --window 60
python benchmark/learned/extract.py vitaldb /data/vitaldb/dev out/w60_vdbdev.npz --window 60 \
    --selection benchmark/learned/vitaldb_dev_selection.json --segments 1800,3600,5400 --step 6
python benchmark/learned/confidence.py train out             # rewrites the shipped model
python benchmark/learned/confidence.py lodo out
python benchmark/learned/extract.py vitaldb /data/vitaldb/test out/w60_vdbtest.npz --window 60 \
    --selection benchmark/learned/vitaldb_test_selection.json --segments 3600
python benchmark/learned/confidence.py test out/w60_vdbtest.npz
python benchmark/learned/neural.py lodo out
python benchmark/learned/neural.py train out --out net.pt
python benchmark/learned/neural.py test out/w60_vdbtest.npz --model net.pt
python benchmark/learned/neural.py export out --model net.pt --out src/breathlens_modulation/assets/neural_rate.npz
```

VitalDB files come from the PhysioNet open-data bucket and are checked against
its SHA256SUMS.txt (see [benchmark/README.md](../benchmark/README.md)).
