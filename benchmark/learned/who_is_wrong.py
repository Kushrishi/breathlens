# SPDX-License-Identifier: GPL-3.0-or-later
"""When breathing is fast, who is wrong? (PROTOCOL_WHO_IS_WRONG.md)

    python benchmark/learned/who_is_wrong.py run out/who.json --workers 4
    python benchmark/learned/who_is_wrong.py score out/who.json --out out/who_summary.json
"""
import argparse
import io
import json
import random
import sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
for p in (HERE.parent, HERE, ROOT/'src'):
    sys.path.insert(0, str(p))

import metrics  # noqa: E402
from mimic4_test import find, parse_header, to_rate  # noqa: E402

BASE = dict(m4='https://physionet.org/files/mimic4wdb/0.1.0/', m3='https://physionet.org/files/mimic3wdb-matched/1.0/')
SELECTION = ROOT/'benchmark'/'results'/'learned'/'who_is_wrong_selection.json'
FS, BLOCK, WINDOW = 125.0, 600.0, 60.0
BLOCKS, MAX_HEADERS, SEED = 40, 400, 20261231
AGREE, FAST, DRAWS = 3.0, 25.0, 4000
THIRD = ('abp', 'art', 'pap')
PULSE = ('pleth', 'pleth l', 'pleth r', 'plethr')


# ---------- reading ----------

def fetch(url, span=None):
    import time
    import urllib.request
    for k in range(5):
        try:
            req = urllib.request.Request(url, headers={} if span is None else {'Range': f'bytes={span[0]}-{span[1]-1}'})
            start, parts = time.time(), []
            with urllib.request.urlopen(req, timeout=60) as r:
                if span is not None and r.status != 206:
                    raise OSError('range not honoured')
                while part := r.read(1 << 16):       # a stalled download is dropped and retried
                    parts.append(part)
                    if time.time()-start > 240:
                        raise OSError('download too slow')
                data = b''.join(parts)
                if span is not None and len(data) != span[1]-span[0]:
                    raise OSError('short read')
                return data
        except Exception:
            if k == 4:
                raise
            time.sleep(2*(k+1))


def decode(raw, fmt):
    """Counts of an interleaved format 16 or 80 byte string, invalid samples as nan."""
    if fmt == '16':
        a = np.frombuffer(raw, '<i2').astype(float)
        a[a == -32768] = np.nan
    elif fmt == '80':
        a = np.frombuffer(raw, 'u1').astype(float) - 128
        a[a == -128] = np.nan
    else:
        raise ValueError(f'format {fmt}')
    return a


def pick(header):
    """{role: signal} or None when pulse, chest or CVP is missing."""
    s = header['signals']
    out = dict(pulse=next((find(s, n) for n in PULSE if find(s, n)), None), chest=find(s, 'resp'), cvp=find(s, 'cvp'),
               third=next((find(s, n) for n in THIRD if find(s, n)), None))
    return out if out['pulse'] and out['chest'] and out['cvp'] else None


def read_block(folder, header, chosen, k, cache):
    """{role: values at FS} for block k (ten minutes) of a segment."""
    out, fs = {}, header['frame_fs']
    start, frames = int(round(k*BLOCK*fs)), int(round(BLOCK*fs))
    for role, s in chosen.items():
        if s is None:
            continue
        same = [t for t in header['signals'] if t['file'] == s['file']]
        col, spf = same.index(s), s['spf']
        if s['fmt'] == '516':
            if s['file'] not in cache:
                import soundfile
                raw, _ = soundfile.read(io.BytesIO(fetch(folder+s['file'])), dtype='int16', always_2d=True)
                if raw.shape[1] != len(same):
                    raise ValueError('channel count')
                cache[s['file']] = raw
            x = cache[s['file']][start*spf:(start+frames)*spf, col].astype(float)
            x[x == -32768] = np.nan
        else:
            if any(t['spf'] != 1 for t in same):
                raise ValueError('mixed rates')
            size = len(same)*(2 if s['fmt'] == '16' else 1)
            key = (s['file'], k)
            if key not in cache:
                cache[key] = decode(fetch(folder+s['file'], (start*size, (start+frames)*size)), s['fmt']).reshape(-1, len(same))
            x = cache[key][:, col]
        out[role] = to_rate((x-s['baseline'])/s['gain'], fs*spf, FS, BLOCK)
    return out


# ---------- rates ----------

def witness(ppg, x):
    """Reference record of one signal, built exactly as the chest reference is."""
    import auricle
    if x is None or np.isfinite(x).sum() < len(x)/2 or np.nanstd(x) == 0:
        return None
    return auricle.record_from_arrays('x', ppg, x, np.zeros(len(ppg)), FS)


def without_heartbeat(x):
    """A pressure signal low-passed at 45 per minute (8th order, zero phase), so the heartbeat does not
    look like breaths. Missing samples stay missing."""
    from scipy.signal import butter, sosfiltfilt
    if x is None or np.isfinite(x).sum() < len(x)/2:
        return None
    ok, i = np.isfinite(x), np.arange(len(x))
    y = np.interp(i, i[ok], x[ok])
    y = sosfiltfilt(butter(8, 0.75, fs=FS, output='sos'), y-y.mean())
    return np.where(ok, y, np.nan)


def peak(x, fs=4.0, lo=6.0, hi=60.0):
    """Strongest spectral peak (breaths/min) of one 60 s trace."""
    p = np.abs(np.fft.rfft((x-x.mean())*np.hanning(len(x)), 4096))**2
    f = np.fft.rfftfreq(4096, 1/fs)*60
    ok = (f >= lo) & (f <= hi)
    return float(f[ok][np.argmax(p[ok])])


def windows(sig):
    from breathlens_modulation import neural
    from breathlens_modulation.count_advanced import count_advanced
    from breathlens_modulation.ppg import modulation_channels
    from breathlens_modulation.spectral import channel_ar_rate
    ppg = sig['pulse']
    if np.isfinite(ppg).sum() < len(ppg)/2:
        return []
    cvp = sig['cvp']
    cvp = cvp if np.isfinite(cvp).any() and -5 <= np.nanmedian(cvp) <= 40 else None
    sig = dict(sig, cvp=without_heartbeat(cvp), third=without_heartbeat(sig.get('third')))
    recs = {k: witness(ppg, sig.get(k)) for k in ('chest', 'cvp', 'third')}
    if recs['chest'] is None:
        return []
    try:
        _, ch, beats = modulation_channels(recs['chest']['ppg'], FS)
    except ValueError:
        return []
    rows = []
    for t0 in np.arange(0, BLOCK-WINDOW+1, WINDOW):
        ref = {k: (np.nan if r is None else metrics.reference(r, t0, t0+WINDOW)) for k, r in recs.items()}
        seg = ch[:, int(t0*4):int((t0+WINDOW)*4)]
        if not np.isfinite(ref['chest']) or seg.shape[1] != 240 or (seg.std(axis=1) == 0).any():
            continue
        pk = beats['peaks']/FS
        rows.append(dict(t0=float(t0), chest=ref['chest'], cvp=ref['cvp'], third=ref['third'], net=neural.rate(seg),
                         hybrid=float(np.median([count_advanced(x) for x in seg]+[channel_ar_rate(x) for x in seg])),
                         guesses=[peak(x) for x in seg], pulse_rate=float(np.sum((pk >= t0) & (pk < t0+WINDOW)))))
    return rows


def person(entry):
    import faulthandler
    faulthandler.dump_traceback_later(600, repeat=True)      # shows where a slow part is
    base, rows, log = BASE[entry['db']], [], Counter()
    todo = [(r['record'].rsplit('/', 1)[0]+'/', s, k) for r in entry['records'] for s, secs in r['segments']
            for k in range(int(secs//BLOCK))]
    random.Random(f"{SEED}-{entry['person']}").shuffle(todo)
    heads, caches, used = {}, {}, 0
    for folder, seg, k in todo:
        if used == BLOCKS:
            break
        try:
            if seg not in heads:
                if len(heads) == MAX_HEADERS:
                    break
                h = parse_header(fetch(base+folder+seg+'.hea').decode())
                heads[seg] = (h, pick(h))
            h, chosen = heads[seg]
            if chosen is None:
                log['no channels'] += 1
                continue
            cache = caches.setdefault(seg, {}) if entry['db'] == 'm4' else {}
            got = windows(read_block(base+folder, h, chosen, k, cache))
        except Exception as exc:  # recorded, never silent
            log[f'error {type(exc).__name__}: {exc}'[:120]] += 1
            continue
        used += 1
        if used % 10 == 0:
            print(entry['person'], used, 'blocks so far', flush=True)
        rows += [dict(r, db=entry['db'], person=entry['person'], segment=seg, block=k) for r in got]
    return dict(person=entry['person'], db=entry['db'], blocks=used, windows=len(rows), log=dict(log)), rows


def run(out, workers, shard=0, shards=1):
    people = json.loads(SELECTION.read_text())['people'][shard::shards]
    done = []
    with Pool(workers) as pool:
        for d in pool.imap_unordered(person, people, chunksize=1):
            done.append(d)
            print(d[0]['person'], d[0]['blocks'], 'blocks', d[0]['windows'], 'windows', flush=True)
    done.sort(key=lambda d: d[0]['person'])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(dict(people=[d[0] for d in done], rows=[r for d in done for r in d[1]])))
    print(len(done), 'people', sum(d[0]['blocks'] for d in done), 'blocks', sum(d[0]['windows'] for d in done), 'windows')
    print(Counter(k for d in done for k in d[0]['log']).most_common(12))


# ---------- scoring ----------

def by_person(who, value, least, stat=np.mean):
    return {p: float(stat(value[who == p])) for p in np.unique(who) if np.sum(who == p) >= least}


def interval(values, stat, seed=SEED):
    v = np.array(list(values), float)
    if not len(v):
        return dict(value=None, low=None, high=None, people=0)
    rng = np.random.default_rng(seed)
    b = stat(v[rng.integers(0, len(v), (DRAWS, len(v)))], axis=1)
    return dict(value=float(stat(v)), low=float(np.percentile(b, 2.5)), high=float(np.percentile(b, 97.5)), people=len(v))


def judge(rows):
    a = {k: np.array([np.nan if r[k] is None else r[k] for r in rows], float) for k in ('chest', 'cvp', 'third', 'net', 'hybrid')}
    who, guesses = np.array([r['person'] for r in rows]), np.array([r['guesses'] for r in rows], float)
    chest, cvp, third = a['chest'], a['cvp'], a['third']

    def near(x, y):
        return np.abs(x-y) <= AGREE
    out = dict(windows=len(rows), people=len(set(who)))
    m = (chest >= 12) & (chest <= 20) & np.isfinite(cvp)
    out['witness_check'] = interval(by_person(who[m], near(chest, cvp)[m], 10).values(), np.mean)
    fast = (chest >= FAST) & np.isfinite(cvp)
    out['people_with_fast'] = len(by_person(who[fast], chest[fast], 8))
    out['cvp_rate_present'] = dict(normal=float(np.isfinite(cvp[(chest >= 12) & (chest <= 20)]).mean()),
                                   fast=float(np.isfinite(cvp[chest >= FAST]).mean()) if (chest >= FAST).any() else None)
    out['chest_cvp_disagree_fast'] = interval(by_person(who[fast], ~near(chest, cvp)[fast], 5).values(), np.mean)
    m = fast & np.isfinite(third)
    votes = dict(chest_outvoted=~near(chest, cvp) & ~near(chest, third) & near(cvp, third),
                 cvp_outvoted=~near(chest, cvp) & ~near(cvp, third) & near(chest, third),
                 third_outvoted=near(chest, cvp) & ~near(chest, third) & ~near(cvp, third))
    q1 = {k: interval(by_person(who[m], v[m], 5).values(), np.mean) for k, v in votes.items()}
    c = q1['chest_outvoted']
    q1['answer'] = 'not established' if c['people'] < 10 else 'yes' if c['value'] >= .10 and c['low'] > .05 else 'no'
    ok = fast & near(chest, cvp) & ((chest+cvp)/2 >= FAST)
    ref = (chest+cvp)/2
    q2 = {k: interval(by_person(who[ok], (a[k]-ref)[ok], 5, np.median).values(), np.median) for k in ('net', 'hybrid')}
    n = q2['net']
    q2['answer'] = 'not established' if n['people'] < 10 else 'yes' if n['value'] <= -5 and n['high'] < -3 else 'no'
    hit = (np.abs(guesses-ref[:, None]) <= AGREE).any(axis=1)
    hits = by_person(who[ok], hit[ok], 5)
    chance = {}
    for p in hits:
        g, other = guesses[ok & (who == p)], ref[ok & (who != p)]
        chance[p] = float((np.abs(g[:, :, None]-other[None, None, :]) <= AGREE).any(axis=1).mean()) if len(other) else np.nan
    q3 = dict(hits=interval(hits.values(), np.median), chance=interval(chance.values(), np.median),
              gain=interval([hits[p]-chance[p] for p in hits], np.median))
    q3['answer'] = ('not established' if q3['hits']['people'] < 10 else
                    'yes' if q3['hits']['value'] >= .70 and q3['gain']['value'] >= .20 and q3['gain']['low'] > .10 else 'no')
    out.update(answer_key=q1, method=q2, pulse=q3)
    w = out['witness_check']['value']
    out['verdict'] = ('stop: CVP is not a fit witness' if w is None or w < .85 else
                      'not established' if out['people_with_fast'] < 12 or 'not established' in (q1['answer'], q3['answer']) else
                      'answer key' if q1['answer'] == 'yes' else 'method' if q3['answer'] == 'yes' else 'limit of the pulse traces')
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('step', choices=('run', 'score'))
    p.add_argument('file', type=Path, nargs='+', help='run: one output; score: one file per shard')
    p.add_argument('--shard', type=int, default=0)
    p.add_argument('--shards', type=int, default=1)
    p.add_argument('--workers', type=int, default=4)
    p.add_argument('--out', type=Path)
    a = p.parse_args(argv)
    if a.step == 'run':
        import faulthandler
        faulthandler.dump_traceback_later(600, repeat=True)
        return run(a.file[0], a.workers, a.shard, a.shards)
    parts = [json.loads(f.read_text()) for f in a.file]
    d = {k: [x for part in parts for x in part[k]] for k in ('people', 'rows')}
    if len({x['person'] for x in d['people']}) != len(d['people']) or len(d['people']) != len(json.loads(SELECTION.read_text())['people']):
        raise SystemExit('people missing or counted twice')
    d['rows'].sort(key=lambda r: (r['person'], r['segment'], r['block'], r['t0']))
    out = judge(d['rows'])
    out['blocks'] = {x['person']: x['blocks'] for x in d['people']}
    text = json.dumps(out, indent=1)
    if a.out:
        a.out.write_text(text+'\n')
    print(text)


if __name__ == '__main__':
    main()
