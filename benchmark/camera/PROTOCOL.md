# Phone-camera page: protocol

Written on 2026-12-14 before any of the tests below were run. Committed on its own,
before the code that produces the results, so the order is visible in Git history.

## What is fixed before testing

1. **Estimator.** The camera page reports the hybrid median (method D in
   [../PROTOCOL.md](../PROTOCOL.md)) on the latest 64 s window, recomputed every 3 s.
   It runs the JavaScript port in `web/camera/core.js`, which must match the Python
   package within 1e-6 breaths/min (`tests/test_camera_port.py`).
2. **Camera signal.** Frame brightness (mean of the frame's centre region) of one
   colour channel, resampled by linear interpolation to a uniform 30 Hz clock from the
   frame timestamps. Brightness is used as is, not inverted: on BUT PPG good-quality
   records, heart rate from the beat detector was within 5 beats/min of the ECG
   reference in 74% (red) and 77% (green) of records this way, against 61% and 64% inverted.
   This choice used BUT PPG only, which has no breathing reference.
3. **Quality check.** Logistic regression on seven features of each 10 s of signal,
   trained on BUT PPG (`train_quality.py`). Threshold: rejects 90% of poor-quality
   recordings in subject-wise cross-validation.
4. **90% range.** Split conformal, Mondrian by the sample SD of the six input rates,
   bins [0,1), [1,2), [2,3), [3,4), [4,6), [6, inf) breaths/min. Calibration data:
   every 64 s window of CapnoBase and BIDMC in `benchmark/results/*_w64_s3.json.gz`
   (both already used to build the method). Residual = reference minus D. Range =
   [D + q05, D + q95] with the finite-sample order statistics
   floor(0.05 (n+1)) and ceil(0.95 (n+1)) of the bin's residuals. The range is
   computed but not shown when the six rates are not all finite.
5. **Simulated camera conditions** (`simulate.py`), parameters from BUT PPG:
   brightness = 200 minus 0.0048 x 200 x (PPG scaled to unit pulse-band SD), the
   median perfusion of good BUT PPG records; frames at 30 fps with 3 ms timing jitter;
   then two conditions:
   - *typical*: 1% dropped frames, white noise at 0.08 x pulse-band SD (median of good
     BUT PPG records);
   - *hard*: 3% dropped frames, noise at 0.20 x (90th percentile of good records),
     slow baseline drift (random walk low-passed at 0.1 Hz, SD equal to the pulse SD)
     and one brightness step of 3 pulse SDs at a random time.
   Seeds are fixed per record.

## Tests, reported whatever the result

- **A. Port check.** JavaScript against Python on the BIDMC example and synthetic
  signals (unit test), and on every simulated VitalDB window of test C.
- **B. Range coverage on clean data.** Share of VitalDB 64 s windows (35 cases,
  `benchmark/results/vitaldb_w64_s3.json.gz`) whose reference lies inside the range,
  pooled and per case, and the median range width. VitalDB was not used to build the
  method or the range.
- **C. Simulated camera conditions.** Same 35 VitalDB cases and windows: per-record
  MAE median of D, and range coverage, for the typical and hard conditions.
- **D. Quality check.** Subject-wise cross-validated AUC on BUT PPG with a 95%
  subject-bootstrap interval.

## What these tests cannot show

No dataset here pairs a phone-camera fingertip recording of a minute or more with a
breathing reference. Tests B and C use clinical pulse oximeter PPG; C only imitates
the camera's timing, noise and drift. How a finger pressed on a phone lens carries
breathing modulation is not tested. The page's paced-breathing check exists for that,
following Lázaro et al. (Physiol. Meas. 2015), who used a metronome as the reference.
