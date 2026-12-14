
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
"""Milestone 3: causal, chunk-streaming experimental receiver for nGFSK-Chat v0.1.1.

No Hilbert transform or zero-phase filtfilt. Sample history is bounded.  A
known-waveform correlator acquires timing/CFO, followed by a causal complex
baseband stream and Gaussian-memory-aware block decision refinements.

This is *not* an ML coherent CPM receiver nor a proven 630-meter weak-signal
receiver. All confidence margins are uncalibrated.
"""
from __future__ import annotations
from dataclasses import dataclass
import math
import numpy as np
from scipy import signal
from ngfsk import (FS,SPS,F_CENTER,PREAMBLE,PAD,IDLE,EOT,gaussian_taps,
                   modulate,decode_frame,frame_symbols,StreamingDisplay)

DOWNSAMPLE=8
DSPS=SPS//DOWNSAMPLE
FRAMESIZE=20*SPS
GAUSS_REACH=2*SPS
PREAMBLE_SAMPLES=512+len(PREAMBLE)*SPS
TEMPLATE_END=512+18*SPS

@dataclass
class DSPEvent:
    kind:str
    text:str
    timestamp_s:float
    confidence:float|None
    frequency_hz:float|None
    symbol_clock_ppm:float
    lock_confidence:float|None=None

class CausalBaseband:
    """State-preserving real/audio mixer and causal complex low-pass filter."""
    def __init__(self,cutoff=75.):
        self.sos=signal.butter(5,cutoff,fs=FS,output='sos')
        self.zi=np.zeros((len(self.sos),2),dtype=complex)
        self.position=0

    def push(self,samples):
        audio=np.asarray(samples,dtype=float).ravel()
        n=np.arange(len(audio),dtype=np.float64)+self.position
        z=2*audio*np.exp(-2j*np.pi*(F_CENTER/FS)*n)
        out,self.zi=signal.sosfilt(self.sos,z,zi=self.zi)
        self.position+=len(audio)
        return out


def _normalized_corr_search(buf,ref,ref_energy,cfo_values,step=8):
    """Normalized complex matched filter at step-sample resolution."""
    # Keep only the waveform length actually represented in the reference.
    b=buf[::step]
    r=ref[::step]
    if len(b)<len(r):return None
    power=np.convolve(np.abs(b)**2,np.ones(len(r)),mode='valid')
    acceptable=power>max(ref_energy*.004/step,1e-8)
    best=(-1.,0,0.)
    k=np.arange(len(r))*step/FS
    for cfo in cfo_values:
        template=r*np.exp(2j*np.pi*cfo*k)
        corr=signal.fftconvolve(b,np.conj(template[::-1]),mode='valid')
        den=np.sqrt(power*np.sum(np.abs(template)**2))+1e-15
        scores=np.abs(corr)/den
        scores[~acceptable]=0
        j=int(np.argmax(scores))
        if scores[j]>best[0]:best=(float(scores[j]),j*step,float(cfo))
    return best


class CausalStationaryLineSuppressor:
    """Narrow complex pole/zero notch; state advances sample by sample in blocks.

    Activated only when the acquisition samples reveal a coherent stationary line.
    This rejects a persistent interferer while avoiding unconditional removal
    of a legal transmitted frequency state.
    """
    def __init__(self,frequency_hz, bandwidth_hz=1.65):
        omega=2*np.pi*frequency_hz/FS
        center=np.exp(1j*omega)
        radius=np.exp(-2*np.pi*bandwidth_hz/FS)
        self.b=np.array([1.0,-center],dtype=complex)
        self.a=np.array([1.0,-radius*center],dtype=complex)
        self.zi=np.zeros(1,dtype=complex)
        self.frequency_hz=float(frequency_hz)

    def push(self,z):
        result,self.zi=signal.lfilter(self.b,self.a,np.asarray(z),zi=self.zi)
        return result


def _detect_stationary_line(observation,reference,cfo_hz):
    """Estimate a stationary in-band interferer from the *known* preamble.

    Remove the best complex scalar multiple of the expected Gaussian-CPFSK
    training waveform.  The residual separates a persistent pure tone from
    legitimate state dwell.  A spectral concentration test prevents false
    notches during ordinary reception and slow fading.
    """
    observed=np.asarray(observation,dtype=complex)
    expected=np.asarray(reference,dtype=complex)
    if len(observed)!=len(expected) or len(expected)<3000:return None
    clock=np.arange(len(expected))/FS
    expected=expected*np.exp(2j*np.pi*cfo_hz*clock)
    amplitude=np.vdot(expected,observed)/(np.vdot(expected,expected)+1e-12)
    residual=observed-amplitude*expected
    frequency,power=signal.periodogram(residual[512:],fs=FS,window='hann',
                          nfft=32768,return_onesided=False,detrend=False)
    allowed=np.flatnonzero(np.abs(frequency)<=64.)
    peak_index=allowed[np.argmax(power[allowed])]
    line_freq=float(frequency[peak_index]);line_power=float(power[peak_index])
    local=(np.abs(frequency-line_freq)<8.0)
    contrast=line_power/(float(np.median(power[local]))+1e-14)
    # Conservative: a genuine continuous interfering carrier has a sharp,
    # persistent peak above ordinary residual noise and waveform mismatch.
    if contrast<14.0 or line_power<0.006:return None
    return line_freq,contrast


class GaussianMemoryDetector:
    """Gaussian frequency-pulse finite-memory decision refinement.

    Works on the decimated *causally filtered* baseband phase discriminator.
    With approximately Gaussian errors it performs conditional least-squares
    coordinate updates, then produces seven contextual symbol metrics.  This
    is a practical approximation, not a calibrated posterior probability.
    """
    def __init__(self):
        h=gaussian_taps()[::DOWNSAMPLE].copy()
        h/=h.sum()
        self.kernel=h
        # A single symbol's sampled contribution, with two-symbol supports.
        full=np.zeros(5*DSPS)
        full[2*DSPS:3*DSPS]=1.
        response=np.convolve(full,h,mode='same')
        self.response=response
        self.offsets=np.arange(-2*DSPS,3*DSPS)

    def matrix(self,nsym=20):
        # Two preceding and two following symbols bound the model. For an
        # interior frame, H is the convolution of 32-sample hold and FIR.
        H=np.zeros((nsym*DSPS,nsym))
        for j in range(nsym):
            p=j*DSPS+self.offsets
            ok=(p>=0)&(p<nsym*DSPS)
            H[p[ok],j]=self.response[ok]
        return H

    def recover(self,baseband,first_sample,cfo_hz,timing_samples,prior=(3,3),noise_floor=4.):
        """Return 20x7 contextual metrics and timing-fit score.

        Args: baseband: complex samples indexed from input origin zero (caller slices).
        first_sample: candidate start in the given buffer.
        timing_samples: fractional symbol period (in 8kHz audio samples).
        """
        # Interpolation resamples the causal baseband to accommodate fractional
        # clock-rate errors. Samples are 8 audio samples apart per discriminator.
        t=first_sample+np.arange(20*DSPS+1)*(timing_samples/DSPS)
        if t[0]<0 or t[-1]+2>=len(baseband):return None
        p=np.arange(len(baseband),dtype=float)
        y=np.interp(t,p,baseband.real)+1j*np.interp(t,p,baseband.imag)
        a=y[:-1];b=y[1:]
        f=np.angle(np.conj(a)*b)*FS/(2*np.pi*(timing_samples/DSPS))-cfo_hz
        weights=np.clip(np.sqrt(np.abs(a*b)),0,.5)
        # suppress low amplitude observations, especially noise and fades
        weights=(weights/(np.max(weights)+1e-12))**2
        if np.max(np.abs(y))<1e-5:return None
        H=self.matrix(20)
        # Preceding 2 symbols influence the beginning of the frame.
        ext=np.concatenate((np.repeat(20*(np.asarray(prior)-3),DSPS),np.zeros(20*DSPS+2*DSPS)))
        memory=np.convolve(ext,self.kernel,mode='same')[2*DSPS:2*DSPS+20*DSPS]
        observation=f-memory
        # Standard mid-symbol decisions provide the initial trajectory.
        raw=np.array([np.average(f[j*DSPS+8:j*DSPS+24]) for j in range(20)])
        symbols=np.clip(np.rint(raw/20+3),0,6).astype(int)
        states=20*(symbols-3.)
        prediction=H@states
        residual=observation-prediction
        w=np.maximum(weights,.02)
        # Coordinate refinement accounts for the Gaussian influence of
        # adjacent symbols, with no discontinuous filter resets.
        local_offset=0.0
        for iteration in range(4):
            if iteration>0:
                # A frame-local phase-rate nuisance parameter absorbs slow
                # fading-induced phase drift without corrupting on-air symbols.
                local_offset=float(np.clip(np.sum(w*residual)/(np.sum(w)+1e-12),-5.,5.))
                residual-=local_offset
            for j in range(20):
                component=H[:,j]
                if not np.any(component):continue
                residual+=component*states[j]
                errs=np.array([np.sum(w*(residual-component*lvl)**2) for lvl in range(-60,61,20)])
                choice=int(np.argmin(errs))
                symbols[j]=choice
                states[j]=20*(choice-3)
                residual-=component*states[j]
        metrics=np.empty((20,7))
        for j in range(20):
            component=H[:,j]
            base=residual+component*states[j]
            costs=np.array([np.sum(w*(base-component*lvl)**2) for lvl in range(-60,61,20)])
            # Relative scores; fixed receiver-scale convention. This scale is
            # heuristic, while ordering accounts for Gaussian ISI.
            metrics[j]=-(costs-costs.min())/(2*max(noise_floor,1)**2*DSPS)
        quality=float(np.sum(w*residual**2)/(np.sum(w)+1e-12))
        return metrics,quality,symbols,raw,local_offset

class CausalStreamingReceiver:
    """Causal streaming receiver, no radio interface.

    Acquisition is streaming waveform correlation; RX attempts CRC-gated
    small timing/frequency adjustments per frame. Lock loss triggers a bounded
    fresh-preamble search (does not guarantee recovery mid-transmission).
    """
    def __init__(self,cfo_limit=8.,acquire_threshold=.73,lock_loss_frames=5,
                 max_buffer_s=8.,ppm_limit=1500.,max_unverified_frames=30):
        self.baseband=CausalBaseband()
        self.notch=None
        self.notch_frequency_hz=None
        self.detected_line_history=[]
        self.notched_buffer=None
        self.raw_buffer=np.empty(0,dtype=complex)
        self.buffer=np.empty(0,dtype=complex)
        self.buffer_start=0
        self.total=0
        self.state='IDLE_RX'
        self.cfo_limit=float(cfo_limit)
        self.acquire_threshold=float(acquire_threshold)
        self.lock_loss_frames=int(lock_loss_frames)
        # A coherent interferer or repeatedly wrong frame alignment must not
        # keep the receiver locked indefinitely without a CRC-valid frame.
        self.max_unverified_frames=int(max_unverified_frames)
        if self.max_unverified_frames<=self.lock_loss_frames:
            raise ValueError('max_unverified_frames must exceed lock_loss_frames')
        self.ppm_limit=float(ppm_limit)
        self.max_buffer=int(max_buffer_s*FS)
        self.next_symbol=None
        self.symbol_period=float(SPS)
        self.cfo=0.
        self.last_two=(3,3)
        self.frame_count=0
        self.bad_frames=0
        self.good_frames=0
        self.display=StreamingDisplay()
        self.events=[]
        self.frame_telemetry=[]  # one observation per attempted on-air frame
        self.detector=GaussianMemoryDetector()
        # Causal fifth-order receive LPF plus phase-increment sampling adds
        # approximately 28 audio samples of delay to the frequency trajectory.
        self.model_delay=60.
        train=modulate(PREAMBLE)
        reference=CausalBaseband().push(train)
        self.ref=reference[:TEMPLATE_END]
        self.ref_power=float(np.sum(np.abs(self.ref)**2))
        self.search_from=0
        self.lock_origin=None
        self.lock_rms=None
        self.min_frame_amplitude_ratio=0.20
        # Signal-lock evidence and frame integrity are deliberately separate.
        # These thresholds are engineering heuristics, not calibrated probabilities.
        self.lock_confidence=0.0
        self.signal_miss_frames=0
        self.quality_reference=None
        self.last_lock_evidence=None

    def _trim(self):
        # Never trim samples required for the immediate frame; bounded queue.
        required=self.total-self.max_buffer
        if self.state=='RECEIVE_DATA':
            required=min(required,int(self.next_symbol)-3*SPS)
        if required>self.buffer_start:
            n=int(required-self.buffer_start)
            self.raw_buffer=self.raw_buffer[n:]
            if self.notched_buffer is not None:self.notched_buffer=self.notched_buffer[n:]
            self.buffer=self.notched_buffer if self.notch is not None else self.raw_buffer
            self.buffer_start+=n

    def push(self,chunk):
        z=self.baseband.push(chunk)
        self.raw_buffer=np.concatenate((self.raw_buffer,z))
        if self.notch is not None:
            self.notched_buffer=np.concatenate((self.notched_buffer,self.notch.push(z)))
            self.buffer=self.notched_buffer
        else:
            self.buffer=self.raw_buffer
        self.total+=len(z)
        output=[]
        if self.state=='IDLE_RX':self._acquire()
        while self.state=='RECEIVE_DATA' and self._frame_ready():
            event=self._decode_next()
            output.append(event);self.events.append(event)
            if event.kind=='EOT':
                self.state='IDLE_RX'
                self.notch=None
                self.notched_buffer=None
                self.notch_frequency_hz=None
                self.buffer=self.raw_buffer
                # Skip the transmitted settling tail before searching again.
                self.search_from=max(self.search_from,int(self.next_symbol)+512)
                break
        self._trim()
        return output

    def _acquire(self):
        # Search only portions not already ruled out by previous chunks.
        if self.total-self.search_from<TEMPLATE_END:return
        begin=max(self.buffer_start,self.search_from)
        b=self.buffer[begin-self.buffer_start:]
        best=_normalized_corr_search(b,self.ref,self.ref_power,np.arange(-self.cfo_limit,self.cfo_limit+.001,1.))
        if best and best[0]>=self.acquire_threshold:
            corr,coarse_origin,offset=best
            origin=begin+coarse_origin
            # Refine start to audio-sample accuracy and CFO by a small
            # waveform-correlation search around the coarse candidate.
            candidate=None
            for sample_origin in range(max(begin,origin-12),origin+13):
                p=sample_origin-self.buffer_start
                obs=self.buffer[p:p+TEMPLATE_END]
                if len(obs)!=TEMPLATE_END:continue
                tt=np.arange(TEMPLATE_END)/FS
                # Residual drift can be estimated on the matched known waveform.
                residual=obs*np.conj(self.ref)*np.exp(-2j*np.pi*offset*tt)
                stride=32
                yy=residual[512:TEMPLATE_END:stride]
                phases=np.unwrap(np.angle(yy))
                ts=tt[512:TEMPLATE_END:stride]
                weights=np.maximum(np.abs(yy),1e-9)
                trend=np.polyfit(ts,phases,1,w=weights)
                refined=float(offset+trend[0]/(2*np.pi))
                if abs(refined)>self.cfo_limit+2:continue
                template=self.ref*np.exp(2j*np.pi*refined*tt)
                score=abs(np.vdot(template,obs))/(np.linalg.norm(template)*np.linalg.norm(obs)+1e-12)
                if candidate is None or score>candidate[0]:candidate=(score,sample_origin,refined)
            if candidate and candidate[0]>=self.acquire_threshold:
                self.lock_origin=candidate[1]
                # The known acquisition sequence allows interference testing
                # without making decisions from unknown payload data.
                train_start=self.lock_origin-self.buffer_start
                train_end=train_start+TEMPLATE_END
                line=_detect_stationary_line(self.raw_buffer[train_start:train_end],self.ref,candidate[2])
                if line is not None:
                    self.notch=CausalStationaryLineSuppressor(line[0])
                    self.notch_frequency_hz=line[0]
                    self.detected_line_history.append({"frequency_hz":line[0],"spectral_contrast":line[1]})
                    self.notched_buffer=self.notch.push(self.raw_buffer)
                    self.buffer=self.notched_buffer
                pre=self.buffer[self.lock_origin-self.buffer_start:self.lock_origin-self.buffer_start+TEMPLATE_END]
                self.lock_rms=float(np.sqrt(np.mean(np.abs(pre)**2)))
                self.next_symbol=float(self.lock_origin+PREAMBLE_SAMPLES)
                self.cfo=candidate[2]
                self.bad_frames=0
                self.frame_count=0
                self.last_two=tuple(PREAMBLE[-2:])
                self.symbol_period=float(SPS)
                self.lock_confidence=float(candidate[0])
                self.signal_miss_frames=0
                self.quality_reference=None
                self.state='RECEIVE_DATA'
                return
        # Keep a trailing overlap to detect a preamble crossing a push boundary.
        self.search_from=max(self.search_from,self.total-TEMPLATE_END-2*SPS)

    def _frame_ready(self):
        # 2 future symbols for Gaussian model lookahead (causal buffering).
        return self.total>=self.next_symbol+20*self.symbol_period+2*SPS

    def _frame_energy_ratio(self, start):
        core=int(round(start))-self.buffer_start
        if core<0 or core+FRAMESIZE>len(self.buffer):
            return 0.
        frame_rms=float(np.sqrt(np.mean(np.abs(self.buffer[core:core+FRAMESIZE])**2)))
        return frame_rms/max(self.lock_rms or 0.,1e-12)

    def _decode_next(self):
        start=self.next_symbol
        ratio=self._frame_energy_ratio(start)
        telemetry={"frame_index":self.frame_count, "rms_ratio":float(ratio), "crc_pass":False, "quality":None, "margin":None, "waveform_credible":False, "accepted":False, "suspicious_fade":False, "ambiguous_fec":False}
        self.frame_telemetry.append(telemetry)
        # Pure noise and silence must not be promoted to text merely because
        # an all-zero logical frame is CRC-valid.  Do not run a trajectory
        # tracker in an erased span.
        if ratio<self.min_frame_amplitude_ratio:
            self._update_lock(False, None)
            return self._reject_frame()

        candidates=[]
        for shift in (-12,-6,0,6,12):
            offset=start+self.model_delay+shift-self.buffer_start
            result=self.detector.recover(self.buffer,offset,self.cfo,self.symbol_period,self.last_two)
            if result is None:continue
            ll,quality,hard,raw,local_offset=result
            try: frame=decode_frame(ll)
            except (ValueError,IndexError):frame=None
            candidates.append((quality+.05*abs(shift),shift,frame,hard,raw,quality,local_offset))
        self.frame_count+=1
        if not candidates:
            self._update_lock(False,None)
            return self._reject_frame()

        best_observation=min(candidates,key=lambda c:c[0])
        # Look for CRC-validated candidates first.  The independent lock test
        # is deliberately done on the waveform even if NONE validates.
        passing=[c for c in candidates if c[2] is not None]
        chosen=min(passing,key=lambda c:c[0]) if passing else best_observation
        _,shift,frame,hard,raw,quality,local_offset=chosen
        telemetry["quality"]=float(quality)
        telemetry["local_cfo_hz"]=float(local_offset)
        telemetry["margin"]=float(min(frame.margins)) if frame is not None else None
        telemetry["crc_pass"]=bool(frame is not None)
        telemetry["frame_kind"]=frame.kind if frame is not None else None
        telemetry["values"]=list(frame.values) if frame is not None else None
        # A low-residual waveform is credible when compared against previous
        # confirmed frames at the same received noise/gain conditions.
        # The floor keeps clean-start acquisition viable. High residuals do
        # not by themselves cause lock loss when CRC still passes.
        baseline=self.quality_reference
        waveform_ok=(baseline is None or quality<=max(8.,baseline*2.5))
        # A valid 8-bit CRC is not evidence of adequate signal energy.  A
        # frame simultaneously showing a large amplitude collapse and a
        # grossly degraded waveform fit is withheld as an erasure, even if
        # a chance CRC collision occurs (observed in seeded fading tests).
        # Thresholds are deliberately conservative and NOT probabilities.
        suspicious_fade=bool(baseline is not None and not waveform_ok and ratio<0.65)
        # At low confidence, CRC-8 can coincidentally match an incorrect
        # decoded frame. Do not release nearly-tied RS candidates as text.
        # This is a conservative erasure rule, not a calibrated probability.
        ambiguous_fec=bool(frame is not None and min(frame.margins)<0.10)
        accepted_frame=(frame is not None and not suspicious_fade and not ambiguous_fec)
        telemetry["ambiguous_fec"]=ambiguous_fec
        telemetry["suspicious_fade"]=suspicious_fade
        telemetry["accepted"]=bool(accepted_frame)
        credible=(ratio>=self.min_frame_amplitude_ratio and (waveform_ok or accepted_frame))
        telemetry["waveform_credible"]=bool(credible)
        self._update_lock(credible,quality)
        if credible:
            # Timing can be updated independently of decoded payload/CRC.
            # Limit each adjustment, especially after a rejected frame.
            gain=.65 if frame is not None else .20
            self.next_symbol+=gain*shift
            self.symbol_period=float(np.clip(self.symbol_period+
                 (.035 if frame is not None else .008)*shift/20.,
                 SPS*(1-self.ppm_limit*1e-6),SPS*(1+self.ppm_limit*1e-6)))
            if frame is not None:
                air=frame_symbols(frame.values)
                self.last_two=tuple(air[-2:])
                expected=np.asarray(air)*20.-60.
            else:
                # In a damaged frame, hard decisions can sustain the Gaussian
                # memory model but are never passed to UTF-8 output.
                self.last_two=tuple(int(v) for v in hard[-2:])
                expected=hard.astype(float)*20.-60.
            errors=np.asarray(raw)-expected
            reliable=errors[np.abs(errors)<15.]
            if len(reliable)>=8:
                residual=float(np.median(reliable)+local_offset)
                self.cfo=float(np.clip(self.cfo+
                        (.12 if frame is not None else .025)*np.clip(residual,-3,3),
                        -self.cfo_limit-3,self.cfo_limit+3))
        self.next_symbol+=20*self.symbol_period
        if not accepted_frame or not credible:
            return self._reject_frame(advanced=True)

        self.bad_frames=0
        self.good_frames+=1
        # Successful frame also refines the reference trajectory residual.
        if self.quality_reference is None:self.quality_reference=quality
        else:self.quality_reference=.9*self.quality_reference+.1*quality
        text=self.display.push(frame)
        return DSPEvent(frame.kind,text,self.next_symbol/FS,
                        min(frame.margins),self.cfo,
                        1e6*(self.symbol_period/SPS-1.),self.lock_confidence)

    def _update_lock(self,credible,quality):
        self.last_lock_evidence={'credible':bool(credible),'trajectory_error':quality}
        if credible:
            self.signal_miss_frames=0
            self.lock_confidence=min(1.,.8*self.lock_confidence+.2)
        else:
            self.signal_miss_frames+=1
            self.lock_confidence=max(0.,self.lock_confidence*.65)

    def _reject_frame(self,advanced=False):
        self.bad_frames+=1
        if not advanced:self.next_symbol+=20*self.symbol_period
        text=self.display.loss()
        ev=DSPEvent('LOSS',text,self.next_symbol/FS,None,self.cfo,
                    1e6*(self.symbol_period/SPS-1.),self.lock_confidence)
        # Count missing *signal evidence*, not simply CRC failures.  A
        # corrupted signal-bearing frame should not force lock loss.
        if (self.signal_miss_frames>=self.lock_loss_frames or
                self.bad_frames>=self.max_unverified_frames):
            self.state='IDLE_RX'
            self.notch=None
            self.notch_frequency_hz=None
            self.notched_buffer=None
            self.buffer=self.raw_buffer
            self.search_from=max(self.search_from,int(self.next_symbol)-4*SPS)
            ev.kind='LOCK_LOST'
        return ev
