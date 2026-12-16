# SPDX-License-Identifier: GPL-3.0-or-later
"""Download the CapnoBase IEEE TBME benchmark (CSV edition) from Borealis Dataverse.

    python benchmark/learned/fetch_capnobase.py /data/capnobase

Lists the dataset's files through the Dataverse API (doi:10.5683/SP2/NLB8IT) and
downloads every ``*_8min_param.csv``, ``*_8min_signal.csv`` and
``*_8min_labels.csv``; a zip file is downloaded and those files extracted. Writes
``SOURCE.json`` with each file's sha256 so the run records exactly what it used.
"""
import hashlib
import io
import json
import re
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

HOST = 'https://borealisdata.ca'
DOI = 'doi:10.5683/SP2/NLB8IT'
WANTED = re.compile(r'(^|/)\d{4}_8min_(param|signal|labels)\.(csv|tab)$')


def get(url):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                return r.read()
        except Exception:  # pragma: no cover - network
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))


def main(argv=None):
    out = Path((argv or sys.argv[1:])[0])
    out.mkdir(parents=True, exist_ok=True)
    listing = json.loads(get(f'{HOST}/api/datasets/:persistentId/versions/:latest/files?persistentId={DOI}'))
    files = [(f['dataFile']['id'], f.get('directoryLabel', ''), f['label']) for f in listing['data']]
    print(f'{len(files)} files in {DOI}')
    saved = {}
    for fid, folder, label in files:
        name = f'{folder}/{label}' if folder else label
        if WANTED.search(name):
            # Dataverse ingests CSV as .tab; format=original returns the uploaded CSV.
            blob = get(f'{HOST}/api/access/datafile/{fid}?format=original')
            name = re.sub(r'\.tab$', '.csv', label)
            (out/name).write_bytes(blob)
            saved[name] = hashlib.sha256(blob).hexdigest()
        elif label.lower().endswith('.zip'):
            blob = get(f'{HOST}/api/access/datafile/{fid}')
            with zipfile.ZipFile(io.BytesIO(blob)) as z:
                for member in z.namelist():
                    if WANTED.search(member):
                        data = z.read(member)
                        (out/Path(member).name).write_bytes(data)
                        saved[Path(member).name] = hashlib.sha256(data).hexdigest()
    params = sorted(n for n in saved if n.endswith('_param.csv'))
    print(f'{len(params)} recordings')
    if len(params) != 42:
        for fid, folder, label in files:
            print(' ', folder, label)
        raise SystemExit(f'expected 42 recordings, got {len(params)}')
    (out/'SOURCE.json').write_text(json.dumps(dict(doi=DOI, files=saved), indent=1, sort_keys=True)+'\n')


if __name__ == '__main__':
    main()
