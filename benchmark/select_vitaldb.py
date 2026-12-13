# SPDX-License-Identifier: GPL-3.0-or-later
"""Download VitalDB .vital files in ascending case id, verify each against SHA256SUMS.txt and keep
the first 40 that contain SNUADC/PLETH and Primus/RR_CO2. Writes vitaldb_selection.json.

  python benchmark/select_vitaldb.py /data/vitaldb
"""
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

import vitaldb

BASE = 'https://physionet-open.s3.amazonaws.com/vitaldb/1.0.0/'
TRACKS = ['SNUADC/PLETH', 'Primus/RR_CO2']


def main(folder, wanted=40):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    sums_path = folder/'SHA256SUMS.txt'
    if not sums_path.exists():
        urllib.request.urlretrieve(BASE+'SHA256SUMS.txt', sums_path)
    sums = dict(reversed(line.split(maxsplit=1)) for line in sums_path.read_text().splitlines() if 'vital_files/' in line)
    sums = {k.strip(): v for k, v in sums.items()}
    chosen, checked = [], []
    for cid in range(1, 6389):
        name = f'vital_files/{cid:04d}.vital'
        if name not in sums:
            continue
        path = folder/f'{cid:04d}.vital'
        if not path.exists():
            urllib.request.urlretrieve(BASE+name, path)
        if hashlib.sha256(path.read_bytes()).hexdigest() != sums[name]:
            sys.exit(f'Checksum mismatch: {name}')
        ok = set(TRACKS) <= set(vitaldb.VitalFile(str(path), track_names=TRACKS).get_track_names())
        checked.append([cid, ok])
        if ok:
            chosen.append(cid)
            if len(chosen) == wanted:
                break
    out = Path(__file__).resolve().parent/'vitaldb_selection.json'
    out.write_text(json.dumps(dict(chosen=chosen, checked=checked)))
    print(f'{len(chosen)} cases from {len(checked)} checked -> {out}')


if __name__ == '__main__':
    main(sys.argv[1])
