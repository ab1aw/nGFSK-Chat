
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
"""Phase B experimental E1 receiver. Wire protocol and transmitter unchanged."""
from collections import deque
import numpy as np
from scipy import signal
from e1_receiver_reference import E1StreamingReceiver as _Reference, _decode_e1
from ngfsk import FS,SPS
from receiver_dsp import CausalBaseband,DSPEvent
from e1_complex import STEP,N,UNIT,OFFSET,DELAY,MARKLEN,CUTOFF,marker_search,refine_marker,branch_metrics,decoded_fit,templates,marker_noise_estimate,suppress_impulses,persistent_line,subtract_line

class E1StreamingReceiver(_Reference):
    waveform_memory=True
    enable_line_cancellation=True
    def __init__(self, acquire_threshold=.82,max_buffer_s=9.,loss_indicator='?'):
        super().__init__(acquire_threshold,max_buffer_s,loss_indicator)
        self.baseband=CausalBaseband(cutoff=CUTOFF);self._rx_gain_threshold=0.
        self._scan=0;self._track=None;self._min_fit=.65;self._min_margin=.7;self._track_min_fit=.80
        self._attempted=deque(maxlen=4096);self._last_accepted_start=None
        self._timing_history=deque(maxlen=24);self._period=float(UNIT);self.clock_ppm=None
        self.impulse_samples=0;self.nonfinite_samples=0;self.line_detections=0;self.line_suppressions=0;self._line_model=None;self._discarded_utf8=0
        self._incomplete_utf8=0;self.enable_blanker=True
        templates()
    def _reset_tracking(self):
        self._track=None;self._timing_history.clear();self._period=float(UNIT);self.clock_ppm=None;self.symbol_period=float(SPS)
    def _predict(self):
        return self._track[0]+round(self._period) if self._track is not None else None
    def _update_clock(self,st,q):
        if q<.84:return
        if not self._timing_history:self._timing_history.append((0,st));return
        n,last=self._timing_history[-1];steps=round((st-last)/UNIT)
        if steps<1 or abs(st-last-steps*UNIT)>24:return
        self._timing_history.append((n+steps,st))
        if len(self._timing_history)>=10:
            v=np.asarray(self._timing_history,float);fit=np.polyfit(v[:,0],v[:,1],1)
            ppm=(fit[0]/UNIT-1)*1e6;err=np.median(abs(v[:,1]-np.polyval(fit,v[:,0])))
            if abs(ppm)<=1500 and err<=2:
                self._period=float(fit[0]);self.clock_ppm=float(ppm);self.symbol_period=self._period/26*STEP
    def _render_checked(self,payload):
        output='';discarded=0
        for byte in payload:
            buffered=self._utf8.getstate()[0]
            try:output+=self._utf8.decode(bytes((byte,)),final=False)
            except UnicodeDecodeError:
                discarded+=len(buffered);self._utf8.reset()
                try:output+=self._utf8.decode(bytes((byte,)),final=False)
                except UnicodeDecodeError:discarded+=1;self._utf8.reset()
        self._discarded_utf8+=discarded
        return output,discarded
    def _loss(self,time_s):
        self._incomplete_utf8+=len(self._utf8.getstate()[0])
        return super()._loss(time_s)
    def _reject(self,st,q,reason,audit):
        self.bad_frames+=1
        self._diagnostic_frames.append(dict(candidate_sample=st*STEP,correlation=q,correlation_metric='complex_normalized_amplitude',diagnostic_schema=2,accepted=False,reason=reason,best_failure=audit))
    def _try_complex(self,z,st,cfo,q,tracked=False):
        local=st-self._origin//STEP
        if local<0 or local+UNIT+DELAY>len(z):return None,{}
        # A refined peak may cross a scan boundary. Deduplicate attempted
        # hypotheses within 4 ms, irrespective of acceptance.
        if any(abs(st-k)<=4 for k in self._attempted):return None,{'decode_status':'duplicate_attempt'}
        self._attempted.append(st)
        m,e,p,scale=branch_metrics(z,local,cfo,memory=self.waveform_memory);audit={};d=_decode_e1(m,audit)
        if d is None:return None,audit
        fit,regret,p20=decoded_fit(e,p,audit['logical_values'])
        audit.update(waveform_fit=fit,decision_regret=regret,fit_p20=p20,metric_scale=scale,tracked=tracked,correlation_metric='complex_normalized_amplitude',likelihood_metric='gaussian_maxlog_projection_v1' if self.waveform_memory else 'pure_tone_projection_v1')
        from e1_protocol import frame_symbols_e1
        diversity=len(set(frame_symbols_e1(tuple(audit['logical_values'][:3]))))
        audit['tone_diversity']=diversity
        # A persistent carrier alone must not become a CRC-valid zero frame
        # on a markerless prediction. Valid NUL frames with a real marker remain legal.
        if diversity<=2 and (tracked or q<.82 or fit<.80):
            audit['decode_status']='low_diversity_insufficient_evidence';return None,audit
        if fit<(self._track_min_fit if tracked else self._min_fit) or d[2]<self._min_margin or regret>.12 or p20<.26:
            audit['decode_status']='confidence_rejected';return None,audit
        # Reporting only: a marker residual cannot establish that the input
        # disturbance is stationary white noise. Keep the laboratory model
        # estimate separately; never present it as validated operational SNR.
        model_estimate=marker_noise_estimate(z,local,cfo,q)
        model_available=bool(model_estimate['snr_valid']) and self._line_model is None
        fields=('snr2500_db','snr_inband_db','signal_power_audio','noise_psd_audio_per_hz','noise_power_bb')
        audit.update(snr_model=model_estimate['snr_model'],noise_enbw_hz=model_estimate['noise_enbw_hz'],
                     snr_valid=False,snr_model_available=model_available,
                     snr_model_applicability='detected_interference' if self._line_model is not None else 'unverified_audio_channel')
        audit.update({k:None for k in fields})
        audit.update({'awgn_model_'+k:model_estimate[k] if model_available else None for k in fields})
        audit.update(line_cancellation_active=self._line_model is not None, line_detections_total=self.line_detections, line_suppressions_total=self.line_suppressions)
        if self._line_model is not None:
            audit.update(interference_frequency_hz=self._line_model['frequency_hz'],interference_drift_hz_s=self._line_model['drift_hz_s'],interference_power_fraction=self._line_model['power_fraction'])
        return (st,cfo,q,d,audit),audit
    def push(self,samples):
        samples=np.asarray(samples,float).ravel()
        if not len(samples):return []
        if len(samples)>8192:
            return [event for i in range(0,len(samples),8192) for event in self.push(samples[i:i+8192])]
        bad=~np.isfinite(samples)
        if bad.any():
            self.nonfinite_samples+=int(bad.sum());samples=np.where(bad,0.,samples)
        if self.enable_blanker:
            samples,n=suppress_impulses(samples);self.impulse_samples+=n
        z=self.baseband.push(samples);self._buffer=np.concatenate((self._buffer,z));self._total+=len(z)
        if len(self._buffer)>self._max_samples:
            drop=((len(self._buffer)-self._max_samples)//STEP)*STEP;self._buffer=self._buffer[drop:];self._origin+=drop
        if self._total-self._last_search_at<FS//8:return []
        self._last_search_at=self._total;z=self._buffer[::STEP];origin=self._origin//STEP
        while self._attempted and self._attempted[0]<origin:self._attempted.popleft()
        hi=origin+len(z)-UNIT-DELAY-12;lo=max(self._scan,origin+4)
        if hi<lo:return []
        scan0=max(origin,lo-12);scan1=hi+12
        seg=z[scan0-origin+OFFSET:scan1-origin+OFFSET+MARKLEN];corr,freq=marker_search(seg)
        self._line_model=None
        if self.enable_line_cancellation:
            line_start=scan0-origin;line_end=min(len(z),hi-origin+UNIT+DELAY+12)
            source=z[line_start:line_end];model=persistent_line(source)
            if model is not None:
                self.line_detections+=1
            if model is not None and model['power_fraction']<.97:
                cleaned=subtract_line(source,model)
                trial=cleaned[OFFSET:scan1-scan0+OFFSET+MARKLEN];c2,f2=marker_search(trial)
                # Select using marker fit alone, never CRC. Do not cancel a
                # line unless its removal materially improves acquisition.
                if len(c2)==len(corr) and len(corr) and c2.max()>corr.max()+.075 and c2.max()>.66:
                    z=z.copy();z[line_start:line_end]=cleaned;corr,freq=c2,f2
                    self._line_model=model;self.line_suppressions+=1
        threshold=max(.45,min(.90,self.acquire_threshold-.16))
        peaks,_=signal.find_peaks(corr,height=threshold,distance=6*N//2)
        pending=[]
        for p in peaks:
            st=scan0+int(p)
            if lo<=st<=hi:
                q,k,cfo=refine_marker(z,st-origin,float(freq[p]));pending.append((k+origin,cfo,q))
        pending.sort();events=[]
        def emit(candidate):
            st,cfo,q,(kind,payload,margin),audit=candidate;pos=(st+6*N)*STEP
            if self._last_accepted_start is not None and st<self._last_accepted_start+UNIT-32:return False
            if self._last_good is not None and pos<=self._last_good+SPS:return False
            self._last_accepted_start=st
            if self._last_good is not None and pos-self._last_good>26*SPS+SPS//2:events.append(self._loss(pos/FS))
            self._last_good=pos;self.cfo=cfo;self.lock_confidence=q;self.good_frames+=1;self.state='RECEIVE_DATA'
            if not audit['tracked']:self._update_clock(st,q)
            text,discarded=self._render_checked(payload) if kind=='DATA' else ('',0)
            incomplete=len(self._utf8.getstate()[0]) if kind=='EOT' else 0
            clock=self.clock_ppm
            self._track=(st,cfo,0)
            if kind=='EOT':
                self._incomplete_utf8+=incomplete;self._utf8.reset();self.state='IDLE_RX';self._last_good=None;self._reset_tracking()
            events.append(DSPEvent(kind,text,(pos+20*SPS)/FS,margin,cfo,clock if clock is not None else 0.,q))
            if discarded or incomplete:events.append(DSPEvent('LOSS',self.loss_indicator,(pos+20*SPS)/FS,None,cfo,clock or 0.,q))
            record=dict(start_sample=pos,start_sample_8k=pos,kind=kind,confidence=q,correlation=q,cfo_hz=cfo,frequency_residual_hz=None,rs_margin=margin,payload_hex=payload.hex(),payload_utf8=text,accepted=True,diagnostic_schema=2,clock_ppm=clock,clock_valid=clock is not None,discarded_utf8_bytes=discarded,incomplete_utf8_bytes=incomplete,impulse_samples_total=self.impulse_samples,nonfinite_samples_total=self.nonfinite_samples,**audit)
            self.frame_telemetry.append(record);self._diagnostic_frames.append(record)
            return True
        while pending or (self._track is not None and self._predict()<=hi):
            pred=self._predict()
            if pred is not None and pred<=hi and (not pending or pending[0][0]>=pred-32):
                nearby=[c for c in pending if abs(c[0]-pred)<=32]
                if nearby:
                    st,cfo,q=max(nearby,key=lambda c:c[2]);pending=[c for c in pending if abs(c[0]-pred)>32];candidate,audit=self._try_complex(z,st,cfo,q)
                else:
                    st=pred;cfo=self._track[1];q=0.;candidate,audit=self._try_complex(z,st,cfo,q,True)
                if candidate and emit(candidate):pass
                else:
                    if audit.get('decode_status')!='duplicate_attempt':self._reject(st,q,'tracking_confidence_or_decode',audit)
                    misses=self._track[2]+1
                    if misses<3:self._track=(pred,self._track[1],misses)
                    else:self._reset_tracking()
                continue
            if not pending:break
            st,cfo,q=pending.pop(0)
            if self._track is not None and st<self._predict()-32:continue
            if self._last_accepted_start is not None and st<self._last_accepted_start+UNIT-32:continue
            if self._last_good is not None and (st+6*N)*STEP<=self._last_good+SPS:continue
            candidate,audit=self._try_complex(z,st,cfo,q)
            if candidate:emit(candidate)
            elif audit.get('decode_status')!='duplicate_attempt':self._reject(st,q,'complex_confidence_or_decode',audit)
        self._scan=hi+1
        if self._last_good is not None and self._total-self._last_good>4*26*SPS:
            self.state='IDLE_RX';self.lock_confidence=0.;self._incomplete_utf8+=len(self._utf8.getstate()[0]);self._utf8.reset();self._last_good=None;self._reset_tracking()
            events.append(DSPEvent('LOCK_LOST',self.loss_indicator,self._total/FS,None,self.cfo,0.,0.))
        self.events.extend(events);return events
