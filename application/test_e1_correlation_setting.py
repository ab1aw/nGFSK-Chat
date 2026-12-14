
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
"""Regression: GUI correlation setting reaches every live E1 RX instance."""
import math
import os
import tempfile
import time
import unittest
from pathlib import Path
from prototype_engine import PrototypeEngine, PrototypeSettings

class CorrelationConfigurationTests(unittest.TestCase):
    def test_default_and_override(self):
        self.assertEqual(PrototypeSettings().correlation_threshold, .82)
        eng=PrototypeEngine(PrototypeSettings(correlation_threshold=.75))
        self.assertEqual(eng._receiver.acquire_threshold,.75)
        self.assertFalse(eng.settings.correlation_threshold == .82)
    def test_reject_unsafe_or_nonfinite_values(self):
        for threshold in (-1, 0, .64, .96, 1.1, float('nan'),float('inf')):
            with self.subTest(threshold=threshold):
                with self.assertRaises(ValueError):
                    PrototypeEngine(PrototypeSettings(correlation_threshold=threshold))
        for threshold in (.65,.75,.82,.95):
            PrototypeEngine(PrototypeSettings(correlation_threshold=threshold))
    def test_threshold_persists_on_receiver_reinstantiation(self):
        e=PrototypeEngine(PrototypeSettings(correlation_threshold=.75))
        from e1_receiver import E1StreamingReceiver
        # All receiver constructors must specify settings.correlation_threshold.
        src=Path(__file__).with_name('prototype_engine.py').read_text(encoding='utf-8')
        self.assertEqual(src.count('E1StreamingReceiver('),3)
        self.assertEqual(src.count('acquire_threshold=self.settings.correlation_threshold'),3)

@unittest.skipUnless(os.environ.get('DISPLAY') or os.name=='nt', 'Tk display required')
class CorrelationGUITests(unittest.TestCase):
    def test_gui_save_load_and_simulated_engine_threshold(self):
        import terminal
        original=terminal.PROFILE
        with tempfile.TemporaryDirectory() as temp:
            terminal.PROFILE=Path(temp)/'profile.json'
            gui=None;other=None
            try:
                gui=terminal.Terminal('sim')
                gui.update()
                self.assertEqual(gui.correlation_threshold.get(),'0.82')
                self.assertIn('Setup',gui.tabs.tab(1,'text'))
                self.assertEqual(str(gui.correlation_entry['state']),'normal')
                gui.correlation_threshold.set('0.75')
                gui._connect()
                deadline=time.monotonic()+6
                while time.monotonic()<deadline and gui.oper_state!='RX':
                    gui.update();time.sleep(.02)
                self.assertEqual(gui.oper_state,'RX')
                self.assertEqual(gui.engine._receiver.acquire_threshold,.75)
                self.assertEqual(gui.sim_peer._receiver.acquire_threshold,.75)
                self.assertEqual(str(gui.correlation_entry['state']),'disabled')
                self.assertEqual(__import__('json').loads(terminal.PROFILE.read_text())['correlation_threshold'],'0.75')
                # Check startup event was emitted through the app, not just stored.
                self.assertIn('E1 sync setting: 0.750',gui.log.get('1.0','end'))
                self.assertIn('complex correlation gate 0.590',gui.log.get('1.0','end'))
                gui._close();gui=None
                other=terminal.Terminal('demo');other.update()
                self.assertEqual(other.correlation_threshold.get(),'0.75')
            finally:
                if gui:gui._close()
                if other:other._close()
                terminal.PROFILE=original

if __name__=='__main__':unittest.main()
