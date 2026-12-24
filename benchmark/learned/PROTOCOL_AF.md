# Does the range hold in atrial fibrillation?

Written on 2026-12-15, before any MIMIC PERform AF data was downloaded. Nothing
is fitted on these data; ranges v3 and v4 are used exactly as frozen.

## Why

Much of the breathing signal in a PPG comes from beat-to-beat timing (the
respiratory sinus arrhythmia and pulse-interval channels). Atrial fibrillation
makes beat timing irregular, so a range calibrated on people in sinus rhythm
may under-cover in AF. No published PPG breathing-rate range that we found has
been tested in AF.

## Data

MIMIC PERform AF (Charlton et al., Zenodo 6807403, ODC Open Database Licence;
drawn from the MIMIC-III Waveform Database Matched Subset, open access): 20
minutes of bedside-monitor PPG, ECG and impedance respiration at 125 Hz for 35
critically ill adults, 19 in AF and 16 not (labels from the source study,
doi:10.1109/ACCESS.2019.2926199). WFDB files, downloaded in GitHub Actions; the
SHA-256 of each zip is recorded.

* **Reference:** the impedance signal, filtered and counted by the two breath
  detectors frozen for Auricle (`auricle.py`); a 60-second window is kept only
  when they agree within 2 breaths/min. Every minute is scored (no activity
  labels).
* **Windows:** 60 seconds every 3 seconds, as in the second held-out test.
* People with fewer than 10 kept windows are left out and counted.

## Pre-set tests (range v3, spontaneous-breathing multiplier, 90% level)

Ventilation status is not given, so the spontaneous-breathing range is primary;
the ventilated range is reported next to it.

1. **AF coverage at least 85%** (the fresh-test bar used for Auricle).
2. **AF no worse than non-AF by more than 10 points:** the lower end of the 95%
   interval for AF coverage minus non-AF coverage (people bootstrapped within
   each group, 4,000 draws) is above −0.10.

"The range holds in AF" only if both pass. With 19 and 16 people the intervals
will be wide; a failure of test 2 because of width is reported as not
established, not as a failure.

Secondary, reported whatever the result: v3 mean half-width; share of people at
80% coverage or more for v3 and v4; per-person median error of the network and
of the hybrid, per group.

## Overlap with MIMIC-III-Ext-PPG

Both datasets come from MIMIC-III waveforms. This test fits nothing, so overlap
does not leak into any model, but MIMIC-III-Ext-PPG is meant to be fresh
people. Rule, frozen now: before the MIMIC-III-Ext-PPG test is scored, any of
its records whose MIMIC-III subject ID matches a record here (from WFDB record
names or header comments, saved in `af_records.json`), or that shares any
10-second PPG segment hash with a record here (same scaling as `af_test.py`),
is removed and counted. If neither IDs nor hashes can be compared, a matching
rule is written into `PROTOCOL_MIMIC.md` before MIMIC is scored.

## Files

`af_test.py`, `tests/test_af.py`, `.github/workflows/af-test.yml` (started by
hand after this protocol is merged; pushes `af_summary.json` and
`af_records.json` to a branch).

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
