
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
"""Transmitter-only E1 Phase 2 qualification: does not use legacy receiver."""
import json
from pathlib import Path
import unittest
import numpy as np
from ngfsk import PAD, IDLE, EOT, FS, SPS, modulate, frame_symbols as frozen_frame_symbols
from streaming import StreamingTransmitter, E1_UNIT_SAMPLES, LEAD_SAMPLES
from e1_protocol import SYNC, frame_symbols_e1, unit_symbols_e1, crc8_e1
from prototype_engine import PrototypeEngine, PrototypeSettings, OperatorReject, E1_HARDWARE_TX_INTERLOCK

REFERENCE=Path(__file__).resolve().parent/'PHASE1_KNOWN_ANSWERS.json'

class E1TxIntegration(unittest.TestCase):
    def test_known_answers(self):
        vectors=json.loads(REFERENCE.read_text())['frames']
        for vector in vectors:
            with self.subTest(frame=vector['name']):
                vals=tuple(vector['values'])
                self.assertEqual(f'{crc8_e1(vals):02X}',vector['crc8_hex'])
                self.assertEqual(list(frame_symbols_e1(vals)),vector['data_symbols'])
                self.assertEqual(list(unit_symbols_e1(vals)),vector['unit_symbols'])

    def transmit(self,text, idle=0):
        tx=StreamingTransmitter()
        tx.type_text(text,0.)
        samples=[tx.start(0.)]
        symbols=[]
        t=len(samples[0])/FS
        while tx.queue:
            kind,w=tx.next_frame(t);samples.append(w)
            vals=tx.frame_log[-1][2]
            symbols.extend(unit_symbols_e1(vals))
            t+=E1_UNIT_SAMPLES/FS
        for _ in range(idle):
            kind,w=tx.next_frame(t);samples.append(w)
            vals=tx.frame_log[-1][2]
            symbols.extend(unit_symbols_e1(vals))
            t+=E1_UNIT_SAMPLES/FS
        tx.manual_turnaround()
        kind,w=tx.next_frame(t);samples.append(w)
        self.assertEqual(kind,'EOT')
        symbols.extend(unit_symbols_e1(tx.frame_log[-1][2]))
        return tx,np.concatenate(samples),tuple(symbols)

    def test_all_frames_sync_with_no_gaps_and_sample_exact(self):
        tx,w,syms=self.transmit('Hello 630m! é € 😀',idle=3)
        self.assertEqual(tx.state,'TURNAROUND')
        self.assertEqual(len(w),len(syms)*SPS+2*LEAD_SAMPLES)
        self.assertLess(float(np.max(np.abs(w-modulate(syms)))),2e-9)
        for start in range(0,len(syms),26):
            self.assertEqual(syms[start:start+6],SYNC)
        self.assertEqual(sum(k=='IDLE' for _,k,_ in tx.frame_log),3)
        self.assertEqual(tx.frame_log[-1][1],'EOT')

    def test_three_byte_capacity_and_padding(self):
        tx,_,syms=self.transmit('ABCDEFZ')
        self.assertEqual([k for _,k,_ in tx.frame_log],['DATA','DATA','DATA','EOT'])
        self.assertEqual(tx.frame_log[0][2],(65,66,67))
        self.assertEqual(tx.frame_log[1][2],(68,69,70))
        self.assertEqual(tx.frame_log[2][2],(90,PAD,PAD))
        self.assertEqual(syms[:26],unit_symbols_e1((65,66,67)))

    def test_eot_and_idle_control_vectors(self):
        tx,_,syms=self.transmit('A',idle=2)
        self.assertEqual(tx.frame_log[-1][2],(EOT,PAD,PAD))
        self.assertIn((IDLE,PAD,PAD),[v for _,_,v in tx.frame_log])

    def test_first_tx_sync_audio_and_schedule(self):
        tx=StreamingTransmitter();tx.type_text('ABCDEF',0)
        first=tx.start(0)
        self.assertEqual(len(first),6*SPS)
        t=len(first)/FS
        self.assertAlmostEqual(t,.192)
        k,w=tx.next_frame(t)
        self.assertEqual(k,'DATA')
        self.assertEqual(len(w),26*SPS)
        self.assertAlmostEqual(tx.frame_log[0][0],.192)
        t+=26*SPS/FS
        k,w=tx.next_frame(t)
        self.assertEqual(k,'DATA')
        self.assertEqual(len(w),26*SPS)
        self.assertAlmostEqual(tx.frame_log[1][0],1.024)
        tx.manual_turnaround()
        k,w=tx.next_frame(t+26*SPS/FS)
        self.assertEqual(k,'EOT')
        self.assertEqual(len(w),20*SPS+2*LEAD_SAMPLES)

    def test_backpressure_and_utf8_three_byte_packing(self):
        tx=StreamingTransmitter(queue_limit=4)
        tx.type_text('é',0)
        self.assertEqual(len(tx.queue),2)
        with self.assertRaises(BufferError):tx.type_text('ABC',0)
        self.assertEqual(len(tx.queue),2)

    def test_normal_operator_tx_unlocked_but_no_automatic_ptt(self):
        self.assertFalse(E1_HARDWARE_TX_INTERLOCK)
        engine=PrototypeEngine(PrototypeSettings(mode='qdx',input_device=0,output_device=1,ptt_line='CAT'))
        self.assertIsNone(engine._ptt)
        self.assertIsNone(engine._audio)
        self.assertEqual(engine._controller.state,'IDLE_RX')

    def test_legacy_framing_not_mutated(self):
        self.assertNotEqual(frozen_frame_symbols((65,66,67)),frame_symbols_e1((65,66,67)))

if __name__=='__main__':unittest.main()
