# SPDX-License-Identifier: GPL-3.0-or-later
"""PERform and AF record to MIMIC-III subject mapping (PROTOCOL_MIMIC.md, amendment of 20 Dec 2026)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'/'learned'))

import perform_subjects as ps  # noqa: E402


def test_maps_record_numbers_through_the_matched_file_list():
    index = ps.record_index(['abc p01/p013476/3000190_0001.hea', 'abc p01/p013476/3000190_0001.dat',
                             'abc p02/p020000/3000999_0002.hea', 'abc p02/p020001/3000999_0003.hea',
                             'abc p00/p000020/p000020-2183-04-28-17-47.hea'])
    assert index == {'3000190': {'p013476'}, '3000999': {'p020000', 'p020001'}}
    recs = [dict(record='a', comments=['<Original Subject ID>: 3000190 <Original Recording ID>: 3000190 '
                                       '<Original File>: 3000190_0010m <subject group>: a']),
            dict(record='b', comments=['<Original Subject ID>: 3000555 <Original File>: 3000555_0001m']),
            dict(record='c', comments=['<Original Subject ID>: 3000999 <Original File>: 3000999_0001m']),
            dict(record='d', comments=['<Original Subject ID>: p000946 <Original Recording ID>: x'])]
    rows = {r['record']: r for r in ps.map_records(recs, index)}
    assert rows['a']['subject'] == 'p013476'
    assert rows['b']['subject'] is None and rows['b']['how'] == 'not in matched subset'
    assert rows['c']['subject'] is None and rows['c']['how'].startswith('ambiguous')
    assert rows['d']['subject'] == 'p000946'
