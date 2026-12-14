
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
"""Replaceable audio and PTT drivers for the nGFSK-Chat demonstrator.

No sound-card or serial-port module is imported unless its driver is selected.
All modes run at the approved on-air format's 8000 Hz sample rate.
"""
from __future__ import annotations
import time
import numpy as np
from ngfsk import FS

CHUNK=1024


def sound_devices():
    """List usable sound-card devices without failing if PortAudio is absent."""
    try:
        import sounddevice as sd
        devices=sd.query_devices()
        inputs=[(None,'System default input')]
        outputs=[(None,'System default output')]
        for i,d in enumerate(devices):
            label=f'{i}: {d["name"]}'
            if d['max_input_channels']>=1:inputs.append((i,label))
            if d['max_output_channels']>=1:outputs.append((i,label))
        return inputs,outputs,None
    except Exception as exc:
        return [(None,'Unavailable')],[(None,'Unavailable')],str(exc)


def serial_ports():
    try:
        from serial.tools import list_ports
        return [p.device for p in list_ports.comports()]
    except Exception:
        return []

class SoundCardAudio:
    def __init__(self,input_device=None,output_device=None):
        try:import sounddevice as sd
        except ImportError as exc:raise RuntimeError('Install sounddevice: pip install sounddevice') from exc
        self.sd=sd;self.input_device=input_device;self.output_device=output_device
        self.rx=None;self.tx=None
    def open_rx(self):
        self.close_rx()
        self.rx=self.sd.InputStream(samplerate=FS,channels=1,dtype='float32',
                                    blocksize=CHUNK,device=self.input_device)
        self.rx.start()
    def read_rx(self):
        if self.rx is None:raise RuntimeError('receive stream not started')
        data,overflow=self.rx.read(CHUNK)
        return np.asarray(data[:,0],dtype=float),bool(overflow)
    def close_rx(self):
        if self.rx is not None:
            stream=self.rx;self.rx=None
            stream.stop();stream.close()
    def open_tx(self):
        self.tx=self.sd.OutputStream(samplerate=FS,channels=1,dtype='float32',
                                     blocksize=CHUNK,device=self.output_device)
        self.tx.start()
    def write_tx(self,audio,receiver=None):
        if self.tx is None:raise RuntimeError('transmit stream not started')
        arr=np.asarray(audio,dtype=np.float32).reshape(-1,1)
        self.tx.write(arr)
        return []
    def close_tx(self):
        if self.tx is not None:
            stream=self.tx;self.tx=None
            # stop() drains PortAudio's active buffer in normal operation.
            stream.stop();stream.close()
    def close(self):
        self.close_tx();self.close_rx()

class LoopbackAudio:
    """Software-only, labeled demonstration. Not an RF or PortAudio test."""
    def __init__(self,realtime=True,noise_std=0.,seed=0):
        self.realtime=bool(realtime);self.noise_std=float(noise_std)
        self.rng=np.random.default_rng(seed)
        self.rx_open=False;self.tx_open=False
    def open_rx(self):self.rx_open=True
    def read_rx(self):
        time.sleep(.04 if self.realtime else .001)
        return np.empty(0),False
    def close_rx(self):self.rx_open=False
    def open_tx(self):self.tx_open=True
    def write_tx(self,audio,receiver=None):
        if not self.tx_open:raise RuntimeError('loopback TX not active')
        arr=np.asarray(audio,dtype=float)
        events=[]
        for start in range(0,len(arr),CHUNK):
            part=arr[start:start+CHUNK]
            if self.noise_std:part=part+self.rng.normal(0.,self.noise_std,len(part))
            if receiver is not None:events.extend(receiver.push(part))
            if self.realtime:time.sleep(len(part)/FS)
        return events
    def close_tx(self):self.tx_open=False
    def close(self):self.close_tx();self.close_rx()

class NoPTT:
    """Never keys any hardware; suitable for demos and externally controlled VOX."""
    label='PTT disabled'
    def assert_tx(self):pass
    def release(self):pass
    def close(self):pass

class SerialLinePTT:
    """Physical RTS or DTR PTT, asserted only after successful port opening.

    Warning: interface may be electrically inverted. Verify the wiring and
    active polarity with a dummy load before connecting an RF transmitter.
    """
    def __init__(self,port,line='RTS',active_high=True):
        if line not in ('RTS','DTR'):raise ValueError('line must be RTS or DTR')
        if not port:raise ValueError('serial port required for hardware PTT')
        try:import serial
        except ImportError as exc:raise RuntimeError('Install pyserial: pip install pyserial') from exc
        self.line=line;self.active_high=bool(active_high)
        # Set inactive states before opening: pyserial otherwise defaults to
        # asserted RTS/DTR. Some drivers may still glitch during port open.
        self.serial=serial.Serial(port=None,baudrate=9600,timeout=.25,
                                 rtscts=False,dsrdtr=False)
        inactive=not self.active_high
        self.serial.rts=inactive
        self.serial.dtr=inactive
        self.serial.port=port
        self.serial.open()
        self._set(False)
    def _set(self,active):
        if self.line=='RTS':self.serial.rts=self.active_high if active else not self.active_high
        else:self.serial.dtr=self.active_high if active else not self.active_high
    def assert_tx(self):self._set(True)
    def release(self):self._set(False)
    def close(self):
        try:self.release()
        finally:self.serial.close()
