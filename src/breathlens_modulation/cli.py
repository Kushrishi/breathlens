# SPDX-License-Identifier: GPL-3.0-or-later
"""Build self-contained research views from three modulation traces on a 4 Hz clock,
supplied directly or derived from a raw PPG."""
import argparse
import base64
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
from . import pulse_check
from . import spectral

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
        block=dict(start=float(times[start]),end=float(times[start]+60),ref=ref,
                   rates=[nullable(r) for r in channel_rates],
                   traces=[[nullable(v) for v in channel] for channel in x])
        if estimator is spectral.estimates_hybrid:
            block['spectral']=[nullable(spectral.channel_ar_rate(channel)) for channel in x]
        blocks.append(block)
    return dict(schema='breathlens.modulation.v1',name=name,source=origin,fs=4,intervals=blocks)


def is_number(text):
    try:
        float(text)
    except ValueError:
        return False
    return True


def decode_csv(blob):
    try:
        return blob.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise ValueError('This is not a plain-text CSV file. In a spreadsheet, export the sheet as CSV (UTF-8).') from None


def read_ppg(blob,column):
    """One PPG column from a CSV with a header row. Returns a float array."""
    with io.StringIO(decode_csv(blob),newline='') as handle:
        reader=csv.DictReader(handle)
        names=[n.strip() for n in reader.fieldnames or ()]
        reader.fieldnames=names
        if not names:
            raise ValueError('The file is empty.')
        if len(names)==1 and (';' in names[0] or '\t' in names[0]):
            raise ValueError('The columns are separated by semicolons or tabs. Save the file with commas between columns '
                             'and points as decimal marks.')
        if column is None:
            candidates=[n for n in names if n.lower() not in ('seconds','time','time [s]','t')]
            if len(candidates)!=1:
                raise ValueError('Name the PPG column with --column. Found: '+', '.join(names))
            column=candidates[0]
        if column not in names:
            numeric=all(is_number(n) for n in names)
            raise ValueError(f'Column {column!r} not found. Found: '+', '.join(names)+
                             ('. The first row must be column names, not data.' if numeric else ''))
        values=[]
        for i,row in enumerate(reader):
            text=(row.get(column) or '').strip()
            try:
                v=float(text)
            except ValueError:
                v=math.nan
            if not math.isfinite(v):
                raise ValueError(f'Missing or non-finite PPG value at data row {i+1}. Trim or interpolate gaps first.')
            values.append(v)
    return np.asarray(values),column


TIME_COLUMNS=('seconds','time','time [s]','t','time_s','timestamp')


def sampling_rate_from_time(blob):
    """Sampling rate implied by a time column in seconds (median step of the first rows), or None."""
    with io.StringIO(decode_csv(blob),newline='') as handle:
        reader=csv.reader(handle)
        header=[n.strip().lower() for n in next(reader,[])]
        index=next((i for i,n in enumerate(header) if n in TIME_COLUMNS),None)
        if index is None:return None
        times=[]
        for row in reader:
            if len(times)>=501:break
            try:times.append(float(row[index]))
            except (ValueError,IndexError):return None
    steps=np.diff(np.asarray(times))
    steps=steps[np.isfinite(steps)&(steps>0)]
    if len(steps)<20:return None
    return float(1/np.median(steps))


def summary_table(result):
    """A short plain-text table of the per-minute results, for the terminal."""
    blocks=result['intervals']
    hybrid='neural' in result['source']
    fmt=lambda v:'-' if v is None else f'{v:.1f}'
    head=['Minute','Median','Agreement']+(['90% range','Neural'] if hybrid else [])+(['Reference'] if any(b['ref'] is not None for b in blocks) else [])
    rows=[]
    for i,b in enumerate(blocks):
        row=[str(i+1),fmt(b['rates'][3]),fmt(b['rates'][4])]
        if hybrid:
            r=b.get('range')
            row+=[f"{r['low']:.1f} to {r['high']:.1f}" if r else '-',fmt(b.get('neural'))]
        if len(head)>len(row):row.append(fmt(b['ref']))
        rows.append(row)
    widths=[max(len(r[k]) for r in [head,*rows]) for k in range(len(head))]
    line=lambda r:'  '.join(c.rjust(w) if k else c.ljust(w) for k,(c,w) in enumerate(zip(r,widths)))
    given=sum(b['rates'][4] is not None for b in blocks)
    return '\n'.join([line(head),*map(line,rows),f'{len(blocks)} minutes, breaths/min. Agreement given in {given} of {len(blocks)}; "-" means withheld.'])


def package_version():
    try:
        from importlib.metadata import version
        return version('breathlens-modulation')
    except Exception:
        return 'unknown'


ESTIMATORS={'count-advanced':estimates,'plateau':plateau.estimates_plateau,'hybrid':spectral.estimates_hybrid}
ESTIMATOR_NAMES={'plateau':plateau.NAME,'hybrid':spectral.NAME}


FONTS={400:'inter-regular.woff2',600:'interdisplay-semibold.woff2'}


def render(record):
    assets=files('breathlens_modulation')/'assets'
    text=lambda n:(assets/n).read_text(encoding='utf-8')
    # The page works offline as one file, so it carries its two fonts.
    fonts='/* Inter, copyright The Inter Project Authors, SIL Open Font License 1.1 */'+''.join(
        f'@font-face{{font-family:Inter;font-weight:{weight};src:url(data:font/woff2;base64,'
        f'{base64.b64encode((assets/name).read_bytes()).decode()}) format("woff2")}}' for weight,name in FONTS.items())
    payload=json.dumps(record,ensure_ascii=True,allow_nan=False,separators=(',',':'))
    payload=payload.replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    return text('lab.html').replace('FONT_SLOT',fonts).replace('STYLE_SLOT',text('overview.css')+text('lab.css')).replace(
        'PROGRAM_SLOT',text('overview.js')+text('lab.js')).replace('PAYLOAD_SLOT',payload)


def main(argv=None):
    p=argparse.ArgumentParser(prog='breathlens-modulation',description=__doc__)
    p.add_argument('--version',action='version',version=f'%(prog)s {package_version()}')
    sub=p.add_subparsers(dest='action')
    demo=sub.add_parser('demo',help='Generate an analytic modulation recording')
    demo.add_argument('--minutes',type=int,default=8)
    inp=sub.add_parser('inspect',help='Inspect an existing 4 Hz three-channel CSV')
    inp.add_argument('csv',type=Path)
    raw=sub.add_parser('ppg',help='Derive the three channels from a raw PPG CSV, then inspect them')
    raw.add_argument('csv',type=Path)
    raw.add_argument('--fs',type=float,required=True,help='PPG sampling rate in Hz')
    raw.add_argument('--column',help='PPG column name (optional when the CSV has one non-time column)')
    for s in (demo,inp,raw):
        s.add_argument('--estimator',choices=sorted(ESTIMATORS),default='count-advanced',
                       help='count-advanced (RRest, default), plateau (plateau-merging) or hybrid (six-rate median with AR spectra)')
        s.add_argument('--merge-plateaus',action='store_true',help='Same as --estimator plateau')
        s.add_argument('--out',type=Path,required=True,help='New directory for the offline view and machine-readable data')
    args=p.parse_args(argv)
    if args.action is None:
        p.print_help(sys.stderr)
        p.exit(2)
    try:
        if args.out.exists():raise ValueError(f'{args.out} already exists. Choose a new output directory.')
        if args.merge_plateaus:
            if args.estimator not in ('count-advanced','plateau'):
                raise ValueError('Choose either --merge-plateaus or --estimator.')
            args.estimator='plateau'
        channels_csv=None
        if args.action=='demo':
            t,x,refs=generate(args.minutes)
            name='Modulation study';origin={'type':'Generated analytic modulation','recipe':'phase-integrated-sine-v1'}
        elif args.action=='ppg':
            from . import ppg
            if not (math.isfinite(args.fs) and args.fs>0):raise ValueError('Give a positive --fs.')
            blob=args.csv.read_bytes()
            signal,column=read_ppg(blob,args.column)
            implied=sampling_rate_from_time(blob)
            if implied is not None and abs(implied-args.fs)>0.02*args.fs:
                print(f'Warning: the time column steps at about {implied:.4g} Hz, but --fs is {args.fs:g}. '
                      'A wrong --fs gives plausible-looking but wrong rates; check it.',file=sys.stderr)
            t,x,beats=ppg.modulation_channels(signal,args.fs)
            minutes=x.shape[1]//SAMPLES
            if minutes<1:raise ValueError('The PPG must contain at least one complete minute.')
            t,x=t[:minutes*SAMPLES],x[:,:minutes*SAMPLES]
            refs=[None]*minutes
            unclear=pulse_check.unclear_minutes(beats,args.fs,minutes)
            if unclear:
                which='all' if len(unclear)==minutes else f'{len(unclear)} of'
                print(f'Warning: no clear pulse in {which} {minutes} minute{"s" if minutes>1 else ""}'
                      +('' if len(unclear)==minutes else ' ('+', '.join(str(m+1) for m in unclear)+')')+
                      '. Do not rely on those rates: noise also gets a rate and a range. Check the column, --fs and the '
                      'sensor contact. An irregular heartbeat can also cause this.',file=sys.stderr)
            name=args.csv.stem
            origin={'type':'Channels derived from raw PPG','sha256':sha256(blob).hexdigest(),'column':column,
                    'fs':args.fs,'extraction':'breathlens-ppg-features-v1','beats':int(len(beats['peaks'])),
                    'unclear_minutes':unclear}
            buffer=io.StringIO(newline='')
            w=csv.writer(buffer,lineterminator='\n');w.writerow(FIELDS)
            for i in range(x.shape[1]):w.writerow([repr(float(t[i])),*(repr(float(v)) for v in x[:,i])])
            channels_csv=buffer.getvalue()
        else:
            blob=args.csv.read_bytes()
            t,x,refs=read_channels(args.csv,blob)
            name=args.csv.stem;origin={'type':'Imported modulation channels','sha256':sha256(blob).hexdigest()}
            tied=tied_minutes(x)
            if tied and args.estimator in ('count-advanced','hybrid'):
                print(f'Warning: {len(tied)} of {x.shape[1]//SAMPLES} minutes repeat a value on adjacent samples. '
                      'Count Advanced misses peaks and troughs spread over equal samples and may withhold those minutes. '
                      'Integer-valued or quantized channels are the usual cause; --estimator plateau (also spelled --merge-plateaus) handles them.',file=sys.stderr)
        estimator=ESTIMATORS[args.estimator]
        if args.estimator in ESTIMATOR_NAMES:
            origin['estimator']=ESTIMATOR_NAMES[args.estimator]
        result=study(t,x,refs,name,origin,estimator)
        if args.estimator=='hybrid':
            from . import neural
            origin['neural']=neural.NAME
            for i,block in enumerate(result['intervals']):
                block['neural']=nullable(neural.rate(x[:,i*SAMPLES:(i+1)*SAMPLES]))
        if args.action=='ppg' and args.estimator=='hybrid':
            from .confidence import reading_ranges
            origin['range']='breathlens.confidence.v1, 90% prediction range'
            for block,rng in zip(result['intervals'],reading_ranges(x,beats,args.fs,len(result['intervals']))):
                if rng is not None:block['range']=rng
        body=json.dumps(result,ensure_ascii=True,allow_nan=False,separators=(',',':'))
        data={'body':body,'sha256':sha256(body.encode()).hexdigest()}
        args.out.parent.mkdir(parents=True,exist_ok=True)
        # Link the completed temporary directory into place by same-filesystem rename.
        with tempfile.TemporaryDirectory(dir=args.out.parent) as temp:
            result=Path(temp)/'complete';result.mkdir()
            (result/'recording.json').write_text(json.dumps(data,allow_nan=False,separators=(',',':'))+'\n',encoding='utf-8')
            (result/'index.html').write_text(render(data),encoding='utf-8')
            if channels_csv is not None:(result/'channels.csv').write_text(channels_csv,encoding='utf-8')
            if args.out.exists():raise ValueError('Destination already exists.')
            result.rename(args.out)
    except FileNotFoundError as exc:
        p.exit(2,f'Could not build view. File not found: {exc.filename}\n')
    except (ValueError,OSError,csv.Error) as exc:
        p.exit(2,f'Could not build view. {exc}\n')
    print(args.out/'index.html')
    print()
    print(summary_table(json.loads(body)))
