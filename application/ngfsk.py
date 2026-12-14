
# Copyright (c) 2026 Michael J. Polia
# 
# Permission is granted to use, copy, and modify this software for any purpose,
# including commercial internal use (use within an organization without selling
# or distributing the software), provided that you do not sell, license, charge
# for, or otherwise commercially distribute the software or any derivative work.
# 
# Redistribution of the original or modified software is permitted only if it is
# provided free of charge, includes this license notice, and is not bundled with
# any paid product, service, or monetized distribution channel. You may not offer
# the software as part of a paid product or service without the express written
# permission of the copyright holder.
# 
# THE SOFTWARE IS PROVIDED “AS IS”, WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED. IN NO EVENT SHALL THE AUTHORS BE LIABLE FOR ANY CLAIM, DAMAGES, OR
# OTHER LIABILITY ARISING FROM THE USE OF THE SOFTWARE.
# 
# For commercial redistribution or licensing inquiries, contact:
#   ab1aw@yahoo.com
"""Experimental nGFSK-Chat v0.1.1 reference; Python 3, NumPy and SciPy.

Implements the normative digital format and waveform; the DSP receiver is an
explicitly limited experimental implementation, not a verified weak-signal modem.
"""
from __future__ import annotations
from dataclasses import dataclass
from functools import lru_cache
import codecs
import math
import numpy as np
from scipy import signal

FS=8000
SPS=256
BAUD=31.25
BT=.5
F_CENTER=1500.
PREAMBLE=(0,6,0,6,1,5,1,5,2,4,2,4,3,0,6,2,5,1,4,3)
PAD=256; IDLE=257; EOT=258
CODEBOOK=np.array([None]*343,dtype=object) if False else None


def digits(value:int)->tuple[int,int,int]:
    if not 0 <= value <= 342: raise ValueError('logical value out of range')
    return value//49,(value//7)%7,value%7


def undigits(ds)->int:
    if len(ds)!=3 or any(not 0 <= int(x) <=6 for x in ds):
        raise ValueError('invalid GF7 triplet')
    return int(ds[0])*49+int(ds[1])*7+int(ds[2])


def rs_encode(value:int)->tuple[int,...]:
    d0,d1,d2=digits(value)
    return (d0,d1,d2,(d0+4*d1+3*d2)%7,(3*d0+6*d1+6*d2)%7)

@lru_cache(maxsize=1)
def codebook()->np.ndarray:
    c=np.array([rs_encode(v) for v in range(343)],dtype=np.int16)
    c.setflags(write=False)
    return c


def rs_soft_decode(metrics:np.ndarray)->tuple[int,float]:
    """343-codeword likelihood search; returns value and uncalibrated runner-up margin."""
    l=np.asarray(metrics,float)
    if l.shape!=(5,7) or not np.isfinite(l).all():raise ValueError('invalid soft metrics')
    c=codebook()
    scores=l[np.arange(5)[None,:],c].sum(axis=1)
    best=int(np.argmax(scores))
    top=np.partition(scores,-2)[-2:]
    margin=float(top[-1]-top[-2])
    if margin <= 1e-12:raise ValueError('ambiguous RS candidate')
    return best,margin


def crc8(values)->int:
    if len(values)!=3:raise ValueError('CRC covers exactly 3 values')
    crc=0
    for v in values:
        if not 0<=int(v)<=342:raise ValueError('invalid logical value')
        for octet in int(v).to_bytes(2,'big'):
            crc ^=octet
            for _ in range(8):crc=((crc<<1)^(7 if crc&128 else 0))&255
    return crc


def classify(values)->str:
    a,b,c=map(int,values)
    if [a,b,c]==[IDLE,PAD,PAD]:return 'IDLE'
    if [a,b,c]==[EOT,PAD,PAD]:return 'EOT'
    if not 0<=a<=255:raise ValueError('illegal first value')
    found_pad=False
    for v in (a,b,c):
        if v==PAD:found_pad=True
        elif not (0<=v<=255) or found_pad:raise ValueError('invalid data/padding order')
    return 'DATA'


def interleave_pair(a,b):
    return tuple(v for pair in zip(a,b) for v in pair)


def frame_symbols(values)->tuple[int,...]:
    if len(values)!=3:raise ValueError('need 3 information values')
    classify(values)
    a,b,c,d=(rs_encode(v) for v in (*values,crc8(values)))
    return interleave_pair(a,b)+interleave_pair(c,d)

@dataclass
class Frame:
    kind:str
    values:tuple[int,int,int]
    payload:bytes
    margins:tuple[float,...]


def decode_frame(metrics:np.ndarray)->Frame:
    l=np.asarray(metrics)
    if l.shape!=(20,7):raise ValueError('frame requires 20 x 7 likelihoods')
    decoded=[]; margins=[]
    for start in (0,10):
        pair=l[start:start+10]
        for i in (0,1):
            v,margin=rs_soft_decode(pair[i::2])
            decoded.append(v);margins.append(margin)
    # codeword order A,B,C,D
    values=tuple(decoded[:3]); check=decoded[3]
    if check>255 or crc8(values)!=check:raise ValueError('frame CRC failed')
    kind=classify(values)
    payload=bytes(v for v in values if v!=PAD) if kind=='DATA' else b''
    return Frame(kind,values,payload,tuple(margins))


def hard_metrics(symbols):
    symbols=np.asarray(symbols,dtype=int)
    if np.any((symbols<0)|(symbols>6)):raise ValueError('invalid tone index')
    l=np.full((len(symbols),7),-100.,dtype=float)
    l[np.arange(len(symbols)),symbols]=0.
    return l


def decode_air_symbols(symbols):
    seq=list(symbols)
    if len(seq)%20:raise ValueError('air symbol count must be multiple of 20')
    return [decode_frame(hard_metrics(seq[k:k+20])) for k in range(0,len(seq),20)]

class StreamingDisplay:
    """Frames are only committed after CRC; reset on rejected frames."""
    def __init__(self):self.decoder=codecs.getincrementaldecoder('utf-8')('strict')
    def push(self,frame:Frame)->str:
        if frame.kind=='IDLE':return ''
        if frame.kind=='EOT':
            try:out=self.decoder.decode(b'',final=True)
            except UnicodeError:out='�'
            self.decoder.reset()
            return out
        out=''
        for octet in frame.payload:
            try:out+=self.decoder.decode(bytes((octet,)),final=False)
            except UnicodeError:
                out+='�';self.decoder.reset()
                try:out+=self.decoder.decode(bytes((octet,)),final=False)
                except UnicodeError:out+='�';self.decoder.reset()
        return out
    def loss(self)->str:
        self.decoder.reset()
        return '�'


def make_frames(text:str):
    """Full-buffer framing reference; streaming TX scheduler is separately documented."""
    data=text.encode('utf-8')
    f=[]
    for k in range(0,len(data),3):
        part=list(data[k:k+3]);part.extend([PAD]*(3-len(part)))
        f.append(tuple(part))
    f.append((EOT,PAD,PAD))
    return f

@lru_cache(maxsize=1)
def gaussian_taps():
    n=np.arange(-512,513,dtype=float)
    b=BT*BAUD
    g=np.exp(-(2*np.pi*np.pi*b*b/np.log(2))*(n/FS)**2)
    h=g/g.sum()
    h.setflags(write=False)
    return h


def modulate(symbols, include_boundaries:bool=True)->np.ndarray:
    """Reference waveform, with fixed 512-sample lead-in/lead-out and 80-sample ramps."""
    s=np.asarray(symbols,dtype=int)
    if np.any((s<0)|(s>6)):raise ValueError('invalid tone index')
    deviations=np.repeat(20.*(s-3),SPS)
    if include_boundaries:deviations=np.pad(deviations,(512,512))
    # fft convolution with zero exterior, kernel 1025 samples
    shaped=signal.fftconvolve(deviations,gaussian_taps(),mode='same')
    f=F_CENTER+shaped
    phi=np.zeros(len(f),float)
    if len(f)>1:phi[1:]=2*np.pi/FS*np.cumsum(f[:-1])
    w=np.ones(len(f))
    if include_boundaries:
        k=np.arange(80)
        w[:80]=.5*(1-np.cos(np.pi*k/79))
        w[-80:]=.5*(1+np.cos(np.pi*k/79))
    return .5*w*np.sin(phi)


def transmit_text(text:str)->np.ndarray:
    air=list(PREAMBLE)
    for f in make_frames(text):air.extend(frame_symbols(f))
    return modulate(air)


def add_awgn(x,snr_db,seed=1234):
    rng=np.random.default_rng(seed)
    s=float(np.mean(np.asarray(x)**2))
    return np.asarray(x)+rng.normal(0, np.sqrt(s/10**(snr_db/10)),size=len(x))


def acquire_and_demodulate(samples, cfo_range=6, cfo_step=2, start_hint=None):
    """Exploratory waveform-correlation acquisition followed by central-window 7-metric detector.

    Computationally modest for short recorded WAVs. CFO and timing grids are
    restricted; real-time resampling and timing-loop updates are NOT implemented.
    """
    audio=np.asarray(samples,dtype=float)
    analytic=signal.hilbert(audio)
    baseband=analytic*np.exp(-2j*np.pi*F_CENTER*np.arange(len(audio))/FS)
    # Band-limit complex baseband before phase differentiation: necessary for noisy audio.
    baseband=signal.sosfiltfilt(signal.butter(5,220,fs=FS,output="sos"),baseband)
    # 512 lead-in + first 18 preamble intervals: not affected by unknown payload
    template_audio=modulate(PREAMBLE)
    z=signal.hilbert(template_audio)*np.exp(-2j*np.pi*F_CENTER*np.arange(len(template_audio))/FS)
    length=512+18*SPS
    ref=z[:length]
    best=(-np.inf,None,None)
    center=np.arange(length,dtype=float)/FS
    for off in np.arange(-cfo_range,cfo_range+cfo_step*.5,cfo_step):
        t=ref*np.exp(2j*np.pi*off*center)
        # correlation amplitude normalized by template energy
        corr=signal.fftconvolve(baseband,np.conj(t[::-1]),mode='valid')
        # near file start or specified hint for bounded use
        if start_hint is not None:
            lo=max(0,int(start_hint)-128);hi=min(len(corr),int(start_hint)+129)
        else:lo=0;hi=len(corr)
        peak=np.argmax(np.abs(corr[lo:hi]))+lo
        val=np.abs(corr[peak])/(np.linalg.norm(t)*np.linalg.norm(baseband[peak:peak+length])+1e-30)
        if val>best[0]:best=(float(val),int(peak),float(off))
    correlation,origin,cfo=best
    first_symbol=origin+512+20*SPS
    count=(len(audio)-first_symbol-512)//SPS
    count=max(0,int(count))
    count=(count//20)*20
    # preamble residual for a cautious fixed noise floor, no claims of calibration
    tone=np.arange(7)*20.-60.
    l=np.zeros((count,7),float)
    for i in range(count):
        p=first_symbol+i*SPS
        # central 128-sample window, local sample indices 64..191
        z=baseband[p+64:p+192]*np.exp(-2j*np.pi*cfo*np.arange(64,192)/FS)
        delta=np.vdot(z[:-1],z[1:])
        fhat=(FS/(2*np.pi))*np.angle(delta)
        l[i]=-((fhat-tone)**2)/(2*9.0**2)
    frames=[]; text=[]; display=StreamingDisplay()
    for k in range(0,len(l),20):
        try:
            frame=decode_frame(l[k:k+20]);frames.append(frame)
            text.append(display.push(frame))
            if frame.kind=='EOT':break
        except ValueError:
            frames.append(None);text.append(display.loss())
    return {'correlation':correlation,'start_sample':origin,'cfo_hz':cfo,'frames':frames,'text':''.join(text),'soft_metrics':l}
