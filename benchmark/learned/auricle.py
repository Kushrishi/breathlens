# SPDX-License-Identifier: GPL-3.0-or-later
"""Interim fresh test of range v2 on the Auricle dataset (PROTOCOL_AURICLE.md).

    python benchmark/learned/auricle.py run out/auricle --workers 4
    python benchmark/learned/auricle.py score out/auricle --write

Auricle 1.0.1 (PhysioNet open access, ODC-By) has finger PPG and a respiratory
belt for 70 adults breathing on their own, 28 of them with heart failure. Only
rest periods are scored. The reference rate comes from the belt, counted by two
independent breath detectors fixed here; a window is kept only when they agree
within 2 breaths/min (the BIDMC agreement rule).
"""
import argparse
import hashlib
import json
import sys
import urllib.request
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT/'src'))

BASE = 'https://physionet-open.s3.amazonaws.com/auricle/1.0.1/'
PPG_FS = 125.0          # finger PPG decimated from 1000 Hz
BELT_FS = 25.0          # belt decimated from 1000 Hz
BAND = (0.1, 0.75)      # belt band-pass, Hz (6 to 45 breaths/min)
REST = 0                # Activity_Annotations value for rest (activity_labels.csv)
SETTLE = 30.0           # seconds after any non-rest period that are not scored
WINDOW, STEP = 60, 3    # as the second held-out test
RESULT = ROOT/'benchmark'/'results'/'learned'/'auricle_summary.json'


# ---------- WFDB format 32 reader (no extra dependency) ----------

def read_header(text):
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.startswith('#')]
    name, n_sig, fs, n_samp = lines[0].split()[:4]
    sigs = []
    for ln in lines[1:1+int(n_sig)]:
        parts = ln.split()
        if parts[1] != '32':
            raise ValueError(f'unsupported format {parts[1]}')
        gain_part = parts[2].split('/')[0]
        if '(' in gain_part:
            gain, baseline = gain_part.rstrip(')').split('(')
        else:
            gain, baseline = gain_part, parts[4]
        sigs.append(dict(name=parts[-1], gain=float(gain), baseline=float(baseline)))
    return dict(record=name, fs=float(fs), samples=int(n_samp), signals=sigs)


def read_signals(header, data, names):
    """Physical values of the named signals; the WFDB invalid sample becomes nan."""
    n = len(header['signals'])
    raw = np.frombuffer(data, dtype='<i4')
    raw = raw[:(len(raw)//n)*n].reshape(-1, n)
    out = {}
    for name in names:
        k = [s['name'] for s in header['signals']].index(name)
        s = header['signals'][k]
        col = raw[:, k].astype(np.float64)
        col[raw[:, k] == np.iinfo(np.int32).min] = np.nan
        out[name] = (col - s['baseline'])/s['gain']
    return out


# ---------- reference breaths from the belt ----------

def _decimate(x, fs, target):
    from scipy.signal import decimate
    q = int(round(fs/target))
    for step in (8, 5, 5, 4, 2):
        while q % step == 0 and q > 1:
            x = decimate(x, step, ftype='fir', zero_phase=True)
            q //= step
    if q != 1:
        raise ValueError('decimation factor not supported')
    return x


def belt_filtered(belt, fs):
    from scipy.signal import butter, sosfiltfilt
    x = _decimate(belt, fs, BELT_FS)
    sos = butter(2, BAND, btype='bandpass', fs=BELT_FS, output='sos')
    return sosfiltfilt(sos, x - np.mean(x))


def breaths_zero_crossing(x, fs, scored):
    """Detector 1: upward crossings of zero after the signal went below -h.

    h is 0.15 x the SD of the filtered belt over scored (rest) samples."""
    h = 0.15*np.std(x[scored]) if scored.any() else 0.0
    times, armed = [], False
    for i in range(1, len(x)):
        if x[i] < -h:
            armed = True
        elif armed and x[i-1] < 0 <= x[i]:
            times.append(i/fs)
            armed = False
    return np.array(times)


def breaths_count_orig(x, fs, scored):
    """Detector 2: peak-trough counting in the style of Schafer and Kratky's count-orig.

    Peaks are local maxima above 0.2 x the third quartile of all maxima; troughs
    are local minima below 0.2 x the first quartile of all minima (scored samples
    only set the thresholds). A breath ends at a peak whose interval from the
    previous valid peak contains exactly one trough."""
    from scipy.signal import argrelextrema
    mx = argrelextrema(x, np.greater)[0]
    mn = argrelextrema(x, np.less)[0]
    mx_s, mn_s = mx[scored[mx]], mn[scored[mn]]
    if len(mx_s) < 4 or len(mn_s) < 4:
        return np.array([])
    peaks = mx[x[mx] > 0.2*np.percentile(x[mx_s], 75)]
    troughs = mn[x[mn] < 0.2*np.percentile(x[mn_s], 25)]
    times = []
    for a, b in zip(peaks[:-1], peaks[1:]):
        if np.count_nonzero((troughs > a) & (troughs < b)) == 1:
            if not times or times[-1] != a/fs:
                times.append(a/fs)
            times.append(b/fs)
    return np.array(times)


def non_rest_intervals(activity, fs):
    """Intervals (s) that are not scored: any non-rest label or missing label, plus SETTLE after."""
    bad = ~(np.round(activity) == REST)
    edges = np.flatnonzero(np.diff(np.r_[0, bad.astype(int), 0]))
    return np.array([(a/fs, b/fs + SETTLE) for a, b in edges.reshape(-1, 2)]).reshape(-1, 2)


def record_from_arrays(rid, ppg, belt, activity, fs):
    """Build the window-extraction record for one session."""
    missing_ppg = ~np.isfinite(ppg)
    art = list(non_rest_intervals(activity, fs))
    if missing_ppg.any():
        edges = np.flatnonzero(np.diff(np.r_[0, missing_ppg.astype(int), 0])).reshape(-1, 2)
        art += [(a/fs, b/fs) for a, b in edges]
    if missing_ppg.all() or (~np.isfinite(belt)).all():
        return None
    idx = np.arange(len(ppg))
    ppg = np.interp(idx, idx[~missing_ppg], ppg[~missing_ppg])
    bad_belt = ~np.isfinite(belt)
    if bad_belt.any():
        edges = np.flatnonzero(np.diff(np.r_[0, bad_belt.astype(int), 0])).reshape(-1, 2)
        art += [(a/fs, b/fs) for a, b in edges]
        belt = np.interp(idx, idx[~bad_belt], belt[~bad_belt])
    x = belt_filtered(belt, fs)
    t_belt = np.arange(len(x))/BELT_FS
    scored = np.ones(len(x), bool)
    for a, b in art:
        scored &= ~((t_belt >= a) & (t_belt < b))
    breaths = [breaths_zero_crossing(x, BELT_FS, scored), breaths_count_orig(x, BELT_FS, scored)]
    return dict(id=rid, ppg=_decimate(ppg, fs, PPG_FS), fs=PPG_FS, breaths=breaths,
                ref_artefacts=np.array(art, float).reshape(-1, 2))


# ---------- download, extract, score ----------

def subject(record):
    """HFC_101_1 -> HFC_101: sessions of one person share a record id for the bootstrap."""
    return '_'.join(record.split('/')[-1].split('_')[:2])


def _fetch(url, attempts=4):
    for k in range(attempts):
        try:
            return urllib.request.urlopen(url, timeout=300).read()
        except Exception:  # pragma: no cover - network
            if k == attempts-1:
                raise
    return b''


def process_session(args):
    import extract
    from breathlens_modulation import neural
    name, sums = args
    meta = dict(session=name, subject=subject(name))
    try:
        hea = _fetch(BASE+f'data/{name}.hea').decode()
        dat = _fetch(BASE+f'data/{name}.dat')
    except Exception as exc:  # pragma: no cover - network
        return dict(meta, usable=False, reason=f'download:{exc}'), []
    for suffix, blob in (('.hea', hea.encode()), ('.dat', dat)):
        if hashlib.sha256(blob).hexdigest() != sums.get(f'data/{name}{suffix}'):
            return dict(meta, usable=False, reason=f'sha256{suffix}'), []
    header = read_header(hea)
    names = ('PPG_Finger', 'Respiration_Belt', 'Activity_Annotations')
    if not set(names) <= {s['name'] for s in header['signals']}:
        return dict(meta, usable=False, reason='signals'), []
    sig = read_signals(header, dat, names)
    del dat
    rec = record_from_arrays(meta['subject'], sig['PPG_Finger'], sig['Respiration_Belt'],
                             sig['Activity_Annotations'], header['fs'])
    if rec is None:
        return dict(meta, usable=False, reason='no_signal'), []
    rows = extract.process(rec, WINDOW, STEP)
    for r in rows:
        r['neural'] = neural.rate(r['channels'])
        r['session'] = name
    meta.update(usable=True, windows=len(rows),
                rest_seconds=float(np.sum(np.round(sig['Activity_Annotations']) == REST)/header['fs']))
    return meta, rows


def _save(path, rows):
    np.savez_compressed(
        path, dataset='auricle', record=np.array([r['record'] for r in rows]),
        session=np.array([r['session'] for r in rows]),
        t0=np.array([r['t0'] for r in rows]), ref=np.array([r['ref'] for r in rows]),
        rates=np.array([r['rates'] for r in rows]).reshape(-1, 6),
        pim=np.array([r['pim'] for r in rows]),
        feats=np.array([r['feats'] for r in rows]),
        neural=np.array([r['neural'] for r in rows]))


def run(out, workers):
    out.mkdir(parents=True, exist_ok=True)
    sums = {name.strip(): digest for digest, name in
            (ln.split(maxsplit=1) for ln in _fetch(BASE+'SHA256SUMS.txt').decode().splitlines() if ln.strip())}
    sessions = [ln.strip() for ln in _fetch(BASE+'RECORDS').decode().splitlines() if ln.strip()]
    metas, rows = [], []
    with Pool(workers) as pool:
        for meta, r in pool.imap(process_session, [(s, sums) for s in sessions]):
            metas.append(meta)
            rows.extend(r)
            print(meta, flush=True)
    _save(out/'w60_auricle_rest.npz', rows)
    (out/'selection.json').write_text(json.dumps(dict(sessions=metas), indent=0)+'\n')


def score(out, write):
    import range_v2
    import range_v3
    result = range_v2.test(out/'w60_auricle_rest.npz', 'spontaneous', out/'range_v2_auricle.json')
    result_v3 = range_v3.test(out/'w60_auricle_rest.npz', 'spontaneous', out/'range_v3_auricle.json')
    d = np.load(out/'w60_auricle_rest.npz')
    rec = np.asarray(d['record']).astype(str)
    ref = d['ref']
    hybrid = np.median(d['rates'], 1)
    nn = d['neural']

    def per_record_mae(est):
        ok = np.isfinite(est)
        return [float(np.mean(np.abs(est[ok & (rec == r)]-ref[ok & (rec == r)])))
                for r in np.unique(rec) if (ok & (rec == r)).any()]

    w = range_v2.windows(out/'w60_auricle_rest.npz')
    spec = json.loads(range_v2.CALIBRATION.read_text())['modes']['spontaneous']
    cohorts = {}
    for cohort in ('HFC', 'NCC'):
        m = np.char.startswith(rec, cohort)
        if m.any():
            cohorts[cohort] = range_v2.evaluate({k: v[m] for k, v in w.items()}, spec)['level_0.9']
    summary = dict(
        protocol='benchmark/learned/PROTOCOL_AURICLE.md', interim=True,
        range_v2=result, range_v3=result_v3, by_cohort_level_0_9=cohorts,
        mae=dict(hybrid_per_record_median=float(np.median(per_record_mae(hybrid))),
                 neural_per_record_median=float(np.median(per_record_mae(nn)))),
        windows=int(len(ref)), records=int(len(np.unique(rec))))
    text = json.dumps(summary, indent=1)+'\n'
    if write:
        RESULT.write_text(text)
    print(json.dumps(summary['range_v2']['checks']), json.dumps(summary['range_v3']['checks']), summary['mae'])
    return summary


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='action', required=True)
    r = sub.add_parser('run')
    r.add_argument('out', type=Path)
    r.add_argument('--workers', type=int, default=4)
    s = sub.add_parser('score')
    s.add_argument('out', type=Path)
    s.add_argument('--write', action='store_true')
    a = p.parse_args(argv)
    if a.action == 'run':
        run(a.out, a.workers)
    else:
        score(a.out, a.write)


if __name__ == '__main__':
    main()
