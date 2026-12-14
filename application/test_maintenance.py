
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
"""Maintenance and no-hardware full-system acceptance tests."""
import time,unittest,threading
from queue import Empty
from unittest.mock import MagicMock
import numpy as np
from prototype_engine import PrototypeEngine,PrototypeSettings
from qdx_sim import SimBus,make_sim_factories
from qdxm import CATError, QDXCAT, RF_GUARD_HZ


def wait_event(engine,match,timeout=12):
    end=time.monotonic()+timeout
    seen=[]
    while time.monotonic()<end:
        try:ev=engine.events.get(timeout=.15)
        except Empty:continue
        seen.append(ev)
        if match(ev):return ev,seen
    raise AssertionError('event timeout: '+repr(seen[-15:]))

class MaintenanceCATTests(unittest.TestCase):
    def make_cat(self):
        bus=SimBus(realtime=False)
        radio,_=bus.endpoint('A')
        cat=QDXCAT('VIRTUAL',serial_factory=lambda **k:radio)
        return cat,radio

    def test_vfo_split_rit_checked_before_tx(self):
        cat,radio=self.make_cat()
        self.assertIn('FR0;',radio.commands)
        self.assertIn('FT0;',radio.commands)
        self.assertIn('SP0;',radio.commands)
        for field in ('fr','ft','sp','rit'):
            setattr(radio,field,1)
            with self.assertRaises(CATError):cat.assert_tx()
            self.assertFalse(radio.tx)
            setattr(radio,field,0)
        cat.close()

    def test_ptt_diagnostic_really_keys_and_dekeys(self):
        cat,radio=self.make_cat()
        self.assertTrue(cat.test_ptt(duration=.05))
        self.assertIn('TX;',radio.commands)
        self.assertGreaterEqual(radio.commands.count('RX;'),2)
        self.assertIn('TQ;',radio.commands)
        self.assertFalse(radio.tx)
        cat.close()

    def test_ptt_test_failure_attempts_release(self):
        cat,radio=self.make_cat();radio.fail_tx=True
        with self.assertRaises(CATError):cat.test_ptt(.05)
        self.assertEqual(radio.commands[-2:],['RX;','TQ;'])
        cat.close()

    def test_dekey_failure_never_reports_success(self):
        cat,radio=self.make_cat();cat.assert_tx();radio.fail_rx=True
        with self.assertRaises(CATError):cat.release()
        self.assertTrue(radio.tx)
        radio.fail_rx=False;cat.close()

    def test_guard_band_margin(self):
        self.assertEqual(RF_GUARD_HZ,100)
        with self.assertRaises(ValueError):QDXCAT._check_frequency(477400)
        self.assertEqual(QDXCAT._check_frequency(477300),477300)

class MaintenanceControllerTests(unittest.TestCase):
    def make_engine(self,queue_limit=512):
        s=PrototypeSettings(mode='demo',loopback_realtime=False,
                            guard_s=0,queue_limit=queue_limit)
        e=PrototypeEngine(s);e.connect()
        wait_event(e,lambda ev:ev[0]=='state' and ev[1]=='RX',3)
        return e

    def test_locked_rx_start_rejection_keeps_worker_alive(self):
        e=self.make_engine()
        try:
            e._controller.receive_detected();e._controller.receiver_locked()
            rid=e.command('begin','PRESERVE TEXT')
            ev,_=wait_event(e,lambda x:x[0]=='rejected',3)
            self.assertEqual(ev[1]['id'],rid)
            self.assertEqual(ev[1]['text'],'PRESERVE TEXT')
            self.assertTrue(e.thread.is_alive())
            e._controller.receiver_complete()
            rid=e.command('begin','OK')
            wait_event(e,lambda x:x[0]=='accepted' and x[1]['id']==rid,4)
        finally:e.disconnect()

    def test_oversized_begin_rejected_before_hardware_switch(self):
        e=self.make_engine(queue_limit=8)
        try:
            rid=e.command('begin','MORE THAN EIGHT')
            result,_=wait_event(e,lambda x:x[0]=='rejected' and x[1]['id']==rid,3)
            self.assertIn('limit',result[1]['reason'])
            self.assertFalse(e._tx_active)
            self.assertTrue(e.thread.is_alive())
        finally:e.disconnect()

    def test_rejected_append_and_invalid_diagnostic_nonfatal(self):
        e=self.make_engine()
        try:
            rid=e.command('append','KEEP ME')
            item,_=wait_event(e,lambda x:x[0]=='rejected',3)
            self.assertEqual(item[1]['text'],'KEEP ME')
            rid=e.command('set_frequency','NaN')
            item,_=wait_event(e,lambda x:x[0]=='rejected' and x[1]['id']==rid,3)
            self.assertTrue(e.thread.is_alive())
        finally:e.disconnect()

    def test_queue_overflow_rejected_without_partial_acceptance(self):
        e=self.make_engine(queue_limit=8)
        try:
            rid=e.command('begin','START')
            wait_event(e,lambda x:x[0]=='accepted' and x[1]['id']==rid,3)
            rid=e.command('append','12345678901234567890')
            item,_=wait_event(e,lambda x:x[0]=='rejected' and x[1]['id']==rid,3)
            self.assertIn('full',item[1]['reason'])
            self.assertTrue(e.thread.is_alive())
        finally:e.disconnect()

class FullSystemSimulationTests(unittest.TestCase):
    def pair(self,**impairments):
        bus=SimBus(realtime=True,**impairments)
        opts=PrototypeSettings(mode='qdx_sim',ptt_line='CAT',ptt_port='VIRTUAL',
                               idle_timeout_s=.2,guard_s=0,queue_limit=512)
        engines=[]
        for name in 'AB':
            a,c=make_sim_factories(bus,name)
            engines.append(PrototypeEngine(opts,audio_factory=a,ptt_factory=c))
        for engine in engines:engine.connect()
        for engine in engines:wait_event(engine,lambda e:e==('state','RX'),4)
        return bus,*engines

    def test_two_independent_stations_full_audio_and_cat_roundtrip(self):
        bus,a,b=self.pair()
        try:
            rid=a.command('begin','SIM TEST 73')
            wait_event(a,lambda e:e[0]=='accepted' and e[1]['id']==rid,4)
            a.command('end')
            received=''
            end=time.monotonic()+12
            while time.monotonic()<end and received!='SIM TEST 73':
                try:k,v=b.events.get(timeout=.3)
                except Empty:continue
                if k=='rx':received+=v
            self.assertEqual(received,'SIM TEST 73')
            wait_event(a,lambda e:e==('state','RX'),6)
            wait_event(b,lambda e:e==('notice','Remote EOT received'),6)
            # Return message uses actual independent station B TX and station A RX.
            b.command('begin','BACK 73');b.command('end')
            got='';end=time.monotonic()+12
            while time.monotonic()<end and got!='BACK 73':
                try:k,v=a.events.get(timeout=.3)
                except Empty:continue
                if k=='rx':got+=v
            self.assertEqual(got,'BACK 73')
            radio_a,_=bus.endpoint('A');radio_b,_=bus.endpoint('B')
            self.assertIn('TX;',radio_a.commands)
            self.assertIn('TX;',radio_b.commands)
            self.assertFalse(radio_a.tx)
        finally:
            self.assertTrue(a.disconnect());self.assertTrue(b.disconnect())

    def test_simulated_ptt_and_frequency_control(self):
        bus,a,b=self.pair()
        try:
            rid=a.command('test_ptt')
            item,events=wait_event(a,lambda e:e[0]=='accepted' and e[1]['id']==rid,5)
            self.assertIn('PTT test passed',repr(events))
            radio,_=bus.endpoint('A')
            self.assertIn('TX;',radio.commands)
            self.assertFalse(radio.tx)
            rid=a.command('set_frequency','475000')
            wait_event(a,lambda e:e[0]=='accepted' and e[1]['id']==rid,5)
            self.assertEqual(radio.frequency,475000)
            rid=a.command('set_frequency','479000')
            wait_event(a,lambda e:e[0]=='rejected' and e[1]['id']==rid,5)
            self.assertTrue(a.thread.is_alive())
        finally:a.disconnect();b.disconnect()

    def test_virtual_usb_audio_write_failure_dekeys_and_latches_fault(self):
        bus,a,b=self.pair()
        try:
            bus.audio['A'].fail_write=True
            a.command('begin','FAIL')
            wait_event(a,lambda e:e[0]=='fault',6)
            a.thread.join(3)
            self.assertFalse(bus.radios['A'].tx)
            self.assertFalse(a.thread.is_alive())
        finally:a.disconnect();b.disconnect()

    def test_virtual_cat_failure_is_visible(self):
        bus,a,b=self.pair()
        try:
            bus.radios['A'].fail_serial=True
            a.command('begin','CAT FAILURE')
            wait_event(a,lambda e:e[0]=='fault',6)
            a.thread.join(3)
            self.assertFalse(a.thread.is_alive())
            # No false guarantee that physical TX was released if serial is gone.
        finally:a.disconnect();b.disconnect()

    def test_receive_overflow_is_reported_without_disconnection(self):
        bus,a,b=self.pair()
        try:
            bus.audio['A'].overflow=True
            wait_event(a,lambda e:e[0]=='notice' and 'overflow' in e[1],4)
            self.assertTrue(a.thread.is_alive())
        finally:a.disconnect();b.disconnect()

    def test_impairment_settings_are_effective(self):
        bus=SimBus(realtime=False,noise_std=.05,gain=.5,clip=.3,
                  fade_depth=.4,tone_hz=1490,drop_probability=0.,
                  frequency_offset_hz=2.,sample_clock_ppm=25,seed=2)
        radio,_=bus.endpoint('A');_,b=bus.endpoint('B');radio.tx=True
        samples=np.sin(2*np.pi*1500*np.arange(6000)/48000)
        bus.send('A',samples)
        captured,_=b.get(6144)
        self.assertLessEqual(np.max(np.abs(captured)),.300001)
        self.assertFalse(np.allclose(captured[:100],samples[:100]))

if __name__=='__main__':unittest.main()
