# SPDX-License-Identifier: GPL-3.0-or-later
"""Wrist-trained centre: pulse plus accelerometer network (PROTOCOL_WRIST_NET.md)

    python benchmark/learned/wrist_net.py dev out/wesad/w60m_wesad.npz out/dalia/w60m_dalia.npz --write
    python benchmark/learned/wrist_net.py freeze out/wesad/w60m_wesad.npz out/dalia/w60m_dalia.npz --write

The shipped network's design (benchmark/learned/neural.py: ten convolutions,
soft labels over 4 to 60 breaths/min, time-stretch and sign augmentation,
AdamW one-cycle, 8 epochs, batch 256) with seven input channels instead of
three: the three 4 Hz pulse modulation channels plus the wrist accelerometer's
x, y, z and magnitude at 4 Hz. The movement-aware range of
PROTOCOL_WRIST_MOTION.md is then built around this centre, from
out-of-fold errors. Development data only: WESAD and PPG-DaLiA.
Requires PyTorch (research only).
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import neural as nn_ref  # noqa: E402
import range_v3  # noqa: E402
import wesad_test as wt  # noqa: E402
import wrist_motion as wm  # noqa: E402

CHANNELS = 7
FOLDS = 5
OOF_SEEDS = (0,)
FINAL_SEEDS = (0, 1, 2)
EDGES = [0.028592639328309646, 0.0852322976821037]   # movement levels, fixed in PROTOCOL_WRIST_MOTION.md
SEED = 20261219
NET = range_v3.MODEL_DIR/'wrist_net.pt'
RANGE = range_v3.MODEL_DIR/'wrist_net_range.json'
DEV = range_v3.MODEL_DIR/'wrist_net_dev.json'


def build():
    import torch.nn as nn
    layers, c = [], CHANNELS
    for o in (32, 64, 64, 128, 128):
        layers += [nn.Conv1d(c, o, 7, padding=3), nn.BatchNorm1d(o), nn.GELU(),
                   nn.Conv1d(o, o, 7, padding=3), nn.BatchNorm1d(o), nn.GELU(), nn.MaxPool1d(2)]
        c = o
    return nn.Sequential(*layers, nn.AdaptiveAvgPool1d(8), nn.Flatten(), nn.Linear(128*8, 256), nn.GELU(),
                         nn.Dropout(0.2), nn.Linear(256, len(nn_ref.BINS)))


def stretch(C, y, rng):
    """neural.stretch for any number of channels."""
    s = rng.uniform(1, 1.5, len(C))
    L = C.shape[-1]
    o = rng.uniform(0, 1, len(C))*(L-1)*(1-1/s)
    pos = o[:, None]+np.arange(L)[None]/s[:, None]
    i0 = np.floor(pos).astype(int)
    i1 = np.minimum(i0+1, L-1)
    w = (pos-i0)[:, None, :]
    g0 = np.take_along_axis(C, np.repeat(i0[:, None, :], C.shape[1], 1), 2)
    g1 = np.take_along_axis(C, np.repeat(i1[:, None, :], C.shape[1], 1), 2)
    return (g0*(1-w)+g1*w).astype(C.dtype), y/s


def train_one(C, y, seed):
    import torch
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    m = build()
    opt = torch.optim.AdamW(m.parameters(), 1e-3, weight_decay=1e-4)
    steps = nn_ref.EPOCHS*((len(C)+255)//256)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 2e-3, total_steps=steps)
    for _ in range(nn_ref.EPOCHS):
        m.train()
        idx = rng.permutation(len(C))
        for b in range(0, len(C), 256):
            j = idx[b:b+256]
            Cb, yb = C[j].copy(), y[j].copy()
            aug = rng.random(len(j)) < 0.5
            if aug.any():
                Cb[aug], yb[aug] = stretch(Cb[aug], yb[aug], rng)
            Cb = Cb*rng.choice([-1, 1], (len(j), C.shape[1], 1)).astype(np.float32)
            x = torch.tensor(nn_ref.norm(Cb), dtype=torch.float32)
            t = torch.tensor(nn_ref.soft(yb), dtype=torch.float32)
            loss = -(t*torch.log_softmax(m(x), 1)).sum(1).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
            sched.step()
    m.eval()
    return m


def predict(models, C):
    return nn_ref.predict(models, C)


def load(path):
    """Windows with signals; same keep rules as wrist_motion.load."""
    d = np.load(path)
    ok = (np.isfinite(d['neural']) & np.isfinite(d['motion']).all(1)
          & np.isfinite(d['acc4']).all((1, 2)) & np.isfinite(d['channels']).all((1, 2)))
    rec = np.array([range_v3.person(r) for r in np.asarray(d['record'])[ok]])
    counts = {r: int((rec == r).sum()) for r in np.unique(rec)}
    keep = np.isin(rec, [r for r, n in counts.items() if n >= wt.MIN_WINDOWS])
    sel = np.flatnonzero(ok)[keep]
    return dict(C=np.concatenate([d['channels'][sel], d['acc4'][sel]], 1).astype(np.float32),
                ref=d['ref'][sel], shipped=d['neural'][sel], feats=d['feats'][sel], rates=d['rates'][sel],
                M=d['motion'][sel], rec=rec[keep], seated=d['seated'][sel],
                dropped=int((~ok).sum()),
                people_left_out_few_windows=sorted(r for r, n in counts.items() if n < wt.MIN_WINDOWS))


def out_of_fold(d, seeds=OOF_SEEDS):
    """Centre estimates for every window from networks that never saw that person."""
    ids = np.unique(d['rec'])
    folds = np.array_split(np.random.default_rng(SEED).permutation(ids), FOLDS)
    est = np.empty(len(d['ref']))
    for k, f in enumerate(folds):
        test = np.isin(d['rec'], f)
        models = [train_one(d['C'][~test], d['ref'][~test], s) for s in seeds]
        est[test] = predict(models, d['C'][test])
        print(f'fold {k+1}/{FOLDS} done', flush=True)
    return est


def range_inputs(d, est):
    return range_v3.inputs(d['feats'], d['rates'], est), d['M']


def build_range(d, est):
    X, M = range_inputs(d, est)
    spec = wm.build(X, M, np.abs(est-d['ref']), d['rec'], EDGES)
    spec['centre'] = 'wrist_net.pt'
    spec['protocol'] = 'benchmark/learned/PROTOCOL_WRIST_NET.md'
    return spec


def person_mae(err, rec):
    return np.array([err[rec == r].mean() for r in np.unique(rec)])


def direction(src, dst):
    oof = out_of_fold(src)
    spec = build_range(src, oof)
    models = [train_one(src['C'], src['ref'], s) for s in FINAL_SEEDS]
    est = predict(models, dst['C'])
    X, M = range_inputs(dst, est)
    s = wm.score(spec, dict(X=X, M=M, err=np.abs(est-dst['ref']), rec=dst['rec'], seated=dst['seated']))
    s['multipliers'] = spec['multipliers']
    s['gate'] = wm.gate(s)
    err_new, err_old = np.abs(est-dst['ref']), np.abs(dst['shipped']-dst['ref'])
    pn, po = person_mae(err_new, dst['rec']), person_mae(err_old, dst['rec'])
    lv = wm.level_of(M, EDGES)
    s['centre'] = dict(
        source_oof_person_mae=float(person_mae(np.abs(oof-src['ref']), src['rec']).mean()),
        target_person_mae_wrist_net=float(pn.mean()), target_person_mae_shipped=float(po.mean()),
        wrist_net_minus_shipped_ci=wt_boot(pn-po),
        target_p90_error_by_level=[float(np.percentile(err_new[lv == k], 90)) if (lv == k).any() else None
                                   for k in range(3)],
        shipped_p90_error_by_level=[float(np.percentile(err_old[lv == k], 90)) if (lv == k).any() else None
                                    for k in range(3)])
    return s


def wt_boot(diff):
    rng = np.random.default_rng(SEED)
    draws = [diff[rng.integers(0, len(diff), len(diff))].mean() for _ in range(wt.DRAWS)]
    return [float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))]


def dev(wesad, dalia, write):
    import torch
    torch.set_num_threads(4)
    a, b = load(wesad), load(dalia)
    out = dict(protocol='benchmark/learned/PROTOCOL_WRIST_NET.md', level_edges=EDGES, cap=wm.CAP,
               note='Development only: WESAD and PPG-DaLiA were already spent as fresh tests.',
               wesad=dict(windows=len(a['ref']), dropped=a['dropped'], left_out=a['people_left_out_few_windows']),
               dalia=dict(windows=len(b['ref']), dropped=b['dropped'], left_out=b['people_left_out_few_windows']),
               directions={})
    for name, src, dst in (('wesad_to_dalia', a, b), ('dalia_to_wesad', b, a)):
        out['directions'][name] = direction(src, dst)
        print(name, json.dumps(out['directions'][name]['gate']), flush=True)
    out['gate_met'] = all(all(v['gate'].values()) for v in out['directions'].values())
    if write:
        DEV.write_text(json.dumps(out, indent=1)+'\n')
    print(json.dumps(out, indent=1))
    return out


def freeze(wesad, dalia, write):
    import torch
    torch.set_num_threads(4)
    a, b = load(wesad), load(dalia)
    cat = {k: np.concatenate([a[k], b[k]]) for k in ('C', 'ref', 'feats', 'rates', 'M', 'rec', 'seated', 'shipped')}
    oof = out_of_fold(cat)
    spec = build_range(cat, oof)
    models = [train_one(cat['C'], cat['ref'], s) for s in FINAL_SEEDS]
    if write:
        torch.save([m.state_dict() for m in models], NET)
        spec['centre_sha256'] = hashlib.sha256(NET.read_bytes()).hexdigest()
        RANGE.write_text(json.dumps(spec)+'\n')
    print(json.dumps(dict(multipliers=spec['multipliers'])))


def load_frozen():
    """(predict function, range spec) of the frozen wrist network."""
    import torch
    spec = json.loads(RANGE.read_text())
    if hashlib.sha256(NET.read_bytes()).hexdigest() != spec['centre_sha256']:
        raise SystemExit('wrist_net.pt does not match the frozen range')
    models = []
    for st in torch.load(NET, weights_only=True):
        m = build()
        m.load_state_dict(st)
        m.eval()
        models.append(m)
    return (lambda C: predict(models, C)), spec


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('action', choices=('dev', 'freeze'))
    p.add_argument('wesad', type=Path)
    p.add_argument('dalia', type=Path)
    p.add_argument('--write', action='store_true')
    a = p.parse_args(argv)
    (dev if a.action == 'dev' else freeze)(a.wesad, a.dalia, a.write)


if __name__ == '__main__':
    main()
