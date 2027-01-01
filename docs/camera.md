# Breathing rate from a phone camera

[Stored example](https://kushrishi.com/breathe) · [source](../web/camera/) · [protocol](../benchmark/camera/PROTOCOL.md)

**1 January 2027: the live camera reading is paused.** BreathLens is now studied as research into when these estimates fail, and a reading of your own breathing from an untested phone page could be relied on when it shouldn't be. The page runs only the stored example below; the camera code stays here unchanged and is switched off by `LIVE_PAUSED` in `web/camera/app.js`. The rest of this page describes the page as it was built and tested.

Hold a fingertip over the phone's back camera and light for about a minute. The page reads the pulse from the light that passes through the finger, runs BreathLens on it, and gives a breathing rate with a 90% range. Everything runs on the phone: frames are averaged to three numbers on a 40 by 30 canvas and thrown away. Nothing is recorded or uploaded. It is research software, not a medical device.

## What it does

1. Camera: rear camera at 30 frames/s, light (torch) on where the browser allows it, exposure and white balance held after the finger settles where the browser allows it. Each frame's centre is averaged per colour, timed by the frame's own timestamp, and resampled to a steady 30 Hz.
2. Finger and quality: a finger is assumed when red dominates the frame. Every second, the last 10 s go through a quality check learned from real phone recordings (below). The page uses whichever of red or green scores better in the first 10 s.
3. Reading: every 3 s after the first 64 s, BreathLens's hybrid estimator runs on the last 64 s: three breathing signals from the pulse (baseline, pulse height, beat timing), a counted rate and a spectral rate for each, and their median. This is the same code as the Python package, ported to JavaScript so the page needs no 30 MB Python download; the port matches Python within 2e-13 breaths/min on 8,956 test windows. The latest reading is pinned in the live panel. About 30 s after the first reading the camera turns off and the page shows the last reading with its range, which can be shared or copied as JSON. Leaving the page also turns the camera off and keeps the reading on screen.
4. Range: a 90% range from split conformal calibration: the more the six rates disagree, the wider the range. A reading is withheld when the rates cannot be computed or the pulse quality was poor for most of the minute.
5. Finding the lens, heat and movement: phones with several back lenses often put the light beside a lens the browser does not use. The page shows a small live preview and two meters (light through the finger, how evenly the lens is covered), opens a camera that can control the light when the first one cannot, and offers a Switch camera button. The light gets warm, so the camera and light turn off after 3 minutes, or after 30 s without a finger. The phone's motion sensor is read once a second: while the acceleration varies by more than 0.15 m/s² (SD within a second), the page asks the user to hold still, and a reading is withheld if that was true for more than a fifth of its minute. While the finger is placed, the guide line names the problem it sees: no red (lens not found), covered but dark (the finger covers a lens but the light does not pass through it, usually because it misses the flash), evenly bright but not red (light getting round the finger), uneven red (lens partly covered), and weak pulse (often pressing too hard). The lens in use is named under the preview. These thresholds are design choices, not fitted to data. They come from the first real-phone tests (December 2026): on a Galaxy S26 Ultra the light sat next to a small lens while the main lens did the measuring, and a reading in a moving car did not work.
6. Self-check: an optional breathing guide (6, 10, 15 or 20 breaths/min) lets anyone check the reading against a known rate, as Lázaro et al. (2015) did with a metronome. Results are kept only in the browser and can be downloaded.

The reading is reported the same way as the other projects: the value, "90% range LOW to HIGH", a "Checked on" line with its evidence level, and a "Not checked" line.

## How it was tested

The order of decisions is in [benchmark/camera/PROTOCOL.md](../benchmark/camera/PROTOCOL.md), committed before the tests ran. Results are in `benchmark/results/camera_*.json`.

| Test | Data | Result |
| --- | --- | --- |
| Quality check | BUT PPG 2.0.0: 3,888 ten-second phone-camera recordings, 50 people, experts' labels | AUC 0.83 (95% CI 0.79 to 0.87), 5-fold cross-validation with each person in one fold |
| Range, pulse oximeter signal | VitalDB, 35 surgical cases, 4,478 windows; not used to build the method or range | held the reference in 93% of windows; median width 10.6 breaths/min |
| Range, simulated camera, typical | same cases, made to look like a phone camera | 84% coverage; per-case error median 2.5 (IQR 1.2 to 5.5) breaths/min |
| Range, simulated camera, hard | adds drift, a brightness step, more noise and dropped frames | 80% coverage; per-case error median 2.4 (IQR 1.9 to 5.9) |
| As the page computes it (typical) | 120 s buffer, window ending at the newest sample | 85% coverage; per-case error median 2.3 |
| Whole page in Chrome | fake camera playing a video made from the stored example | reading 18, range 10 to 25; reference about 21 to 23 |
| Movement in Chrome | same fake camera plus simulated shaking (about 0.9 m/s² SD) | "hold still" shown; reading withheld |

So the range holds on the pulse oximeter signals it was calibrated for but is too narrow on camera-like signals: it held the reference rate 84% of the time, not 90%. The page says so next to every reading.

How the camera imitation was built: brightness falls as blood rises, with the pulse size (0.48% of brightness) and noise (8% of the pulse, 20% for "hard") taken from the median and 90th percentile of BUT PPG's good recordings, 30 frames/s with 3 ms timing jitter and 1 to 3% dropped frames ([simulate.py](../benchmark/camera/simulate.py)).

The quality check is a logistic regression on seven features of 10 s of signal: how concentrated the spectrum is at the pulse rate, beat shape consistency, beat interval variation, agreement of beat and spectral pulse rates, slow drift, kurtosis and pulse size. At its threshold it rejects 90% of recordings the experts rated poor and keeps 58% of those they rated good. On recordings rated good, the beat detector's pulse rate was within 5 beats/min of the ECG in 74% (red) and 77% (green).

## How it compares

| Study | Phone signal | Breathing reference | Result |
| --- | --- | --- | --- |
| Karlen et al., IEEE JBHI 2015 | Samsung Galaxy Ace, 20 frames/s, 19 adults, 60 s | capnography, spontaneous breathing | RMSE 6.0 breaths/min (2.3 for a pulse oximeter on the same people), 27% withheld |
| Lázaro et al., Physiol. Meas. 2015 | iPhone 4S, iPod 5, HTC One M8, 30 young adults | metronome, 12 to 36 breaths/min | median relative error about 1% at normal rates, worse above 30 |
| Nam et al., PLoS One 2016 | front camera watching the chest (finger on the back camera gave heart rate only), 11 adults | chest belts, mostly metronome-paced | median error about 1 to 1.6% paced, 3.8% spontaneous |
| Bae et al., Commun. Med. 2022 (Google) | finger on Pixel 3 back camera for heart rate, 95 people; breathing came from the front camera watching the chest (Pixel 4, 50 people) | reference devices | heart rate MAPE 1.6%; breathing MAE 0.78 breaths/min (front camera, not fingertip) |
| This page | any phone browser, no install | none yet on phones; simulated camera on VitalDB with capnography | 90% range shown with each reading; measured coverage 84% on simulated camera signals |

Differences: the earlier studies needed a custom app on specific phones and report error after the fact; this page runs in any modern phone browser, shows a range with every reading, says how often that range was right in testing, and lets each user test it on themselves.

Fingertip guidance in the best-documented system (Bae et al. 2022): it picks the part of the frame with the best signal, gives no reading below a set signal-to-noise level, suppresses large motion-related changes, allows up to three tries, and was tested with the flash on and off and in dim light. This page does the same kinds of things in a browser: a learned quality gate instead of an SNR cut-off, a motion-sensor gate, a live preview and guide line instead of retries, and a lamp fallback when no light can be turned on. It does not search the frame for the best region; it averages the centre. Neither paper reports finger pressure or heat warnings; this page has both, from real-phone feedback.

## Simulated or real phone

Keep these apart when reading any number on this page.

| What | How it was tested | Status |
| --- | --- | --- |
| Rate and range numbers above | simulated camera signals made from VitalDB, and Chrome with a fake camera playing a made-up video | simulated only |
| Lens choice, light, guide messages, heat and no-finger shutoff, motion gate | Chrome with a fake camera and simulated shaking; lens ordering by unit tests on camera labels | simulated only |
| Galaxy S26 Ultra, Chrome, 15 Dec 2026 | one person, by hand, no breathing reference | ran end to end; the light sat beside a small lens, not the measuring one, and warmed the finger (led to the lens and heat fixes). Not an accuracy result |
| Moving car, 15 Dec 2026 | a friend's phone, by hand | did not work, as expected (led to the motion gate) |
| iPhone, other Android phones | not tried | unknown |

No phone model is claimed to work until a record like the ones above, with a counted or paced reference, is added here.

## What is not known

- No public dataset pairs a minute or more of phone-camera fingertip video with a breathing reference, so the camera itself has not been tested against measured breathing. The simulation copies the camera's timing, noise and drift, not how a finger pressed on a lens carries breathing.
- The range was calibrated on hospital pulse oximeter data and is too narrow on camera-like signals.
- It cannot tell that breathing has stopped. The estimator gives an ordinary-looking rate even when the breathing pattern is removed from a hospital pulse recording ([details](learned.md#when-there-is-no-breathing-signal)).
- On adults at rest with a hospital-type finger sensor, this page's estimator had a larger average error than always answering 16 breaths/min ([details](learned.md#against-using-no-sensor)).
- Not tested on: movement, children, irregular breathing, dark or very cold fingers, every phone model. iPhone torch control needs iOS 17.4 or later; some Android phones do not let the browser hold exposure.

The next step is a small paced-breathing study on real phones: a few people, three guided rates each, run on this page. That would move the camera evidence from "simulated" to "measured".

## Reproduce

```sh
python -m pip install . wfdb scikit-learn vitaldb==1.7.2 playwright==1.62.0
python benchmark/camera/train_quality.py /data/butppg          # BUT PPG 2.0.0 from PhysioNet
python benchmark/camera/conformal.py
python benchmark/camera/run_camera.py /data/vitaldb/vital_files --sums /data/vitaldb/SHA256SUMS.txt
python benchmark/camera/write_evidence.py
python benchmark/camera/make_example.py
python tools/gen_camera_filters.py
python -m unittest tests.test_camera_port
python tools/check_camera.py web/camera --camera
```

Data: BUT PPG 2.0.0 (Nemcova et al., PhysioNet, CC BY 4.0, doi:10.13026/tn53-8153); VitalDB 1.0.0 (PhysioNet open-data bucket); BIDMC record 01 for the stored example (ODC-BY 1.0).

## Installing it

While the live reading was on, the page could be added to the home screen from the browser menu ("Install app" or "Add to Home Screen"), opening full screen and working offline. There is no app-store version: that should wait until the camera has been tested against a known breathing rate on real phones.
