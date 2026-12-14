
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
import tempfile,unittest,wave,json
from pathlib import Path
import numpy as np
from e1_diagnostics import DiagnosticSession
from e1_receiver import E1StreamingReceiver
from qdxm import QDXAudio

class DiagnosticTests(unittest.TestCase):
    def test_raw_audio_wav_frame_and_level_logs(self):
        with tempfile.TemporaryDirectory() as temp:
            d=DiagnosticSession(temp,port='COM5',input_device=1,dial_hz=474000)
            a=np.linspace(-.75,.75,6144,dtype=np.float32)
            d.raw_rx(a,False)
            d.frame({'accepted':True,'kind':'DATA','payload_hex':'414243','correlation':.91})
            out=d.directory
            d.close()
            with wave.open(str(out/'qdx_rx_raw_48000.wav'),'rb') as w:
                self.assertEqual((w.getnchannels(),w.getframerate(),w.getnframes()),(1,48000,6144))
                self.assertEqual(np.frombuffer(w.readframes(6144),'<i2')[0],int(a[0]*32767))
            records=[json.loads(x) for x in (out/'receiver_frames.jsonl').read_text().splitlines()]
            self.assertEqual([x['kind'] for x in records],['session_start','audio_block','frame_candidate','session_end'])
            self.assertEqual(records[1]['value']['samples'],6144)
    def test_frame_diagnostics_pop_is_destructive(self):
        r=E1StreamingReceiver();r._diagnostic_frames.append({'accepted':False})
        self.assertEqual(r.pop_diagnostics(),[{'accepted':False}])
        self.assertEqual(r.pop_diagnostics(),[])

if __name__=='__main__':unittest.main()
