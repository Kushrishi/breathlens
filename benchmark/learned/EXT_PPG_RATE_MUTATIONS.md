# Mutation checks for ext_ppg_rate.py (24 Dec 2026, before freezing)

Each mutation was applied to the code on its own, and the synthetic tests were run with `pytest -x`. A mutation is caught if at least one test fails. The first run caught 10 of 16. Five tests were then added (margin, audit rule, wrong-count threshold, whole-interval verdict, and tighter strict-reference and decoy checks). The six mutations that survived the first run were rerun, and all were caught. After the changes-only check, nine more mutations were tried on the new code (below); eight were caught at once, and the ninth after its check was moved ahead of data loading and given a test. The final suite has 42 tests, and all pass on the unmutated code. 25 of 25 mutations are caught.

| Mutation | Change | Caught by |
|---|---|---|
| fast_edge | FAST 24.5 → 20.5 | test_audit_draw_is_blind_and_complete |
| device_bar | −3 → −1 | test_small_under_reading_inside_device_bar_is_refuted |
| margin | 0.02 → 0.05 | test_coverage_margin_is_two_points (added) |
| min_people | 100 → 10 | test_too_few_fast_people_is_not_established |
| contiguity | tolerance 1 sample → 5 s | test_pairing_contiguous_only_and_preceding_link |
| preceding_link | 60 s → 30 s link | test_pairing_contiguous_only_and_preceding_link |
| p2_band | P2 banded by own reference | test_transient_reference_error_alone_is_not_replicated_by_p2 |
| width_rule | ratio limit ≥ 1 → ≥ 0 | test_fixed_width_verdicts_need_width_too |
| audit_rule | (1+q)/2 → q | test_audit_needs_more_than_the_wrong_share (added) |
| whole_subject | drop only excluded subjects | test_record_match_drops_the_whole_subject |
| strict_tol | label–reference tolerance 2 → 5 | test_strict_reference (tightened) |
| decoy_band | decoys drawn from the fast band | test_audit_draw_is_blind_and_complete (tightened) |
| fold_check | fold check removed | test_format_surprises_stop_loudly |
| refuted_reading | refuted reading never reached | test_no_effect_is_refuted |
| verdict_sign | confirmed on the interval's lower end | test_verdict_needs_the_whole_interval (added) |
| audit_wrong | wrong-count threshold 3 → 8 | test_audit_counts_a_window_wrong_beyond_three (added) |
| sheet_empty | empty cell accepted | test_sheet_x_is_uncountable_and_empty_stops (added) |
| lock_mismatch | changed sheet accepted by extract | test_audit_lock_order (added) |
| draw_overwrite | audit-draw may overwrite | test_audit_draw_never_overwrites (added) |
| score_once | score may run twice | test_score_runs_once_but_survives_a_crash (added) |
| q_scaling | q not scaled to P1 windows | test_audit_limit_is_scaled_to_the_p1_windows (added) |
| multiplicity | patients drawn twice counted once | test_equal_weight_resamples_patients_with_multiplicity (added) |
| zero_note | one zero match accepted without a note | test_one_zero_match_needs_a_written_note (added) |
| extract_lock | extract runs without the audit lock | test_extract_stops_before_any_signal_without_a_finished_audit (added) |
| score_hash | score ignores a changed sheet | test_score_stops_if_the_sheet_changed_after_extract (added) |

## Amendment 1 (1 January 2027): comparison with a fixed guess

Each mutation was applied alone to `ext_ppg_rate.py`, and the amendment's tests were run (`pytest -k "guess or amendment or hybrid"`). All 8 were caught.

| Mutation | Caught |
|---|---|
| Guess 16 changed to 18 | yes |
| "better" judged on the lower limit instead of the upper | yes |
| "worse" judged on the upper limit instead of the lower | yes |
| Network replaced by the hybrid in the judged outcome | yes |
| Minimum lowered from 100 to 50 patients | yes |
| Window-weighted difference instead of one value per patient | yes |
| Guess error measured against the estimate instead of the reference | yes |
| Level changed from 95% to the primaries' 98.33% | yes |
