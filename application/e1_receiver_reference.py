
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
"""E1 UTF-8 receiver: causal chunk-streaming compact-sync acquisition.

Experimental and intentionally separate from the v0.1.1 receiver.  A six-tone
frequency-trajectory marker is acquired from causal baseband, followed by an
independently CRC-checked RS(5,3) data frame. No transmitter positions are used.
The thresholds are not calibrated RF receiver performance specifications.
"""
from __future__ import annotations
from dataclasses import dataclass
import codecs
from collections import deque
import numpy as np
from scipy import signal
from scipy.ndimage import gaussian_filter1d
from ngfsk import FS, SPS, F_CENTER, PAD, IDLE, EOT, codebook, rs_soft_decode, classify
from e1_protocol import SYNC, crc8_e1
from receiver_dsp import CausalBaseband, DSPEvent

DECIMATION=16
DSPS=SPS//DECIMATION
UNIT_SAMPLES=26*DSPS
FRAME_SAMPLES=20*DSPS
MARK_SAMPLES=len(SYNC)*DSPS
FREQUENCY_HZ=FS//DECIMATION
TONE_FREQ=np.arange(7)*20.-60.


def _decode_e1(metrics, audit=None):
    """Existing independent codeword ML choices, E1 CRC and frame classification."""
    m=np.asarray(metrics,float)
    if m.shape!=(20,7) or not np.isfinite(m).all():
        if audit is not None:audit['decode_status']='invalid_metrics'
        return None
    values=[]; margins=[]
    try:
        for start in (0,10):
            for offset in (0,1):
                value,margin=rs_soft_decode(m[start+offset:start+10:2])
                values.append(value);margins.append(margin)
        info=tuple(values[:3])
        expected_crc=crc8_e1(info)
        if audit is not None:
            audit.update({'logical_values':values,'crc_expected':expected_crc,
                'crc_received':values[3], 'rs_margins':margins})
        if values[3]>255 or expected_crc!=values[3]:
            if audit is not None:audit['decode_status']='crc_mismatch_or_invalid_crc_value'
            return None
        kind=classify(info)
        payload=bytes(v for v in info if v!=PAD) if kind=='DATA' else b''
        if audit is not None:audit['decode_status']='accepted'
        return (kind,payload,float(min(margins)))
    except (ValueError,IndexError) as exc:
        if audit is not None:audit['decode_status']='rs_decoder_error';audit['error']=str(exc)
        return None


class E1StreamingReceiver:
    """Chunked causal E1 receiver with blind, independent compact marker scans.

    Each accepted frame is independent. No acquisition state or Gaussian filter
    state from a previous frame is required to decode after a long interruption.
    The acquisition metric operates on the 500-Hz decimated phase rate of the
    *causally filtered* real sound-card audio. Work and memory are bounded by a
    rolling ~9-s capture; seek is always based on received samples.
    """
    def __init__(self, acquire_threshold=.82, max_buffer_s=9., loss_indicator='?'):
        if not isinstance(loss_indicator,str) or len(loss_indicator)!=1:
            raise ValueError('loss indicator must contain one character')
        self.loss_indicator=loss_indicator
        self.acquire_threshold=float(acquire_threshold)
        self.baseband=CausalBaseband(cutoff=100.)
        self.state='IDLE_RX'
        self._buffer=np.empty(0,dtype=np.complex128)
        self._origin=0  # absolute 8-kHz sample position, inclusive
        self._total=0
        self._max_samples=int(max_buffer_s*FS)
        self._marker=gaussian_filter1d(np.repeat((np.asarray(SYNC,float)-3)*20.,DSPS),1.5,mode='nearest')
        self._marker-=self._marker.mean()
        self._marker_energy=np.sum(self._marker**2)
        self._decoded_starts=set()
        self._last_good=None
        self._last_search_at=-1
        self._last_control_eot=-10**10
        self._utf8=codecs.getincrementaldecoder('utf-8')('strict')
        self._rx_gain_threshold=.005
        self.frame_telemetry=deque(maxlen=4096)
        self._diagnostic_frames=deque(maxlen=8192)
        self.events=deque(maxlen=4096)
        self.good_frames=0
        self.bad_frames=0
        self.lock_confidence=0.
        self.cfo=0.
        self.symbol_period=float(SPS)
        self._last_lock_event_at=-1

    def pop_diagnostics(self):
        """Return and clear bounded instrument records for on-disk logging."""
        result=list(self._diagnostic_frames)
        self._diagnostic_frames.clear()
        return result

    def set_loss_indicator(self,character):
        if not isinstance(character,str) or len(character)!=1:raise ValueError('single character required')
        self.loss_indicator=character

    def _render(self,payload):
        output=''
        for byte in payload:
            try:output+=self._utf8.decode(bytes((byte,)),final=False)
            except UnicodeDecodeError:
                # Invalid continuations after mid-frame entry cannot contaminate
                # following valid characters. Never synthesize a Unicode codepoint.
                self._utf8.reset()
                try:output+=self._utf8.decode(bytes((byte,)),final=False)
                except UnicodeDecodeError:self._utf8.reset()
        return output

    def _loss(self,time_s):
        self._utf8.reset()
        return DSPEvent('LOSS',self.loss_indicator,time_s,None,self.cfo,0.,self.lock_confidence)

    def _frequency(self):
        z=self._buffer[::DECIMATION]
        if len(z)<2:return np.empty(0)
        return np.angle(z[1:]*np.conj(z[:-1]))*(FREQUENCY_HZ/(2*np.pi))

    def _markers(self,f):
        if len(f)<MARK_SAMPLES:return []
        template=self._marker
        numer=signal.fftconvolve(f,template[::-1],mode='valid')
        # Mean-subtracted normalized correlation is insensitive to CFO.
        power=signal.fftconvolve(f*f,np.ones(len(template)),mode='valid')
        summed=signal.fftconvolve(f,np.ones(len(template)),mode='valid')
        variance=np.maximum(0.,power-summed*summed/len(template))
        corr=numer/(np.sqrt(variance*self._marker_energy)+1e-9)
        # Only waveform-quality *candidates*. Data is never released on sync alone.
        peaks,_=signal.find_peaks(corr,height=self.acquire_threshold,
                                   distance=MARK_SAMPLES//2)
        return sorted(((float(corr[p]),int(p)) for p in peaks),reverse=True)

    def _try_marker(self,f,start,strength):
        best=None
        best_failed=None
        for delta in range(-7,8):
            st=start+delta
            mi=st+np.arange(6)[:,None]*DSPS+np.arange(5,12)[None,:]
            frame_start=st+MARK_SAMPLES
            fi=frame_start+np.arange(20)[:,None]*DSPS+np.arange(5,12)[None,:]
            if mi.min()<0 or fi.max()>=len(f):continue
            # A marker-specific frequency estimate also rejects gross impostors.
            marker_est=np.median(f[mi],axis=1)
            cfo=float(np.median(marker_est-(np.array(SYNC)-3)*20.))
            if abs(cfo)>10.:
                if best_failed is None:best_failed={'decode_status':'cfo_limit','cfo_hz':cfo,'timing_offset':delta}
                continue
            estimated=np.median(f[fi],axis=1)-cfo
            metrics=-((estimated[:,None]-TONE_FREQ[None,:])**2)/50.
            audit={}
            decoded=_decode_e1(metrics,audit=audit)
            if decoded is None:
                if best_failed is None or (audit.get('decode_status')=='crc_mismatch_or_invalid_crc_value' and best_failed.get('decode_status')!='crc_mismatch_or_invalid_crc_value'):
                    best_failed={'timing_offset':delta,'cfo_hz':cfo,**audit}
                continue
            # Avoid selecting an excessively poor timing fit when there is an
            # alternative CRC-valid candidate at the same marker.
            residual=float(np.percentile(np.min(np.abs(estimated[:,None]-TONE_FREQ),axis=1),80))
            score=(float(strength),-abs(delta),-residual)
            if best is None or score>best[0]:best=(score,frame_start,decoded,cfo,residual,audit)
        return best,best_failed

    def push(self,samples):
        samples=np.asarray(samples,float).ravel()
        if not len(samples):return []
        z=self.baseband.push(samples)
        self._buffer=np.concatenate((self._buffer,z))
        self._total+=len(z)
        if len(self._buffer)>self._max_samples:
            excess=len(self._buffer)-self._max_samples
            # Align decimation origin to the global 16-sample grid.
            drop=(excess//DECIMATION)*DECIMATION
            self._buffer=self._buffer[drop:]
            self._origin+=drop
            self._decoded_starts={p for p in self._decoded_starts if p>=self._origin}
        # Avoid repeated full searches for every tiny soundcard callback.
        if self._total-self._last_search_at<FS//8:return []
        self._last_search_at=self._total
        f=self._frequency()
        observations=[]
        for strength,st in self._markers(f):
            # Reject very low-energy noise/candidate markers, and hold partial
            # data frames until the next callback rather than marking a loss.
            local=st*DECIMATION
            if local<0 or local+26*SPS>len(self._buffer):
                # Partial candidates may be completed on the next audio callback.
                continue
            rms=float(np.sqrt(np.mean(np.abs(self._buffer[local:local+6*SPS])**2)))
            if rms<self._rx_gain_threshold:
                self._diagnostic_frames.append({'candidate_sample':self._origin+local,
                    'correlation':strength,'marker_rms':rms,'accepted':False,'reason':'low_energy'})
                continue
            candidate,failed=self._try_marker(f,st,strength)
            if candidate is None:
                self._diagnostic_frames.append({'candidate_sample':self._origin+local,
                    'correlation':strength,'marker_rms':rms,'accepted':False,
                    'reason':'no_valid_rs_crc_candidate',
                    'best_failure':failed,
                    'note':'No candidate passed all timing/CFO/RS/CRC checks'})
                continue
            _,frame_position,(kind,payload,margin),cfo,residual,decode_audit=candidate
            position=self._origin+frame_position*DECIMATION
            if any(abs(position-old)<=8*DECIMATION for old in self._decoded_starts):
                continue
            # Exclude a genuinely weaker second hypothesis for the same event.
            self._decoded_starts.add(position)
            observations.append((position,kind,payload,margin,cfo,strength,residual,decode_audit))
        events=[]
        for pos,kind,payload,margin,cfo,strength,residual,decode_audit in sorted(observations):
            if self._last_good is not None and pos<=self._last_good+8*DECIMATION:
                continue
            # A gap of more than one unit in on-air frame starts indicates
            # missing verified data; its exact text length is unknown.
            if self._last_good is not None and pos-self._last_good>26*SPS+SPS//2:
                events.append(self._loss(pos/FS))
            self._last_good=pos
            self.cfo=cfo
            self.lock_confidence=strength
            self.good_frames+=1
            self.state='RECEIVE_DATA'
            text=self._render(payload) if kind=='DATA' else ''
            if kind=='EOT':
                self._utf8.reset()
                self.state='IDLE_RX'
                self._last_good=None
            ev=DSPEvent(kind,text,(pos+20*SPS)/FS,margin,cfo,0.,strength)
            events.append(ev)
            record={'start_sample':pos,'start_sample_8k':pos,'kind':kind,
                'confidence':strength,'correlation':strength,
                'cfo_hz':cfo,'frequency_residual_hz':residual,'rs_margin':margin,
                'payload_hex':payload.hex(),'payload_utf8':text,'accepted':True,**decode_audit}
            self.frame_telemetry.append(record)
            self._diagnostic_frames.append(record)
        # When no valid marker+frame for several units, remove stale lock.
        if self._last_good is not None and self._total-self._last_good>4*26*SPS:
            self.state='IDLE_RX'
            self.lock_confidence=0.
            self._utf8.reset()
            self._last_good=None
            ev=DSPEvent('LOCK_LOST',self.loss_indicator,self._total/FS,None,self.cfo,0.,0.)
            events.append(ev)
        self.events.extend(events)
        return events
