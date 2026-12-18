# SPDX-License-Identifier: GPL-3.0-or-later
"""Fresh test on WESAD wrist PPG against published networks (PROTOCOL_WESAD.md)

    python benchmark/learned/wesad_test.py run out/wesad      # in Actions
    python benchmark/learned/wesad_test.py score out/wesad --write

WESAD (Schmidt et al., ICMI 2018): 15 people, wrist blood volume pulse at 64 Hz
(Empatica E4) and chest respiration at 700 Hz (RespiBAN), recorded together.
Terms: scientific, non-commercial use with credit; no signal is stored or
published here, only summary numbers. Nothing is fitted. Both signals are
resampled to 125 Hz; the reference and windows are those of the Auricle, AF and
MIMIC PERform tests (two breath detectors that must agree within 2 breaths/min,
60-second windows every 3 seconds).
"""
import argparse
import hashlib
import io
import json
import pickle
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

URL = 'https://uni-siegen.sciebo.de/s/HGdUkoNlW1Ub0Gx/download'
FS = 125
WRIST_FS, CHEST_FS = 64, 700
WINDOW, STEP = 60, 3
MIN_WINDOWS = 10
SEED = 20261218
DRAWS = 4000
COVERAGE_BAR = 0.85
RESULT = ROOT/'benchmark'/'results'/'learned'/'wesad_summary.json'

# Published per-subject mean absolute error on WESAD, breaths/min. Every one was
# trained on WESAD (leave-one-subject-out or transfer); BreathLens never saw it.
PUBLISHED = [
    dict(method='RRWaveNet, transfer from BIDMC', mae=1.52, window_s=64,
         source='Osathitporn et al. 2023, arXiv 2208.08672, Table III'),
    dict(method='RRWaveNet', mae=1.92, window_s=64, source='Osathitporn et al. 2023, Table II'),
    dict(method='RespWatch', mae=2.26, window_s=64, source='Osathitporn et al. 2023, Table II'),
    dict(method='Bian et al.', mae=2.45, window_s=64, source='Osathitporn et al. 2023, Table II'),
    dict(method='Kazemi et al. transfer learning', mae=3.09, window_s=32,
         source='Kazemi et al. 2025, Proc. ACM IMWUT 9(1):7, Table 1'),
    dict(method='RRWaveNet (as reproduced by Kazemi et al.)', mae=3.38, window_s=32,
         source='Kazemi et al. 2025, Table 1'),
    dict(method='Multi-scale CNN', mae=3.46, window_s=32, source='Kazemi et al. 2025, Table 1'),
]


class _ArraysOnly(pickle.Unpickler):
    """WESAD ships Python pickles. Only numpy array reconstruction is allowed, so a
    tampered file cannot run code."""
    ALLOWED = {('numpy.core.multiarray', '_reconstruct'), ('numpy._core.multiarray', '_reconstruct'),
               ('numpy', 'ndarray'), ('numpy', 'dtype'), ('_codecs', 'encode'),
               ('numpy.core.multiarray', 'scalar'), ('numpy._core.multiarray', 'scalar')}

    def find_class(self, module, name):
        if (module, name) not in self.ALLOWED:
            raise pickle.UnpicklingError(f'blocked {module}.{name}')
        return super().find_class(module, name)


def load_pickle(raw):
    return _ArraysOnly(io.BytesIO(raw), encoding='latin1').load()


def to_125(x, fs):
    """Polyphase resampling to 125 Hz (64 -> 125: up 125, down 64; 700 -> 125: up 5, down 28)."""
    from math import gcd
    from scipy.signal import resample_poly
    g = gcd(FS, fs)
    return resample_poly(np.asarray(x, float).ravel(), FS//g, fs//g)


def signals(obj):
    """Wrist BVP and chest respiration, both at 125 Hz and cut to the same length."""
    ppg = to_125(obj['signal']['wrist']['BVP'], WRIST_FS)
    resp = to_125(obj['signal']['chest']['Resp'], CHEST_FS)
    n = min(len(ppg), len(resp))
    return ppg[:n], resp[:n]


def _download(path, attempts=4):
    for k in range(attempts):
        try:
            with urllib.request.urlopen(URL, timeout=600) as r, open(path, 'wb') as f:
                while chunk := r.read(1 << 20):
                    f.write(chunk)
            return
        except Exception:  # pragma: no cover - network
            if k == attempts-1:
                raise


def run(out):
    import auricle
    import extract
    from breathlens_modulation import neural
    out.mkdir(parents=True, exist_ok=True)
    zpath = out/'wesad.zip'
    _download(zpath)
    h = hashlib.sha256()
    with open(zpath, 'rb') as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    meta = dict(source=URL, sha256=h.hexdigest(), records=[])
    rows = []
    with zipfile.ZipFile(zpath) as z:
        names = sorted(n for n in z.namelist() if n.endswith('.pkl'))
        for name in names:
            rid = Path(name).stem
            ppg, resp = signals(load_pickle(z.read(name)))
            rec = auricle.record_from_arrays(rid, ppg, resp, np.zeros(len(ppg)), float(FS))
            r = [] if rec is None else extract.process(rec, WINDOW, STEP)
            for w in r:
                w['neural'] = neural.rate(w['channels'])
                w['session'] = rid
            meta['records'].append(dict(record=rid, seconds=round(len(ppg)/FS, 1), windows=len(r)))
            rows.extend(r)
            print(rid, len(r), flush=True)
    auricle._save(out/'w60_wesad.npz', rows)
    (out/'records.json').write_text(json.dumps(meta, indent=1)+'\n')
    zpath.unlink()


def rank(mae, ci, published=PUBLISHED):
    """Place by point estimate; 'better than' or 'worse than' a published value only
    when the whole 95% interval is on one side of it."""
    order = sorted([(p['mae'], p['method']) for p in published] + [(mae, 'BreathLens network')])
    position = [m for _, m in order].index('BreathLens network') + 1
    return dict(position=position, of=len(order),
                shown_better_than=[p['method'] for p in published if ci[1] < p['mae']],
                shown_worse_than=[p['method'] for p in published if ci[0] > p['mae']])


def score(out, write):
    import perform_test as pt
    import range_v3
    import range_v4
    from breathlens_modulation.confidence import TreeEnsemble
    d = pt.load([out/'w60_wesad.npz'])
    err, herr, rec = d['err'], d['hybrid_err'], d['rec']
    counts = {r: int((rec == r).sum()) for r in np.unique(rec)}
    keep = np.isin(rec, [r for r, n in counts.items() if n >= MIN_WINDOWS])
    ens = TreeEnsemble(json.loads(range_v3.model_path('spontaneous').read_text()))
    w3 = (ens.quantiles['0.9']*ens.scale(d['X']))[keep]
    w4 = range_v4.half_width(json.loads(range_v4.model_path('spontaneous').read_text()),
                             ens.scale(d['X']))[keep]
    err, herr, rec = err[keep], herr[keep], rec[keep]
    ids = np.unique(rec)
    person_mae = np.array([err[rec == r].mean() for r in ids])
    rng = np.random.default_rng(SEED)
    draws = [person_mae[rng.integers(0, len(ids), len(ids))].mean() for _ in range(DRAWS)]
    ci = [float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))]
    mae = float(person_mae.mean())
    _, cov3, _ = range_v4.person_table(err, w3, rec)
    _, cov4, _ = range_v4.person_table(err, w4, rec)
    result = dict(
        protocol='benchmark/learned/PROTOCOL_WESAD.md',
        people=int(len(ids)), windows=int(len(err)),
        people_left_out_few_windows=sorted(r for r, n in counts.items() if n < MIN_WINDOWS),
        excluded_no_neural=d['excluded_no_neural'],
        network_person_mae_mean=mae, network_person_mae_ci=ci,
        network_person_mae_sd=float(person_mae.std(ddof=1)) if len(ids) > 1 else None,
        rank=rank(mae, ci), published=PUBLISHED,
        v3_coverage=float(np.mean(err <= w3)),
        v3_coverage_ci=pt._boot(rec, lambda i: np.mean(err[i] <= w3[i])),
        v3_mean_half_width=float(w3.mean()),
        v3_share_people_at_least_80=float(np.mean(cov3 >= 0.8)),
        v4_share_people_at_least_80=float(np.mean(cov4 >= 0.8)),
        network_vs_hybrid=pt.paired_people(err, herr, rec),
    )
    result['tests'] = dict(v3_coverage_at_least_85=result['v3_coverage'] >= COVERAGE_BAR,
                           network_vs_hybrid=result['network_vs_hybrid']['verdict'])
    if write:
        RESULT.write_text(json.dumps(result, indent=1)+'\n')
    print(json.dumps(dict(mae=mae, ci=ci, rank=result['rank'], tests=result['tests'])))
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
