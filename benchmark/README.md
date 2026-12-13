# Public benchmark

`run.py` derives the three modulation channels from raw PPG with
`breathlens_modulation.ppg`, applies each estimator to sliding windows, and
scores it against an independent respiratory reference. The protocol, including
what was fixed before each dataset was opened, is in [PROTOCOL.md](PROTOCOL.md).
Results and their limits are reported in [docs/benchmark.md](../docs/benchmark.md).
The per-window outputs of every committed run are in `results/` (gzipped JSON).

No data is redistributed here. Obtain it from the original publishers:

| Dataset | Source | Files used |
| --- | --- | --- |
| CapnoBase IEEE TBME benchmark (42 x 8 min, 300 Hz) | Borealis Dataverse, [doi:10.5683/SP2/NLB8IT](https://doi.org/10.5683/SP2/NLB8IT), CSV edition | `*_8min_param.csv`, `*_8min_signal.csv`, `*_8min_labels.csv` |
| BIDMC PPG and Respiration Dataset 1.0.0 (53 x 8 min, 125 Hz) | [PhysioNet](https://physionet.org/content/bidmc/1.0.0/), [doi:10.13026/C2208R](https://doi.org/10.13026/C2208R) | `bidmc_csv/*_Signals.csv`, `bidmc_csv/*_Breaths.csv`, `SHA256SUMS.txt` |
| VitalDB 1.0.0 | [PhysioNet](https://physionet.org/content/vitaldb/1.0.0/) (also the `physionet-open` S3 bucket) | 40 `.vital` files listed in `vitaldb_selection.json`, `SHA256SUMS.txt` |

```sh
python -m pip install . vitaldb==1.7.2   # vitaldb only for the VitalDB loader
python benchmark/run.py capnobase /data/capnobase --window 64
python benchmark/run.py bidmc /data/bidmc/bidmc_csv --sums /data/bidmc/SHA256SUMS.txt --window 64
python benchmark/select_vitaldb.py /data/vitaldb      # downloads and verifies, about 1 GB
python benchmark/run.py vitaldb /data/vitaldb --sums /data/vitaldb/SHA256SUMS.txt --window 64
python benchmark/report.py                           # prints the tables in docs/benchmark.md
```

Use `--window 32`, `--window 60 --step 60` and `--heartpy` (needs `heartpy`) for
the other committed runs. Set `OMP_NUM_THREADS=1` when running several in
parallel. The committed runs used Python 3.13, NumPy 2.3.5 and SciPy 1.18.1
(each result file records its environment).
