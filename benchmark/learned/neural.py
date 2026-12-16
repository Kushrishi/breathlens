# SPDX-License-Identifier: GPL-3.0-or-later
"""A small convolutional network that reads the three 4 Hz modulation channels of a 60 s
window and outputs a breathing rate (see PROTOCOL.md for the fixed design).

    python benchmark/learned/neural.py lodo  FEATURES_DIR             # leave-one-dataset-out
    python benchmark/learned/neural.py heldout FEATURES_DIR --test bidmc --out r.json
    python benchmark/learned/neural.py train FEATURES_DIR --out net.pt
    python benchmark/learned/neural.py test  FEATURES_DIR/w60_vdbtest.npz --model net.pt --out r.json

Output: a probability over rates 4 to 60 breaths/min in 0.5 steps; the estimate is its mean.
Training: soft labels (Gaussian, SD 1 breath/min), random time-stretch (rate divided by
1 to 1.5) on half of each batch, random sign per channel, AdamW with a one-cycle schedule,
8 epochs, batch 256. Three seeds are trained and their estimates averaged.
Requires PyTorch (research only; not a runtime dependency).
"""
import argparse
import json
import platform
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from metrics import paired  # noqa: E402

BINS = np.arange(4, 60.01, 0.5)
TRAIN_SETS = ('capnobase', 'bidmc', 'vdbdev')
SEEDS = (0, 1, 2)
EPOCHS = 8


def load(path, name):
    d = np.load(path)
    return dict(C=d['channels'].astype(np.float32), ref=d['ref'], est=np.median(d['rates'], 1),
                rec=np.array([f'{name}:{r}' for r in d['record']]))


def norm(C):
    C = C-C.mean(-1, keepdims=True)
    return C/(C.std(-1, keepdims=True)+1e-6)


def build():
    import torch.nn as nn
    layers, c = [], 3
    for o in (32, 64, 64, 128, 128):
        layers += [nn.Conv1d(c, o, 7, padding=3), nn.BatchNorm1d(o), nn.GELU(),
                   nn.Conv1d(o, o, 7, padding=3), nn.BatchNorm1d(o), nn.GELU(), nn.MaxPool1d(2)]
        c = o
    return nn.Sequential(*layers, nn.AdaptiveAvgPool1d(8), nn.Flatten(), nn.Linear(128*8, 256), nn.GELU(),
                         nn.Dropout(0.2), nn.Linear(256, len(BINS)))


def stretch(C, y, rng):
    """Slow a window down by s in [1, 1.5]: the rate becomes y / s."""
    s = rng.uniform(1, 1.5, len(C))
    L = C.shape[-1]
    o = rng.uniform(0, 1, len(C))*(L-1)*(1-1/s)
    pos = o[:, None]+np.arange(L)[None]/s[:, None]
    i0 = np.floor(pos).astype(int)
    i1 = np.minimum(i0+1, L-1)
    w = (pos-i0)[:, None, :]
    g0 = np.take_along_axis(C, np.repeat(i0[:, None, :], 3, 1), 2)
    g1 = np.take_along_axis(C, np.repeat(i1[:, None, :], 3, 1), 2)
    return (g0*(1-w)+g1*w).astype(C.dtype), y/s


def soft(y):
    p = np.exp(-0.5*((BINS[None]-y[:, None])/1.0)**2)
    return p/p.sum(1, keepdims=True)


def train_one(C, y, seed):
    import torch
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    m = build()
    opt = torch.optim.AdamW(m.parameters(), 1e-3, weight_decay=1e-4)
    steps = EPOCHS*((len(C)+255)//256)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 2e-3, total_steps=steps)
    for _ in range(EPOCHS):
        m.train()
        idx = rng.permutation(len(C))
        for b in range(0, len(C), 256):
            j = idx[b:b+256]
            Cb, yb = C[j].copy(), y[j].copy()
            aug = rng.random(len(j)) < 0.5
            if aug.any():
                Cb[aug], yb[aug] = stretch(Cb[aug], yb[aug], rng)
            Cb = Cb*rng.choice([-1, 1], (len(j), 3, 1)).astype(np.float32)
            x = torch.tensor(norm(Cb), dtype=torch.float32)
            t = torch.tensor(soft(yb), dtype=torch.float32)
            loss = -(t*torch.log_softmax(m(x), 1)).sum(1).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
            sched.step()
    m.eval()
    return m


def predict(models, C):
    import torch
    outs = []
    with torch.no_grad():
        for m in models:
            est = []
            for b in range(0, len(C), 1024):
                p = torch.softmax(m(torch.tensor(norm(C[b:b+1024]), dtype=torch.float32)), 1).numpy()
                est.append((p*BINS).sum(1))
            outs.append(np.concatenate(est))
    return np.mean(outs, 0)


def records(data, pred):
    out = {}
    for i, r in enumerate(data['rec']):
        out.setdefault(r, []).append(dict(ref=float(data['ref'][i]), neural=float(pred[i]), hybrid=float(data['est'][i])))
    return out


def score(data, pred):
    recs = records(data, pred)
    def med(key):
        return float(np.median([np.mean([abs(w[key]-w['ref']) for w in ws]) for ws in recs.values()]))
    return dict(records=len(recs), windows=int(len(pred)), neural_mae_median=med('neural'),
                hybrid_mae_median=med('hybrid'), paired_neural_minus_hybrid=paired(recs, 'neural', 'hybrid'))


def per_patient(data, pred):
    """Per-patient mean absolute error, summarised as published BIDMC papers report it."""
    recs = records(data, pred)
    out = {}
    for key in ('neural', 'hybrid'):
        mae = np.array([np.mean([abs(w[key]-w['ref']) for w in ws]) for ws in recs.values()])
        out[key] = dict(mean=float(mae.mean()), sd=float(mae.std()), median=float(np.median(mae)),
                        per_record={r: float(m) for r, m in zip(recs, mae)})
    return out


def export(states, out):
    """Fold batch norm into each convolution and save float16 weights for the NumPy runtime."""
    arrays = {}
    for i, st in enumerate(states):
        conv_ids = [k for k in st if k.endswith('.weight') and st[k].dim() == 3]
        for layer, key in enumerate(conv_ids):
            base = key.rsplit('.', 1)[0]
            bn = str(int(base)+1)
            w, b = st[key].numpy().astype(np.float64), st[base+'.bias'].numpy().astype(np.float64)
            g, beta = st[bn+'.weight'].numpy(), st[bn+'.bias'].numpy()
            mu, var = st[bn+'.running_mean'].numpy(), st[bn+'.running_var'].numpy()
            scale = g/np.sqrt(var+1e-5)
            arrays[f'net{i}.conv{layer}.w'] = (w*scale[:, None, None]).astype(np.float16)
            arrays[f'net{i}.conv{layer}.b'] = ((b-mu)*scale+beta).astype(np.float16)
        lin = [k for k in st if k.endswith('.weight') and st[k].dim() == 2]
        for j, key in enumerate(lin):
            base = key.rsplit('.', 1)[0]
            arrays[f'net{i}.fc{j+1}.w'] = st[key].numpy().astype(np.float16)
            arrays[f'net{i}.fc{j+1}.b'] = st[base+'.bias'].numpy().astype(np.float16)
    np.savez_compressed(out, **arrays)
    print(out, sum(v.size for v in arrays.values()), 'parameters')


def main(argv=None):
    import torch
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('action', choices=('lodo', 'heldout', 'train', 'test', 'export'))
    p.add_argument('--test', choices=TRAIN_SETS, help='heldout: the dataset left out of training')
    p.add_argument('path', type=Path)
    p.add_argument('--model', type=Path)
    p.add_argument('--out', type=Path)
    a = p.parse_args(argv)
    torch.set_num_threads(max(1, torch.get_num_threads()))
    env = dict(python=platform.python_version(), numpy=np.__version__, torch=torch.__version__)
    if a.action == 'lodo':
        parts = {n: load(a.path/f'w60_{n}.npz', n) for n in TRAIN_SETS}
        result = {}
        for test in TRAIN_SETS:
            tr = [parts[n] for n in TRAIN_SETS if n != test]
            C, y = np.concatenate([d['C'] for d in tr]), np.concatenate([d['ref'] for d in tr])
            t0 = time.time()
            models = [train_one(C, y, s) for s in SEEDS]
            result[test] = score(parts[test], predict(models, parts[test]['C']))
            r = result[test]
            print(f"{test}: neural {r['neural_mae_median']:.2f} hybrid {r['hybrid_mae_median']:.2f} "
                  f"paired {r['paired_neural_minus_hybrid']} ({time.time()-t0:.0f}s)", flush=True)
    elif a.action == 'heldout':
        parts = {n: load(a.path/f'w60_{n}.npz', n) for n in TRAIN_SETS}
        tr = [parts[n] for n in TRAIN_SETS if n != a.test]
        C, y = np.concatenate([d['C'] for d in tr]), np.concatenate([d['ref'] for d in tr])
        models = [train_one(C, y, s) for s in SEEDS]
        pred = predict(models, parts[a.test]['C'])
        result = dict(test=a.test, trained_on=[n for n in TRAIN_SETS if n != a.test],
                      training_windows=int(len(y)), **score(parts[a.test], pred),
                      per_patient_mae=per_patient(parts[a.test], pred))
        pp = result['per_patient_mae']
        print(f"{a.test}: network {pp['neural']['mean']:.2f} +- {pp['neural']['sd']:.2f}, "
              f"hybrid {pp['hybrid']['mean']:.2f} +- {pp['hybrid']['sd']:.2f} (mean per patient)")
    elif a.action == 'train':
        parts = [load(a.path/f'w60_{n}.npz', n) for n in TRAIN_SETS]
        C, y = np.concatenate([d['C'] for d in parts]), np.concatenate([d['ref'] for d in parts])
        models = [train_one(C, y, s) for s in SEEDS]
        torch.save([m.state_dict() for m in models], a.out)
        print(a.out)
        return
    elif a.action == 'export':
        export(torch.load(a.model), a.out)
        return
    else:
        states = torch.load(a.model)
        models = []
        for st in states:
            m = build()
            m.load_state_dict(st)
            m.eval()
            models.append(m)
        data = load(a.path, 'vitaldb_test')
        result = score(data, predict(models, data['C']))
        print(json.dumps(result, indent=1))
    if a.out:
        a.out.write_text(json.dumps(dict(environment=env, result=result), indent=1)+'\n')


if __name__ == '__main__':
    main()
