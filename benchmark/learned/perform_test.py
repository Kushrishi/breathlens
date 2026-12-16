# SPDX-License-Identifier: GPL-3.0-or-later
"""Interim fresh test on MIMIC PERform training and testing adults (PROTOCOL_PERFORM.md)

    python benchmark/learned/perform_test.py run out/perform     # in Actions
    python benchmark/learned/perform_test.py score out/perform --write

MIMIC PERform Training and Testing Datasets (Charlton et al., Zenodo 6950488,
CC BY 4.0; from the MIMIC-III Waveform Database): 10 minutes of bedside-monitor
PPG and impedance respiration at 125 Hz for 100 adults each. Nothing is fitted.
The reference and windows are those of the AF test (af_test.py). Records already
seen in the AF test, by subject ID or 10-second PPG segment hash, are removed.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT/'src'))

import af_test  # noqa: E402

# The training and testing sets sit in an earlier version of the MIMIC PERform
# Zenodo concept than the AF set (record 6950488, as linked from the ppg-beats docs).
BASE = 'https://zenodo.org/records/6950488/files/'
GROUPS = {'train_a': 'mimic_perform_train_a_wfdb.zip', 'test_a': 'mimic_perform_test_a_wfdb.zip'}
WINDOW, STEP = af_test.WINDOW, af_test.STEP
MIN_WINDOWS = af_test.MIN_WINDOWS
SEED = 20261216
DRAWS = 4000
COVERAGE_BAR = 0.85
RESULT = ROOT/'benchmark'/'results'/'learned'/'perform_summary.json'
RECORDS = ROOT/'benchmark'/'results'/'learned'/'perform_records.json'
AF_RECORDS = ROOT/'benchmark'/'results'/'learned'/'af_records.json'
_SUBJECT = re.compile(r'Original Subject ID>:\s*(p\d+)')


def subject_id(comments):
    """MIMIC-III subject id (e.g. 'p000946') from WFDB header comments, else None."""
    for c in comments or []:
        found = _SUBJECT.search(c)
        if found:
            return found.group(1)
    return None


def segment_hashes(ppg, fs):
    """10-second PPG segment hashes, same scaling as af_test.py."""
    x = np.nan_to_num(np.asarray(ppg, dtype=float))
    x = np.round((x - x.mean())/(x.std() or 1.0)*1000).astype('<i2')
    seg = int(10*fs)
    return [hashlib.sha256(x[i:i+seg].tobytes()).hexdigest() for i in range(0, len(x)-seg+1, seg)]


def seen_before(entry, seen_subjects, seen_hashes):
    """Reason a record was already seen, else None."""
    sid = entry.get('subject')
    if sid and sid in seen_subjects:
        return f'subject {sid} seen in {seen_subjects[sid]}'
    shared = set(entry.get('ppg_segment_sha256', [])) & seen_hashes.keys()
    if shared:
        return f'PPG segment seen in {seen_hashes[next(iter(sorted(shared)))]}'
    return None


def _prior():
    """Subjects and segment hashes from the AF test."""
    subjects, hashes = {}, {}
    if AF_RECORDS.exists():
        for r in json.loads(AF_RECORDS.read_text())['records']:
            sid = subject_id(r.get('comments'))
            if sid:
                subjects.setdefault(sid, r['record'])
            for h in r.get('ppg_segment_sha256', []):
                hashes.setdefault(h, r['record'])
    return subjects, hashes


def run(out):
    import auricle
    import extract
    from breathlens_modulation import neural
    out.mkdir(parents=True, exist_ok=True)
    meta = dict(source='Zenodo 6950488', files={}, records=[])
    subjects, hashes = _prior()
    for group, fname in GROUPS.items():
        blob = af_test._fetch(BASE+fname+'?download=1')
        meta['files'][fname] = hashlib.sha256(blob).hexdigest()
        rows = []
        for rid, ppg, resp, fs, info in af_test.records_from_zip(blob, group, out/'raw'):
            entry = dict(record=rid, group=group, fs=fs, subject=subject_id(info.get('comments')), **info)
            if ppg is None or abs(fs - 125.0) > 1e-6:
                entry.update(usable=False, reason='signals' if ppg is None else f'fs {fs}')
                meta['records'].append(entry)
                continue
            entry['ppg_segment_sha256'] = segment_hashes(ppg, fs)
            reason = seen_before(entry, subjects, hashes)
            # Later records are checked against earlier ones in this test too.
            if entry['subject']:
                subjects.setdefault(entry['subject'], rid)
            for h in entry['ppg_segment_sha256']:
                hashes.setdefault(h, rid)
            if reason:
                entry.update(usable=False, reason=f'already seen: {reason}')
                meta['records'].append(entry)
                continue
            rec = auricle.record_from_arrays(rid, ppg, resp, np.zeros(len(ppg)), fs)
            r = [] if rec is None else extract.process(rec, WINDOW, STEP)
            for w in r:
                w['neural'] = neural.rate(w['channels'])
                w['session'] = rid
            entry.update(usable=bool(r), windows=len(r), samples=int(len(ppg)))
            meta['records'].append(entry)
            rows.extend(r)
            print(rid, len(r), flush=True)
        auricle._save(out/f'w60_{group}.npz', rows)
    (out/'records.json').write_text(json.dumps(meta, indent=1)+'\n')


def _boot(rec, fn):
    ids = np.unique(rec)
    index = {r: np.flatnonzero(rec == r) for r in ids}
    rng = np.random.default_rng(SEED)
    vals = [fn(np.concatenate([index[r] for r in rng.choice(ids, len(ids))])) for _ in range(DRAWS)]
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]


def paired_people(err, herr, rec):
    """Per-person mean error of network and hybrid, and the mean difference with a
    person-bootstrap 95% interval and a verdict that reads only the interval."""
    ids = np.unique(rec)
    net = np.array([err[rec == r].mean() for r in ids])
    hyb = np.array([herr[rec == r].mean() for r in ids])
    diff = net - hyb
    rng = np.random.default_rng(SEED)
    draws = [diff[rng.integers(0, len(diff), len(diff))].mean() for _ in range(DRAWS)]
    ci = [float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))]
    verdict = ('network_more_accurate' if ci[1] < 0 else
               'hybrid_more_accurate' if ci[0] > 0 else 'not_established')
    return dict(people=int(len(ids)), network_minus_hybrid=float(diff.mean()), ci=ci,
                network_better_people=int((diff < 0).sum()), verdict=verdict,
                network_person_mae_median=float(np.median(net)),
                hybrid_person_mae_median=float(np.median(hyb)))


def load(paths):
    import range_v3
    parts = [range_v3.load_windows(p) for p in paths]
    return dict(X=np.concatenate([p['X'] for p in parts]),
                err=np.concatenate([p['err'] for p in parts]),
                hybrid_err=np.concatenate([p['hybrid_err'] for p in parts]),
                rec=np.concatenate([p['rec'] for p in parts]),
                excluded_no_neural=int(sum(p['excluded_no_neural'] for p in parts)))


def pool_scores(paths, mode):
    import range_v3
    import range_v4
    from breathlens_modulation.confidence import TreeEnsemble
    d = load(paths)
    if len(d['X']) == 0:
        raise SystemExit('no usable windows: see records.json')
    ens = TreeEnsemble(json.loads(range_v3.model_path(mode).read_text()))
    scale = ens.scale(d['X'])
    w3 = ens.quantiles['0.9']*scale
    w4 = range_v4.half_width(json.loads(range_v4.model_path(mode).read_text()), scale)
    err, herr, rec = d['err'], d['hybrid_err'], d['rec']
    counts = {r: int((rec == r).sum()) for r in np.unique(rec)}
    keep = np.isin(rec, [r for r, n in counts.items() if n >= MIN_WINDOWS])
    left_out = sorted(r for r, n in counts.items() if n < MIN_WINDOWS)
    err, herr, rec, w3, w4 = err[keep], herr[keep], rec[keep], w3[keep], w4[keep]
    ids, cov4, _ = range_v4.person_table(err, w4, rec)
    _, cov3, _ = range_v4.person_table(err, w3, rec)
    return dict(
        people=int(len(ids)), windows=int(len(err)), people_left_out_few_windows=left_out,
        excluded_no_neural=d['excluded_no_neural'],
        v3_coverage=float(np.mean(err <= w3)), v3_coverage_ci=_boot(rec, lambda i: np.mean(err[i] <= w3[i])),
        v3_mean_half_width=float(w3.mean()),
        v3_share_people_at_least_80=float(np.mean(cov3 >= 0.8)),
        v4_share_people_at_least_80=float(np.mean(cov4 >= 0.8)),
        network_rms=float(np.sqrt(np.mean(err**2))),
        network_rms_ci=_boot(rec, lambda i: float(np.sqrt(np.mean(err[i]**2)))),
        network_vs_hybrid=paired_people(err, herr, rec),
    )


def score(out, write):
    paths = {g: out/f'w60_{g}.npz' for g in GROUPS}
    result = dict(protocol='benchmark/learned/PROTOCOL_PERFORM.md', modes={},
                  published_comparable='none found on this data (search 2026-12-16)')
    for mode in ('spontaneous', 'ventilated'):
        result['modes'][mode] = dict(pooled=pool_scores(list(paths.values()), mode),
                                     **{g: pool_scores([p], mode) for g, p in paths.items()})
    p = result['modes']['spontaneous']['pooled']
    rms_hi = p['network_rms_ci'][1]
    rms_lo = p['network_rms_ci'][0]
    result['tests'] = dict(
        v3_coverage_at_least_85=p['v3_coverage'] >= COVERAGE_BAR,
        network_vs_hybrid=p['network_vs_hybrid']['verdict'],
        device_form_network=('within_3' if rms_hi < 3 else 'above_3' if rms_lo > 3 else 'not_established'),
    )
    if write:
        RESULT.write_text(json.dumps(result, indent=1)+'\n')
        RECORDS.write_text(json.dumps(json.loads((out/'records.json').read_text()), indent=0)+'\n')
    print(json.dumps(result['tests']))
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='action', required=True)
    r = sub.add_parser('run')
    r.add_argument('out', type=Path)
    s = sub.add_parser('score')
    s.add_argument('out', type=Path)
    s.add_argument('--write', action='store_true')
    a = p.parse_args(argv)
    if a.action == 'run':
        run(a.out)
    else:
        score(a.out, a.write)


if __name__ == '__main__':
    main()
