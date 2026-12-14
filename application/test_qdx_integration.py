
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
"""QDX controller integration checks without attaching a real transmitter."""
import time, unittest
from unittest.mock import MagicMock
import numpy as np
from prototype_engine import PrototypeEngine, PrototypeSettings
from qdxm import CATError


def events_until(engine, predicate, seconds=12):
    output=[]
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        try:item=engine.events.get(timeout=.25)
        except Exception:continue
        output.append(item)
        if predicate(item,output):return output
    raise AssertionError('timed out: '+repr(output[-8:]))


class FastQDXAudio:
    def __init__(self):
        self.rx=False;self.tx=False;self.frames=[]
    def open_rx(self):self.rx=True
    def read_rx(self):time.sleep(.005);return np.empty(0),False
    def close_rx(self):self.rx=False
    def open_tx(self):self.tx=True
    def write_tx(self,audio,receiver=None):
        self.frames.append(np.asarray(audio).copy());return []
    def close_tx(self):self.tx=False
    def close(self):self.close_tx();self.close_rx()


class TestQDXIntegration(unittest.TestCase):
    def settings(self):
        return PrototypeSettings(mode='qdx',ptt_line='CAT',ptt_port='COM19',
                  input_device=1,output_device=2,idle_timeout_s=.1,guard_s=0)

    def test_qdx_transmission_ptt_order_and_cat_diagnostics(self):
        e=PrototypeEngine(self.settings())
        radio=MagicMock(spec=['assert_tx','release','close','check_health',
                 'set_frequency','read_frequency','firmware','frequency_hz','cat_timeout_s'])
        radio.firmware='1_10';radio.frequency_hz=474000;radio.cat_timeout_s=12
        radio.read_frequency.return_value=474000
        radio.set_frequency.return_value=475000
        audio=FastQDXAudio()
        order=[]
        radio.assert_tx.side_effect=lambda:order.append('TX')
        radio.release.side_effect=lambda:order.append('RX')
        e._make_ptt=lambda:radio
        e._make_audio=lambda:audio
        e.connect()
        try:
            events_until(e,lambda event,_:event==('status','RX — ready (qdx); E1-UTF8 0.2.0'))
            e.command('radio_status')
            events_until(e,lambda ev,_:ev[0]=='radio')
            e.command('set_frequency','475000')
            events_until(e,lambda ev,_:ev[0]=='radio' and ev[1]['frequency']==475000)
            e.command('begin','QDX TEST');e.command('end')
            events_until(e,lambda ev,_:ev==('status','RX — ready'))
            self.assertTrue(audio.frames)
            self.assertEqual(order[0],'TX')
            self.assertIn('RX',order)
            radio.assert_tx.assert_called_once()
            radio.check_health.assert_called()
        finally:self.assertTrue(e.disconnect())

    def test_qdx_audio_failure_requests_dekey(self):
        e=PrototypeEngine(self.settings())
        radio=MagicMock(spec=['assert_tx','release','close','check_health','firmware',
                              'frequency_hz','cat_timeout_s'])
        radio.firmware='1_10';radio.frequency_hz=474000;radio.cat_timeout_s=12
        audio=FastQDXAudio()
        def fail(*args):raise OSError('simulated PortAudio failure')
        audio.write_tx=fail
        e._make_ptt=lambda:radio
        e._make_audio=lambda:audio
        e.connect()
        try:
            events_until(e,lambda ev,_:ev[0]=='status' and 'ready' in ev[1])
            e.command('begin','TEST')
            events_until(e,lambda ev,_:ev[0]=='fault' and 'simulated PortAudio' in ev[1])
        finally:
            self.assertTrue(e.disconnect())
        radio.assert_tx.assert_called()
        radio.release.assert_called()

    def test_qdx_health_failure_stops_transmission(self):
        e=PrototypeEngine(self.settings())
        radio=MagicMock(spec=['assert_tx','release','close','check_health',
                  'firmware','frequency_hz','cat_timeout_s'])
        radio.firmware='1_10';radio.frequency_hz=474000;radio.cat_timeout_s=12
        radio.check_health.side_effect=CATError('missing heartbeat')
        audio=FastQDXAudio()
        e._make_ptt=lambda:radio;e._make_audio=lambda:audio
        e.connect()
        try:
            events_until(e,lambda ev,_:ev[0]=='status' and 'ready' in ev[1])
            e.command('begin','TEST')
            events_until(e,lambda ev,_:ev[0]=='fault' and 'missing heartbeat' in ev[1])
        finally:self.assertTrue(e.disconnect())
        radio.release.assert_called()

if __name__=='__main__':unittest.main()
