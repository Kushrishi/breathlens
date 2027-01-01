# SPDX-License-Identifier: GPL-3.0-or-later
"""Fresh test of the fast-breathing failure on MIMIC-III-Ext-PPG (PROTOCOL_EXT_PPG_RATE.md)

Frozen with its protocol on 2026-12-24, before any MIMIC-III-Ext-PPG file was
downloaded; access is pending. Until then it has run only on synthetic inputs
(tests/test_ext_ppg_rate.py).

Stages, all on the local machine that holds the credentialed data:

    python benchmark/learned/ext_ppg_rate.py checks ROOT OUT      # format and counts, no estimate
    python benchmark/learned/ext_ppg_rate.py reference ROOT OUT   # references only, no model output
    python benchmark/learned/ext_ppg_rate.py audit-draw ROOT OUT  # blinded audit images, before any estimate
    (the auditor fills OUT/audit/counts.csv, or OUT/audit/ABANDONED.txt records why not)
    python benchmark/learned/ext_ppg_rate.py extract ROOT OUT     # locks the sheet; features and estimates, resumable shards
    python benchmark/learned/ext_ppg_rate.py score OUT --write    # once; stops if a result exists

A dated note in OUT/exclusion_note.txt is required if either exclusion match
count is zero (see check_rows).

The data, window files and audit images stay on that machine: they are never
uploaded, committed or sent to GitHub Actions (PhysioNet Credentialed Health
Data Use Agreement 1.5.0). Only the aggregate result file is committed.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT/'src'))

TEST_FOLDS = {8, 9}            # strat_fold is 0 to 9; the benchmark's test folds
ALL_FOLDS = set(range(10))
SEGMENT_S = 30.0
WINDOW_S = 60.0
FS = 125.0
FAST = 24.5                    # the post hoc band edge (BANDS of posthoc_accuracy.py)
BANDS = (('<=8', -np.inf, 8.5), ('9-11', 8.5, 11.5), ('12-20', 11.5, 20.5), ('21-24', 20.5, 24.5), ('>=25', 24.5, np.inf))
DEVICE_BAR = -3.0              # breaths/min
NI_MARGIN = 0.02               # P3 coverage margin, chosen after Tests 4 to 6 were seen
ALPHA = 0.05/3                 # three primaries, Bonferroni
MIN_PEOPLE = 100               # patients with >= MIN_BAND_WINDOWS windows in the outcome's set
MIN_BAND_WINDOWS = 10
MIN_WINDOWS = 10               # per patient overall, as in Tests 4 to 6
AUDIT_N, AUDIT_REPEAT, AUDIT_DECOY = 200, 20, 40
AUDIT_WRONG = 3.0              # breaths/min
SEED = 20261224
# Amendment of 1 January 2027 (before any MIMIC-III-Ext-PPG file was opened): comparison with a
# fixed guess. The guess, level and rule below are fixed in PROTOCOL_EXT_PPG_RATE.md, section
# "Amendment 1". Nothing above this line changes.
GUESS = 16.0                   # breaths/min, the middle of 12 to 20; not fitted on any data
GUESS_ALPHA = 0.05             # outside the three-primary Bonferroni family
DRAWS = 4000
SHARD = 5000                   # pairs per extraction shard
REQUIRED = ('subject_id', 'record_id', 'event_id', 'segment_id', 'signal_file_name', 'folder_path',
            'start_segment', 'strat_fold', 'median_30s_rr', 'resp_sqi')
RESULT = ROOT/'benchmark'/'results'/'learned'/'ext_ppg_rate_summary.json'
CONSTANTS = ROOT/'benchmark'/'results'/'learned'/'posthoc_accuracy.json'
PERFORM_SUBJECTS = ROOT/'benchmark'/'results'/'learned'/'perform_subjects.json'


class FormatError(SystemExit):
    """The data do not look as the protocol assumed: stop, amend in writing, rerun."""


# ---------------------------------------------------------------- ids and exclusions

def subject_key(value):
    """'p000946', '946', '946.0' -> '946'."""
    s = str(value).strip().lstrip('pP')
    return str(int(float(s)))


def record_key(value):
    """'3000190_0010', '3000190_0010m', '3008714_0005;' -> '3000190'."""
    return str(value).strip().split('_')[0].strip(';').lstrip('0') or '0'


def excluded_sets():
    """Subjects and waveform record numbers already seen through MIMIC PERform and
    the AF test: 117 mapped subjects and 234 distinct source record numbers."""
    d = json.loads(PERFORM_SUBJECTS.read_text())['sets']
    subjects = frozenset(subject_key(s) for v in d.values() for s in v['subjects'])
    records = frozenset(record_key(r['original_file']) for v in d.values() for r in v['rows'])
    return subjects, records


# ---------------------------------------------------------------- selection and format checks

def _seconds(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        import pandas as pd
        return pd.Timestamp(value).value/1e9


def check_rows(rows, excl_subjects, excl_records, note=None):
    """Stop loudly on format surprises. Returns the subjects to drop (excluded
    subjects plus every subject with an excluded record) and the counts. If
    either match count is zero, the run stops unless `note` (the text of a dated
    written note explaining it) is given."""
    if not rows:
        raise FormatError('metadata.csv has no rows')
    missing = [c for c in REQUIRED if c not in rows[0]]
    if missing:
        raise FormatError(f'missing columns: {missing}')
    folds, fold_of = set(), {}
    for r in rows:
        f = float(r['strat_fold'])
        if f != int(f):
            raise FormatError(f"non-integer strat_fold {r['strat_fold']!r}")
        f = int(f)
        folds.add(f)
        s = subject_key(r['subject_id'])
        if fold_of.setdefault(s, f) != f:
            raise FormatError(f'subject {s} is in more than one fold')
    if folds != ALL_FOLDS:
        raise FormatError(f'folds are {sorted(folds)}, not 0 to 9')
    seen_subjects = {subject_key(r['subject_id']) for r in rows} & excl_subjects
    record_subjects = {subject_key(r['subject_id']) for r in rows if record_key(r['record_id']) in excl_records}
    if not seen_subjects and not record_subjects:
        raise FormatError('no excluded subject or record matches: identifier format differs from the assumption')
    if (not seen_subjects or not record_subjects) and not (note and note.strip()):
        raise FormatError(f'subject matches {len(seen_subjects)}, record matches {len(record_subjects)}: '
                          'a zero needs a dated note in OUT/exclusion_note.txt before any signal is read')
    drop = frozenset(seen_subjects | record_subjects)
    return drop, dict(exclusion_note=bool(note and note.strip()), excluded_subjects_matched=len(seen_subjects),
                      subjects_with_excluded_record=len(record_subjects), subjects_dropped=len(drop),
                      subjects_dropped_in_test_folds=len({s for s in drop if fold_of[s] in TEST_FOLDS}))


def pair_segments(rows, drop=frozenset()):
    """Non-overlapping 60 s windows from contiguous 30 s segments of the test folds.

    Within one record and rhythm event, segments are sorted by start and paired
    greedily from the earliest when the second starts exactly 30 s after the first
    (within one sample). Each pair records the index of the pair that ends exactly
    where it starts (its preceding window), else -1."""
    counts = dict(segments_in_test_folds=0, segments_dropped_subject=0, unpaired=0, pairs=0, pairs_with_preceding=0)
    groups, gaps = {}, []
    for r in rows:
        if int(float(r['strat_fold'])) not in TEST_FOLDS:
            continue
        counts['segments_in_test_folds'] += 1
        if subject_key(r['subject_id']) in drop:
            counts['segments_dropped_subject'] += 1
            continue
        groups.setdefault((str(r['record_id']), str(r['event_id'])), []).append(r)
    pairs, prev = [], []
    for key in sorted(groups):
        seg = sorted(groups[key], key=lambda r: _seconds(r['start_segment']))
        starts = [_seconds(r['start_segment']) for r in seg]
        gaps += list(np.diff(starts))
        i, last = 0, None
        while i < len(seg):
            if i+1 < len(seg) and abs(starts[i+1] - starts[i] - SEGMENT_S) <= 1/FS:
                joined = last is not None and abs(starts[i] - _seconds(pairs[last][0]['start_segment']) - WINDOW_S) <= 1/FS
                prev.append(last if joined else -1)
                pairs.append((seg[i], seg[i+1]))
                last = len(pairs)-1
                i += 2
            else:
                counts['unpaired'] += 1
                last = None
                i += 1
    counts['pairs'] = len(pairs)
    counts['pairs_with_preceding'] = int(sum(p >= 0 for p in prev))
    if counts['segments_in_test_folds'] and not pairs:
        g = float(np.median(gaps)) if gaps else float('nan')
        raise FormatError(f'zero contiguous pairs; median gap between segment starts is {g} (expected 30 s)')
    return pairs, np.array(prev, int), counts


def read_rows(root):
    with open(Path(root)/'metadata.csv', newline='') as f:
        return list(csv.DictReader(f))


def strict_reference(ref, label_a, label_b, sqi_a, sqi_b):
    """Primary reference kept only when both segments' dataset labels exist, have
    resp_sqi >= 0, and lie within 2 breaths/min of it and of each other."""
    ok = (np.isfinite(ref) & np.isfinite(label_a) & np.isfinite(label_b) & (sqi_a >= 0) & (sqi_b >= 0)
          & (np.abs(label_a-ref) <= 2) & (np.abs(label_b-ref) <= 2) & (np.abs(label_a-label_b) <= 2))
    return np.where(ok, ref, np.nan)


# ---------------------------------------------------------------- signals (local only)

def _channel(record, name):
    for i, n in enumerate(record.sig_name):
        if n.lower().startswith(name):
            return record.p_signal[:, i].astype(float)
    return None


def load_pair(folder, a, b):
    """((ppg, resp), None) for 60 s, or (None, cause)."""
    import wfdb
    ppg, resp = [], []
    for seg in (a, b):
        rec = wfdb.rdrecord(str(Path(folder)/seg['folder_path']/seg['signal_file_name']))
        if abs(rec.fs - FS) > 1e-6:
            return None, 'sampling rate'
        p, r = _channel(rec, 'pleth'), _channel(rec, 'resp')
        if p is None or r is None:
            return None, 'no PLETH or RESP channel'
        ppg.append(p)
        resp.append(r)
    return (np.concatenate(ppg), np.concatenate(resp)), None


def _record(a, ppg, resp):
    import auricle
    return auricle.record_from_arrays(f"{a['record_id']}_{a['event_id']}_{a['segment_id']}", ppg, resp,
                                      np.zeros(len(ppg)), FS)


def reference_only(folder, a, b):
    """Primary reference of the 60 s window (frozen rule of Tests 4 to 6), no model output."""
    import metrics
    sig, cause = load_pair(folder, a, b)
    if sig is None:
        return float('nan'), cause
    r = _record(a, *sig)
    if r is None:
        return float('nan'), 'signal all missing'
    ref = metrics.reference(r, 0.0, WINDOW_S)
    return float(ref), None if np.isfinite(ref) else 'no consistent reference'


def window_from_pair(folder, a, b):
    """One 60 s window with reference, features and network estimate, or (None, cause)."""
    import extract
    from breathlens_modulation import neural
    sig, cause = load_pair(folder, a, b)
    if sig is None:
        return None, cause
    r = _record(a, *sig)
    w = [] if r is None else extract.process(r, WINDOW_S, WINDOW_S)
    if not w:
        return None, 'no scored window (reference or rates missing)'
    x = w[0]
    x['neural'] = neural.rate(x['channels'])
    x['session'] = subject_key(a['subject_id'])
    x['label_a'], x['label_b'] = float(a['median_30s_rr'] or 'nan'), float(b['median_30s_rr'] or 'nan')
    x['sqi_a'], x['sqi_b'] = float(a['resp_sqi'] or 'nan'), float(b['resp_sqi'] or 'nan')
    return x, None


def _selection(root, out):
    rows = read_rows(root)
    note = Path(out)/'exclusion_note.txt'
    drop, c1 = check_rows(rows, *excluded_sets(), note=note.read_text() if note.exists() else None)
    pairs, prev, c2 = pair_segments(rows, drop)
    return pairs, prev, {**c1, **c2}


def run_checks(root, out):
    """Allowed after freezing and before outcomes: format and counts, no estimate."""
    import hashlib
    out.mkdir(parents=True, exist_ok=True)
    pairs, prev, counts = _selection(root, out)
    sums = Path(root)/'SHA256SUMS.txt'
    if sums.exists():
        bad = 0
        for ln in sums.read_text().splitlines():
            if ln.strip():
                digest, name = ln.split(maxsplit=1)
                p = Path(root)/name.strip()
                if p.exists() and hashlib.sha256(p.read_bytes()).hexdigest() != digest:
                    bad += 1
        counts['checksum_mismatches'] = bad
    (out/'checks.json').write_text(json.dumps(counts, indent=1)+'\n')
    print(json.dumps(counts, indent=1))


def run_reference(root, out):
    out.mkdir(parents=True, exist_ok=True)
    pairs, prev, counts = _selection(root, out)
    refs, causes = [], {}
    for a, b in pairs:
        ref, cause = reference_only(root, a, b)
        refs.append(ref)
        if cause:
            causes[cause] = causes.get(cause, 0) + 1
    refs = np.array(refs)
    counts['reference_losses'] = causes
    counts['reference_by_band'] = {n: int(((refs > lo) & (refs <= hi)).sum()) for n, lo, hi in BANDS}
    np.savez_compressed(out/'references.npz', ref=refs, prev=prev,
                        person=np.array([subject_key(a['subject_id']) for a, _ in pairs]))
    (out/'reference_counts.json').write_text(json.dumps(counts, indent=1)+'\n')


def lock_audit(out):
    """Before any estimate: the audit sheet must be complete (every cell a count or
    'x'), or OUT/audit/ABANDONED.txt must record why it was not done. The lock
    (sheet SHA-256, or 'abandoned') is written once and must match on reruns."""
    import hashlib
    sheet, abandoned, lock = out/'audit'/'counts.csv', out/'audit'/'ABANDONED.txt', out/'audit_lock.json'
    if abandoned.exists() and abandoned.read_text().strip():
        state = dict(audit='abandoned', note=abandoned.read_text().strip())
    elif sheet.exists():
        read_sheet(sheet)                                           # stops on an unfinished sheet
        state = dict(audit='done', sha256=hashlib.sha256(sheet.read_bytes()).hexdigest())
    else:
        raise FormatError('no audit sheet: run audit-draw and finish the audit, or record ABANDONED.txt')
    if lock.exists():
        if json.loads(lock.read_text()) != state:
            raise FormatError('audit sheet changed after it was locked')
    else:
        lock.write_text(json.dumps(state, indent=1)+'\n')
    return state


def write_shard(path, rows, causes):
    """Atomic write of one shard; fixed column counts, so an empty shard loads too."""
    from breathlens_modulation.confidence import FEATURE_NAMES
    tmp = path.with_name(path.stem + '.partial.npz')
    np.savez_compressed(tmp, pair=np.array([w['pair'] for w in rows], int),
                        session=np.array([w['session'] for w in rows], dtype=str),
                        ref=np.array([w['ref'] for w in rows], float),
                        rates=np.array([w['rates'] for w in rows], float).reshape(len(rows), 6),
                        feats=np.array([w['feats'] for w in rows], float).reshape(len(rows), len(FEATURE_NAMES)),
                        neural=np.array([w['neural'] for w in rows], float),
                        label_a=np.array([w['label_a'] for w in rows], float),
                        label_b=np.array([w['label_b'] for w in rows], float),
                        sqi_a=np.array([w['sqi_a'] for w in rows], float), sqi_b=np.array([w['sqi_b'] for w in rows], float),
                        causes=json.dumps(causes))
    tmp.rename(path)


def run_extract(root, out):
    """Resumable: each shard of SHARD pairs is written once (atomically) and skipped on rerun."""
    lock_audit(out)
    pairs, prev, counts = _selection(root, out)
    shards = out/'shards'
    shards.mkdir(parents=True, exist_ok=True)
    for s in range(0, len(pairs), SHARD):
        path = shards/f'w60_{s//SHARD:05d}.npz'
        if path.exists():
            continue
        rows, causes = [], {}
        for k in range(s, min(s+SHARD, len(pairs))):
            x, cause = window_from_pair(root, *pairs[k])
            if x is None:
                causes[cause] = causes.get(cause, 0) + 1
                continue
            x['pair'] = k
            rows.append(x)
        write_shard(path, rows, causes)
    (out/'extract_counts.json').write_text(json.dumps(counts, indent=1)+'\n')


# ---------------------------------------------------------------- blinded audit

def draw_audit(ref, person, seed=SEED):
    """Audit sample drawn from references only, before any estimate exists:
    AUDIT_N windows with reference >= 25 (a patient with probability proportional
    to its fast windows, then one of its windows not yet drawn), AUDIT_DECOY
    windows at 12 to 20 drawn the same way so that a fast rhythm is not implied,
    and AUDIT_REPEAT of the fast windows shown again. Returns entries
    (role, window index) in shuffled sheet order."""
    rng = np.random.default_rng(seed)

    def draw(mask, n):
        idx = np.flatnonzero(mask)
        chosen = set()
        ids, counts = np.unique(person[idx], return_counts=True)
        while len(chosen) < min(n, len(idx)):
            p = rng.choice(ids, p=counts/counts.sum())
            left = [int(i) for i in idx[person[idx] == p] if int(i) not in chosen]
            if left:
                chosen.add(int(rng.choice(left)))
        return sorted(chosen)

    fast = draw(np.isfinite(ref) & (ref > FAST), AUDIT_N)
    decoy = draw(np.isfinite(ref) & (ref > 11.5) & (ref <= 20.5), AUDIT_DECOY)
    repeat = [int(i) for i in rng.choice(fast, min(AUDIT_REPEAT, len(fast)), replace=False)] if fast else []
    entries = [('fast', i) for i in fast] + [('decoy', i) for i in decoy] + [('repeat', i) for i in repeat]
    return [entries[k] for k in rng.permutation(len(entries))]


def clopper_pearson_upper(k, n, conf=0.95):
    """One-sided upper confidence limit for a binomial share."""
    from scipy.stats import beta
    return 1.0 if k >= n else float(beta.ppf(conf, k+1, n-k))


def audit_result(counted, ref):
    """counted: {window index: counted breaths in 60 s, nan if uncountable} for the fast sample.
    frame_fast_windows = every window with a fast reference, the frame the sample was drawn from."""
    idx = np.array(sorted(counted))
    c = np.array([counted[i] for i in idx], float)
    wrong = (~np.isfinite(c)) | (np.abs(c - ref[idx]) > AUDIT_WRONG)
    q = clopper_pearson_upper(int(wrong.sum()), len(idx))
    return dict(windows=int(len(idx)), wrong=int(wrong.sum()), uncountable=int((~np.isfinite(c)).sum()),
                q_upper_95=q, frame_fast_windows=int(np.sum(np.isfinite(ref) & (ref > FAST))))


def read_sheet(path):
    """{blind_id: count or nan}. 'x' = uncountable; an empty cell means unfinished and stops."""
    values = {}
    with open(path, newline='') as f:
        for row in csv.DictReader(f):
            cell = row['breaths_in_60s'].strip()
            if not cell:
                raise FormatError(f"audit sheet unfinished: window {row['blind_id']} is empty ('x' = uncountable)")
            values[int(row['blind_id'])] = float('nan') if cell.lower() == 'x' else float(cell)
    if not values:
        raise FormatError('audit sheet has no rows')
    return values


def audit_from_sheet(path, entries):
    """The auditor's sheet: blind_id,breaths_in_60s ('x' = uncountable)."""
    counted, repeats = {}, {}
    sheet = read_sheet(path)
    if sorted(sheet) != list(range(len(entries))):
        raise FormatError('audit sheet ids do not match the key')
    for k, v in sheet.items():
        role, i = entries[k]
        if role == 'fast':
            counted[i] = v
        elif role == 'repeat':
            repeats[i] = v
    rep = [(counted[i], v) for i, v in repeats.items() if i in counted]
    agree = [abs(a-b) <= AUDIT_WRONG for a, b in rep if np.isfinite(a) and np.isfinite(b)]
    return counted, dict(repeat_pairs=len(rep), repeat_within_3=int(sum(agree)))


def run_audit_draw(root, out):
    """Writes RESP-only images and a blank count sheet; the key stays separate."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    if (out/'audit_key.json').exists() or (out/'audit').exists():
        raise FormatError('audit already drawn: audit-draw never overwrites')
    refs = np.load(out/'references.npz')
    entries = draw_audit(refs['ref'], refs['person'])
    (out/'audit_key.json').write_text(json.dumps(entries)+'\n')     # never opened by the auditor
    pairs, _, _ = _selection(root, out)
    sheet = out/'audit'
    sheet.mkdir(exist_ok=True)
    for k, (_, i) in enumerate(entries):
        sig, _ = load_pair(root, *pairs[i])
        resp = sig[1]
        t = np.arange(len(resp))/FS
        fig, ax = plt.subplots(figsize=(14, 2.6), dpi=100)
        ax.plot(t, resp, lw=0.8, color='black')
        ax.set_xlim(0, WINDOW_S)
        ax.set_xticks(np.arange(0, 61, 5))
        ax.grid(axis='x', lw=0.4)
        ax.set_yticks([])
        ax.set_xlabel('seconds')
        ax.set_title(f'window {k}')
        fig.tight_layout()
        fig.savefig(sheet/f'window_{k:03d}.png')
        plt.close(fig)
    with open(sheet/'counts.csv', 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['blind_id', 'breaths_in_60s'])
        for k in range(len(entries)):
            w.writerow([k, ''])
    (sheet/'README.txt').write_text(
        'Each image shows 60 seconds of the impedance respiration signal only: no estimate, no reference, no band.\n'
        'Count the breaths you see in the 60 seconds and write the number in counts.csv (it is the rate in breaths/min).\n'
        "Write x if the breaths cannot be counted; an empty cell means unfinished. Some windows appear twice.\n"
        'Work in one or two sittings. If the audit cannot be finished, write the reason in ABANDONED.txt before extract.\n')


# ---------------------------------------------------------------- analysis

def _boot(person, fn, alpha):
    ids = np.unique(person)
    index = {p: np.flatnonzero(person == p) for p in ids}
    rng = np.random.default_rng(SEED)
    vals = np.array([fn(np.concatenate([index[p] for p in rng.choice(ids, len(ids))])) for _ in range(DRAWS)])
    vals = vals[np.isfinite(vals)]
    return [float(np.percentile(vals, 100*alpha/2)), float(np.percentile(vals, 100*(1-alpha/2)))]


def _boot_people(n, fn, alpha):
    """Percentile bootstrap over n per-patient values: patients drawn with
    replacement, so a patient drawn twice counts twice."""
    rng = np.random.default_rng(SEED)
    vals = np.array([fn(rng.integers(0, n, n)) for _ in range(DRAWS)])
    vals = vals[np.isfinite(vals)]
    return [float(np.percentile(vals, 100*alpha/2)), float(np.percentile(vals, 100*(1-alpha/2)))]


def _per_person(person, values, mask=None):
    """Per-patient arrays of values (only patients with at least one window in mask)."""
    mask = np.ones(len(person), bool) if mask is None else mask
    p, v = person[mask], values[mask]
    order = np.argsort(p, kind='stable')
    p, v = p[order], v[order]
    cuts = np.flatnonzero(p[1:] != p[:-1]) + 1
    return np.split(v, cuts) if len(v) else []


def _med(x):
    return float(np.median(x)) if len(x) else float('nan')


def _people_with(person, mask):
    ids, n = np.unique(person[mask], return_counts=True)
    return int(np.sum(n >= MIN_BAND_WINDOWS))


def _verdict(ci):
    return 'confirmed' if ci[1] < DEVICE_BAR else 'refuted' if ci[0] > DEVICE_BAR else 'not_established'


def under_reading(signed, person, band, label, alpha=ALPHA, equal_weight=False):
    """Median signed network error over every window in the set. The minimum counts
    patients with 10 or more windows in the set; all windows in the set are used."""
    people = _people_with(person, band)
    if equal_weight:
        medians = np.array([np.median(v) for v in _per_person(person, signed, band)])
        point = _med(medians)
    else:
        point = _med(signed[band])
    res = dict(test=label, windows=int(band.sum()), people_with_10=people, median=point)
    if people < MIN_PEOPLE:
        return dict(res, verdict='not_established', reason=f'fewer than {MIN_PEOPLE} patients with {MIN_BAND_WINDOWS}+ windows')
    if equal_weight:
        ci = _boot_people(len(medians), lambda k: _med(medians[k]), alpha)
    else:
        ci = _boot(person, lambda i: _med(signed[i][band[i]]), alpha)
    return dict(res, interval=ci, level=1-alpha, verdict=_verdict(ci))


def fixed_width(err, w, constant, person, alpha, equal_weight=False):
    """Coverage difference (constant minus learned) and width ratio. With
    equal_weight, each patient's coverages and mean width are computed once and
    patients are resampled with multiplicity."""
    if equal_weight:
        c_p = np.array([np.mean(v) for v in _per_person(person, (err <= constant).astype(float))])
        l_p = np.array([np.mean(v) for v in _per_person(person, (err <= w).astype(float))])
        w_p = np.array([np.mean(v) for v in _per_person(person, w)])
        learned, const_cov, mean_w = float(l_p.mean()), float(c_p.mean()), float(w_p.mean())
        diff = _boot_people(len(c_p), lambda k: np.mean(c_p[k]) - np.mean(l_p[k]), alpha)
        ratio = _boot_people(len(w_p), lambda k: np.mean(w_p[k])/constant, alpha)
    else:
        learned, const_cov, mean_w = float(np.mean(err <= w)), float(np.mean(err <= constant)), float(w.mean())
        diff = _boot(person, lambda i: np.mean(err[i] <= constant) - np.mean(err[i] <= w[i]), alpha)
        ratio = _boot(person, lambda i: np.mean(w[i])/constant, alpha)
    people = int(len(np.unique(person)))
    if people < MIN_PEOPLE:
        verdict = 'not_established'
    elif diff[0] > -NI_MARGIN and ratio[0] >= 1:
        verdict = 'constant_preferred'
    elif diff[0] > -NI_MARGIN:
        verdict = 'non_inferior_coverage_width_advantage_not_shown'
    else:
        verdict = 'not_shown'
    return dict(learned_coverage=learned, constant_coverage=const_cov, coverage_target=0.85,
                constant_half_width=float(constant), learned_mean_half_width=mean_w,
                constant_minus_learned_interval=diff, width_ratio_learned_over_constant=mean_w/float(constant),
                width_ratio_interval=ratio, level=1-alpha, people=people, verdict=verdict,
                margin_note='the 2-point margin was chosen after Tests 4 to 6 were seen')


def against_guess(err_est, err_guess, person, label, alpha=GUESS_ALPHA):
    """Amendment 1. Each patient's mean absolute error of the estimate minus that of always
    answering GUESS; the mean over patients (each patient once), with a percentile bootstrap
    over patients resampled with multiplicity. 'better' needs the whole interval below 0,
    'worse' the whole interval above 0; otherwise 'not_shown'. Needs MIN_PEOPLE patients."""
    d = np.array([np.mean(a) - np.mean(b) for a, b in zip(_per_person(person, err_est), _per_person(person, err_guess))])
    res = dict(test=label, guess=GUESS, people=int(len(d)), estimate_mean_error=float(np.mean([np.mean(a) for a in _per_person(person, err_est)])),
               guess_mean_error=float(np.mean([np.mean(b) for b in _per_person(person, err_guess)])),
               difference=float(d.mean()), people_better=int((d < 0).sum()), level=1-alpha,
               protocol_note='Amendment 1 of 1 January 2027, added before any Ext-PPG file was opened')
    if len(d) < MIN_PEOPLE:
        return dict(res, verdict='not_established', reason=f'fewer than {MIN_PEOPLE} patients')
    ci = _boot_people(len(d), lambda k: float(np.mean(d[k])), alpha)
    return dict(res, interval=ci, verdict='better' if ci[1] < 0 else 'worse' if ci[0] > 0 else 'not_shown')


def combined(p1, p2, audit_ok):
    """The six exclusive, complete readings of the protocol."""
    v1, v2 = p1['verdict'], p2['verdict']
    if v1 == 'confirmed' and v2 == 'confirmed':
        return ('confirmed against audited impedance' if audit_ok is True
                else 'replicated; persistent reference error not excluded')
    if v1 == 'confirmed' and v2 == 'not_established':
        return 'replicated; transient reference error unresolved'
    if v1 == 'confirmed' and v2 == 'refuted':
        return ('replicated only when banded by the same window; compatible with transient reference error '
                'or brief episodes')
    if v1 == 'refuted':
        return 'median under-reading of 3 breaths/min or more refuted'
    return 'not established'


def analyse(d, widths, constants, audit=None):
    """d: ref, prev_ref (reference of the preceding contiguous window, nan if none),
    net, hyb, person, strict_ref. widths: v3, v4, v6 arrays. constants: v3, v6.
    audit: audit_result() dict or None."""
    ref, prev_ref, net, hyb, person = d['ref'], d['prev_ref'], d['net'], d['hyb'], d['person']
    ids, n = np.unique(person, return_counts=True)
    keep = np.isin(person, ids[n >= MIN_WINDOWS]) & np.isfinite(ref) & np.isfinite(net) & np.isfinite(hyb)
    ref, prev_ref, net, hyb, person = ref[keep], prev_ref[keep], net[keep], hyb[keep], person[keep]
    strict = d['strict_ref'][keep]
    widths = {k: v[keep] for k, v in widths.items()}
    signed, err = net - ref, np.abs(net - ref)
    out = dict(protocol='benchmark/learned/PROTOCOL_EXT_PPG_RATE.md', windows=int(len(ref)),
               people=int(len(np.unique(person))))
    p1_band = ref > FAST
    p2_band = np.isfinite(prev_ref) & (prev_ref > FAST)
    out['P1_reference_band'] = under_reading(signed, person, p1_band, 'reference >= 25')
    out['P2_preceding_window_band'] = under_reading(signed, person, p2_band, 'preceding window reference >= 25')
    out['P3_fixed_width_v3'] = fixed_width(err, widths['v3'], constants['v3'], person, ALPHA)
    audit_ok = None
    if audit is not None:
        share_ci = _boot(person, lambda i: np.mean(signed[i][p1_band[i]] < DEVICE_BAR), ALPHA)
        p1_windows = int(p1_band.sum())
        q = min(1.0, audit['q_upper_95']*audit['frame_fast_windows']/p1_windows) if p1_windows else 1.0
        needed = (1+q)/2
        audit_ok = bool(share_ci[0] > needed)
        out['audit'] = dict(audit, p1_windows=p1_windows, q_scaled_to_p1=q, share_needed=needed,
                            share_below_bar=float(np.mean(signed[p1_band] < DEVICE_BAR)),
                            share_below_bar_interval=share_ci, condition_met=audit_ok,
                            scope='references wrong by more than 3 breaths/min; smaller reference errors not excluded')
    out['fast_breathing_verdict'] = combined(out['P1_reference_band'], out['P2_preceding_window_band'], audit_ok)
    sec = {}
    sec['equal_patient_weight'] = dict(
        P1=under_reading(signed, person, p1_band, 'reference >= 25, patient medians', equal_weight=True),
        P2=under_reading(signed, person, p2_band, 'preceding >= 25, patient medians', equal_weight=True),
        P3=fixed_width(err, widths['v3'], constants['v3'], person, ALPHA, equal_weight=True))
    sec['strict_reference'] = under_reading(signed, person, np.isfinite(strict) & (strict > FAST),
                                            'strict reference >= 25', alpha=0.05)
    sec['hybrid_estimate_band'] = under_reading(signed, person, hyb > FAST, 'hybrid estimate >= 25 (descriptive)',
                                                alpha=0.05)
    sec['by_reference_band'] = {}
    for name, lo, hi in BANDS:
        m = (ref > lo) & (ref <= hi)
        sec['by_reference_band'][name] = dict(
            windows=int(m.sum()), people=int(len(np.unique(person[m]))), network_median=_med(signed[m]),
            hybrid_median=_med((hyb-ref)[m]),
            **{f'{k}_coverage': float(np.mean(err[m] <= w[m])) if m.any() else float('nan') for k, w in widths.items()},
            **{f'constant_{k}_coverage': float(np.mean(err[m] <= c)) if m.any() else float('nan')
               for k, c in constants.items()})
    sec['fixed_width_v6'] = fixed_width(err, widths['v6'], constants['v6'], person, 0.05)
    sec['coverage'] = {k: dict(coverage=float(np.mean(err <= w)), mean_half_width=float(w.mean()),
                               interval=_boot(person, lambda i, w=w: np.mean(err[i] <= w[i]), 0.05))
                       for k, w in widths.items()}
    per = {k: np.array([np.mean(err[person == p] <= w[person == p]) for p in np.unique(person)]) for k, w in widths.items()}
    sec['share_people_at_least_80'] = {k: float(np.mean(v >= 0.8)) for k, v in per.items()}
    out['secondary'] = sec
    guess_err = np.abs(GUESS - ref)
    out['amendment_1_against_always_16'] = dict(
        network=against_guess(err, guess_err, person, 'network vs always 16'),
        hybrid_descriptive=against_guess(np.abs(hyb - ref), guess_err, person, 'hybrid vs always 16 (descriptive)'))
    return out


def _load_shards(out):
    parts = [np.load(p) for p in sorted((out/'shards').glob('w60_*.npz')) if '.partial' not in p.name]
    keys = ('pair', 'session', 'ref', 'rates', 'feats', 'neural', 'label_a', 'label_b', 'sqi_a', 'sqi_b')
    z = {k: np.concatenate([p[k] for p in parts]) for k in keys}
    causes = {}
    for p in parts:
        for c, v in json.loads(str(p['causes'])).items():
            causes[c] = causes.get(c, 0) + v
    return z, causes


def losses_by_band(refs, z_pairs):
    """Pairs with a reference but no scored window, by reference band."""
    scored = np.zeros(len(refs), bool)
    scored[z_pairs] = True
    return {n: int(((refs > lo) & (refs <= hi) & ~scored).sum()) for n, lo, hi in BANDS}


def score(out, write):
    """Runs once. Stops if a result already exists or the audit sheet changed after
    extract locked it. A crash before the result is written leaves no result, so
    score can simply be run again."""
    import hashlib
    done = out/'ext_ppg_rate_summary.json'
    if done.exists() or (write and RESULT.exists()):
        raise FormatError('a result already exists: score runs once')
    lock = json.loads((out/'audit_lock.json').read_text())
    sheet = out/'audit'/'counts.csv'
    if lock['audit'] == 'done' and hashlib.sha256(sheet.read_bytes()).hexdigest() != lock['sha256']:
        raise FormatError('audit sheet differs from the one locked before extract')
    import range_v3
    import range_v4
    import range_v6
    from breathlens_modulation.confidence import TreeEnsemble
    z, causes = _load_shards(out)
    refs = np.load(out/'references.npz')
    prev_of = refs['prev'][z['pair']]
    prev_ref = np.where(prev_of >= 0, refs['ref'][np.maximum(prev_of, 0)], np.nan)
    mode = 'spontaneous'
    X = range_v3.inputs(z['feats'], z['rates'], z['neural'])
    scale = TreeEnsemble(json.loads(range_v3.model_path(mode).read_text())).scale(X)
    m6, m3 = range_v6.multipliers(mode)
    widths = dict(v3=m3*scale, v6=m6*scale, v4=range_v4.half_width(json.loads(range_v4.model_path(mode).read_text()), scale))
    c = json.loads(CONSTANTS.read_text())['constants']
    constants = dict(v3=c['v3_calibration']['half_width'], v6=c['v6_calibration']['half_width'])
    d = dict(ref=z['ref'], prev_ref=prev_ref, net=z['neural'], hyb=np.median(z['rates'], 1), person=z['session'],
             strict_ref=strict_reference(z['ref'], z['label_a'], z['label_b'], z['sqi_a'], z['sqi_b']))
    audit = None
    if lock['audit'] == 'done':
        entries = [tuple(e) for e in json.loads((out/'audit_key.json').read_text())]
        counted, rep = audit_from_sheet(sheet, entries)
        audit = dict(audit_result(counted, refs['ref']), **rep)
    res = analyse(d, widths, constants, audit)
    res['counts'] = dict(json.loads((out/'extract_counts.json').read_text()), extraction_losses=causes,
                         losses_with_reference_by_band=losses_by_band(refs['ref'], z['pair']),
                         reference=json.loads((out/'reference_counts.json').read_text()))
    res['audit_state'] = lock['audit']
    text = json.dumps(res, indent=1)+'\n'
    tmp = out/'ext_ppg_rate_summary.partial.json'
    tmp.write_text(text)
    tmp.rename(done)
    if write:
        RESULT.write_text(text)
    print(text)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    for name in ('checks', 'reference', 'audit-draw', 'extract'):
        s = sub.add_parser(name)
        s.add_argument('root', type=Path)
        s.add_argument('out', type=Path)
    s = sub.add_parser('score')
    s.add_argument('out', type=Path)
    s.add_argument('--write', action='store_true')
    a = p.parse_args(argv)
    {'checks': run_checks, 'reference': run_reference, 'audit-draw': run_audit_draw,
     'extract': run_extract}.get(a.cmd, lambda *_: score(a.out, a.write))(*(
        (a.root, a.out) if a.cmd != 'score' else ()))


if __name__ == '__main__':
    main()
