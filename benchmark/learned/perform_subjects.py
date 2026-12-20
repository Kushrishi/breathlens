# SPDX-License-Identifier: GPL-3.0-or-later
"""Map MIMIC PERform and AF-test records to MIMIC-III subjects (PROTOCOL_MIMIC.md, amendment
of 20 December 2026).

    python benchmark/learned/perform_subjects.py SHA256SUMS.txt --write

MIMIC PERform headers give a waveform record number as "Original Subject ID"
(for example 3000190), not a MIMIC-III subject. In the open MIMIC-III Waveform
Database Matched Subset (mimic3wdb-matched 1.0), every segment file is named
<record number>_<segment> inside its subject's folder (pNN/pNNNNNN/), so the
subset's file list (SHA256SUMS.txt) maps record numbers to subjects. A record
number that is not in the matched subset cannot be mapped and is listed.
No signal is read.
"""
import argparse
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent/'results'/'learned'
OUT = RESULTS/'perform_subjects.json'
SOURCE = 'https://physionet.org/files/mimic3wdb-matched/1.0/SHA256SUMS.txt'
SEGMENT = re.compile(r'(p\d\d/p(\d{6}))/(\d{7})_\d{4}\.hea$')


def record_index(lines):
    """{waveform record number: set of subject folders} from the matched subset's file list."""
    out = {}
    for ln in lines:
        m = SEGMENT.search(ln.strip())
        if m:
            out.setdefault(m.group(3), set()).add('p' + m.group(2))
    return out


def original_ids(comments):
    """(subject field, recording field, file field) from a PERform header comment."""
    text = ' '.join(comments)
    get = (lambda key: (re.search(rf'<{key}>:\s*(\S+)', text) or [None, None])[1])
    return get('Original Subject ID'), get('Original Recording ID'), get('Original File')


def map_records(records, index):
    rows = []
    for r in records:
        sid, rid, fname = original_ids(r.get('comments', []))
        if sid and re.fullmatch(r'p\d{6}', sid):          # AF test: already a MIMIC-III subject
            subject, how = sid, 'subject field'
        else:
            number = (fname or rid or sid or '').split('_')[0]
            subjects = sorted(index.get(number, ()))
            subject = subjects[0] if len(subjects) == 1 else None
            how = ('matched subset' if len(subjects) == 1 else
                   'ambiguous: ' + ','.join(subjects) if subjects else 'not in matched subset')
        rows.append(dict(record=r['record'], group=r.get('group'), original_subject_field=sid,
                         original_file=fname, subject=subject, how=how))
    return rows


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('sums', type=Path, help='mimic3wdb-matched 1.0 SHA256SUMS.txt')
    p.add_argument('--write', action='store_true')
    a = p.parse_args(argv)
    index = record_index(a.sums.read_text().splitlines())
    out = dict(source=SOURCE, matched_record_numbers=len(index), sets={})
    for name in ('perform_records.json', 'af_records.json'):
        rows = map_records(json.loads((RESULTS/name).read_text())['records'], index)
        out['sets'][name] = dict(records=len(rows), mapped=sum(r['subject'] is not None for r in rows),
                                 unmapped=[r['record'] for r in rows if r['subject'] is None],
                                 subjects=sorted({r['subject'] for r in rows if r['subject']}), rows=rows)
    for name, s in out['sets'].items():
        print(name, s['records'], 'records,', s['mapped'], 'mapped,', len(s['subjects']), 'subjects,',
              len(s['unmapped']), 'unmapped')
    if a.write:
        OUT.write_text(json.dumps(out, indent=1)+'\n')


if __name__ == '__main__':
    main()
