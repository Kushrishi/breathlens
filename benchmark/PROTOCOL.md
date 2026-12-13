# Benchmark protocol and its history

This file records what was decided before each result was seen. It was kept as
a working note during development on 2026-12-13 and is copied here unchanged in
substance; only formatting and file names were adjusted.

## 1. Before any candidate was scored

Development data: CapnoBase IEEE TBME benchmark (42 x 8 min). Held-out data:
BIDMC (53 x 8 min). The baseline (RRest Count Advanced per channel, median and
SD <= 4 fusion), a reimplementation of the Pimentel et al. (2017) AR method and
HeartPy had already been scored on both datasets with the raw-PPG front end in
`src/breathlens_modulation/ppg.py`. That front end was written once and has not
been changed since; no parameter was tuned on either dataset.

Candidates, all on the same 4 Hz floor/amplitude/interval channels, every
window, no tuning:

- A: median of the three Count Advanced rates (the existing BreathLens median).
- B: Pimentel-style median AR spectrum peak (orders 2-19, 4-65 breaths/min).
- C: median of {three Count Advanced rates, B}.
- D: median of {three Count Advanced rates, three per-channel median-AR peaks}.

Selection rule: lowest mean of the per-record-MAE medians at 32 s and 64 s
windows on CapnoBase, all at 100% coverage. The winner is then run once on BIDMC
and reported whatever the result. Secondary, reported but not used for
selection: withholding a window when the SD of the candidate's inputs exceeds 4
breaths/min, as in Karlen's fusion rule.

Outcome on CapnoBase: D was selected (0.78 and 0.51; A 1.79 and 1.52; B 1.09 and
0.51; C 1.36 and 1.12).

## 2. After the BIDMC run, before any VitalDB data was opened

BIDMC result: D did not beat A when paired by record (D better in 23 of 53
records at 64 s), although D's per-record-MAE median was lower. Because BIDMC
has now informed us, a third, untouched dataset was added as the final held-out
test. No candidate, parameter or rule was changed before it ran.

- Dataset: VitalDB 1.0.0 on the PhysioNet open-data bucket (physionet-open on
  S3), files checked against the bucket's SHA256SUMS.txt.
- Cases: the first 40 case ids in ascending order whose .vital file contains
  both SNUADC/PLETH and Primus/RR_CO2 (`vitaldb_selection.json`; 40 of the
  first 41 ids qualified). No other selection.
- Segment: recording seconds 3600 to 4080 (minute 60 to 68) of each case.
- Reference: the anaesthesia machine's capnography respiratory rate
  (Primus/RR_CO2, numeric). For a window, the reference is the median of the
  numeric samples in the window; the window is excluded if fewer than 3 samples
  exist or their range exceeds 2 breaths/min (mirrors the BIDMC agreement rule).
- Missing PLETH samples in the segment are linearly interpolated for extraction,
  and any window that contains an originally missing PLETH sample is excluded
  from scoring for every method. A case whose segment has no PLETH or no
  reference is skipped (5 of 40 were).
- Methods: A, B, C, D and the gated variants, same windows (32 s and 64 s, 3 s
  step). Reported whatever the result.

## 3. Reference definitions (fixed before the first run)

- CapnoBase: rate from consecutive capnogram start-of-expiration labels inside
  the window, (n-1)/(last-first); windows touching a labelled CO2 artefact are
  excluded.
- BIDMC: the same count-based rate for each of the two annotators; the window
  is excluded when the annotators differ by more than 2 breaths/min, otherwise
  their mean is used.

## 4. Analyses added after results were seen (labelled post hoc in the report)

- VitalDB windows whose reference is below 4 breaths/min (capnography reading 0
  to 2, that is no detected breathing, while the ventilator runs) fall outside
  every method's range. A sensitivity summary excluding them is reported
  separately; the primary VitalDB numbers keep them, as pre-declared.
- 60 s non-overlapping windows, the lab's native unit, are reported as a
  secondary view.

## 5. Added after an in-project review (2026-12-13, after all results above)

These notes were written after every result had been seen. They correct how the
sections above can be read; they did not change any method or result.

- Because A and B had been scored on BIDMC before candidates C and D were
  defined, and D combines them, BIDMC is a validation set for D, not a clean
  held-out set as section 1 calls it. Only VitalDB (section 2) was opened after
  D was fixed.
- Section 1 says the front end "has not been changed since". The repository
  cannot confirm that order, because the work was committed in one commit.
- "100% coverage" in section 1 is approximate at 32 s: A, C and D have an
  estimate in 99.96% of CapnoBase windows.
- The windows with a VitalDB reference below 4 breaths/min come from case 0009
  (35 of its 37 windows at 64 s); at 32 s there are 40 such windows, 36 from
  0009 and 4 from 0018.
