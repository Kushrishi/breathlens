# Fast-breathing failure: fresh pre-set test on MIMIC-III-Ext-PPG

**Frozen by the commit that adds this file, 24 December 2026, before any MIMIC-III-Ext-PPG file was downloaded.** Credentialed access is still pending. Draft 1 and the changes in draft 2 were checked internally before freezing; there was no outside review. The dated amendments to `PROTOCOL_MIMIC.md`, `PROTOCOL_AF.md`, `PROTOCOL_PERFORM.md` and `PROTOCOL_RANGE_V2.md`, `PROTOCOL_RANGE_V3.md`, `PROTOCOL_RANGE_V4.md` and `PROTOCOL_RANGE_V6.md` are in the same commit. Nothing here was tuned on these data. The dataset's structure comes from its public PhysioNet page (v1.1.0, read 24 Dec 2026). The design comes from post hoc findings on Tests 3 to 6, which are seen data.

## Why this test

Six held-out sets were examined post hoc, after every pre-set result was known. In them the network under-read breathing when the reference rate was 25 breaths/min or more. In three of four intensive-care groups the median error was −11.5 to −13.2 breaths/min, and coverage in that band was 44% to 75%. Three explanations remain:

* **(a)** The PPG signal or the estimators fail at fast rates.
* **(b)** Regression to the mean. The bands were defined by an automatic impedance reference, and that reference's own errors push windows into the fast band.
* **(c)** A chance finding among many post hoc cuts.

The draft paper calls the finding a hypothesis. This test is meant to settle it on patients never examined. It also repeats the post hoc fixed-width comparison as a pre-set outcome.

## Data

* **Dataset:** MIMIC-III-Ext-PPG v1.1.0 (PhysioNet, credentialed, DOI 10.13026/r6k1-xt76). It holds 30 s segments at 125 Hz. PPG is in every segment and RESP (impedance) is present where available. The respiratory-rate subset (4,695 subjects, about 5.5 million segments) carries the dataset labels `median_30s_rr` and `resp_sqi`.
* **Test folds only:** `strat_fold` 8 and 9 in the dataset's 0-to-9 numbering, which are the benchmark paper's test folds. They are used once, for this protocol and for the outcomes already listed in `PROTOCOL_MIMIC.md`. The signals and labels of folds 0 to 7 are not analysed here. Their metadata rows are read only for the format checks below.
* **Patients already seen are removed whole,** before any signal is read:
  * every subject mapped from MIMIC PERform and the AF test (117 subjects, `perform_subjects.json`);
  * every subject with any record whose MIMIC-III waveform record number matches one of the 234 PERform or AF source records.

  The counts are reported. This replaces the segment-hash rule (see the amendment to `PROTOCOL_MIMIC.md`).
* **Local machine only.** The data are downloaded to Kush's own computer, checked against PhysioNet's SHA256SUMS, and processed there. No signal, window file, audit image or per-patient row goes to GitHub, GitHub Actions or any cloud service (PhysioNet Credentialed Health Data Use Agreement 1.5.0). Only the aggregate result file is committed.

## Windows and references

* **Window:** 60 s made of two contiguous 30 s segments from the same record and rhythm event. The second segment starts 30 s after the first, within one sample. Segments are paired greedily from the earliest, without overlap. Each window goes through the frozen extraction of Tests 4 to 6 (`extract.process`, window 60 s). The tests' earlier protocols specified windows every 3 s, so this is a dated amendment (below).
* **Preceding window:** the window that ends exactly where this one starts, in the same record and event. If there is none, the window has no preceding reference.
* **Primary reference:** the frozen rule of Tests 4 to 6. The RESP signal is counted by two automatic breath detectors, and the window is kept only when the two agree within 2 breaths/min.
* **Strict reference (secondary):** the primary reference, kept only when all of these hold for both segments:
  * the dataset label `median_30s_rr` (a third detector on the same RESP signal) exists;
  * `resp_sqi` is 0 or more;
  * the two labels lie within 2 breaths/min of the primary reference and of each other.
* **People:** patients with at least 10 scored windows, as in Tests 4 to 6. Breathing mode is not recorded, so the spontaneous-mode ranges are used, as in Tests 3 to 6.

## Fixed in advance

The network, scale model and multipliers are unchanged: v3, v4 and v6 as in the repository at the freezing commit. The fixed-width constants come only from the learned ranges' own calibration windows and are already saved in `posthoc_accuracy.json`:

* ±8.057 breaths/min for v3 (15,983 VitalDB windows);
* ±10.464 for v6 (25,867 windows).

No threshold, multiplier or band is changed on these data. Throughout, "25 or more" means a rate above 24.5; the reference averages two detectors, so it need not be a whole number. This fast-band edge and the other band edges (each band runs above the lower edge up to the upper, at x.5) are those of the post hoc analysis. They were chosen after Tests 3 to 6 were seen and are disclosed as such.

## Primary outcomes (three; Bonferroni, so each interval is at the 98.33% level)

Intervals are percentile bootstraps over patients, 4,000 draws, seed 20261224. Signed error is the network estimate minus the reference. Each statistic uses every window in its set.

* **P1, replication.** The median signed network error in windows whose primary reference is 25 or more.
  * *Confirmed* if the whole interval is below −3 breaths/min, the root-mean-square accuracy that a cleared pulse oximeter states (Masimo RRp, FDA K193242).
  * *Refuted* if the whole interval is above −3.
  * Otherwise *not established*.
* **P2, transient reference-error control.** The same statistic in windows whose preceding window's primary reference is 25 or more. The band is set by a different 60 s of RESP, so a gross reference error confined to one window cannot place that window in the band. A sustained fast state (sustained breathing or a sustained reference fault) is not separated from this by P2; the audit addresses it. Same verdict rule as P1. (Draft 1 banded by the hybrid estimate. That was dropped, because the hybrid shares the PPG signal with the network and is itself biased at fast rates.)
* **P3, fixed width.** The coverage of the constant ±8.057 range minus the coverage of v3, over all windows. The two coverages are reported next to the 85% target.
  * *Constant preferred* if the lower end of the coverage-difference interval is above −2 points **and** the lower end of the width-ratio interval (v3 mean half-width over 8.057) is 1 or more.
  * *Non-inferior coverage, width advantage not shown* if only the first condition holds.
  * Otherwise *not shown*.

  The 2-point margin was chosen after Tests 4 to 6 were seen, and that is stated with the result.
* **Minimum:** P1 and P2 each need at least 100 patients with 10 or more windows in their set; P3 needs at least 100 patients. With fewer, that outcome is *not established*. Every window in the set is used, not only those of the counted patients. There is no other rescue, and the minimum is never lowered after any count is seen.

## Blinded audit of the reference (fixed now; done before any estimate exists)

**Purpose.** To decide whether a confirmed under-reading is measured against correct breath counts.

**Sample.** After the reference stage and before extraction, the script draws a sample from the references alone:

* 200 windows with a reference of 25 or more (a patient with probability proportional to its fast windows, then one of its windows);
* 40 decoy windows at 12 to 20, so that no fast rhythm is implied;
* 20 of the fast windows shown a second time.

**Counting.** Kush counts breaths on images that show only 60 s of RESP: no estimate, reference, band or role. He is therefore blind to the reference and the estimate, but not to the likely band, which a fast trace shows. He works in one or two sittings. Uncountable windows are entered as 'x'; an empty cell means unfinished. He knows the hypothesis, and this is stated with the result. The key file stays separate until the sheet is complete.

**Order, enforced by the code.** `audit-draw` never overwrites an existing draw or sheet. `extract` stops unless every cell is filled, and records the sheet's SHA-256 before any estimate is computed. `score` stops if the sheet's hash differs from that record, or if a result already exists. A crash that wrote no result leaves nothing behind, so `score` can be run again. If the audit is abandoned, the reason is recorded in `ABANDONED.txt` before `extract`, and the audit counts as not done.

**Errors.** A fast window is *wrong* if it is uncountable or if the count differs from the reference by more than 3 breaths/min. *q* is the one-sided 95% Clopper–Pearson upper limit of the wrong share. The sample is drawn from every fast reference window, but P1 uses only scored windows from patients with 10 or more, so *q* is multiplied by (fast windows in the audit frame ÷ fast windows in P1), capped at 1.

**Condition met** if the lower 98.33% limit of the share of fast windows that the network under-reads by more than 3 exceeds (1 + *q*)/2, with *q* scaled as above. If met, the audit shows that references wrong by more than 3 breaths/min cannot alone account for the median under-reading; smaller reference errors are not excluded. The repeat agreement (within 3 breaths/min) and the decoy counts are reported.

## Combined reading (six exclusive readings, fixed now)

| P1 | P2 | Audit | Reading |
|---|---|---|---|
| confirmed | confirmed | met | **confirmed against audited impedance** |
| confirmed | confirmed | not met or not done | replicated; persistent reference error not excluded |
| confirmed | not established | any | replicated; transient reference error unresolved |
| confirmed | refuted | any | replicated only when banded by the same window; compatible with transient reference error or brief episodes |
| refuted | any | any | median under-reading of 3 breaths/min or more refuted |
| not established | any | any | not established |

No other wording is used for the fast-breathing finding.

## Secondary outcomes (no correction; reported whatever they show)

* P1 to P3 with each patient weighted equally: the median of patient medians, the mean of patient coverages, and the width ratio from patient mean widths. Each patient's statistic is computed once, and patients are resampled with multiplicity, so a patient drawn twice counts twice.
* P1 under the strict reference (95%).
* The network median error with the band set by the hybrid estimate. This is descriptive only; it was draft 1's proposed control.
* A table by reference band (8 or less, 9 to 11, 12 to 20, 21 to 24, 25 or more) giving windows, patients, network and hybrid median error, and the coverage of v3, v4, v6 and both constants.
* v6 against the ±10.464 constant, as P3 at the 95% level. It carries the label "patient overlap with v6's calibration set not excluded".
* Pooled coverage of v3, v4 and v6 with 95% intervals, and the share of patients covered at least 80% of the time. The v3, v4 and v6 outcomes already set in `PROTOCOL_RANGE_V3.md`, `PROTOCOL_RANGE_V4.md`, `PROTOCOL_RANGE_V6.md` and `PROTOCOL_MIMIC.md` are scored under those files, on the same windows, not here.
* Losses by cause (no PLETH or RESP channel, no consistent reference, no scored window), and windows that had a reference but no score, by reference band.

## Independence, stated with the result

* v3, v4 and the ±8.057 constant were calibrated only on VitalDB (Seoul), so they share no patients with this test.
* The network was trained partly on 53 BIDMC recordings, from the same hospital's earlier database. Those patients cannot be mapped, so they are **not excluded**.
* v6 and its constant were calibrated on PERform `train_a`. 118 of the 200 PERform records cannot be mapped, so those patients are not excluded either.
* This is a new set of patients from the same hospital and the same database family. It is **not** external validation.

## Power (synthetic, assumptions only)

`power/ext_ppg_rate_power.py` simulates the primaries on synthetic cohorts. No Ext-PPG value is used, and every assumption is written in that file. It shows how often each outcome ends *not established* because of size alone. The figures are in `power/ext_ppg_rate_power.json`, from 100 cohorts per row with 500 bootstrap draws (fewer than the real 4,000, for speed).

**Assumptions:** 40 windows per patient; patient mean rate N(19.9, 5); a lasting breathing state (lag-1 correlation 0.8); 10% of references off by ±8.

* **P1 and P2.** The minimum of 100 patients with 10 or more fast windows is what binds.
  * With 150 patients, every outcome was not established.
  * With 300 patients, about half were not established. When the minimum was reached, a −5 or −12 fast bias gave "confirmed" and a −1 bias gave "refuted".
  * With 600 or 900 patients, all 100 cohorts gave the right answer in both P1 and P2: −12 and −5 were confirmed, and −1 was refuted. The 10% of gross reference errors never produced a false confirmation.
* **P3.**
  * When the learned width carries no information and is 6% wider, "constant preferred" came out in 80% of cohorts at 150 patients and in all cohorts at 300, 600 and 900.
  * When v3 is 43% wider and covers 85% because its width tracks the error, the constant falls 5 to 10 points short and P3 is not shown, as it should be.

Real patients probably contribute far more than 40 windows; Kinalioglu et al. (Physiol. Meas. 2026) report a median of 751 non-overlapping 30 s segments per patient in their cohort from this dataset. So the minimum depends mainly on how many test-fold patients have RESP and fast breathing. The `reference` stage counts this before any estimate exists. If fewer than 100 patients qualify, P1 and P2 end not established, and no rule is changed.

The benchmark paper's label median of 19.9 breaths/min (interquartile range 15.7 to 24.8) suggests that roughly a quarter of segments are at 25 or more. The two test folds hold about a fifth of the 4,695 subjects.

## What will not be done

* No refit, recalibration or threshold change.
* No second look at folds 8 and 9 for any other design.
* No exclusion added after the data are opened.
* No ECG-derived reference. It was considered and declined: the repository has no validated ECG-derived respiration method, and in these monitors the impedance and ECG share electrodes, so the two references would not be fully independent.

Failures are reported in the paper, `docs/learned.md` and the trust report.

## Allowed before outcomes

Only these may run between freezing and scoring. Each prints counts alone; `reference` and `extract` also store values on the local machine, which nobody inspects before `score`:

1. **`checks`:** metadata format and counts, checksums.
2. **`reference`:** references only, with losses by cause and windows per band.
3. **`audit-draw`:** RESP-only images.
4. **The audit itself.**
5. **`extract`:** stops unless the audit sheet is complete (or abandoned and recorded), locks the sheet's hash, then works in resumable shards; nothing is scored.

`score` runs once, after `extract`.

## Format stops

The script stops with an error, and nothing is scored, if any of these occurs:

* a required column is missing;
* folds are not whole numbers 0 to 9;
* a subject appears in more than one fold;
* no excluded subject or record matches (an identifier-format mismatch), or either match count is zero and no dated note in `exclusion_note.txt` explains it;
* the test folds give no contiguous pairs (the median start gap is reported).

Any rule change after a stop is written here, with its date, before any signal is read.

## Code and checks before freezing

`ext_ppg_rate.py` and `tests/test_ext_ppg_rate.py` run on synthetic inputs only, and all 42 tests pass (`python -m pytest -q tests/test_ext_ppg_rate.py`; the package CI's unittest run skips them because it does not install pytest). The tests cover:

* identifier normalisation and the exclusion file;
* whole-subject removal;
* each format stop;
* contiguity and the preceding-window link;
* the strict reference;
* a real fast under-reading replicated in P1 and P2;
* a transient reference error not replicated by P2;
* the audit condition and the wrong-count threshold;
* the whole-interval verdict and the 2-point margin;
* refutation with no effect and with a small bias;
* the minimum;
* every combined reading;
* the width rule in P3;
* audit blindness;
* the order of steps: sheet format ('x' and empty cells), the audit lock and its hash, no overwrite by `audit-draw`, `extract` stopping without a finished audit, `score` running once and surviving a crash;
* the audit limit scaled to the P1 windows;
* equal-weight intervals that resample patients with multiplicity;
* the zero-match note;
* an empty shard loading;
* an end-to-end run on two synthetic 30 s WFDB files.

The mutations tried, and which tests catch them, are listed in `EXT_PPG_RATE_MUTATIONS.md`.

## Dated amendments to earlier protocols (in the same commit)

**`PROTOCOL_MIMIC.md` ("Overlap with the AF test"), `PROTOCOL_AF.md` ("Overlap with MIMIC-III-Ext-PPG") and `PROTOCOL_PERFORM.md` ("Overlap with MIMIC-III-Ext-PPG"), the same amendment in each, of 24 December 2026:**

> The segment-hash half of this rule, stated in `PROTOCOL_MIMIC.md`, `PROTOCOL_AF.md` and `PROTOCOL_PERFORM.md`, cannot be applied. PERform and AF hashes are of 10 s windows z-scored over each 10-minute record, which cannot align with Ext-PPG's 30 s segments. It is replaced, before any MIMIC-III-Ext-PPG file was opened, by whole-subject removal: every Ext-PPG subject that is mapped (117) or that has any record whose waveform record number matches one of the 234 PERform or AF source records is removed and counted. The comparator's "folds 9 and 10" are `strat_fold` 8 and 9 in the dataset's 0-to-9 numbering.

**`PROTOCOL_RANGE_V2.md` (MIMIC-III-Ext-PPG item) and the Ext-PPG tests in `PROTOCOL_RANGE_V3.md`, `PROTOCOL_RANGE_V4.md` and `PROTOCOL_RANGE_V6.md`, amendment of 24 December 2026:**

> Ext-PPG is distributed as 30 s segments, not continuous records. Its windows are 60 s pairs of contiguous segments without overlap, not windows every 3 s. The test set is the patients of `strat_fold` 8 and 9 after whole-subject removal (`PROTOCOL_EXT_PPG_RATE.md`). Each outcome's rule is otherwise unchanged.

## Amendment 1 (1 January 2027): comparison with a fixed guess

**Added before any MIMIC-III-Ext-PPG file was downloaded or opened.** Kush's PhysioNet credentialing is still pending, so no one on this project has had access to the data. Kush approved this amendment on 1 January 2027. Everything above this section is unchanged: it is byte for byte the text frozen in 3f387b2 (SHA-256 2433d1b951c97d2c64d975c9800f2fd5ac6dbb3bf1db9acddd317b4dbec8ba98), with the erratum of 25 December 2026 (`ERRATUM_EXT_PPG_RATE_2026-12-25.md`). No primary or secondary outcome, rule, threshold, audit step, minimum or combined reading above changes.

**Why it is added now.** After the freeze, a post hoc comparison on data already used (`posthoc_no_sensor.py`, 1 January 2027) found that the network was not shown to beat always answering 16 breaths/min at rest or in either intensive-care set. So a coverage pass, or a confirmed fast-breathing result, would not show on its own that the PPG estimate is more accurate than a guess. This amendment tests that question on patients never examined. It was prompted by seen data, and that is stated with the result.

**Fixed now.**

* **Guess:** always 16 breaths/min, the middle of the 12 to 20 normal band. It is not fitted on any data.
* **Estimate judged:** the network estimate. The hybrid estimate is reported the same way as a descriptive result with no verdict.
* **Windows and patients:** the same windows and patients as P1 to P3 (every scored window of patients with 10 or more), with the primary reference.
* **Statistic:** for each patient, the mean absolute error of the network minus the mean absolute error of always answering 16. The outcome is the mean of these differences over patients, with each patient counted once. The number of patients with a negative difference is reported.
* **Interval:** 95% percentile bootstrap over patients, resampled with multiplicity, 4,000 draws, seed 20261224. It sits outside the three-primary Bonferroni family, whose 98.33% level is unchanged.
* **Verdict:** *better than the guess* if the whole interval is below 0; *worse than the guess* if the whole interval is above 0; otherwise *not shown*.
* **Minimum:** 100 patients, as for P3. With fewer, *not established*. The minimum is never lowered after any count is seen.
* **Wording:** the result is reported beside P1 to P3 and the combined reading, never in place of them. A pass of P3 or of any coverage outcome is not described as clinical value unless this outcome is *better than the guess*.

**Code and checks.** `ext_ppg_rate.py` adds `GUESS`, `GUESS_ALPHA` and `against_guess()`, and `analyse()` adds `amendment_1_against_always_16` to the result without changing any earlier field. Nine tests were added to `tests/test_ext_ppg_rate.py` (51 pass, all synthetic). Eight mutations of the new code were tried and all eight were caught (`EXT_PPG_RATE_MUTATIONS.md`, Amendment 1).
