# SPDX-License-Identifier: GPL-3.0-or-later
# Based on RRest, copyright (C) 2016 King's College London. Python adaptation by BreathLens, 2026.
"""Python implementation of the published Count Advanced algorithm and the three-channel fusion rule.

This portable implementation is checked against RRest v3 CtA.m and SFu.m executed in Octave.
Original algorithms and upstream source references are documented in README.md.
"""
import numpy as np


def count_advanced(trace,fs=4):
    x=np.asarray(trace,dtype=float)
    if x.ndim!=1 or len(x)<3 or not np.isfinite(x).all():return np.nan
    slope=np.diff(x)
    turns=np.flatnonzero(((slope[:-1]>0)&(slope[1:]<0))|((slope[:-1]<0)&(slope[1:]>0)))+1
    if len(turns)<3:return np.nan
    threshold=.3*np.percentile(abs(np.diff(x[turns])),75,method='hazen')
    while len(turns)>=3:
        amplitudes=abs(np.diff(x[turns]))
        smallest=int(np.argmin(amplitudes))
        if amplitudes[smallest]>threshold:break
        turns=np.delete(turns,[smallest,smallest+1])
    if len(turns)<3:return np.nan
    if x[turns[0]]<x[turns[1]]:turns=turns[1:]
    if x[turns[-1]]<x[turns[-2]]:turns=turns[:-1]
    if len(turns)<3:return np.nan
    cycles=(len(turns)-1)/2
    return float(60*fs*cycles/(turns[-1]-turns[0]))


def estimates(envelopes):
    channels=np.array([count_advanced(x) for x in envelopes])
    if not np.isfinite(channels).all():return [*channels,np.nan,np.nan]
    fused=np.mean(channels) if channels.std(ddof=1)<=4 else np.nan
    return [*channels,np.median(channels),fused]
