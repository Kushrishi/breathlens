# Erratum to PROTOCOL_EXT_PPG_RATE.md (25 December 2026)

This note corrects one background sentence in the frozen protocol. The protocol file itself is unchanged: it stays as committed in 3f387b2 (SHA-256 2433d1b951c97d2c64d975c9800f2fd5ac6dbb3bf1db9acddd317b4dbec8ba98).

Line 7 says that in three of four intensive-care groups the median error at a reference rate of 25 breaths/min or more was −11.5 to −13.2 breaths/min, "and coverage in that band was 44% to 75%". In those three groups the coverage was 44% to 70%: AF group 44.4%, Test 5 46.8%, Test 6 70.1% (`benchmark/results/learned/posthoc_accuracy.json`, band `>=25`). The 75% (74.9%) belongs to the fourth group, the non-AF group of Test 4, which did not read low (median −1.9).

Nothing in the test plan changes. The figure is background only. No primary or secondary outcome, decision rule, threshold, audit rule or minimum sample size uses it, and the power simulation (`power/ext_ppg_rate_power.py`) does not take it as an input.
