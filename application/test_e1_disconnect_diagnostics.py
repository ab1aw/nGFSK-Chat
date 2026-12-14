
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
"""Regression tests for the instrumented GUI's asynchronous Disconnect path.

Uses fake audio/CAT hardware: NO physical radio or RF activity.
"""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from prototype_engine import PrototypeEngine, PrototypeSettings
from test_qdx_integration import FastQDXAudio, events_until


class InstrumentedDisconnectRegression(unittest.TestCase):
    def make_engine(self, directory):
        settings=PrototypeSettings(mode='qdx',ptt_line='CAT',ptt_port='COM5',
            input_device=1,output_device=4,dial_frequency_hz=474000,
            diagnostics_dir=str(directory))
        engine=PrototypeEngine(settings)
        radio=MagicMock(spec=['assert_tx','release','close','check_health',
            'firmware','frequency_hz','cat_timeout_s'])
        radio.firmware='1_10'
        radio.frequency_hz=474000
        radio.cat_timeout_s=120
        engine._make_ptt=lambda:radio
        engine._make_audio=lambda:FastQDXAudio()
        return engine,radio

    def test_gui_disconnect_is_clean_and_terminal_events_are_logged(self):
        with tempfile.TemporaryDirectory() as tmp:
            e,radio=self.make_engine(Path(tmp))
            e.connect()
            events_until(e,lambda ev,_:ev==('state','RX'))
            self.assertTrue(e.disconnect(timeout=5))
            self.assertFalse(e.thread.is_alive())
            self.assertFalse(e._fault_latched)
            self.assertIsNone(e._diagnostics)
            logs=list(Path(tmp).glob('*/receiver_frames.jsonl'))
            self.assertEqual(len(logs),1)
            events=[json.loads(line) for line in logs[0].read_text(encoding='utf8').splitlines()]
            self.assertEqual(events[-1]['kind'],'session_end')
            self.assertIn({'kind':'status','value':'Disconnected'},
                [{'kind':x['kind'],'value':x['value']} for x in events])
            self.assertIn({'kind':'state','value':'DISCONNECTED'},
                [{'kind':x['kind'],'value':x['value']} for x in events])
            radio.release.assert_called()
            self.assertTrue(e.disconnect(timeout=5),'Repeated disconnect must be harmless')

    def test_diagnostics_close_failure_does_not_reenter_logger(self):
        with tempfile.TemporaryDirectory() as tmp:
            e,_=self.make_engine(Path(tmp))
            e.connect()
            events_until(e,lambda ev,_:ev==('state','RX'))
            original_close=e._diagnostics.close
            def failing_close():
                original_close()
                raise OSError('injected close failure')
            e._diagnostics.close=failing_close
            self.assertTrue(e.disconnect(timeout=5))
            self.assertFalse(e.thread.is_alive())
            self.assertIsNone(e._diagnostics)
            events=[]
            while not e.events.empty():events.append(e.events.get_nowait())
            self.assertTrue(any(k=='fault' and 'Diagnostic file close:' in str(v) for k,v in events))

if __name__=='__main__':unittest.main()
