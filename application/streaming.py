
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
"""Incremental nGFSK-Chat v0.1.1 audio and conversational scheduling.

Works on sample chunks without a sound card. No RF/PTT device is accessed.
Receiver is an experimental chunked, bounded-history implementation; its
tracking feedback is heuristic and not a certified weak-signal design.
"""
from __future__ import annotations
from collections import deque
from dataclasses import dataclass
import numpy as np
from scipy import signal
from ngfsk import (FS,SPS,PREAMBLE,PAD,IDLE,EOT,gaussian_taps,frame_symbols,
                   StreamingDisplay,decode_frame,rs_encode,F_CENTER)
from e1_protocol import SYNC as E1_SYNC, frame_symbols_e1, UNIT_SECONDS

FRAME_SAMPLES=20*SPS
E1_UNIT_SAMPLES=26*SPS
LEAD_SAMPLES=512

class StreamingWaveform:
    """Exact v0.1.1 continuous waveform from appended 7-FSK symbols.

    Emits all samples that have >=512 future samples of Gaussian lookahead.
    Returned blocks may be smaller than a symbol; call finish() once on EOT.
    """
    def __init__(self):
        self.zi=np.zeros(len(gaussian_taps())-1)
        self.pending=np.empty(0)
        self.phase=0.
        self.output_index=0
        self.finished=False
        self._append_deviations(np.zeros(LEAD_SAMPLES))

    def _append_deviations(self, samples):
        y,self.zi=signal.lfilter(gaussian_taps(),[1.],samples,zi=self.zi)
        self.pending=np.concatenate((self.pending,y))
        if len(self.pending)<=LEAD_SAMPLES:return np.empty(0)
        shaped=self.pending[LEAD_SAMPLES:].copy()
        self.pending=self.pending[-LEAD_SAMPLES:]
        freq=F_CENTER+shaped
        delta=2*np.pi/FS*freq
        angles=self.phase+np.concatenate(([0.],np.cumsum(delta[:-1])))
        self.phase=(self.phase+float(np.sum(delta)))%(2*np.pi)
        out=.5*np.sin(angles)
        k=np.arange(self.output_index,self.output_index+len(out))
        start=k<80
        out[start]*=.5*(1-np.cos(np.pi*k[start]/79))
        self.output_index+=len(out)
        return out

    def push_symbols(self,symbols):
        if self.finished:raise RuntimeError('waveform finalized')
        s=np.asarray(symbols,int)
        if np.any((s<0)|(s>6)):raise ValueError('invalid symbols')
        return self._append_deviations(np.repeat(20.*(s-3),SPS))

    def finish(self):
        if self.finished:raise RuntimeError('waveform finalized')
        self.finished=True
        # 512 trailing zero-deviation samples plus 512 lookahead needed by FIR
        out=self._append_deviations(np.zeros(2*LEAD_SAMPLES))
        if len(out)!=2*LEAD_SAMPLES:raise RuntimeError('incorrect tail size')
        k=np.arange(80)
        out[-80:]*=.5*(1+np.cos(np.pi*k/79))
        return out

class StreamingTransmitter:
    """E1-UTF8 generator, retaining the v0.1.1 byte queue.

    start() emits the first six-symbol SYNC. Each next_frame() emits the
    following 20-symbol protected frame plus the NEXT six-symbol SYNC,
    except EOT, which emits the frame and waveform tail. This pipelining
    preserves contiguous 26-symbol air units and continuous Gaussian/phase
    state despite the engine's existing audio-write boundary.

    E1 receiver is integrated separately in e1_receiver.py.
    """
    def __init__(self,flush_ms=250,idle_s=2.,queue_limit=256):
        self.flush_s=flush_ms/1000
        self.idle_s=idle_s
        self.queue_limit=queue_limit
        self.queue=deque()
        self.state='IDLE_RX'
        self.close_requested=False
        self.wave=StreamingWaveform()
        self.last_data_end=None
        self.last_activity_end=None
        self.frame_log=[]
        self.start_time=None

    def type_text(self,text,at_s):
        if self.state in ('TX_END','TURNAROUND') or self.close_requested:
            raise RuntimeError('transmission is closing')
        data=text.encode('utf-8')
        if len(self.queue)+len(data)>self.queue_limit:
            raise BufferError('TX queue full; no text was accepted')
        for b in data:self.queue.append((b,float(at_s)))

    def start(self,at_s=0.):
        if self.state!='IDLE_RX':raise RuntimeError('already started')
        self.state='TX_START';self.start_time=float(at_s)
        audio=self.wave.push_symbols(E1_SYNC)
        self.state='TX_DATA' if self.queue else 'TX_IDLE'
        self.last_activity_end=float(at_s)+len(audio)/FS
        return audio

    def manual_turnaround(self):self.close_requested=True

    def next_frame(self,at_s):
        if self.state not in ('TX_DATA','TX_IDLE'):raise RuntimeError('TX not active')
        at_s=float(at_s)
        if len(self.queue)>=3 or (self.queue and (at_s-self.queue[0][1]>=self.flush_s or self.close_requested)):
            values=[self.queue.popleft()[0] for _ in range(min(3,len(self.queue)))]
            values.extend([PAD]*(3-len(values)))
            self.state='TX_DATA';kind='DATA';self.last_data_end=at_s+FRAME_SAMPLES/FS
            self.last_activity_end=self.last_data_end
        elif self.close_requested or (not self.queue and self.last_activity_end is not None and at_s-self.last_activity_end>=self.idle_s):
            values=[EOT,PAD,PAD];kind='EOT';self.state='TX_END'
        else:
            values=[IDLE,PAD,PAD];kind='IDLE';self.state='TX_IDLE'
        self.frame_log.append((at_s,kind,tuple(values)))
        # The first SYNC was already sent at start(), and on subsequent calls
        # the immediately preceding write sent the next frame's SYNC.
        symbols=frame_symbols_e1(values)
        if kind!='EOT':
            symbols+=E1_SYNC
        out=self.wave.push_symbols(symbols)
        if kind=='EOT':
            out=np.concatenate((out,self.wave.finish()))
            self.state='TURNAROUND'
        return kind,out

@dataclass
class RxEvent:
    kind:str
    text:str
    timestamp_s:float
    confidence:float|None

class StreamingReceiver:
    """Chunk-based sample receiver, emitting CRC-validated frame events before EOT.

    Initial acquisition uses short preamble template. Every decoded 20-symbol
    frame uses independent block-metric extraction from buffered complex baseband.
    A small local timing search and bounded CFO correction are driven by CRC
    validated frames. This is not full waveform-memory sequence decoding.
    """
    def __init__(self,cfo_range=6.,cfo_step=2.,max_audio_s=30.):
        from ngfsk import modulate
        self.cfo_range=cfo_range;self.cfo_step=cfo_step
        self.max_audio_s=max_audio_s
        self.buf=np.empty(0,dtype=float)
        self.state='IDLE_RX'
        self.origin=None;self.next_sample=None;self.cfo=0.
        self.frame_index=0;self.display=StreamingDisplay()
        self.events=[]
        self.last_good_sample=None
        self._template=modulate(PREAMBLE)
        self._template_end=LEAD_SAMPLES+18*SPS
        q=signal.hilbert(self._template)
        self._ref=(q*np.exp(-2j*np.pi*F_CENTER*np.arange(len(q))/FS))[:self._template_end]

    def push(self,chunk):
        self.buf=np.concatenate((self.buf,np.asarray(chunk,float).ravel()))
        new=[]
        if self.state=='IDLE_RX' and len(self.buf)>=self._template_end+128:
            self._acquire()
        if self.state=='RECEIVE_DATA':
            # Reserve a small pad after the frame for stable forward/back filtering.
            while len(self.buf)>=self.next_sample+FRAME_SAMPLES+256:
                ev=self._receive_frame()
                new.append(ev);self.events.append(ev)
                if ev.kind=='EOT':
                    # Preserve a short tail for acquisition of a subsequent transmission.
                    self.buf=self.buf[max(0,self.next_sample-LEAD_SAMPLES):]
                    self.next_sample=None
                    self.origin=None
                    break
        if self.state=='RECEIVE_DATA' and self.next_sample>12*FS:
            drop=self.next_sample-4*FS
            self.buf=self.buf[drop:]
            self.next_sample-=drop
            self.origin=None
            self.last_good_sample=max(0,self.last_good_sample-drop)
        return new

    def _baseband(self):
        z=signal.hilbert(self.buf)
        z*=np.exp(-2j*np.pi*F_CENTER*np.arange(len(z))/FS)
        return signal.sosfiltfilt(signal.butter(5,220,fs=FS,output='sos'),z)

    def _acquire(self):
        z=self._baseband()
        best=(0.,None,None)
        for off in np.arange(-self.cfo_range,self.cfo_range+self.cfo_step*.5,self.cfo_step):
            ref=self._ref*np.exp(2j*np.pi*off*np.arange(len(self._ref))/FS)
            corr=signal.fftconvolve(z,np.conj(ref[::-1]),mode='valid')
            peak=int(np.argmax(np.abs(corr)))
            norm=np.linalg.norm(z[peak:peak+len(ref)])*np.linalg.norm(ref)
            value=float(abs(corr[peak])/(norm+1e-30))
            if value>best[0]:best=(value,peak,float(off))
        if best[0]<.68:return
        self.origin=best[1]
        self.cfo=best[2]
        self.next_sample=self.origin+LEAD_SAMPLES+len(PREAMBLE)*SPS
        self.state='RECEIVE_DATA'
        self.last_good_sample=self.next_sample

    def _metrics(self,base,p,start_cfo):
        indices=p+np.arange(FRAME_SAMPLES)
        if indices[-1]>=len(base) or indices[0]<0:return None
        # Apply instantaneous CFO to adjacent phase-difference measurements.
        sig=base[indices]*np.exp(-2j*np.pi*start_cfo*indices/FS)
        blocks=sig.reshape(20,SPS)
        d=np.sum(np.conj(blocks[:,64:191])*blocks[:,65:192],axis=1)
        fhat=FS/(2*np.pi)*np.angle(d)
        tones=np.arange(7)*20-60
        ll=-(fhat[:,None]-tones[None,:])**2/(2*9.**2)
        return ll,fhat

    def _receive_frame(self):
        base=self._baseband()
        # Maintain timing with bounded search, using verified CRC as guard.
        candidates=[]
        for offset in (-8,-4,0,4,8):
            result=self._metrics(base,self.next_sample+offset,self.cfo)
            if result is None:continue
            ll,fhat=result
            try:
                frame=decode_frame(ll)
                candidates.append((min(frame.margins),-abs(offset),offset,frame,fhat))
            except ValueError:pass
        if candidates:
            _,_,offset,frame,fhat=max(candidates,key=lambda v:(v[0],v[1]))
            self.next_sample+=FRAME_SAMPLES+offset
            air=frame_symbols(frame.values)
            # Bound feedback, avoid response to large model error and noisy frames.
            # Average only moderate-confidence mid-symbol frequency residuals.
            err=fhat-(np.asarray(air)*20.-60.)
            residual=float(np.median(err[np.abs(err)<12])) if np.any(np.abs(err)<12) else 0.
            self.cfo+=float(np.clip(.15*residual,-.75,.75))
            text=self.display.push(frame)
            ev=RxEvent(frame.kind,text,self.next_sample/FS,min(frame.margins))
            self.last_good_sample=self.next_sample
            if frame.kind=='EOT':self.state='IDLE_RX'
            return ev
        self.next_sample+=FRAME_SAMPLES
        if self.next_sample-self.last_good_sample>=3*FS:
            self.state='IDLE_RX'
        return RxEvent('LOSS',self.display.loss(),self.next_sample/FS,None)

class HalfDuplexController:
    """Logical eight-state protocol controller, with explicit hardware acknowledgments.

    Does NOT key a radio. Applications must drive request_* transitions from actual
    audio-device and PTT acknowledgments; the 0.2-s guard is enforced after release.
    """
    VALID=('IDLE_RX','ACQUIRE','RECEIVE_DATA','TX_START','TX_DATA',
           'TX_IDLE','TX_END','TURNAROUND')
    def __init__(self,guard_s=.2):
        self.state='IDLE_RX'
        self.guard_s=float(guard_s)
        self.release_at=None
        self.fault=None

    def receive_detected(self):
        if self.state=='IDLE_RX':self.state='ACQUIRE'

    def receiver_locked(self):
        if self.state=='ACQUIRE':self.state='RECEIVE_DATA'

    def receiver_complete(self):
        if self.state in ('ACQUIRE','RECEIVE_DATA'):self.state='IDLE_RX'

    def request_tx(self,override=False):
        if self.state in ('ACQUIRE','RECEIVE_DATA') and not override:
            raise RuntimeError('remote transmission active: operator override required')
        if self.state not in ('IDLE_RX','ACQUIRE','RECEIVE_DATA'):
            raise RuntimeError('cannot start a second transmission')
        self.state='TX_START'

    def tx_started(self,has_data):
        if self.state!='TX_START':raise RuntimeError('not in TX_START')
        self.state='TX_DATA' if has_data else 'TX_IDLE'

    def tx_frame(self,kind):
        if self.state not in ('TX_DATA','TX_IDLE','TX_END'):
            raise RuntimeError('TX frame invalid in current state')
        if kind=='EOT':self.state='TX_END'
        elif kind=='IDLE':self.state='TX_IDLE'
        elif kind=='DATA':self.state='TX_DATA'
        else:raise ValueError('unknown frame kind')

    def audio_drained(self):
        if self.state!='TX_END':raise RuntimeError('audio drain too early')
        self.state='TURNAROUND'

    def ptt_released(self,at_s):
        if self.state!='TURNAROUND':raise RuntimeError('not turning around')
        self.release_at=float(at_s)

    def rx_ready(self,at_s,hardware_rx_ready):
        if self.state!='TURNAROUND' or self.release_at is None:return False
        if not hardware_rx_ready or float(at_s)<self.release_at+self.guard_s:return False
        self.state='IDLE_RX';self.release_at=None
        return True

    def hardware_fault(self,message):
        self.fault=str(message)
        # Do not report successful IDLE_RX on a hardware failure.
        if self.state=='IDLE_RX':self.state='TURNAROUND'
