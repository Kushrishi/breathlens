# Breathing rate from a phone camera

`index.html` is a static page: no build step, no server code, no third-party scripts.
Since 1 January 2027 the live camera reading is paused (`LIVE_PAUSED` in `app.js`, and `.live-only` in `index.html`): the page runs only the stored example. Set it to `false` and remove the `.live-only{display:none}` rule to restore it.
Serve this folder over HTTPS (phones only allow the camera on secure pages).

| File | Contents |
| --- | --- |
| `core.js` | BreathLens (beats, channels, Count Advanced, AR spectra, hybrid median) in JavaScript, checked against Python by `tests/test_camera_port.py` |
| `filters.js` | Butterworth sections from SciPy (`tools/gen_camera_filters.py`) |
| `quality.js`, `quality-model.json` | 10 s signal-quality check, trained by `benchmark/camera/train_quality.py` on BUT PPG 2.0.0 (Nemcova et al., PhysioNet, CC BY 4.0) |
| `range-model.json` | 90% range bins from `benchmark/camera/conformal.py` |
| `evidence.json` | "Checked on" and "Not checked" text, written from saved results by `benchmark/camera/write_evidence.py` |
| `example-signal.json` | stored example: BIDMC record 01 (ODC-BY 1.0) made to look like a camera (`benchmark/camera/make_example.py`) |
| `capture.js`, `app.js` | camera choice and switching, torch, exposure lock, frame averaging, motion check, page logic |
| `manifest.webmanifest`, `sw.js`, `icon-*.png` | install to the home screen and work offline |

Write-up and test results: [docs/camera.md](../../docs/camera.md). Browser check:
`python tools/check_camera.py web/camera --camera`.
