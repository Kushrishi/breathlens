# SPDX-License-Identifier: GPL-3.0-or-later
"""Second held-out test of the shipped learned range and neural rate (PROTOCOL_TEST2.md).

    python benchmark/learned/heldout2.py run   /data/vitaldb2 out/test2      # select, download, extract
    python benchmark/learned/heldout2.py score out/test2 --write               # outcomes

`run` downloads one VitalDB file at a time from PhysioNet's open mirror, checks it
against SHA256SUMS.txt, decides whether it is usable from which samples exist,
extracts the windows and deletes the file. `score` reads the saved windows and
writes benchmark/results/learned/test2_summary.json.
"""
import argparse
import csv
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

BASE = 'https://physionet-open.s3.amazonaws.com/vitaldb/1.0.0/'
TRACKS = ['SNUADC/PLETH', 'Primus/RR_CO2']
EXCLUDED = set(range(1, 202)) | set(range(3001, 3107))
SPONTANEOUS = ('Spinal', 'Sedationalgesia')
GENERAL_TARGET = 150
SELECTION_SEED = 20261215
SEGMENT = 480
WINDOW, STEP = 60, 3
STRATA = ('spontaneous', 'general')
SEGMENTS = ('middle', 'end')
BANDS = ((0, 10), (10, 18.0001), (18.0001, 999))
RESULT = ROOT/'benchmark'/'results'/'learned'/'test2_summary.json'


def candidates(clinical_rows):
    """(case id, stratum) in the fixed order of the protocol."""
    spont = sorted(int(r['caseid']) for r in clinical_rows
                   if r['ane_type'] in SPONTANEOUS and int(r['caseid']) not in EXCLUDED)
    general = sorted(int(r['caseid']) for r in clinical_rows
                     if r['ane_type'] == 'General' and int(r['caseid']) not in EXCLUDED)
    order = np.random.default_rng(SELECTION_SEED).permutation(len(general))
    return [(c, 'spontaneous') for c in spont] + [(general[i], 'general') for i in order]


def span(ppg_finite, rr_finite, fs):
    """Seconds (start, end) where both tracks have samples, from presence only."""
    p, r = np.flatnonzero(ppg_finite), np.flatnonzero(rr_finite)
    if not len(p) or not len(r):
        return None
    start = max(p[0]/fs, float(r[0]))
    end = min((p[-1]+1)/fs, float(r[-1]+1))
    return (start, end) if end > start else None


def segment_starts(start, end):
    """Middle and end segment start seconds (end only for spans of 960 s or more)."""
    if end-start < SEGMENT:
        return {}
    out = {'middle': int(np.floor((start+end)/2-SEGMENT/2))}
    if end-start >= 2*SEGMENT:
        out['end'] = int(np.floor(end-SEGMENT))
    return out


def _download(cid, folder, sums):
    name = f'vital_files/{cid:04d}.vital'
    path = folder/f'{cid:04d}.vital'
    for attempt in range(4):
        try:
            urllib.request.urlretrieve(BASE+name, path)
            break
        except Exception:  # pragma: no cover - network
            if attempt == 3:
                raise
    if hashlib.sha256(path.read_bytes()).hexdigest() != sums[name]:
        raise RuntimeError(f'checksum mismatch: {name}')
    return path


def process_case(args):
    """Download, check, segment and extract one case. Returns (meta, rows by segment)."""
    import vitaldb
    import extract
    from breathlens_modulation import neural

    cid, stratum, folder, sums = args
    meta = dict(case=cid, stratum=stratum)
    try:
        path = _download(cid, folder, sums)
    except Exception as exc:  # pragma: no cover - network
        return dict(meta, usable=False, reason=f'download:{exc}'), {}
    try:
        vf = vitaldb.VitalFile(str(path), track_names=TRACKS)
        if not set(TRACKS) <= set(vf.get_track_names()):
            return dict(meta, usable=False, reason='tracks'), {}
        fs = 500.0
        ppg_all = vf.to_numpy(['SNUADC/PLETH'], 1/fs)[:, 0]
        rr_all = vf.to_numpy(['Primus/RR_CO2'], 1.0)[:, 0]
        sp = span(np.isfinite(ppg_all), np.isfinite(rr_all), fs)
        starts = segment_starts(*sp) if sp else {}
        if not starts:
            return dict(meta, usable=False, reason='span'), {}
        meta.update(usable=True, span=[round(sp[0], 1), round(sp[1], 1)], starts=starts)
        out = {}
        for seg, t0 in starts.items():
            ppg = ppg_all[int(t0*fs):int((t0+SEGMENT)*fs)]
            missing = np.isnan(ppg)
            if missing.all():
                out[seg] = []
                continue
            idx = np.arange(len(ppg))
            ppg = np.interp(idx, idx[~missing], ppg[~missing])
            rec = dict(id=f'{cid:04d}@{seg}', ppg=ppg, fs=fs, breaths=None,
                       rr_numeric=rr_all[t0:t0+SEGMENT], missing=missing,
                       ref_artefacts=np.zeros((0, 2)))
            rows = extract.process(rec, WINDOW, STEP)
            for r in rows:
                r['neural'] = neural.rate(r['channels'])
            out[seg] = rows
        meta['windows'] = {k: len(v) for k, v in out.items()}
        return meta, out
    finally:
        path.unlink(missing_ok=True)


def _save(path, rows):
    np.savez_compressed(
        path, dataset='vitaldb_test2', record=np.array([r['record'] for r in rows]),
        t0=np.array([r['t0'] for r in rows]), ref=np.array([r['ref'] for r in rows]),
        rates=np.array([r['rates'] for r in rows]).reshape(-1, 6),
        pim=np.array([r['pim'] for r in rows]), feats=np.array([r['feats'] for r in rows]),
        neural=np.array([r['neural'] for r in rows]))


def run(folder, out, workers):
    folder.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    sums_text = urllib.request.urlopen(BASE+'SHA256SUMS.txt').read().decode()
    sums = {name.strip(): digest for digest, name in
            (line.split(maxsplit=1) for line in sums_text.splitlines() if 'vital_files/' in line)}
    clinical = urllib.request.urlopen(BASE+'clinical_data.csv').read().decode('utf-8-sig')
    order = candidates(list(csv.DictReader(clinical.splitlines())))
    metas, rows = [], {(s, g): [] for s in STRATA for g in SEGMENTS}
    general_used = 0
    with Pool(workers) as pool:
        spont = [c for c in order if c[1] == 'spontaneous']
        general = [c for c in order if c[1] == 'general']
        results = list(pool.imap(process_case, [(c, s, folder, sums) for c, s in spont]))
        position = 0
        while general_used < GENERAL_TARGET and position < len(general):
            batch = general[position:position+4*workers]
            position += len(batch)
            for meta, segs in pool.imap(process_case, [(c, s, folder, sums) for c, s in batch]):
                if general_used >= GENERAL_TARGET:
                    meta = dict(meta, usable=False, reason='not_needed', windows={})
                    segs = {}
                elif meta['usable']:
                    general_used += 1
                results.append((meta, segs))
    for meta, segs in results:
        metas.append(meta)
        for seg, seg_rows in segs.items():
            rows[(meta['stratum'], seg)].extend(seg_rows)
    for (stratum, seg), seg_rows in rows.items():
        _save(out/f'w60_test2_{stratum}_{seg}.npz', seg_rows)
    (out/'selection.json').write_text(json.dumps(dict(cases=metas), indent=0)+'\n')
    print({k: len(v) for k, v in rows.items()})


def _band_errors(ref, est):
    out = {}
    for lo, hi in BANDS:
        keep = (ref >= lo) & (ref < hi) & np.isfinite(est)
        out[f'{lo:g}-{min(hi, 999):.0f}'] = dict(
            windows=int(keep.sum()), mae=float(np.abs(est[keep]-ref[keep]).mean()) if keep.any() else None)
    return out


def score_part(path, spec):
    import confidence
    import device_metrics as dm
    import metrics
    from breathlens_modulation.confidence import TreeEnsemble

    data = confidence.load(path, 'test2')
    if len(data['err']) == 0:
        return dict(windows=0, records=0)
    model = TreeEnsemble(spec)
    out = confidence.evaluate(model.scale(data['X']), data, spec['conformal_quantiles'],
                              spec['constant_quantiles'], spec['spread_quantiles'])
    raw = np.load(path)
    nn = raw['neural']
    records = {}
    for i, rid in enumerate(data['rec']):
        records.setdefault(rid, []).append(dict(
            ref=float(data['ref'][i]), hybrid=float(data['est'][i]),
            neural=None if not np.isfinite(nn[i]) else float(nn[i])))
    out['neural'] = dict(
        neural_mae_median=float(np.median(list(metrics.per_record_mae(records, 'neural').values()))),
        hybrid_mae_median=float(np.median(list(metrics.per_record_mae(records, 'hybrid').values()))),
        paired_neural_minus_hybrid=metrics.paired(records, 'neural', 'hybrid'))
    result = dict(records=records)
    out['device'] = {m: dict(dm.summarise(result, m), verdict=None) for m in ('hybrid', 'neural')}
    for m in out['device']:
        out['device'][m]['verdict'] = dm.verdict(out['device'][m])
    out['bands'] = dict(hybrid=_band_errors(data['ref'], data['est']),
                        neural=_band_errors(data['ref'], nn))
    return out


def checks(part):
    """The four pre-set tests of PROTOCOL_TEST2.md."""
    if not part.get('windows'):
        return None
    lv = part['level_0.9']
    return dict(
        coverage_at_least_85=lv['learned']['coverage'] >= 0.85,
        width_ratio_below_1=lv['width_ratio_ci'][1] < 1,
        trusted_half_better=part['keep_0.5']['difference_ci'][1] < 0,
        neural_better=part['neural']['paired_neural_minus_hybrid']['ci_high'] < 0)


def score(out, write):
    model_path = ROOT/'src'/'breathlens_modulation'/'assets'/'confidence_model.json'
    neural_path = ROOT/'src'/'breathlens_modulation'/'assets'/'neural_rate.npz'
    spec = json.loads(model_path.read_text())
    summary = dict(
        protocol='benchmark/learned/PROTOCOL_TEST2.md',
        confidence_model_sha256=hashlib.sha256(model_path.read_bytes()).hexdigest(),
        neural_sha256=hashlib.sha256(neural_path.read_bytes()).hexdigest(), parts={})
    selection = json.loads((out/'selection.json').read_text())['cases']
    summary['counts'] = {
        s: dict(checked=sum(c['stratum'] == s and c.get('reason') != 'not_needed' for c in selection),
                usable=sum(c['stratum'] == s and c['usable'] for c in selection),
                not_usable={r: sum(c['stratum'] == s and c.get('reason', '').startswith(r)
                                   for c in selection) for r in ('tracks', 'span', 'download')})
        for s in STRATA}
    for stratum in STRATA:
        for seg in SEGMENTS:
            part = score_part(out/f'w60_test2_{stratum}_{seg}.npz', spec)
            part['checks'] = checks(part)
            summary['parts'][f'{stratum}_{seg}'] = part
    text = json.dumps(summary, indent=1, default=float)+'\n'
    if write:
        RESULT.parent.mkdir(parents=True, exist_ok=True)
        RESULT.write_text(text)
    for key, part in summary['parts'].items():
        if part.get('windows'):
            lv = part['level_0.9']['learned']
            print(f"{key}: {part['records']} records, {part['windows']} windows, cover90 {lv['coverage']:.3f}, "
                  f"checks {part['checks']}")
    return summary


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('action', choices=('run', 'score'))
    p.add_argument('paths', nargs='+', type=Path)
    p.add_argument('--workers', type=int, default=4)
    p.add_argument('--write', action='store_true')
    a = p.parse_args(argv)
    if a.action == 'run':
        run(a.paths[0], a.paths[1], a.workers)
    else:
        score(a.paths[0], a.write)


if __name__ == '__main__':
    main()
