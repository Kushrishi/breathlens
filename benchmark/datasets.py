# SPDX-License-Identifier: GPL-3.0-or-later
"""Loaders for the three public datasets used in benchmark/run.py.

Each loader yields records: id, ppg (finite float array), fs, and either breath
annotation times (seconds, one array per annotator) or a 1 Hz numeric reference.
None of the data is redistributed here. See benchmark/README.md for sources.
"""
import csv
import hashlib
import json
from pathlib import Path

import numpy as np


def _numbers(cell):
    return np.array([float(v) for v in cell.split()]) if cell.strip() else np.array([])


def verify_sha256(folder, sums_file, names):
    """Check each named file in folder against a PhysioNet SHA256SUMS.txt. Raise on any mismatch."""
    sums = {}
    for line in Path(sums_file).read_text().splitlines():
        if line.strip():
            digest, name = line.split(maxsplit=1)
            sums[name.strip()] = digest
    for name in names:
        key = next((k for k in sums if k == name or k.endswith('/'+name)), None)
        if key is None:
            raise ValueError(f'{name} is not listed in {sums_file}')
        if hashlib.sha256((Path(folder)/Path(name).name).read_bytes()).hexdigest() != sums[key]:
            raise ValueError(f'Checksum mismatch for {name}')
    return len(names)


def capnobase(folder):
    """CapnoBase IEEE TBME benchmark, CSV edition (42 cases, 8 min). Reference: capnogram
    start-of-expiration labels; windows touching a labelled CO2 artefact are excluded."""
    folder = Path(folder)
    for p in sorted(folder.glob('*_8min_param.csv')):
        cid = p.name.split('_8min')[0]
        with open(p) as f:
            par = next(csv.DictReader(f))
        fs, fs_co2 = float(par['samplingrate_pleth']), float(par['samplingrate_co2'])
        sig = np.genfromtxt(folder/f'{cid}_8min_signal.csv', delimiter=',', skip_header=1)
        with open(folder/f'{cid}_8min_labels.csv') as f:
            lab = next(csv.DictReader(f))
        artefacts = _numbers(lab['co2_artif_x'])/fs_co2
        yield dict(id=cid, ppg=sig[:, 1], fs=fs, breaths=[_numbers(lab['co2_startexp_x'])/fs_co2],
                   ref_artefacts=artefacts.reshape(-1, 2) if len(artefacts) else np.zeros((0, 2)))


def bidmc(folder, sums=None):
    """BIDMC PPG and Respiration Dataset 1.0.0, CSV edition (53 records, 8 min, 125 Hz).
    Reference: breaths annotated on impedance pneumography by two annotators."""
    folder = Path(folder)
    files = sorted(folder.glob('bidmc_*_Signals.csv'))
    if sums:
        verify_sha256(folder, sums, [f'bidmc_csv/{p.name}' for p in files] +
                      [f'bidmc_csv/{p.name.replace("Signals", "Breaths")}' for p in files])
    for p in files:
        rid = p.name.split('_')[1]
        with open(p) as f:
            header = [h.strip() for h in f.readline().split(',')]
        sig = np.genfromtxt(p, delimiter=',', skip_header=1)
        b = np.genfromtxt(folder/f'bidmc_{rid}_Breaths.csv', delimiter=',', skip_header=1)
        fs = 125.0
        yield dict(id=rid, ppg=sig[:, header.index('PLETH')], fs=fs,
                   breaths=[b[:, k][np.isfinite(b[:, k])]/fs for k in (0, 1)], ref_artefacts=np.zeros((0, 2)))


def vitaldb(folder, selection, sums=None, t0=3600, t1=4080):
    """VitalDB 1.0.0 .vital files: SNUADC/PLETH (500 Hz) and Primus/RR_CO2 (capnography RR numeric)
    over recording seconds t0..t1. Requires the `vitaldb` package."""
    import vitaldb as vdb
    folder = Path(folder)
    cases = json.loads(Path(selection).read_text())['chosen']
    if sums:
        verify_sha256(folder, sums, [f'vital_files/{c:04d}.vital' for c in cases])
    for cid in cases:
        vf = vdb.VitalFile(str(folder/f'{cid:04d}.vital'), track_names=['SNUADC/PLETH', 'Primus/RR_CO2'])
        fs = 500.0
        ppg = vf.to_numpy(['SNUADC/PLETH'], 1/fs)[:, 0][int(t0*fs):int(t1*fs)]
        rr = vf.to_numpy(['Primus/RR_CO2'], 1.0)[:, 0][t0:t1]
        if len(ppg) < (t1-t0)*fs or np.isnan(ppg).all() or np.isfinite(rr).sum() < 3:
            continue
        missing = np.isnan(ppg)
        idx = np.arange(len(ppg))
        ppg = np.interp(idx, idx[~missing], ppg[~missing])
        yield dict(id=f'{cid:04d}', ppg=ppg, fs=fs, breaths=None, rr_numeric=rr, missing=missing,
                   ref_artefacts=np.zeros((0, 2)))
