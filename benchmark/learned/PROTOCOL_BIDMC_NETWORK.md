# Ranking the network on BIDMC with BIDMC held out of training

Fixed on 16 December 2026, before the run below. It answers the rank question
left open in [docs/benchmark.md](../../docs/benchmark.md): the shipped network
was trained with BIDMC, so its BIDMC error cannot be put next to published
trained networks.

## What runs

* **Network:** the frozen recipe in `neural.py` (PROTOCOL.md, "Neural
  estimator"), unchanged: three seeds, 8 epochs, same augmentation.
* **Training data:** CapnoBase (42 recordings) and the VitalDB development set
  (`vitaldb_dev_selection.json`, segments at 1,800, 3,600 and 5,400 s, step
  6 s). No BIDMC window is used for training or for any choice.
* **Test data:** every 60 s window of the 53 BIDMC recordings, 3 s step,
  reference from the annotated breaths, no quality filter. Data from PhysioNet,
  checked against its `SHA256SUMS.txt`; CapnoBase from Borealis Dataverse
  (doi:10.5683/SP2/NLB8IT), its file hashes saved with the result.
* **Command:** `neural.py heldout out --test bidmc` in
  `.github/workflows/bidmc-network-rank.yml`.

## Outcome and rank

* **Statistic:** mean over patients of each patient's mean absolute error, with
  the population SD, the statistic RRWaveNet's Table II reports. Median per
  patient and the paired network-minus-hybrid difference are also reported.
* **Rank:** the network's mean is placed in the BIDMC rank table of
  docs/benchmark.md (RRWaveNet 1.66, RespWatch 1.66, RespNet 2.06, Bian et al.
  2.16, hybrid 2.63) and its position stated, whatever it is. A tie is not
  claimed as a win: the network ranks above a method only if its mean is lower
  by at least 0.1 breaths/min, the precision of the published rows.

## Differences from the published rows, stated with the result

* 60 s windows (the network's fixed input) against their 64 s; RRWaveNet's
  32 s result (1.62) is close to its 64 s one, so window length is a small
  effect there.
* They train on other BIDMC patients (leave one subject out); this network
  never sees BIDMC, a harder test of transfer.
* They remove windows with a quality index under 0.9; this run keeps every
  window.
* Not blind: a single-seed version of this hold-out was the development check
  that fixed the network design (median per-patient MAE 0.50, PROTOCOL.md).
  The rank is reported as development-stage evidence, not a fresh test.
