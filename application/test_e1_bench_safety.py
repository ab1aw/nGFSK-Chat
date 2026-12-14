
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
"""Bench authorization tests are mock-only; never open real audio or CAT."""
import unittest,time
from unittest.mock import MagicMock
from prototype_engine import PrototypeEngine,PrototypeSettings,OperatorReject
from e1_bench_authorization import BenchPermit,permit_is_valid

class BenchGateTests(unittest.TestCase):
    def settings(self,permit=None,mode='qdx'):
        return PrototypeSettings(mode=mode,ptt_line='CAT' if mode=='qdx' else 'Off',
          ptt_port='FAKE',input_device=1,output_device=2,bench_permit=permit)
    def test_ordinary_qdx_operator_transmit_is_enabled(self):
        e=PrototypeEngine(self.settings())
        e._audio=MagicMock(); e._ptt=MagicMock(spec=["assert_tx","release","check_health"])
        from streaming import StreamingTransmitter
        e._start_tx('test')
        e._ptt.assert_tx.assert_called_once()
        e._audio.open_tx.assert_called_once()
    def test_normal_qdx_ptt_diagnostic_available(self):
        e=PrototypeEngine(self.settings())
        e._ptt=MagicMock()
        e._process_command('test_ptt','')
        e._ptt.test_ptt.assert_called_once()
    def test_soundcard_hardware_cannot_be_armed(self):
        p=BenchPermit(time.monotonic()+60)
        with self.assertRaises(ValueError):PrototypeEngine(self.settings(p,mode='soundcard'))
    def test_expired_permit_rejected(self):
        self.assertFalse(permit_is_valid(BenchPermit(time.monotonic()-1)))
    def test_invalid_limits_rejected(self):
        self.assertFalse(permit_is_valid(BenchPermit(time.monotonic()+60, max_tx_s=35)))
    def test_one_message_cap_and_append_blocked(self):
        p=BenchPermit(time.monotonic()+60,max_payload_bytes=5)
        e=PrototypeEngine(self.settings(p));e._audio=MagicMock();e._ptt=MagicMock(spec=["assert_tx","test_ptt","release"])
        with self.assertRaises(OperatorReject):e._start_tx('too long!')
        e._ptt.assert_tx.assert_not_called()
        with self.assertRaises(OperatorReject):e._process_command('append','test')
    def test_no_ordinary_gui_permit(self):
        self.assertIsNone(self.settings().bench_permit)
if __name__=='__main__':unittest.main()

class BenchControllerMockIntegration(unittest.TestCase):
    def test_explicit_permit_allows_one_mock_qdx_message_and_dekeys(self):
        from test_qdx_integration import FastQDXAudio, events_until
        permit=BenchPermit(time.monotonic()+60,max_tx_s=25.,max_payload_bytes=72)
        settings=PrototypeSettings(mode='qdx',ptt_line='CAT',ptt_port='FAKE',
            input_device=1,output_device=2,guard_s=0.,idle_timeout_s=.1,bench_permit=permit)
        engine=PrototypeEngine(settings)
        radio=MagicMock(spec=['assert_tx','release','close','check_health',
            'set_frequency','read_frequency','firmware','frequency_hz','cat_timeout_s'])
        radio.firmware='1_10'; radio.frequency_hz=474000;radio.cat_timeout_s=120
        audio=FastQDXAudio();engine._make_ptt=lambda:radio;engine._make_audio=lambda:audio
        engine.connect()
        try:
            events_until(engine,lambda ev,_:ev==('state','RX'))
            engine.command('begin','Bench test 73')
            engine.command('end')
            events_until(engine,lambda ev,_:ev==('status','RX — ready'),seconds=12)
            self.assertTrue(audio.frames)
            radio.assert_tx.assert_called_once()
            radio.release.assert_called()
            engine.command('begin','second')
            e=events_until(engine,lambda ev,_:ev[0]=='rejected')
            self.assertIn('single-use',str(e[-1]))
        finally:
            self.assertTrue(engine.disconnect())
