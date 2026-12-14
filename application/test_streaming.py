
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
"""Integration and regression checks for chunked streaming modem."""
import unittest
import numpy as np
from scipy import signal
from ngfsk import (PREAMBLE,frame_symbols,PAD,EOT,IDLE,modulate,FS,SPS,
                   transmit_text,decode_air_symbols,StreamingDisplay)
from streaming import StreamingWaveform,StreamingTransmitter,StreamingReceiver,FRAME_SAMPLES,LEAD_SAMPLES

class WaveformRegression(unittest.TestCase):
    def test_bit_exact_waveform_against_offline(self):
        symbols=list(PREAMBLE)+list(frame_symbols((72,73,PAD)))+list(frame_symbols((EOT,PAD,PAD)))
        for pattern in (1,7,20,31):
            w=StreamingWaveform();out=[]
            for k in range(0,len(symbols),pattern):out.append(w.push_symbols(symbols[k:k+pattern]))
            out.append(w.finish())
            combined=np.concatenate(out)
            self.assertEqual(combined.shape,modulate(symbols).shape)
            self.assertLess(np.max(np.abs(combined-modulate(symbols))),2e-9)
            self.assertEqual(combined[0],0)
            self.assertAlmostEqual(combined[-1],0,places=12)

class TxSchedule(unittest.TestCase):
    def test_packing_and_idle_eot(self):
        tx=StreamingTransmitter()
        tx.type_text('ABCDEF',0)
        blocks=[tx.start(0)]
        for t in (.704,1.344,1.984,2.624,3.264,3.904,4.544):
            k,x=tx.next_frame(t);blocks.append(x)
        self.assertEqual([f[1] for f in tx.frame_log],['DATA','DATA','IDLE','IDLE','IDLE','IDLE','EOT'])
        self.assertEqual(tx.frame_log[0][2],(65,66,67))
        self.assertEqual(tx.frame_log[1][2],(68,69,70))
        self.assertEqual(tx.state,'TURNAROUND')
        tx1=StreamingTransmitter();tx1.start(0)
        kinds=[tx1.next_frame(t)[0] for t in (.704,1.344,1.984,2.624,3.264)]
        self.assertEqual(kinds[-1],'EOT')

    def test_flush_and_queue_overflow(self):
        tx=StreamingTransmitter(queue_limit=4)
        tx.type_text('A',.5);tx.start(0)
        k,_=tx.next_frame(.704)
        self.assertEqual(k,'IDLE')
        k,_=tx.next_frame(1.344)
        self.assertEqual(k,'DATA')
        self.assertEqual(tx.frame_log[-1][2],(65,PAD,PAD))
        with self.assertRaises(BufferError):tx.type_text('12345',1.4)
        self.assertEqual(len(tx.queue),0)

    def test_manual_turnaround_drains(self):
        tx=StreamingTransmitter();tx.type_text('ABCD',0);tx.start(0)
        tx.manual_turnaround()
        self.assertEqual(tx.next_frame(.704)[0],'DATA')
        self.assertEqual(tx.next_frame(1.344)[0],'DATA')
        self.assertEqual(tx.next_frame(1.984)[0],'EOT')
        self.assertEqual(tx.state,'TURNAROUND')

class LiveRx(unittest.TestCase):
    def make_wave(self,text,with_idle=0):
        tx=StreamingTransmitter();tx.type_text(text,0)
        pieces=[tx.start(0)]
        t=(LEAD_SAMPLES+len(PREAMBLE)*SPS)/FS
        while tx.queue:
            kind,block=tx.next_frame(t);pieces.append(block);t+=.64
        for _ in range(with_idle):
            kind,block=tx.next_frame(t);pieces.append(block);t+=.64
        tx.manual_turnaround()
        kind,block=tx.next_frame(t);pieces.append(block)
        return np.concatenate(pieces)

    def test_incremental_data_before_eot(self):
        wave=self.make_wave('Hello 630m!',with_idle=2)
        rx=StreamingReceiver(cfo_range=0)
        events=[]
        for i in range(0,len(wave),1024):
            events.extend(rx.push(wave[i:i+1024]))
        self.assertEqual(''.join(e.text for e in events if e.kind=='DATA'),'Hello 630m!')
        self.assertEqual(sum(e.kind=='IDLE' for e in events),2)
        self.assertEqual(events[-1].kind,'EOT')
        self.assertLess(events[0].timestamp_s,events[-1].timestamp_s)

    def test_offset_and_noisy_chunk_input(self):
        wave=self.make_wave('Hi!')
        padded=np.pad(wave,(83,0))
        rng=np.random.default_rng(13)
        padded=padded+rng.normal(0,.03,size=len(padded))
        rx=StreamingReceiver(cfo_range=0)
        events=[]
        for i in range(0,len(padded),1536):events.extend(rx.push(padded[i:i+1536]))
        self.assertEqual(''.join(e.text for e in events if e.kind=='DATA'),'Hi!')
        self.assertEqual(events[-1].kind,'EOT')

if __name__=='__main__':unittest.main()

class HalfDuplexTests(unittest.TestCase):
    def test_guard_and_override(self):
        from streaming import HalfDuplexController
        h=HalfDuplexController(guard_s=.2)
        self.assertEqual(len(h.VALID),8)
        h.receive_detected();h.receiver_locked()
        with self.assertRaises(RuntimeError):h.request_tx()
        h.request_tx(override=True);h.tx_started(True)
        h.tx_frame('DATA');h.tx_frame('EOT')
        with self.assertRaises(RuntimeError):h.ptt_released(1)
        h.audio_drained();h.ptt_released(1.0)
        self.assertFalse(h.rx_ready(1.19,True))
        self.assertFalse(h.rx_ready(1.21,False))
        self.assertTrue(h.rx_ready(1.21,True))
        self.assertEqual(h.state,'IDLE_RX')

    def test_long_stream_cfo_and_bounded_buffers(self):
        text='The quick brown fox jumps over the lazy dog. A second sentence extends the buffer.'
        w=LiveRx().make_wave(text,2)
        z=signal.hilbert(w)*np.exp(2j*np.pi*4*np.arange(len(w))/FS)
        rx=StreamingReceiver(cfo_range=6,cfo_step=2)
        events=[]
        for i in range(0,len(w),2048):events+=rx.push(np.real(z[i:i+2048]))
        self.assertEqual(''.join(e.text for e in events if e.kind=='DATA'),text)
        self.assertEqual(events[-1].kind,'EOT')
        self.assertLessEqual(len(rx.buf),12*FS+2048)
