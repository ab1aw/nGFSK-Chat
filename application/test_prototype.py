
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
"""User-facing prototype integration and safety tests, no PortAudio required."""
import time,unittest
from unittest.mock import MagicMock
import numpy as np
from prototype_engine import PrototypeEngine,PrototypeSettings
from prototype_io import LoopbackAudio,NoPTT
from ngfsk import FS


def run_message(engine,text,timeout=20):
    engine.command('begin',text);engine.command('end')
    got=[];status=[]
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        typ,value=engine.events.get(timeout=1)
        if typ=='fault':raise AssertionError(value)
        if typ=='rx':got.append(value)
        if typ=='status':
            status.append(value)
            if value=='RX — ready' and got:return ''.join(got),status
    raise AssertionError('timeout: '+repr(status))

class TestPrototype(unittest.TestCase):
    def test_loopback_ascii_and_utf8(self):
        e=PrototypeEngine(PrototypeSettings(mode='demo',loopback_realtime=False,
                                            idle_timeout_s=.3,guard_s=0.))
        e.connect()
        try:
            for message in ('Hello 630m! 73','café – 73'):
                got,status=run_message(e,message)
                self.assertEqual(got,message)
                self.assertTrue(any('TX' in x for x in status))
        finally:self.assertTrue(e.disconnect())

    def test_loopback_backend_never_keys_radio(self):
        with self.assertRaises(ValueError):
            PrototypeEngine(PrototypeSettings(mode='demo',ptt_line='RTS',ptt_port='COM1'))

    def test_loopback_streaming_chunk_safe(self):
        from receiver_dsp import CausalStreamingReceiver
        from ngfsk import frame_symbols,modulate,PREAMBLE,EOT,PAD
        audio=modulate(PREAMBLE+frame_symbols((65,66,67))+frame_symbols((EOT,PAD,PAD)))
        rx=CausalStreamingReceiver()
        out=[]
        for p in range(0,len(audio),511):out+=rx.push(audio[p:p+511])
        self.assertEqual(''.join(ev.text for ev in out if ev.kind=='DATA'),'ABC')
        self.assertTrue(any(ev.kind=='EOT' for ev in out))

    def test_ptt_released_after_tx_fault(self):
        class FaultAudio:
            def open_rx(self):pass
            def close_rx(self):pass
            def open_tx(self):pass
            def write_tx(self,audio,receiver=None):raise OSError('mock write failure')
            def close_tx(self):pass
            def close(self):pass
            def read_rx(self):time.sleep(.01);return np.empty(0),False
        ptt=MagicMock(spec=["assert_tx","release","close"])
        e=PrototypeEngine(PrototypeSettings(mode='demo',loopback_realtime=False))
        e._make_audio=lambda:FaultAudio()
        e._make_ptt=lambda:ptt
        e.connect();e.command('begin','HI')
        import queue
        observed_fault=False
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            try:kind,value=e.events.get(timeout=.2)
            except queue.Empty:continue
            if kind=='fault' and 'mock write failure' in value:
                observed_fault=True;break
        self.assertTrue(observed_fault, 'audio fault must reach operator')
        self.assertTrue(e.disconnect(timeout=5))
        ptt.assert_tx.assert_called_once()
        ptt.release.assert_called()
        ptt.close.assert_called_once()

    def test_no_unbounded_event_queue(self):
        e=PrototypeEngine(PrototypeSettings())
        self.assertEqual(e.events.maxsize,4096)
        self.assertEqual(e.commands.maxsize,256)

    def test_config_validation(self):
        with self.assertRaises(ValueError):
            PrototypeEngine(PrototypeSettings(idle_timeout_s=0))
        with self.assertRaises(ValueError):
            PrototypeEngine(PrototypeSettings(mode='invalid'))
        with self.assertRaises(ValueError):
            PrototypeEngine(PrototypeSettings(guard_s=-.1))

class TestHardwareAdapters(unittest.TestCase):
    def test_ptt_serial_configured_inactive_before_open(self):
        import sys,types
        from unittest.mock import patch
        from prototype_io import SerialLinePTT
        port=MagicMock()
        fake=types.SimpleNamespace(Serial=lambda **kwargs:port)
        with patch.dict(sys.modules,{'serial':fake}):
            obj=SerialLinePTT('/dev/fake',line='RTS',active_high=True)
            self.assertEqual(port.rts,False)
            self.assertEqual(port.dtr,False)
            port.open.assert_called_once()
            obj.assert_tx();self.assertEqual(port.rts,True)
            obj.release();self.assertEqual(port.rts,False)
            obj.close();port.close.assert_called_once()

    def test_hardware_rx_path_with_synthetic_recording(self):
        import queue
        from ngfsk import modulate,PREAMBLE,frame_symbols,EOT,PAD
        message='Radio RX simulated'
        data=message.encode('utf-8')
        values=[]
        for i in range(0,len(data),3):
            x=list(data[i:i+3]);x.extend([PAD]*(3-len(x)));values+=list(frame_symbols(x))
        values+=list(frame_symbols((EOT,PAD,PAD)))
        recording=modulate(PREAMBLE+tuple(values))
        class RecordingAudio:
            def __init__(self):self.pos=0
            def open_rx(self):pass
            def close_rx(self):pass
            def open_tx(self):raise AssertionError('not transmitting')
            def write_tx(self,*_):raise AssertionError('not transmitting')
            def close_tx(self):pass
            def close(self):pass
            def read_rx(self):
                start=self.pos;self.pos+=1024
                if start>=len(recording):
                    time.sleep(.001)
                    return np.empty(0),False
                return recording[start:self.pos],False
        e=PrototypeEngine(PrototypeSettings(mode='soundcard'))
        e._make_audio=RecordingAudio
        e._make_ptt=NoPTT
        e.connect()
        out=[];eot=False
        try:
            deadline=time.monotonic()+25
            while time.monotonic()<deadline and not eot:
                try:kind,value=e.events.get(timeout=.5)
                except queue.Empty:continue
                if kind=='rx':out.append(value)
                if kind=='notice' and 'Remote EOT' in value:eot=True
                if kind=='fault':raise AssertionError(value)
        finally:e.disconnect()
        self.assertEqual(''.join(out),message)
        self.assertTrue(eot)

if __name__=="__main__":unittest.main()
