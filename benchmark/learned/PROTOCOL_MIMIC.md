# MIMIC-III-Ext-PPG: what the fresh test will score

Written on 2026-12-15, before any MIMIC-III-Ext-PPG data was downloaded (the
data needs credentialed PhysioNet access, which is pending). This file lists
every pre-set test that MIMIC will settle, so that none is chosen after the
results are seen. Each range test keeps its own protocol; this file adds one
secondary.

## Range tests (pre-set in their own protocols)

* Range v2: `PROTOCOL_RANGE_V2.md`.
* Range v3: `PROTOCOL_RANGE_V3.md` (three tests at the 90% level).
* Range v4: `PROTOCOL_RANGE_V4.md` (share of people at 80% coverage or more,
  with a width cap against v3).

## Secondary: device-form accuracy

The question: does the estimate reach the accuracy a cleared pulse oximeter
states? On the 35 VitalDB recordings the hybrid estimator's root-mean-square
error was 2.74 breaths/min, but the interval reached 3.31 against the 3
breaths/min that Masimo RRp states (FDA K193242). That scoring form was chosen
after the VitalDB errors were known. MIMIC gives a pre-set, larger test.

* **Measure:** root-mean-square error over every window with a reference of 4
  to 70 breaths/min, for the network estimate and for the hybrid median of six
  rates, each on its own (a window with no estimate is counted, not scored).
* **Interval:** person bootstrap, 4,000 resamples.
* **Verdict per estimator:** "within 3 breaths/min" only if the whole 95%
  interval is below 3; "above" if the whole interval is above 3; otherwise not
  established.
* **Windows:** the same 60-second windows the range tests use. The VitalDB
  figure used 64-second windows; the two numbers are reported side by side, not
  pooled.
* **Code:** `device_rms.py`, test `tests/test_device_rms.py`. Command:
  `python benchmark/learned/device_rms.py WINDOWS.npz --out device_rms_mimic.json`
  per breathing mode file.

## Not retested

The hybrid-versus-default comparison (VitalDB, not established) is not
retested: the network estimate had a lower error than both on every test
since, so the network is what MIMIC tests.

## Limits

A maker's figure comes from its own subjects and reference; this compares
numbers, not devices.

## Overlap with the AF test

MIMIC PERform AF (`PROTOCOL_AF.md`) also comes from MIMIC-III waveforms. Before
MIMIC-III-Ext-PPG is scored, records that match an AF-test record by subject ID
or by 10-second PPG segment hash (`af_records.json`) are removed and counted.
