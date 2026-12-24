# Interim fresh test: MIMIC PERform training and testing sets (adults)

Written on 2026-12-16, before any of these data were downloaded. Nothing is
fitted on these data; range v3, range v4, the network and the hybrid are used
exactly as frozen.

## Why

MIMIC-III-Ext-PPG, the main fresh test, waits on credentialed access. The MIMIC
PERform training and testing sets are open, come from critically ill adults on
bedside monitors, and have never been used by this repository. Only the AF set
from the same collection was used (`PROTOCOL_AF.md`). They give a fresh test of
range v3 and of the network against the hybrid in a setting unlike VitalDB
surgery or Auricle rest.

## Data

MIMIC PERform Training Dataset and MIMIC PERform Testing Dataset (Charlton et
al., Zenodo 6950488, CC BY 4.0; from the MIMIC-III Waveform Database): each has
10-minute recordings of PPG, ECG and impedance respiration at 125 Hz for 100
adults and 100 neonates. **Adults only** (`mimic_perform_train_a_wfdb.zip`,
`mimic_perform_test_a_wfdb.zip`): the estimators were never built for neonatal
breathing rates. The SHA-256 of each zip is recorded.

* **Reference:** the impedance signal, counted by the two breath detectors frozen
  for Auricle (`auricle.py`); a 60-second window is kept only when they agree
  within 2 breaths/min, as in the AF test.
* **Windows:** 60 seconds every 3 seconds. People with fewer than 10 kept
  windows are left out and counted.
* **Already seen people:** a record that matches a MIMIC PERform AF record
  (`af_records.json`) by MIMIC-III subject ID or by any 10-second PPG segment
  hash is removed before scoring and counted. The same applies between the two
  sets: a person in both is scored once, in the training set.
* The two sets are pooled for the pre-set tests (up to 200 adults); each set is
  also reported on its own.

**Source correction (2026-12-16, before any data was read):** the first run
asked Zenodo record 6807403 (the AF set's record) for these files and got
"not found"; nothing was downloaded. The training and testing zips are in
record 6950488, an earlier version of the same MIMIC PERform record, as linked
from the dataset documentation. Only the download address changed.

## Pre-set tests

Ventilation status is not given, so the spontaneous-breathing range is primary
and the ventilated range is reported next to it.

1. **Range v3 coverage:** 90% range (spontaneous multiplier) covers at least 85%
   of windows (the Auricle bar). Interval: person bootstrap, 4,000 draws,
   reported.
2. **Network against hybrid:** per-person mean absolute error, network minus
   hybrid. The network is more accurate only if the upper end of the 95% person
   bootstrap interval of the mean difference is below 0; less accurate if the
   lower end is above 0; otherwise not established.

Secondary, reported whatever the result: v3 mean half-width; share of people at
80% coverage or more, v3 and v4; per-person median error of each estimator;
network root-mean-square error with the device-form rule of
`PROTOCOL_MIMIC.md` (whole interval below 3 breaths/min); each set alone.

## Published comparable

No published breathing-rate result on these two sets was found (web search on
2026-12-16 for "MIMIC PERform" with respiratory rate and PPG). The result will
say "no published comparable on this data". The best published result on
MIMIC PPG overall is Moulaeifard et al. 2026 on MIMIC-III-Ext-PPG, a different
set of segments; it is the bar for that test (`PROTOCOL_MIMIC.md`), not this one.

## Overlap with MIMIC-III-Ext-PPG

Both come from MIMIC-III waveforms. Rule, frozen now: before MIMIC-III-Ext-PPG
is scored, its records that match any record here (subject ID or 10-second PPG
segment hash, saved in `perform_records.json`) are removed and counted, as for
the AF set.

## Limits

* Impedance breathing in ICU patients is noisy; the two-detector agreement rule
  keeps the clearer minutes, so the test covers those minutes only.
* Ten minutes per person: about 180 overlapping windows each, so people, not
  windows, set the width of every interval.

## Files

`perform_test.py`, `tests/test_perform.py`, `.github/workflows/perform-test.yml`
(started by hand after this protocol is merged; pushes `perform_summary.json`
and `perform_records.json` to a branch).

## Amendment, 24 December 2026: whole-subject removal replaces segment hashes

Made before any MIMIC-III-Ext-PPG file was downloaded (credentialed access still
pending), in the same commit as `PROTOCOL_EXT_PPG_RATE.md`. The same amendment
is made in `PROTOCOL_MIMIC.md`, `PROTOCOL_AF.md` and `PROTOCOL_PERFORM.md`.

The segment-hash half of the overlap rule cannot be applied. The PERform and AF
hashes are of 10 s windows z-scored over each 10-minute record, which cannot
align with Ext-PPG's 30 s segments. It is replaced by whole-subject removal:
every Ext-PPG subject that is mapped (117 subjects, `perform_subjects.json`), or
that has any record whose waveform record number matches one of the 234 PERform
or AF source records, is removed with all its records and counted. If either
match count is zero, `ext_ppg_rate.py` stops until a dated note explains it.
