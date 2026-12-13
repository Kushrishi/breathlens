# SPDX-License-Identifier: GPL-3.0-or-later
"""Build self-contained research views from three modulation traces on a 4 Hz clock."""
import argparse
import csv
import io
from hashlib import sha256
from importlib.resources import files
import json
import math
from pathlib import Path
import sys
import tempfile

import numpy as np

from .count_advanced import estimates
from . import plateau

CHANNELS = ('floor', 'amplitude', 'interval')
SAMPLES = 240
FIELDS = ('seconds', *CHANNELS)


def nullable(value):
    return float(value) if np.isfinite(value) else None


def generate(minutes):
    """An analytic 4 Hz fixture, including disagreement, dropout and flat input."""
    if not 1 <= minutes <= 1440:
        raise ValueError('Choose from 1 through 1440 complete fixture minutes.')
    t = np.arange(minutes*SAMPLES, dtype=float)/4
    minute = (t//60).astype(int)
    rates = np.array([15, 15, 20, 20, 12, 12, 15, 15])[minute%8]
    traces = []
    for k in range(3):
        # Minute 4 deliberately doubles only the amplitude-channel frequency.
        f = rates * np.where((minute%8==3) & (k==1), 2, 1)
        phase = np.r_[0., np.cumsum(f[:-1]/240)]*2*np.pi + 0.27*(k+1)
        values = np.sin(phase)*(1-0.16*k)
        traces.append(values)
    traces[0][(t%480>=252)&(t%480<257)] = np.nan
    for values in traces:
        values[minute%8==6] = 0.
    return t, np.asarray(traces), rates[::SAMPLES].astype(int).tolist()


def read_channels(path, blob=None):
    times, values = [], []
    if blob is None:
        blob=path.read_bytes()
    with io.StringIO(blob.decode('utf-8-sig'), newline='') as handle:
        reader=csv.DictReader(handle)
        if tuple(reader.fieldnames or ())!=FIELDS:
            raise ValueError('Expected columns seconds,floor,amplitude,interval in that order.')
        for i,row in enumerate(reader):
            if None in row or any(row.get(name) is None for name in FIELDS):
                raise ValueError(f'Unexpected column count at data row {i+1}.')
            time=float(row['seconds'])
            if not math.isfinite(time) or (i and abs(time-(times[0]+i/4))>1e-8) or time<0:
                raise ValueError(f'Invalid 4 Hz clock at data row {i+1}.')
            sample=[float(row[name]) if row[name].strip() else np.nan for name in CHANNELS]
            if any(row[name].strip() and not math.isfinite(v) for name,v in zip(CHANNELS,sample)):
                raise ValueError(f'Non-finite input at data row {i+1}. Use an empty cell for a missing sample.')
            times.append(time);values.append(sample)
    if not times or len(times)%SAMPLES:
        raise ValueError('Input must contain a positive number of complete 240-sample minutes.')
    return np.asarray(times),np.asarray(values).T,[None]*(len(times)//SAMPLES)


def tied_minutes(traces):
    """Indices of minutes where any channel repeats a finite value on adjacent samples.

    Count Advanced, like RRest CtA.m, misses a turning point spread over equal
    samples, which can withhold the whole minute. Integer-valued or quantized
    channels are the usual cause.
    """
    minutes=[]
    for i in range(traces.shape[1]//SAMPLES):
        x=traces[:,i*SAMPLES:(i+1)*SAMPLES]
        if ((np.diff(x,axis=1)==0)&np.isfinite(x[:,1:])).any():minutes.append(i)
    return minutes


def study(times,traces,references,name,origin,estimator=estimates):
    blocks=[]
    for i,ref in enumerate(references):
        start=i*SAMPLES
        x=traces[:,start:start+SAMPLES]
        channel_rates=estimator(x)
        blocks.append(dict(start=float(times[start]),end=float(times[start]+60),ref=ref,
                           rates=[nullable(r) for r in channel_rates],
                           traces=[[nullable(v) for v in channel] for channel in x]))
    return dict(schema='breathlens.modulation.v1',name=name,source=origin,fs=4,intervals=blocks)


def render(record):
    assets=files('breathlens_modulation')/'assets'
    text=lambda n:(assets/n).read_text(encoding='utf-8')
    payload=json.dumps(record,ensure_ascii=True,allow_nan=False,separators=(',',':'))
    payload=payload.replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    return text('lab.html').replace('STYLE_SLOT',text('overview.css')+text('lab.css')).replace(
        'PROGRAM_SLOT',text('overview.js')+text('lab.js')).replace('PAYLOAD_SLOT',payload)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='action',required=True)
    demo=sub.add_parser('demo',help='Generate an analytic modulation recording')
    demo.add_argument('--minutes',type=int,default=8)
    inp=sub.add_parser('inspect',help='Inspect an existing 4 Hz three-channel CSV')
    inp.add_argument('csv',type=Path)
    for s in (demo,inp):
        s.add_argument('--merge-plateaus',action='store_true',
                       help='Treat a run of equal samples as one turning point (not RRest; off by default)')
        s.add_argument('--out',type=Path,required=True,help='New directory for the offline view and machine-readable data')
    args=p.parse_args(argv)
    try:
        if args.out.exists():raise ValueError('Choose a new output directory.')
        if args.action=='demo':
            t,x,refs=generate(args.minutes)
            name='Modulation study';origin={'type':'Generated analytic modulation','recipe':'phase-integrated-sine-v1'}
        else:
            blob=args.csv.read_bytes()
            t,x,refs=read_channels(args.csv,blob)
            name=args.csv.stem;origin={'type':'Imported modulation channels','sha256':sha256(blob).hexdigest()}
            tied=tied_minutes(x)
            if tied and not args.merge_plateaus:
                print(f'Warning: {len(tied)} of {x.shape[1]//SAMPLES} minutes repeat a value on adjacent samples. '
                      'Count Advanced misses peaks and troughs spread over equal samples and may withhold those minutes. '
                      'Integer-valued or quantized channels are the usual cause; --merge-plateaus handles them.',file=sys.stderr)
        estimator=estimates
        if args.merge_plateaus:
            origin['estimator']=plateau.NAME
            estimator=plateau.estimates_plateau
        body=json.dumps(study(t,x,refs,name,origin,estimator),ensure_ascii=True,allow_nan=False,separators=(',',':'))
        data={'body':body,'sha256':sha256(body.encode()).hexdigest()}
        args.out.parent.mkdir(parents=True,exist_ok=True)
        # Link the completed temporary directory into place by same-filesystem rename.
        with tempfile.TemporaryDirectory(dir=args.out.parent) as temp:
            result=Path(temp)/'complete';result.mkdir()
            (result/'recording.json').write_text(json.dumps(data,allow_nan=False,separators=(',',':'))+'\n',encoding='utf-8')
            (result/'index.html').write_text(render(data),encoding='utf-8')
            if args.out.exists():raise ValueError('Destination already exists.')
            result.rename(args.out)
    except (ValueError,OSError,csv.Error) as exc:
        p.exit(2,f'Could not build view. {exc}\n')
    print(args.out/'index.html')
