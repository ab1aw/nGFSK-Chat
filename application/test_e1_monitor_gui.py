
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
import os,time,unittest
from unittest.mock import patch
@unittest.skipUnless(os.environ.get('DISPLAY') or os.name=='nt','requires GUI display')
class MonitorGUITests(unittest.TestCase):
    def setUp(self):
        from terminal import Terminal
        self.gui=Terminal('demo')
        self.gui.update()
    def tearDown(self):
        self.gui._close()
    def test_third_tab_and_version(self):
        self.assertEqual(len(self.gui.tabs.tabs()),3)
        self.assertIn('Receiver Monitor',self.gui.tabs.tab(2,'text'))
        self.assertIn('0.2.0',self.gui.title())
        self.assertIn('0.2.0',self.gui.tabs.nametowidget(self.gui.tabs.tabs()[0]).winfo_toplevel().title())
    def test_monitor_event_fields_and_staleness(self):
        self.gui._monitor_audio({'rms':.0877,'dbfs':-21.14,'peak':.1718,'clipped':0})
        self.assertEqual(self.gui.monitor_fields['rms'].get(),'0.0877')
        self.gui._monitor_frame({'data':21,'eot':1,'decoder_rejected':7,'other_rejected':20,
            'erasures':2,'correlation':.9421,'cfo_hz':-3.2,'last_frame_at':time.monotonic()})
        self.assertEqual(self.gui.monitor_fields['valid_data'].get(),'21')
        self.assertEqual(self.gui.monitor_fields['rejected'].get(),'7')
        self.assertEqual(self.gui.monitor_fields['eot'].get(),'1')
        self.assertEqual(self.gui.monitor_fields['correlation'].get(),'0.9421')
        self.gui.oper_state='DISCONNECTED'
        self.gui._monitor_staleness()
        self.assertEqual(self.gui.monitor_fields['rms'].get(),'—')
        self.assertEqual(self.gui.monitor_fields['valid_data'].get(),'21')
    def test_monitor_resets_new_connection(self):
        self.gui.monitor_fields['valid_data'].set('20')
        self.gui._monitor_reset()
        self.assertEqual(self.gui.monitor_fields['valid_data'].get(),'0')

if __name__=='__main__':unittest.main()
