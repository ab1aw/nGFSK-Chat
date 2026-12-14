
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
"""Hardware-free QDX firmware 1.10 and 48-kHz USB audio simulation.

Uses production QDXCAT and QDXAudio, not a different modem or controller.
Virtual streams model frame pacing, optional channel degradation and USB faults.
No PortAudio, pyserial or RF hardware is opened.
"""
from __future__ import annotations
import threading,time
from collections import deque
import numpy as np
from scipy.signal import hilbert
from qdxm import QDXCAT,QDXAudio

class SimFault(OSError): pass

class SimRadio:
    def __init__(self, name, bus):
        self.name=name;self.bus=bus;self.commands=[];self.rx=bytearray()
        self.frequency=474000;self.tx=False;self.mode=2;self.vox=0
        self.watchdog_enabled=1;self.watchdog_seconds=12
        self.fr=0;self.ft=0;self.sp=0;self.rit=0
        self.closed=False;self.fail_serial=False;self.fail_tx=False
        self.fail_rx=False;self.fail_frequency=False
        self.last_cat=time.monotonic();self._lock=threading.RLock()
    def reset_input_buffer(self):
        with self._lock:self.rx.clear()
    def flush(self):pass
    def write(self, data):
        with self._lock:
            if self.fail_serial or self.closed:raise SimFault('Virtual CAT port disconnected')
            if b'\r' in data or b'\n' in data:raise AssertionError('CAT CR/LF prohibited')
            cmd=data.decode('ascii');self.commands.append(cmd)
            if not cmd.endswith(';'):raise AssertionError('CAT requires semicolon')
            now=time.monotonic()
            if self.tx and self.watchdog_enabled and now-self.last_cat>self.watchdog_seconds:
                self.tx=False
            self.last_cat=now
            response=None
            if cmd=='RX;':
                if not self.fail_rx:self.tx=False
            elif cmd=='TX;':
                if not self.fail_tx:self.tx=True
            elif cmd=='TQ;':response=f'TQ{int(self.tx)};'
            elif cmd=='VN;':response='VN1_10;'
            elif cmd=='ID;':response='ID020;'
            elif cmd=='MD;':response=f'MD{self.mode};'
            elif cmd=='MD2;':self.mode=2
            elif cmd=='Q3;':response=f'Q3{self.vox};'
            elif cmd=='QB;':response=f'QB{self.watchdog_enabled};'
            elif cmd=='QC;':response=f'QC{self.watchdog_seconds};'
            elif cmd=='FA;':response=f'FA{self.frequency:011d};'
            elif cmd.startswith('FA') and cmd[2:-1].isdigit():
                if not self.fail_frequency:self.frequency=int(cmd[2:-1])
            elif cmd in ('FR;','FT;','SP;','RT;'):
                attr={'FR':'fr','FT':'ft','SP':'sp','RT':'rit'}[cmd[:2]]
                response=f'{cmd[:2]}{getattr(self,attr)};'
            elif cmd in ('FR0;','FT0;','SP0;'):
                if cmd.startswith('FR'):self.fr=0;self.ft=0;self.sp=0
                if cmd.startswith('FT'):self.ft=0;self.fr=0;self.sp=0
                if cmd.startswith('SP'):self.sp=0
            else:response='?;'
            if response:self.rx.extend(response.encode('ascii'))
            return len(data)
    def read(self,n):
        with self._lock:
            if self.fail_serial or self.closed:raise SimFault('Virtual CAT port disconnected')
            b=bytes(self.rx[:n]);del self.rx[:n];return b
    def close(self):
        with self._lock:self.closed=True

class SimAudioEndpoint:
    def __init__(self,name,bus):
        self.name=name;self.bus=bus;self.blocks=deque();self._head=np.empty(0,dtype=np.float32)
        self.lock=threading.Lock();self.ready=threading.Condition(self.lock);self.overflow=False;self.fail_read=False
        self.fail_write=False;self.block_write_s=0.;self.clipped=0
    def put(self,data):
        a=np.asarray(data,dtype=np.float32).ravel().copy()
        with self.lock:
            self.blocks.append(a)
            if len(self.blocks)>150:
                self.blocks.popleft();self.overflow=True
            self.ready.notify_all()
    def get(self,n,*,realtime=False,source_active=False):
        """Return one capture block without fabricating silence *inside* a burst.

        When a producer is supplying a burst, its write boundaries are not
        RF silence. Wait briefly for the remainder of a partial read rather
        than padding that partial block with zero-valued samples. A silent
        channel with no buffered data still returns actual zeros.
        """
        with self.ready:
            out=np.zeros(n,dtype=np.float32);i=0
            deadline=time.monotonic()+1.25 if realtime else 0.
            while i<n:
                if not len(self._head) and self.blocks:self._head=self.blocks.popleft()
                if not len(self._head):
                    if not realtime or (i==0 and not source_active):break
                    remaining=deadline-time.monotonic()
                    if remaining<=0:break
                    self.ready.wait(timeout=remaining)
                    continue
                k=min(n-i,len(self._head));out[i:i+k]=self._head[:k]
                self._head=self._head[k:];i+=k
            overflow=self.overflow;self.overflow=False
        return out,overflow

class SimBus:
    """Two-station cross-connected audio and CAT units; deterministic impairments."""
    def __init__(self, *,noise_std=0., gain=1., clip=1., fade_depth=0.,
                 tone_hz=0., drop_probability=0.,frequency_offset_hz=0.,
                 sample_clock_ppm=0., seed=1, realtime=True):
        self.radios={};self.audio={};self.noise_std=noise_std;self.gain=gain
        self.clip=clip;self.fade_depth=fade_depth;self.tone_hz=tone_hz
        self.drop_probability=drop_probability;self.realtime=realtime
        self.frequency_offset_hz=float(frequency_offset_hz)
        self.sample_clock_ppm=float(sample_clock_ppm)
        self.rng=np.random.default_rng(seed);self.lock=threading.Lock()
        self.sample_offset={}
    def endpoint(self,name):
        with self.lock:
            if name not in self.radios:
                self.radios[name]=SimRadio(name,self)
                self.audio[name]=SimAudioEndpoint(name,self)
                self.sample_offset[name]=0
            return self.radios[name],self.audio[name]
    def send(self,from_name,samples):
        src_radio,_=self.endpoint(from_name)
        if not src_radio.tx:raise SimFault('Virtual QDX output with CAT PTT off')
        a=np.asarray(samples,dtype=np.float32).ravel().copy()
        with self.lock:
            offset=self.sample_offset[from_name];self.sample_offset[from_name]+=len(a)
            t=(offset+np.arange(len(a)))/48000.
            if self.fade_depth:a*=1.-self.fade_depth*.5*(1.+np.sin(2*np.pi*.43*t))
            a*=self.gain
            if self.frequency_offset_hz:
                a=np.real(hilbert(a)*np.exp(2j*np.pi*self.frequency_offset_hz*t)).astype(np.float32)
            if self.sample_clock_ppm:
                ratio=1+self.sample_clock_ppm*1e-6
                new_n=max(1,int(round(len(a)/ratio)))
                a=np.interp(np.arange(new_n)*ratio,np.arange(len(a)),a,
                            left=a[0],right=a[-1]).astype(np.float32)
                t=(offset+np.arange(len(a)))/48000.
            if self.tone_hz:a+=.07*np.sin(2*np.pi*self.tone_hz*t)
            if self.noise_std:a+=self.rng.normal(0,self.noise_std,len(a))
            a=np.clip(a,-self.clip,self.clip)
            peers=[(name,ep) for name,ep in self.audio.items() if name!=from_name]
            for name,ep in peers:
                if self.rng.random()<self.drop_probability:
                    ep.overflow=True
                else:ep.put(a)

class SimStream:
    def __init__(self,bus,name,kind,**kw):
        self.bus=bus;self.name=name;self.kind=kind;self.started=False
        self.closed=False;self.kw=kw
    def start(self):self.started=True
    def stop(self):self.started=False
    def close(self):self.closed=True
    def read(self,n):
        if self.closed or not self.started:raise SimFault('virtual input not active')
        _,ep=self.bus.endpoint(self.name)
        if ep.fail_read:raise SimFault('Injected USB input failure')
        if self.bus.realtime:time.sleep(n/48000)
        active=any(r.tx for name,r in self.bus.radios.items() if name!=self.name)
        data,overflow=ep.get(n,realtime=self.bus.realtime,source_active=active)
        return data.reshape(-1,1),overflow
    def write(self,data):
        if self.closed or not self.started:raise SimFault('virtual output not active')
        _,ep=self.bus.endpoint(self.name)
        if ep.fail_write:raise SimFault('Injected USB output failure')
        if ep.block_write_s:time.sleep(ep.block_write_s)
        samples=np.asarray(data).ravel()
        if not self.bus.realtime:
            self.bus.send(self.name,samples)
            return
        # A PortAudio write paces the transmitted samples. Sending the whole
        # 0.832-s E1 block in one instant followed by a sleep created a
        # nonphysical gap on the peer's simulated 6144-sample reads.
        for i in range(0,len(samples),6144):
            part=samples[i:i+6144]
            self.bus.send(self.name,part)
            time.sleep(len(part)/48000.)

class SimSoundDevice:
    def __init__(self,bus,name):self.bus=bus;self.name=name;self.streams=[]
    def check_input_settings(self,**kw):
        if kw['samplerate']!=48000:raise ValueError('virtual QDX only supports 48000 Hz')
    check_output_settings=check_input_settings
    def InputStream(self,**kw):
        s=SimStream(self.bus,self.name,'input',**kw);self.streams.append(s);return s
    def OutputStream(self,**kw):
        s=SimStream(self.bus,self.name,'output',**kw);self.streams.append(s);return s

def make_sim_factories(bus,name):
    """Inject production audio and CAT adapters backed by one virtual radio."""
    radio,endpoint=bus.endpoint(name)
    def cat():
        if radio.closed:raise SimFault('Virtual CAT port disconnected')
        return QDXCAT('VIRTUAL-'+name,serial_factory=lambda **kw:radio)
    def audio():return QDXAudio(0,0,level=1.,sd_module=SimSoundDevice(bus,name))
    return audio,cat
