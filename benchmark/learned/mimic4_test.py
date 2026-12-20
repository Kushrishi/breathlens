# SPDX-License-Identifier: GPL-3.0-or-later
"""Fresh test of range v6 on the open MIMIC-IV Waveform Database (PROTOCOL_RANGE_V6.md)

    python benchmark/learned/mimic4_test.py run out/mimic4      # in Actions, after the protocol merges
    python benchmark/learned/mimic4_test.py score out/mimic4 --write

MIMIC-IV Waveform Database v0.1.0 (Moody et al., PhysioNet, ODbL 1.0, open access):
bedside-monitor signals of 198 adult intensive care patients. For each patient,
the first listed record is read, and in it the first segment that holds both
Pleth and Resp for at least ten minutes. Its first ten minutes are scored with
the windows and impedance reference of the MIMIC PERform test (perform_test.py).
Nothing is fitted here.
"""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT/'src'))

import af_test  # noqa: E402

BASE = 'https://physionet.org/files/mimic4wdb/0.1.0/'
MINUTES = 10.0
FS = 125.0                     # Pleth and Resp are resampled to this rate
MIN_PEOPLE = 60                # fewer scored people: "not established"
COVERAGE_BAR = 0.85
SEED = 20261218
DRAWS = 4000
WINDOW, STEP, MIN_WINDOWS = af_test.WINDOW, af_test.STEP, af_test.MIN_WINDOWS
RESULT = ROOT/'benchmark'/'results'/'learned'/'mimic4_summary.json'
RECORDS = ROOT/'benchmark'/'results'/'learned'/'mimic4_records.json'
INVALID = {'516': -32768, '16': -32768}


def parse_header(text):
    """Fields of a WFDB header: record line and one dict per signal line."""
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.startswith('#')]
    head = lines[0].split()
    name, n_sig = head[0].split('/')[0], int(head[1])
    frame_fs = float(head[2].split('/')[0].split('(')[0]) if len(head) > 2 else 250.0
    length = int(head[3]) if len(head) > 3 else None
    multi = '/' in head[0]
    body = lines[1:]
    if multi:
        segments = []
        for ln in body[:int(head[0].split('/')[1])]:
            seg, n = ln.split()[:2]
            segments.append((seg, int(n)))
        return dict(name=name, frame_fs=frame_fs, length=length, segments=segments)
    sigs = []
    for ln in body[:n_sig]:
        p = ln.split()
        fmt, _, spf = p[1].partition('x')
        g = p[2].split('/')[0] if len(p) > 2 else '200'
        adc_zero = int(p[4]) if len(p) > 4 else 0
        if '(' in g:
            gain, base = g.rstrip(')').split('(')
            base = float(base)
        else:
            gain, base = g, float(adc_zero)
        sigs.append(dict(file=p[0], fmt=fmt.split(':')[0].split('+')[0], spf=int(spf or 1),
                         gain=float(gain) or 200.0, baseline=base, name=p[8] if len(p) > 8 else ''))
    return dict(name=name, frame_fs=frame_fs, length=length, signals=sigs)


def find(sigs, wanted):
    for s in sigs:
        if s['name'].strip().lower() == wanted:
            return s
    return None


def frames_needed(frame_fs):
    return int(math.ceil(MINUTES*60*frame_fs))


def read_signal(path, sig, frames, channel=0, channels=1):
    """Physical values of one signal (FLAC format 516 or format 16), first `frames` frames.

    A FLAC file can hold several signals as channels, in the order the header lists
    the signals stored in that file; `channel` is this signal's place in that order.
    (Fixed 20 Dec 2026: the first run read one-signal files only; see the deviation
    note in PROTOCOL_RANGE_V6.md.)"""
    n = frames*sig['spf']
    if sig['fmt'] == '516':
        import soundfile
        raw, _ = soundfile.read(str(path), dtype='int16', frames=n, always_2d=True)
        if raw.shape[1] != channels:
            raise ValueError(f'{path}: header lists {channels} signal(s) in this file, FLAC has {raw.shape[1]}')
        raw = raw[:, channel]
    elif sig['fmt'] == '16':
        raw = np.fromfile(path, dtype='<i2', count=n)
    else:
        raise ValueError(f'unsupported format {sig["fmt"]}')
    x = raw.astype(np.float64)
    x[raw == INVALID[sig['fmt']]] = np.nan
    return (x - sig['baseline'])/sig['gain']


def to_rate(x, fs, target, seconds):
    """Linear resampling onto a uniform grid at `target` Hz; NaN stays NaN."""
    t = np.arange(len(x))/fs
    grid = np.arange(int(round(seconds*target)))/target
    ok = np.isfinite(x)
    y = np.interp(grid, t[ok], x[ok]) if ok.sum() > 1 else np.full(len(grid), np.nan)
    bad = np.interp(grid, t, (~ok).astype(float)) > 0
    y[bad] = np.nan
    return y


def choose_segment(master, seg_headers):
    """First segment, in record order, with Pleth and Resp and at least MINUTES of frames."""
    need = frames_needed(master['frame_fs'])
    for seg, n in master['segments']:
        if seg == '~' or n < need or seg not in seg_headers:
            continue
        h = seg_headers[seg]
        if find(h['signals'], 'pleth') and find(h['signals'], 'resp'):
            return seg
    return None


def load_segment(folder, header):
    """Pleth and Resp, first MINUTES, both at FS."""
    frames = frames_needed(header['frame_fs'])
    out = []
    for name in ('pleth', 'resp'):
        s = find(header['signals'], name)
        same = [t for t in header['signals'] if t['file'] == s['file']]
        x = read_signal(Path(folder)/s['file'], s, frames, same.index(s), len(same))
        out.append(to_rate(x, header['frame_fs']*s['spf'], FS, MINUTES*60))
    return out


def _get(url):
    return af_test._fetch(url)


def patient(pdir, out):
    """(records.json entry, windows) for one patient folder of the RECORDS list."""
    import auricle
    import extract
    from breathlens_modulation import neural
    entry = dict(patient=pdir.rstrip('/').split('/')[-1])
    rows = []
    try:
        recs = [ln.strip() for ln in _get(BASE+pdir+'RECORDS').decode().splitlines() if ln.strip()]
        rec = recs[0]
        folder = out/'raw'/pdir/rec.split('/')[0]
        folder.mkdir(parents=True, exist_ok=True)
        master = parse_header(_get(BASE+pdir+rec+'.hea').decode())
        entry.update(record=rec, frame_fs=master['frame_fs'])
        need = frames_needed(master['frame_fs'])
        headers = {}
        for seg, n in master['segments']:
            if seg == '~' or n < need:
                continue
            headers[seg] = parse_header(_get(BASE+pdir+rec.split('/')[0]+'/'+seg+'.hea').decode())
            if choose_segment(master, headers) == seg:
                break
        seg = choose_segment(master, headers)
        if seg is None:
            entry.update(usable=False, reason='no 10-minute segment with Pleth and Resp')
            return entry, rows
        h = headers[seg]
        for f in sorted({find(h['signals'], name)['file'] for name in ('pleth', 'resp')}):
            (folder/f).write_bytes(_get(BASE+pdir+rec.split('/')[0]+'/'+f))
        ppg, resp = load_segment(folder, h)
        entry.update(segment=seg, signals=[s['name'] for s in h['signals']],
                     pleth_missing=float(np.mean(~np.isfinite(ppg))), resp_missing=float(np.mean(~np.isfinite(resp))))
        r = auricle.record_from_arrays(entry['patient'], ppg, resp, np.zeros(len(ppg)), FS)
        w = [] if r is None else extract.process(r, WINDOW, STEP)
        for x in w:
            x['neural'] = neural.rate(x['channels'])
            x['session'] = entry['patient']
        entry.update(usable=bool(w), windows=len(w))
        rows = w
    except Exception as exc:  # recorded, never silent
        entry.update(usable=False, reason=f'error: {type(exc).__name__}: {exc}')
    return entry, rows


def run(out):
    import auricle
    out.mkdir(parents=True, exist_ok=True)
    patients = [ln.strip() for ln in _get(BASE+'RECORDS').decode().splitlines() if ln.strip()]
    meta = dict(source='PhysioNet mimic4wdb 0.1.0', patients=len(patients), records=[])
    rows = []
    for pdir in patients:
        entry, w = patient(pdir, out)
        meta['records'].append(entry)
        rows.extend(w)
        print(entry.get('patient'), entry.get('windows'), entry.get('reason', ''), flush=True)
    auricle._save(out/'w60_mimic4.npz', rows)
    (out/'records.json').write_text(json.dumps(meta, indent=1)+'\n')


def _boot(rec, fn):
    ids = np.unique(rec)
    index = {r: np.flatnonzero(rec == r) for r in ids}
    rng = np.random.default_rng(SEED)
    vals = [fn(np.concatenate([index[r] for r in rng.choice(ids, len(ids))])) for _ in range(DRAWS)]
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]


def mode_scores(d, mode):
    import range_v6
    from breathlens_modulation.confidence import TreeEnsemble
    import range_v3
    m6, m3 = range_v6.multipliers(mode)
    scale = TreeEnsemble(json.loads(range_v3.model_path(mode).read_text())).scale(d['X'])
    w3, w6 = m3*scale, m6*scale
    err, rec = d['err'], d['rec']
    per = {r: np.flatnonzero(rec == r) for r in np.unique(rec)}
    c6 = np.array([np.mean(err[i] <= w6[i]) for i in per.values()])
    c3 = np.array([np.mean(err[i] <= w3[i]) for i in per.values()])
    return dict(
        people=len(per), windows=int(len(err)),
        v6_coverage=float(np.mean(err <= w6)), v6_coverage_ci=_boot(rec, lambda i: np.mean(err[i] <= w6[i])),
        v3_coverage=float(np.mean(err <= w3)), v3_coverage_ci=_boot(rec, lambda i: np.mean(err[i] <= w3[i])),
        v6_minus_v3_ci=_boot(rec, lambda i: np.mean(err[i] <= w6[i]) - np.mean(err[i] <= w3[i])),
        v6_mean_half_width=float(w6.mean()), v3_mean_half_width=float(w3.mean()),
        width_ratio_v6_over_v3=float(m6/m3),
        v6_share_people_at_least_80=float(np.mean(c6 >= 0.8)),
        v3_share_people_at_least_80=float(np.mean(c3 >= 0.8)))


def score(out, write, only=None, result_path=RESULT):
    """Score the windows; `only` (a records.json) restricts to the patients it scored."""
    import perform_test
    import range_v6
    d = perform_test.load([out/'w60_mimic4.npz'])
    if only is not None:
        first = {r['patient'] for r in json.loads(Path(only).read_text())['records'] if r.get('windows')}
        sel = np.isin(d['rec'], sorted(first))
        d = {k: (v[sel] if isinstance(v, np.ndarray) else v) for k, v in d.items()}
    counts = {r: int((d['rec'] == r).sum()) for r in np.unique(d['rec'])}
    keep = np.isin(d['rec'], [r for r, n in counts.items() if n >= MIN_WINDOWS])
    left_out = sorted(r for r, n in counts.items() if n < MIN_WINDOWS)
    d = {k: (v[keep] if isinstance(v, np.ndarray) else v) for k, v in d.items()}
    result = dict(protocol=range_v6.PROTOCOL, data='MIMIC-IV Waveform Database v0.1.0',
                  model_sha256=hashlib.sha256(range_v6.MODEL.read_bytes()).hexdigest(),
                  people_left_out_few_windows=left_out, modes={})
    for mode in ('spontaneous', 'ventilated'):
        result['modes'][mode] = mode_scores(d, mode)
    s = result['modes']['spontaneous']
    if s['people'] < MIN_PEOPLE:
        verdict = 'not_established_too_few_people'
    elif s['v6_coverage'] >= COVERAGE_BAR and s['v6_coverage_ci'][1] >= COVERAGE_BAR:
        verdict = 'pass'
    else:
        verdict = 'fail'
    result['tests'] = dict(
        primary_v6_coverage=verdict,
        width_at_most_1_6x_v3=s['width_ratio_v6_over_v3'] <= range_v6.DEV_WIDTH_RATIO,
        v3_coverage_at_least_85=bool(s['v3_coverage'] >= COVERAGE_BAR and s['v3_coverage_ci'][1] >= COVERAGE_BAR),
        v6_beats_v3=('v6_covers_more' if s['v6_minus_v3_ci'][0] > 0 else
                     'v3_covers_more' if s['v6_minus_v3_ci'][1] < 0 else 'not_established'),
        network_vs_hybrid=perform_test.paired_people(d['err'], d['hybrid_err'], d['rec']))
    if only is not None:
        result['subset'] = f'patients scored in {Path(only).name}'
    if write:
        result_path.write_text(json.dumps(result, indent=1)+'\n')
    if write and only is None:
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
    s.add_argument('--only', type=Path, help='records.json of an earlier run: score only its patients')
    s.add_argument('--result', type=Path, default=RESULT)
    a = p.parse_args(argv)
    if a.action == 'run':
        run(a.out)
    else:
        score(a.out, a.write, a.only, a.result)


if __name__ == '__main__':
    main()
