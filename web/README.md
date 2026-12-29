# BreathLens in your browser

`index.html` runs BreathLens on a PPG file inside your browser with
[Pyodide](https://pyodide.org). The file is read locally and never uploaded. Python runs in a Web Worker, so the page
stays responsive while it estimates.
Build the servable folder with `python web/build.py web/dist`.

## Public example

`example-bidmc_01.csv` is the time and PLETH columns of record `bidmc_01` from the
BIDMC PPG and Respiration Dataset 1.0.0 (Pimentel et al., IEEE TBME 2017; PhysioNet,
[doi:10.13026/C2208R](https://doi.org/10.13026/C2208R)), released under the
[Open Data Commons Attribution License 1.0](https://opendatacommons.org/licenses/by/1-0/).
The source `bidmc_csv/bidmc_01_Signals.csv` matched PhysioNet's `SHA256SUMS.txt`
(`21495169cc36e82352d8e12cc6430927946d02d240b030715088d02396ea2d5c`); only the two
columns were kept.

`example-reference.json` holds the per-minute reference used in the benchmark: the
mean of the two annotators' breath counts on impedance pneumography
(`bidmc_01_Breaths.csv`, SHA-256 `698846517e27e7789d855875bae9774db3c189900efae8e486c300ed5ce58037`),
excluded when they differ by more than 2 breaths/min (`benchmark/metrics.py`).
