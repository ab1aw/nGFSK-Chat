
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
"""QDX-M firmware 1.10 CAT simulator and 48kHz audio-adapter tests.

Does NOT exercise a physical transceiver or prove preservation of Gaussian RF.
"""
import unittest, time
import numpy as np
from qdxm import QDXCAT, CATError, QDXAudio, StatefulResampler, FACTOR
from prototype_engine import PrototypeEngine, PrototypeSettings

class FakeSerial:
    def __init__(self, *, port, **kwargs):
        self.port=port;self.closed=False;self.rx=bytearray();self.commands=[]
        self.frequency=474000;self.mode=2;self.tx=0;self.vox=0
        self.watchdog_enabled=1;self.watchdog_seconds=12
        self.fail_tx=False;self.fail_dekey=False;self.fail_frequency=False
        self.fr=0;self.ft=0;self.sp=0;self.rit=0
    def reset_input_buffer(self):self.rx.clear()
    def flush(self):pass
    def write(self, data):
        assert b'\r' not in data and b'\n' not in data
        cmd=data.decode('ascii');self.commands.append(cmd)
        answer=None
        if cmd=='RX;':
            if not self.fail_dekey:self.tx=0
        elif cmd=='TX;':
            if not self.fail_tx:self.tx=1
        elif cmd=='TQ;':answer=f'TQ{self.tx};'
        elif cmd=='VN;':answer='VN1_10;'
        elif cmd=='MD;':answer=f'MD{self.mode};'
        elif cmd=='MD2;':self.mode=2
        elif cmd=='Q3;':answer=f'Q3{self.vox};'
        elif cmd=='QB;':answer=f'QB{self.watchdog_enabled};'
        elif cmd=='QC;':answer=f'QC{self.watchdog_seconds};'
        elif cmd in ('FR;','FT;','SP;','RT;'):
            name=cmd[:2];answer=f'{name}{getattr(self,{"FR":"fr","FT":"ft","SP":"sp","RT":"rit"}[name])};'
        elif cmd in ('FR0;','FT0;','SP0;'):
            self.fr=0;self.ft=0;self.sp=0
        elif cmd=='FA;':answer=f'FA{self.frequency:011d};'
        elif cmd.startswith('FA') and cmd.endswith(';'):
            if not self.fail_frequency:self.frequency=int(cmd[2:-1])
        else:answer='?;'
        if answer:self.rx.extend(answer.encode())
    def read(self, n):
        if not self.rx:return b''
        data=bytes(self.rx[:n]);del self.rx[:n];return data
    def close(self):self.closed=True

class TestQDXCAT(unittest.TestCase):
    def make(self):
        devices=[]
        def factory(**kwargs):
            v=FakeSerial(**kwargs);devices.append(v);return v
        cat=QDXCAT('COM19',serial_factory=factory)
        return cat,devices[0]

    def test_connect_verifies_firmware_usb_vox_watchdog(self):
        cat,s=self.make()
        self.assertEqual(cat.firmware,'1_10')
        self.assertEqual(cat.frequency_hz,474000)
        self.assertEqual(s.commands[:2],['RX;','TQ;'])
        self.assertTrue(all(cmd.endswith(';') for cmd in s.commands))
        cat.close();self.assertTrue(s.closed)

    def test_frequency_roundtrip_and_bounds(self):
        cat,s=self.make()
        self.assertEqual(cat.set_frequency(475000),475000)
        self.assertIn('FA00000475000;',s.commands)
        for x in (470000,478000,479000,600000):
            with self.assertRaises(ValueError):cat.set_frequency(x)
        cat.close()

    def test_ptt_and_readback(self):
        cat,s=self.make()
        cat.assert_tx();self.assertEqual(s.tx,1)
        self.assertIn('TX;',s.commands)
        cat.check_health()
        cat.release();self.assertEqual(s.tx,0)
        cat.close()

    def test_failed_transmit_confirmation_does_not_leave_tx(self):
        cat,s=self.make();s.fail_tx=True
        with self.assertRaises(CATError):cat.assert_tx()
        self.assertEqual(s.tx,0)
        cat.close()

    def test_frequency_check_blocks_tx_on_unexpected_radio_change(self):
        cat,s=self.make();s.frequency=475000
        with self.assertRaises(CATError):cat.assert_tx()
        self.assertNotIn('TX;',s.commands)
        cat.close()

    def test_watchdog_heartbeat(self):
        cat,s=self.make();cat.cat_timeout_s=3
        cat.assert_tx();count=s.commands.count('TQ;')
        time.sleep(1.2)
        self.assertGreater(s.commands.count('TQ;'),count)
        cat.release();cat.close()

    def test_settings_require_cat_and_explicit_devices(self):
        with self.assertRaises(ValueError):
            PrototypeEngine(PrototypeSettings(mode='qdx'))
        with self.assertRaises(ValueError):
            PrototypeEngine(PrototypeSettings(mode='qdx',ptt_line='CAT'))

class FakeAudioStream:
    def __init__(self,**kwargs):
        self.kwargs=kwargs;self.written=[];self.closed=False
    def start(self):pass
    def write(self,x):self.written.append(np.array(x,copy=True))
    def read(self,n):return np.zeros((n,1),dtype=np.float32),False
    def stop(self):pass
    def close(self):self.closed=True
class FakeSD:
    def __init__(self):self.streams=[]
    def InputStream(self,**kwargs):
        s=FakeAudioStream(**kwargs);self.streams.append(s);return s
    def OutputStream(self,**kwargs):
        s=FakeAudioStream(**kwargs);self.streams.append(s);return s

class TestQDXAudio(unittest.TestCase):
    def test_sample_count_and_chunk_invariance(self):
        rng=np.random.default_rng(9)
        samples=rng.normal(0,.1,4096)
        a=StatefulResampler();b=StatefulResampler()
        one=a.upsample(samples)
        parts=[b.upsample(samples[:215]),b.upsample(samples[215:1902]),b.upsample(samples[1902:])]
        np.testing.assert_allclose(one,np.concatenate(parts),rtol=0,atol=1e-7)
        self.assertEqual(len(one),4096*6)
        received=a.downsample(one)
        self.assertEqual(len(received),4096)
        c=StatefulResampler()
        received_chunks=[c.downsample(one[:23]),c.downsample(one[23:723]),c.downsample(one[723:])]
        np.testing.assert_allclose(received,np.concatenate(received_chunks),rtol=0,atol=1e-9)

    def test_audio_opens_48k_and_drains(self):
        sd=FakeSD();a=QDXAudio(3,4,sd_module=sd)
        a.open_rx();data,overflow=a.read_rx()
        self.assertFalse(overflow);self.assertEqual(len(data),1024)
        a.close_rx();a.open_tx()
        a.write_tx(np.sin(np.arange(256)/7))
        self.assertEqual(sd.streams[-1].kwargs['samplerate'],48000)
        self.assertEqual(len(sd.streams[-1].written[0]),1536)
        a.close_tx();self.assertTrue(sd.streams[-1].closed)

if __name__=='__main__':unittest.main()
