# SPDX-License-Identifier: GPL-3.0-or-later
"""Does the range hold in atrial fibrillation? (PROTOCOL_AF.md)

    python benchmark/learned/af_test.py run out/af        # in Actions: download, extract windows
    python benchmark/learned/af_test.py score out/af --write

MIMIC PERform AF (Charlton et al., Zenodo 6807403, ODbL; from the MIMIC-III
Waveform Database Matched Subset) has 20 minutes of bedside-monitor PPG, ECG
and impedance respiration at 125 Hz for 35 critically ill adults, 19 in atrial
fibrillation and 16 not. Beat-to-beat timing carries much of the breathing
signal in a PPG, and AF scrambles it, so a range calibrated in sinus rhythm may
under-cover in AF. Nothing is fitted here.

The reference rate comes from the impedance signal, counted by the two breath
detectors frozen for Auricle; a window is kept only when they agree within 2
breaths/min.
"""
import argparse
import hashlib
import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT/'src'))

BASE = 'https://zenodo.org/records/6807403/files/'
GROUPS = {'af': 'mimic_perform_af_wfdb.zip', 'non_af': 'mimic_perform_non_af_wfdb.zip'}
PPG_NAMES = ('ppg', 'pleth')
RESP_NAMES = ('resp', 'imp', 'impedance')
WINDOW, STEP = 60, 3
MIN_WINDOWS = 10
SEED = 20261215
DRAWS = 4000
RESULT = ROOT/'benchmark'/'results'/'learned'/'af_summary.json'
OVERLAP = ROOT/'benchmark'/'results'/'learned'/'af_records.json'


def _fetch(url, attempts=4):
    for k in range(attempts):
        try:
            return urllib.request.urlopen(url, timeout=300).read()
        except Exception:  # pragma: no cover - network
            if k == attempts-1:
                raise
    return b''


def pick(names, wanted):
    """Index of the first signal whose lower-case name is in wanted, else None."""
    low = [n.strip().strip(',;').lower() for n in names]  # headers write 'PPG,'
    for w in wanted:
        if w in low:
            return low.index(w)
    return None


DTYPES = {'16': '<i2', '80': 'u1', '32': '<i4'}


def read_wfdb(hea_path):
    """Minimal WFDB reader for formats 16, 80 and 32 with one shared .dat file.

    Returns (fs, names, physical signals [samples x channels], comments)."""
    text = Path(hea_path).read_text()
    comments = [ln[1:].strip() for ln in text.splitlines() if ln.startswith('#')]
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.startswith('#')]
    head = lines[0].split()
    n_sig, fs = int(head[1]), float(head[2].split('/')[0])
    files, fmts, gains, bases, names = set(), set(), [], [], []
    for ln in lines[1:1+n_sig]:
        parts = ln.split()
        files.add(parts[0])
        fmts.add(parts[1].split('x')[0].split(':')[0].split('+')[0])
        g = parts[2].split('/')[0] if len(parts) > 2 else '200'
        if '(' in g:
            gain, base = g.rstrip(')').split('(')
        else:
            gain, base = g, (parts[4] if len(parts) > 4 else '0')
        gains.append(float(gain) or 200.0)
        bases.append(float(base))
        names.append(parts[8] if len(parts) > 8 else f'sig{len(names)}')
    if len(files) != 1 or len(fmts) != 1 or next(iter(fmts)) not in DTYPES:
        raise ValueError(f'unsupported WFDB layout {files} {fmts}')
    fmt = next(iter(fmts))
    raw = np.fromfile(Path(hea_path).parent/next(iter(files)), dtype=DTYPES[fmt])
    raw = raw[:(len(raw)//n_sig)*n_sig].reshape(-1, n_sig).astype(np.float64)
    if fmt == '80':
        raw -= 128
        invalid = {'80': -128}[fmt]
    else:
        invalid = np.iinfo(DTYPES[fmt]).min
    raw[raw == invalid] = np.nan
    return fs, names, (raw - np.array(bases))/np.array(gains), comments


def records_from_zip(blob, group, workdir):
    """Yield (record id, ppg, resp, fs, info) for every WFDB record in the zip."""
    target = workdir/group
    target.mkdir(parents=True, exist_ok=True)
    zipfile.ZipFile(io.BytesIO(blob)).extractall(target)
    for hea in sorted(target.rglob('*.hea')):
        rid = f'{group}_{hea.stem}'
        try:
            fs, names, sig, comments = read_wfdb(hea)
        except ValueError as exc:
            yield rid, None, None, 0.0, dict(signals=[], comments=[], error=str(exc))
            continue
        ip, ir = pick(names, PPG_NAMES), pick(names, RESP_NAMES)
        info = dict(signals=names, comments=comments)
        if ip is None or ir is None:
            yield rid, None, None, fs, info
            continue
        yield rid, sig[:, ip], sig[:, ir], fs, info


def run(out):
    import auricle
    import extract
    from breathlens_modulation import neural
    out.mkdir(parents=True, exist_ok=True)
    meta = dict(source='Zenodo 6807403', files={}, records=[])
    for group, fname in GROUPS.items():
        blob = _fetch(BASE+fname+'?download=1')
        meta['files'][fname] = hashlib.sha256(blob).hexdigest()
        rows = []
        for rid, ppg, resp, fs, info in records_from_zip(blob, group, out/'raw'):
            entry = dict(record=rid, group=group, fs=fs, **info)
            if ppg is None or abs(fs - 125.0) > 1e-6:
                entry.update(usable=False, reason='signals' if ppg is None else f'fs {fs}')
                meta['records'].append(entry)
                continue
            rec = auricle.record_from_arrays(rid, ppg, resp, np.zeros(len(ppg)), fs)
            r = [] if rec is None else extract.process(rec, WINDOW, STEP)
            for w in r:
                w['neural'] = neural.rate(w['channels'])
                w['session'] = rid  # one recording per person
            # 10-second PPG segment hashes (int16 after per-record scaling) for the
            # overlap rule in PROTOCOL_MIMIC.md.
            x = np.nan_to_num(ppg)
            x = np.round((x - x.mean())/(x.std() or 1.0)*1000).astype('<i2')
            seg = int(10*fs)
            entry.update(usable=bool(r), windows=len(r), samples=int(len(ppg)),
                         ppg_segment_sha256=[hashlib.sha256(x[i:i+seg].tobytes()).hexdigest()
                                             for i in range(0, len(x)-seg+1, seg)])
            meta['records'].append(entry)
            rows.extend(r)
            print(rid, len(r), flush=True)
        auricle._save(out/f'w60_{group}.npz', rows)
    (out/'records.json').write_text(json.dumps(meta, indent=1)+'\n')


def _person_boot(rec, fn):
    ids = np.unique(rec)
    index = {r: np.flatnonzero(rec == r) for r in ids}
    rng = np.random.default_rng(SEED)
    vals = [fn(np.concatenate([index[r] for r in rng.choice(ids, len(ids))])) for _ in range(DRAWS)]
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]


def group_scores(path, mode):
    """v3 90% coverage and width, v4 person share, network and hybrid error for one group."""
    import range_v3
    import range_v4
    from breathlens_modulation.confidence import TreeEnsemble
    d = range_v3.load_windows(path)
    if len(d['X']) == 0:
        raise SystemExit(f'no usable windows in {path.name}: see records.json')
    ens = TreeEnsemble(json.loads(range_v3.model_path(mode).read_text()))
    scale = ens.scale(d['X'])
    w3 = ens.quantiles['0.9']*scale
    spec4 = json.loads(range_v4.model_path(mode).read_text())
    w4 = range_v4.half_width(spec4, scale)
    err, herr, rec = d['err'], d['hybrid_err'], d['rec']
    keep = np.isin(rec, [r for r in np.unique(rec) if (rec == r).sum() >= MIN_WINDOWS])
    err, herr, rec, w3, w4 = err[keep], herr[keep], rec[keep], w3[keep], w4[keep]
    ids, cov4, _ = range_v4.person_table(err, w4, rec)
    _, cov3, _ = range_v4.person_table(err, w3, rec)
    per_mae = [float(np.mean(err[rec == r])) for r in ids]
    per_hmae = [float(np.mean(herr[rec == r])) for r in ids]
    return dict(
        people=int(len(ids)), windows=int(len(err)), excluded_no_neural=d['excluded_no_neural'],
        v3_coverage=float(np.mean(err <= w3)), v3_coverage_ci=_person_boot(rec, lambda i: np.mean(err[i] <= w3[i])),
        v3_mean_half_width=float(w3.mean()),
        v3_share_people_at_least_80=float(np.mean(cov3 >= 0.8)),
        v4_share_people_at_least_80=float(np.mean(cov4 >= 0.8)),
        network_mae_person_median=float(np.median(per_mae)),
        hybrid_mae_person_median=float(np.median(per_hmae)),
    ), (err, w3, rec)


def difference(a, b):
    """AF minus non-AF v3 coverage, bootstrapping people within each group."""
    (ea, wa, ra), (eb, wb, rb) = a, b
    rng = np.random.default_rng(SEED)

    def draw(e, w, r):
        ids = np.unique(r)
        pick_ids = rng.choice(ids, len(ids))
        idx = np.concatenate([np.flatnonzero(r == p) for p in pick_ids])
        return np.mean(e[idx] <= w[idx])

    vals = [draw(ea, wa, ra) - draw(eb, wb, rb) for _ in range(DRAWS)]
    return dict(af_minus_non_af=float(np.mean(ea <= wa) - np.mean(eb <= wb)),
                ci=[float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))])


def score(out, write):
    result = dict(protocol='benchmark/learned/PROTOCOL_AF.md', modes={})
    for mode in ('spontaneous', 'ventilated'):
        af, af_raw = group_scores(out/'w60_af.npz', mode)
        non, non_raw = group_scores(out/'w60_non_af.npz', mode)
        result['modes'][mode] = dict(af=af, non_af=non, difference=difference(af_raw, non_raw))
    p = result['modes']['spontaneous']
    result['checks'] = dict(af_coverage_at_least_85=p['af']['v3_coverage'] >= 0.85,
                            af_no_worse_than_non_af_by_10=p['difference']['ci'][0] > -0.10)
    result['holds_in_af'] = all(result['checks'].values())
    text = json.dumps(result, indent=1)+'\n'
    if write:
        RESULT.write_text(text)
        meta = json.loads((out/'records.json').read_text())
        OVERLAP.write_text(json.dumps(meta, indent=0)+'\n')
    print(json.dumps(result['checks']), result['holds_in_af'])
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
