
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
"""Lossless input-side 48-kHz QDX capture plus structured E1 receiver telemetry.

Opt-in for the bench CLI; enabled by default for hardware QDX GUI in this
experimental release. Capture is from PortAudio BEFORE 48k->8k resampling.
WAV is mono IEEE-compatible 16-bit PCM; raw sounddevice float32 is quantized.
No audio is synthesized or altered on the receiver's signal path.
"""
from __future__ import annotations
from datetime import datetime,timezone
from pathlib import Path
import json,os,time,wave
import numpy as np
from app_version import VERSION, PROTOCOL, RECEIVER_BUILD

class DiagnosticSession:
    def __init__(self,root,*,port,input_device,dial_hz):
        root=Path(root);stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
        self.directory=root/(stamp+'_'+''.join(c for c in str(port) if c.isalnum()))
        self.directory.mkdir(parents=True,exist_ok=False)
        self.wav=wave.open(str(self.directory/'qdx_rx_raw_48000.wav'),'wb')
        self.wav.setnchannels(1);self.wav.setsampwidth(2);self.wav.setframerate(48000)
        self.log=(self.directory/'receiver_frames.jsonl').open('x',encoding='utf8',buffering=1)
        self.blocks=0;self.samples=0;self.peak=0.;self.clipped=0
        self.event('session_start',{'port':port,'input_device':input_device,'dial_hz':dial_hz,
            'sample_rate_hz':48000,'format':'signed 16-bit PCM (float32 input quantized)',
            'receiver_sample_rate_hz':8000,'application_version':VERSION,'protocol':PROTOCOL,
            'receiver_build':RECEIVER_BUILD,'diagnostic_schema':2})
    def event(self,kind,value):
        self.log.write(json.dumps({'utc':datetime.now(timezone.utc).isoformat(),
            'monotonic_s':round(time.monotonic(),6),'kind':kind,'value':value},
            default=str,ensure_ascii=False)+'\n')
    def raw_rx(self,data,overflow=False):
        a=np.asarray(data,dtype=np.float32).reshape(-1)
        if not len(a):return
        self.blocks+=1;self.samples+=len(a)
        absolute=np.abs(a);self.peak=max(self.peak,float(np.max(absolute)))
        self.clipped+=int(np.count_nonzero(absolute>=.999))
        pcm=(np.clip(a,-1.,1.)*32767.).astype('<i2')
        self.wav.writeframesraw(pcm.tobytes())
        rms=float(np.sqrt(np.mean(a.astype(np.float64)**2)))
        self.event('audio_block',{'offset_48k':self.samples-len(a),'samples':len(a),
            'rms':rms,'peak':float(np.max(absolute)), 'clipped':int(np.count_nonzero(absolute>=.999)),
            'overflow':bool(overflow)})
    def frame(self,details):
        self.event('frame_candidate',details)
    def close(self):
        self.event('session_end',{'audio_blocks':self.blocks,'samples_48k':self.samples,
            'duration_s':self.samples/48000.,'peak':self.peak,'clipped_samples':self.clipped})
        self.wav.close();self.log.close()
