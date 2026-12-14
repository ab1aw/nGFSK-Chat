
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
"""Experimental complex waveform detector; no ground-truth inputs."""
from functools import lru_cache
import numpy as np
from scipy import signal
from ngfsk import FS,SPS,gaussian_taps
from e1_protocol import SYNC,frame_symbols_e1
STEP=8; RATE=FS//STEP; N=SPS//STEP; UNIT=26*N
DELAY=5; EDGE=12; OFFSET=DELAY+EDGE; MARKLEN=6*N-2*EDGE
CFO_GRID=np.arange(-24.,25.,4.); CUTOFF=115.
@lru_cache(maxsize=1)
def templates():
    sos=signal.butter(5,CUTOFF,fs=FS,output='sos')
    def waveform(tones):
        f=signal.fftconvolve(np.repeat((np.asarray(tones)-3)*20.,SPS),gaussian_taps(),mode='same')
        p=np.r_[0.,np.cumsum(f[:-1])]*2*np.pi/FS
        return signal.sosfilt(sos,np.exp(1j*p))[::STEP]
    w=waveform([3,3,*SYNC,3,3]); mark=w[2*N+OFFSET:2*N+OFFSET+MARKLEN].copy(); mark/=np.linalg.norm(mark)
    bank=np.empty((7,7,7,N),complex)
    for a in range(7):
        for b in range(7):
            for c in range(7):
                w=waveform([a,a,a,b,c,c,c]); v=w[3*N+DELAY:4*N+DELAY]; bank[a,b,c]=v/np.linalg.norm(v)
    return mark,bank,mark[None,:]*np.exp(2j*np.pi*CFO_GRID[:,None]*np.arange(MARKLEN)/RATE)
def marker_search(z):
    _,_,bank=templates()
    if len(z)<MARKLEN:return np.empty(0),np.empty(0)
    den=np.sqrt(np.maximum(np.convolve(abs(z)**2,np.ones(MARKLEN),mode='valid'),0)); good=den>1e-14
    best=np.zeros(len(den)); freq=np.zeros(len(den))
    for c,r in zip(CFO_GRID,bank):
        raw=abs(signal.fftconvolve(z,r[::-1].conj(),mode='valid'))
        q=np.divide(raw,den,out=np.zeros_like(raw),where=good)
        mask=q>best; best[mask]=q[mask];freq[mask]=c
    return np.minimum(best,1.),freq
def refine_marker(z,st,cfo):
    mark,_,_=templates(); cf=np.arange(cfo-4,cfo+4.01,1.)
    refs=mark[None,:]*np.exp(2j*np.pi*cf[:,None]*np.arange(MARKLEN)/RATE)
    best=(-1.,st,cfo)
    for k in range(st-4,st+5):
        i=k+OFFSET
        if i<0 or i+MARKLEN>len(z):continue
        y=z[i:i+MARKLEN];norm=np.linalg.norm(y)
        if norm<1e-14:continue
        scores=abs(np.einsum('ij,j->i',refs.conj(),y))/norm; j=int(np.argmax(scores));q=float(scores[j])
        if q>best[0]:best=(q,k,float(cf[j]))
    return best
def branch_metrics(z,st,cfo,*,memory=True):
    _,bank,_=templates(); start=st+6*N+DELAY
    if not memory:
        pure=np.exp(2j*np.pi*(np.arange(7)[:,None]-3)*20*np.arange(N)/RATE)/np.sqrt(N)
        bank=np.broadcast_to(pure[None,:,None,:],(7,7,7,N))
    y=z[start:start+20*N].reshape(20,N)*np.exp(-2j*np.pi*cfo*np.arange(20*N).reshape(20,N)/RATE)
    energy=abs(np.einsum('abcn,jn->jabc',bank.conj(),y,optimize=False))**2; power=np.sum(abs(y)**2,axis=1)
    residual=np.maximum(power-energy.max(axis=(1,2,3)),0)
    scale=max(float(np.median(residual))/(N-1),float(np.median(power))/80,1e-30)
    branch=energy/scale
    alpha=np.full((21,7,7),-1e12);alpha[0,SYNC[-1],:]=0
    for j in range(20):alpha[j+1]=np.max(alpha[j,:,:,None]+branch[j],axis=0)
    beta=np.zeros((21,7,7))
    for j in range(19,-1,-1):beta[j]=np.max(branch[j]+beta[j+1,None,:,:],axis=2)
    metrics=np.stack([np.max(alpha[j,:,:,None]+branch[j]+beta[j+1,None,:,:],axis=(0,2)) for j in range(20)])
    metrics-=metrics.max(axis=1,keepdims=True)
    return metrics,energy,power,scale
def decoded_fit(energy,power,values):
    syms=list(frame_symbols_e1(tuple(values[:3]))); chosen=[]
    for j,b in enumerate(syms):
        a=SYNC[-1] if j==0 else syms[j-1]
        chosen.append(float(energy[j,a,b,syms[j+1]]) if j<19 else float(np.max(energy[j,a,b,:])))
    chosen=np.asarray(chosen);total=max(float(power.sum()),1e-30)
    return float(chosen.sum()/total),float((energy.max(axis=(1,2,3))-chosen).sum()/total),float(np.percentile(np.divide(chosen,power,out=np.zeros_like(chosen),where=power>1e-30),20))

@lru_cache(maxsize=1)
def noise_model():
    """White input noise covariance after the actual Butterworth and decimation."""
    h=signal.sosfilt(signal.butter(5,CUTOFF,fs=FS,output='sos'),np.r_[1.,np.zeros(4095)])
    ac=signal.fftconvolve(h,h[::-1],mode='full')[len(h)-1:]
    r=ac[:MARKLEN*STEP:STEP]/ac[0]
    return float(FS*ac[0]),r[abs(np.arange(MARKLEN)[:,None]-np.arange(MARKLEN)[None,:])]

def marker_noise_estimate(z,st,cfo,q):
    """Conditional AWGN estimate, not a calibrated RF/SINR measurement.
    Subtract the colored-noise projection bias using the filter covariance.
    Unknown/near-perfect or absent markers return an explicitly invalid estimate.
    """
    result=dict(snr_model='conditional_white_audio_v1',snr_valid=False,snr2500_db=None,
                signal_power_audio=None,noise_psd_audio_per_hz=None,noise_power_bb=None,
                snr_inband_db=None,noise_enbw_hz=noise_model()[0])
    if q<.70 or q>.998 or st+OFFSET<0:return result
    mark=templates()[0]*np.exp(2j*np.pi*cfo*np.arange(MARKLEN)/RATE)
    y=z[st+OFFSET:st+OFFSET+MARKLEN]
    if len(y)!=MARKLEN:return result
    enbw,cov=noise_model();eta=float(np.real(np.einsum('i,ij,j->',mark.conj(),cov,mark,optimize=False)))
    energy=float(np.vdot(y,y).real);project=float(abs(np.vdot(mark,y))**2)
    noise=(energy-project)/(MARKLEN-eta);sig=(project-eta*noise)/MARKLEN
    if noise<=1e-30 or sig<=0:return result
    density=noise/(2*enbw)
    result.update(snr_valid=True,snr2500_db=float(10*np.log10(sig/(2*density*2500))),
                  signal_power_audio=sig/2,noise_psd_audio_per_hz=density,
                  noise_power_bb=noise,snr_inband_db=float(10*np.log10(sig/noise)))
    return result


def suppress_impulses(samples):
    """Conservative 8-kHz pre-channel-filter isolated impulse blanker.
    Limit to extreme excursions in a block; do not blank sustained bursts.
    The bound and flags are exposed; this is not a general QRN estimator.
    """
    a=np.asarray(samples,float)
    if len(a)<64:return a,0
    typical=float(np.median(np.abs(a)))
    if typical<=1e-15:return a,0
    mask=np.abs(a)>12*typical
    n=int(mask.sum())
    if not n or n>max(1,int(.02*len(a))):return a,0
    edges=np.diff(np.r_[False,mask,False].astype(np.int8));runs=np.flatnonzero(edges==-1)-np.flatnonzero(edges==1)
    if len(runs) and int(runs.max())>16:return a,0
    out=a.copy();out[mask]=0.;return out,n


def persistent_line(z):
    """Development estimator for one coherent, stationary or slowly drifting line.

    Only a persistent, substantial, coherent complex phasor is modeled. A
    legitimate modulated waveform can resemble a line; cancellation is therefore
    an experimental optional path, not a blanket notch.
    """
    n=len(z)
    if n<600:return None
    from scipy.fft import fft,fftfreq,next_fast_len
    t=(np.arange(n)-(n-1)/2)/RATE;powr=float(np.mean(abs(z)**2))
    if not np.isfinite(powr) or powr<=1e-28:return None
    nfft=next_fast_len(8*n);freq=fftfreq(nfft,1/RATE);mask=abs(freq)<=105
    best=None
    for drift in (0.,-1.,-.5,.5,1.):
        u=z*np.exp(-1j*np.pi*drift*t*t)
        spec=abs(fft(u,nfft));spec[~mask]=0.;k=int(np.argmax(spec));f=float(freq[k]);v=np.exp(2j*np.pi*(f*t+.5*drift*t*t));a=np.mean(z*v.conj());frac=float(abs(a)**2/powr)
        if best is None or frac>best[0]:best=(frac,f,drift,a,v)
        # Over this ~1 s observation, a <=1 Hz/s drift cannot move enough
        # energy to justify a drift bank for an absent initial line.
        if drift==0. and frac<.18:return None
    frac,f,drift,a,v=best
    if frac<.22:return None
    part=np.array([np.mean(x) for x in np.array_split(z*v.conj(),6)])
    # Sustained phasor, not one short symbol or a large transition.
    coherence=abs(part.mean())/(np.mean(abs(part))+1e-30)
    if coherence<.92 or min(abs(part))<.50*abs(a) or max(abs(part))>1.65*abs(a):return None
    return dict(frequency_hz=f,drift_hz_s=drift,amplitude=a,power_fraction=frac,coherence=float(coherence))


def subtract_line(z,model):
    """Subtract the bounded fitted phasor over the observation used to fit it."""
    t=(np.arange(len(z))-(len(z)-1)/2)/RATE
    return z-model['amplitude']*np.exp(2j*np.pi*(model['frequency_hz']*t+.5*model['drift_hz_s']*t*t))
