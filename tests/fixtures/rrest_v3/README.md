# RRest v3 cross-check fixture

Outputs of RRest's own MATLAB code, run in GNU Octave 8.4.0 on 2026-12-14, for
237 four-hertz windows of 240 samples (`windows.csv.gz`, one window per row,
12 significant digits). `tests/test_rrest_crosscheck.py` compares BreathLens's
Python adaptation against them.

| File | Origin |
| --- | --- |
| RRest `RRest_v3.0/Algorithms/estimate_rr/CtA.m` | github.com/peterhcharlton/RRest at f5022e7029c5b6d6b8159b665dccc2c8f267976e, SHA-256 0e685d114d9cd466897308b3ea2ed63d339a235950d49bd4fc4edbbef7765fc1. Not redistributed here. |
| RRest `RRest_v3.0/Algorithms/fuse_rr/SFu.m` | Same commit, SHA-256 9bb565f1522d56980a7fe976af509171504e81e3d37b1d59cec05ba3e9afcdff. Not redistributed here. |
| `run_cta.m` | Driver: one window per call over seconds 0-60, then SFu on consecutive triples of window rates. |
| `octave_cta.csv` | CtA rate per window. `-1` marks a window where Octave stopped with an error because the window has no extrema (`prctile` of an empty vector). |
| `octave_sfu.csv` | SFu output for windows (1,2,3), (4,5,6), ... |

Windows: sinusoids at 4-60 breaths/min and four phases, noisy sinusoids,
white noise, random walks, sinusoids rounded to integer levels, the triangle
fixture, a constant, and the finite channels of the generated demo.

To regenerate: clone RRest at that commit next to this folder as `RRest`,
`gunzip -k windows.csv.gz`, then `octave --no-gui -q run_cta.m`.
