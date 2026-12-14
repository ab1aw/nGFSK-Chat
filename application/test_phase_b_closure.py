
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
"""Closure-specific, hardware-free controller and reporting regressions."""
import time,threading,unittest
from queue import Queue,Empty
from unittest.mock import MagicMock
import numpy as np
from prototype_engine import PrototypeEngine,PrototypeSettings
from test_qdx_integration import FastQDXAudio,events_until
from e1_monitor import FrameMonitor
from e1_receiver import E1StreamingReceiver
from test_e1_phase3 import make_audio

class ClosureTests(unittest.TestCase):
    def test_snr_model_never_claims_unverified_operational_validity(self):
        rng=np.random.default_rng(8700000);x=make_audio('Model é€😀')*.02
        x=np.r_[x,np.zeros(4096)]+rng.normal(0,.006,len(x)+4096)
        rx=E1StreamingReceiver();rx.push(x);a=[r for r in rx.pop_diagnostics() if r['accepted']]
        self.assertGreater(len(a),0)
        self.assertTrue(any(r['snr_model_available'] for r in a))
        for r in a:
            self.assertFalse(r['snr_valid']);self.assertIsNone(r['snr2500_db']);self.assertIsNone(r['snr_inband_db'])
            self.assertEqual(r['snr_model_applicability'],'unverified_audio_channel')
        s=FrameMonitor().observe(a);self.assertFalse(s['snr_valid']);self.assertIsNone(s['snr2500_db'])
    def test_rx_event_overload_is_explicit_and_bounded(self):
        e=PrototypeEngine(PrototypeSettings());e.events=Queue(maxsize=4)
        for n in range(4):e._report('rx',str(n))
        e._report('rx','overflow text');e._report('state','RX')
        self.assertTrue(e.stopping.is_set());self.assertTrue(e._fault_latched)
        self.assertTrue(e._event_overload_latched);self.assertEqual(e.events.qsize(),4)
        items=[e.events.get_nowait() for _ in range(4)]
        self.assertEqual([k for k,v in items].count('fault'),1)
        self.assertIn('delivery incomplete',items[-1][1])
        self.assertFalse(any(k=='state' for k,v in items))
    def _engine(self):
        e=PrototypeEngine(PrototypeSettings(mode='qdx',ptt_line='CAT',ptt_port='VIRTUAL',input_device=1,output_device=2,guard_s=0))
        audio=FastQDXAudio();radio=MagicMock(spec=['assert_tx','release','close','check_health','firmware','frequency_hz','cat_timeout_s']);radio.firmware='1_10';radio.frequency_hz=474000;radio.cat_timeout_s=12
        e._make_audio=lambda:audio;e._make_ptt=lambda:radio
        return e,audio,radio
    def test_full_queue_prevents_pending_tx_keying(self):
        e,audio,radio=self._engine();entered=threading.Event();unblock=threading.Event()
        def read():entered.set();unblock.wait(3);return np.empty(0),False
        audio.read_rx=read;e.connect()
        try:
            events_until(e,lambda item,_:item==('state','RX'));self.assertTrue(entered.wait(2))
            e.command('begin','must not key');e.events=Queue(maxsize=4)
            for n in range(4):e._report('rx',str(n))
            e._report('rx','overflow');unblock.set();e.thread.join(4)
            self.assertFalse(e.thread.is_alive());radio.assert_tx.assert_not_called();radio.release.assert_called();radio.close.assert_called()
            self.assertTrue(e._fault_latched)
        finally:unblock.set();self.assertTrue(e.disconnect())
    def test_overload_while_tx_releases_mock_radio_without_next_write(self):
        e,audio,radio=self._engine();entered=threading.Event();unblock=threading.Event()
        def write(samples,receiver=None):audio.frames.append(np.array(samples));entered.set();unblock.wait(3);return []
        audio.write_tx=write;e.connect()
        try:
            events_until(e,lambda item,_:item==('state','RX'));e.command('begin','Test 73');self.assertTrue(entered.wait(3))
            e.events=Queue(maxsize=4)
            for n in range(4):e._report('rx',str(n))
            e._report('rx','overflow');unblock.set();e.thread.join(4)
            self.assertFalse(e.thread.is_alive());radio.assert_tx.assert_called_once();radio.release.assert_called();radio.close.assert_called();self.assertEqual(len(audio.frames),1)
            self.assertTrue(e._fault_latched);self.assertFalse(e._tx_active)
        finally:unblock.set();self.assertTrue(e.disconnect())
    def test_command_backpressure_rejects_extra_without_growth(self):
        e,audio,radio=self._engine();entered=threading.Event();unblock=threading.Event()
        def read():entered.set();unblock.wait(3);return np.empty(0),False
        audio.read_rx=read;e.connect()
        try:
            events_until(e,lambda item,_:item==('state','RX'));self.assertTrue(entered.wait(2))
            for _ in range(e.commands.maxsize):e.command('radio_status')
            with self.assertRaises(BufferError):e.command('begin','excess')
            self.assertEqual(e.commands.qsize(),e.commands.maxsize)
            e.stopping.set();unblock.set();e.thread.join(4);radio.assert_tx.assert_not_called();radio.release.assert_called()
        finally:unblock.set();self.assertTrue(e.disconnect())
if __name__=='__main__':unittest.main()
