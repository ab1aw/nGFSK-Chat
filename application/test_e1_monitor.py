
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
"""Monitor-only tests: read-only telemetry with zero impact on E1 wire format."""
import math
import unittest
import numpy as np
from e1_monitor import AudioLevelMonitor,FrameMonitor
from app_version import VERSION, WINDOW_TITLE

class MonitorTests(unittest.TestCase):
    def test_rolling_audio_and_decimation(self):
        now=[0.]
        mon=AudioLevelMonitor(rate=100,window_s=.5,update_s=.25,clock=lambda:now[0])
        a=np.ones(25,dtype=np.float32)*.25
        v=mon.push(a)
        self.assertAlmostEqual(v['rms'],.25)
        self.assertAlmostEqual(v['dbfs'],20*math.log10(.25))
        self.assertEqual(v['samples'],25)
        self.assertIsNone(mon.push(a))
        now[0]=.25
        v=mon.push(np.ones(25,dtype=np.float32)*.5)
        self.assertEqual(v['samples'],50)
        self.assertAlmostEqual(v['rms'],math.sqrt((25*.25**2+25*.5**2)/50))
        self.assertEqual(v['clipped'],0)
        now[0]=.5
        v=mon.push(np.ones(50,dtype=np.float32))
        self.assertEqual(v['samples'],50)
        self.assertEqual(v['clipped'],50)
        self.assertAlmostEqual(v['peak'],1.)
    def test_empty_and_zero_audio(self):
        mon=AudioLevelMonitor(rate=100)
        self.assertIsNone(mon.push([]))
        self.assertIsNone(mon.push([]))
        self.assertIsNone(mon.push([0,0,0])['dbfs'])
    def test_frame_candidate_classification(self):
        m=FrameMonitor()
        items=[{'accepted':False,'reason':'low_energy'},
               {'accepted':False,'reason':'no_valid_rs_crc_candidate'},
               {'accepted':True,'kind':'DATA','correlation':.947,'cfo_hz':-3.2},
               {'accepted':True,'kind':'IDLE','correlation':.943,'cfo_hz':-2.1},
               {'accepted':True,'kind':'EOT','correlation':.956,'cfo_hz':-2.5}]
        s=m.observe(items,clock=lambda:123.)
        self.assertEqual((s['data'],s['eot'],s['decoder_rejected'],s['other_rejected']), (1,1,1,1))
        self.assertAlmostEqual(s['correlation'],.956)
        self.assertEqual(s['last_frame_at'],123.)
        self.assertEqual(m.loss()['erasures'],1)
    def test_version(self):
        self.assertEqual(VERSION,'0.2.0')
        self.assertIn('0.2.0',WINDOW_TITLE)

if __name__=='__main__':unittest.main()
