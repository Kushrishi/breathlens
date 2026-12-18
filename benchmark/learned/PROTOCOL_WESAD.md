# Fresh test on WESAD wrist PPG, against published networks

**Fixed on 18 December 2026, before WESAD was downloaded.** Nothing in BreathLens
has used WESAD (`PROTOCOL_AURICLE.md` lists it as not used). Nothing is fitted
or tuned here.

## Question

BreathLens was built on fingertip and bedside PPG. On wrist PPG from a
consumer-grade wearable, recorded while people sit, stand, read, speak and do
mental arithmetic, how accurate is the shipped network, how does it rank
against published networks on the same data, and does the 90% range hold?
"Wearables" is a stated untested limit in the CMBEC draft; this tests it.

## Data

WESAD (Schmidt et al., ICMI 2018, doi 10.1145/3242969.3242985): 15 people, about
two hours each, wrist blood volume pulse at 64 Hz (Empatica E4) and chest
respiration at 700 Hz (RespiBAN), recorded together. Terms: scientific,
non-commercial use with credit. Downloaded in Actions; no signal, window or
feature file is stored, uploaded or published, only the summary numbers.

* Both signals are resampled to 125 Hz (polyphase) and cut to the same length.
* **Reference:** the chest respiration signal, counted by the two breath
  detectors frozen for Auricle (`auricle.py`). A 60-second window is kept only
  when they agree within 2 breaths/min, as in the Auricle, AF and MIMIC PERform
  tests. No windows are removed for movement.
* **Windows:** 60 seconds every 3 seconds. People with fewer than 10 kept windows
  are left out and counted.
* The pickles are read with a loader that accepts only numpy arrays.

## Published comparable

Per-subject mean absolute error on WESAD, breaths/min. Every method was trained
on WESAD, by leave-one-subject-out or by transfer, so each saw other WESAD people
during training. BreathLens never saw WESAD. Their references and window
selection are their own, so this is the same data and metric, not the same
windows.

| Method | MAE | Window | Source |
| --- | ---: | ---: | --- |
| RRWaveNet, transfer from BIDMC | 1.52 | 64 s | Osathitporn et al. 2023, arXiv 2208.08672, Table III |
| RRWaveNet | 1.92 | 64 s | same, Table II |
| RespWatch | 2.26 | 64 s | same, Table II |
| Bian et al. | 2.45 | 64 s | same, Table II |
| Kazemi et al., transfer learning | 3.09 | 32 s | Kazemi et al. 2025, Proc. ACM IMWUT 9(1):7, Table 1 |
| RRWaveNet, as reproduced by Kazemi et al. | 3.38 | 32 s | same |
| Multi-scale CNN | 3.46 | 32 s | same |

The strongest is RRWaveNet with transfer from BIDMC (1.52).

## Pre-set tests

1. **Rank (primary).** Network error per person (mean absolute error over that
   person's kept windows), averaged over people, with a 95% person-bootstrap
   interval (4,000 draws, seed 20261218). Its place among the seven published
   values is set by the point estimate. BreathLens is called better than a
   published method only if the whole interval is below that method's value,
   and worse only if the whole interval is above it; otherwise the two are not
   separated.
2. **Range v3 coverage:** the spontaneous 90% range covers at least 85% of kept
   windows (the Auricle bar), with a person-bootstrap interval.
3. **Network against hybrid:** per-person mean absolute error, network minus
   hybrid, verdict from the 95% interval as in `PROTOCOL_PERFORM.md`.

Secondary, reported whatever the result: standard deviation of per-person
error, range v3 mean half-width, share of people covered at least 80% of the
time (v3 and v4), number of windows kept.

**Power.** With 15 people and a per-person spread near 1 breath/min (RRWaveNet
reports ±0.96), the interval of the mean is about ±0.5, enough to separate
BreathLens from the strongest and weakest published values if it is near
either, not from those close to it.

## Limits

* The comparators were trained on WESAD; BreathLens was not. A rank below them
  is expected and is reported as it falls.
* The agreement rule keeps the windows with the clearest chest breathing, which
  may favour any method; published methods did not use it.
* 15 young adults in one lab; mostly seated.

## Files

`wesad_test.py`, `tests/test_wesad.py`, `.github/workflows/wesad-test.yml`. The
workflow runs on a push to the `wesad-test` branch after this protocol is
committed there, and pushes `wesad_summary.json` to the same branch. The
result goes to `main` through one pull request.
