# SPDX-License-Identifier: GPL-3.0-or-later
"""MIMIC PERform interim test helpers (benchmark/learned/PROTOCOL_PERFORM.md)."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'/'learned'))
sys.path.insert(0, str(ROOT/'benchmark'))

import perform_test as pt  # noqa: E402
from breathlens_modulation.confidence import FEATURE_NAMES  # noqa: E402


def test_subject_id_from_real_header_comment():
    c = ['<Original Subject ID>: p000946 <Original Recording ID>: p000946-2120-05-14 <Original File>: x']
    assert pt.subject_id(c) == 'p000946'
    assert pt.subject_id(['no id here']) is None
    assert pt.subject_id(None) is None


def test_seen_before_by_subject_or_segment():
    subjects, hashes = {'p1': 'af_1'}, {'abc': 'af_2'}
    assert 'subject p1' in pt.seen_before(dict(subject='p1'), subjects, hashes)
    assert 'af_2' in pt.seen_before(dict(subject='p9', ppg_segment_sha256=['abc']), subjects, hashes)
    assert pt.seen_before(dict(subject='p9', ppg_segment_sha256=['zzz']), subjects, hashes) is None


def test_segment_hashes_match_the_af_scaling():
    """Fails if the hash scaling drifts from af_test.py, which would break the overlap rule."""
    rng = np.random.default_rng(0)
    ppg = rng.normal(size=125*35)
    hashes = pt.segment_hashes(ppg, 125.0)
    assert len(hashes) == 3
    assert hashes == pt.segment_hashes(ppg*3 + 7, 125.0)


def test_af_records_carry_subject_ids():
    """The overlap rule needs ids from the saved AF records."""
    subjects, hashes = pt._prior()
    assert len(subjects) >= 30 and len(hashes) > 1000


def test_paired_people_reads_only_the_interval():
    rng = np.random.default_rng(1)
    rec = np.repeat(np.arange(40).astype(str), 30)
    herr = rng.gamma(2.0, 1.5, len(rec))
    better = pt.paired_people(herr*0.5, herr, rec)
    assert better['verdict'] == 'network_more_accurate' and better['ci'][1] < 0
    same = pt.paired_people(herr, herr, rec)
    assert same['verdict'] == 'not_established'
    worse = pt.paired_people(herr*2, herr, rec)
    assert worse['verdict'] == 'hybrid_more_accurate'


def _windows(path, people, rng, prefix):
    n = people*30
    ref = rng.uniform(10, 20, n)
    np.savez_compressed(path, dataset='x', record=np.array([f'{prefix}{i % people}' for i in range(n)]),
                        session=np.array(['s']*n), t0=np.zeros(n), ref=ref,
                        rates=np.tile(ref[:, None], (1, 6)) + rng.normal(0, 3, (n, 1)), pim=ref,
                        feats=rng.normal(1, 0.1, (n, len(FEATURE_NAMES))),
                        neural=ref + rng.normal(0, 0.5, n))


def test_score_on_synthetic_windows(tmp_path):
    rng = np.random.default_rng(2)
    _windows(tmp_path/'w60_train_a.npz', 12, rng, 'tr')
    _windows(tmp_path/'w60_test_a.npz', 12, rng, 'te')
    out = pt.score(tmp_path, write=False)
    pooled = out['modes']['spontaneous']['pooled']
    assert pooled['people'] == 24
    assert out['modes']['spontaneous']['train_a']['people'] == 12
    assert out['tests']['network_vs_hybrid'] == 'network_more_accurate'
    assert out['tests']['v3_coverage_at_least_85'] is True
    assert out['tests']['device_form_network'] == 'within_3'
