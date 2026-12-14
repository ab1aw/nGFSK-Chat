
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
"""Deterministic Milestone-3 DSP regression tests; not RF-performance certification."""
import unittest
import numpy as np
from scipy import signal
from ngfsk import FS, SPS, PREAMBLE
from receiver_dsp import CausalStreamingReceiver
from test_streaming import LiveRx

class CausalReceiverRegression(unittest.TestCase):
    @staticmethod
    def feed(wave,chunk=2048,**kw):
        rx=CausalStreamingReceiver(**kw)
        events=[]
        for j in range(0,len(wave),chunk):
            events.extend(rx.push(wave[j:j+chunk]))
        return rx,events

    @staticmethod
    def text(events):
        return ''.join(e.text for e in events if e.kind=='DATA')

    def test_streamed_data_idle_eot_multiple_chunk_sizes(self):
        target='Hello 630m!'
        waveform=LiveRx().make_wave(target,2)
        for sz in (256,1024,4096):
            with self.subTest(chunk=sz):
                rx,ev=self.feed(waveform,sz,cfo_limit=0)
                self.assertEqual(self.text(ev),target)
                self.assertEqual(sum(e.kind=='IDLE' for e in ev),2)
                self.assertEqual(ev[-1].kind,'EOT')
                self.assertEqual(rx.state,'IDLE_RX')
                self.assertLess(len(rx.buffer),rx.max_buffer+sz)

    def test_arbitrary_start_offset_and_carrier_offset(self):
        target='The quick brown fox.'
        waveform=LiveRx().make_wave(target,1)
        analytic=signal.hilbert(waveform)
        for shift in (-4.,4.,8.):
            with self.subTest(cfo=shift):
                shifted=np.real(analytic*np.exp(2j*np.pi*shift*np.arange(len(waveform))/FS))
                padded=np.pad(shifted,(83,80))
                rx,ev=self.feed(padded,2048,cfo_limit=10)
                self.assertEqual(self.text(ev),target)
                self.assertEqual(ev[-1].kind,'EOT')
                self.assertAlmostEqual(rx.cfo,shift,delta=1.0)

    def test_deterministic_additive_noise(self):
        target='The quick brown fox.'
        waveform=LiveRx().make_wave(target,1)
        wave=waveform+np.random.default_rng(14).normal(0,.12,len(waveform))
        _,ev=self.feed(wave,cfo_limit=8)
        self.assertEqual(self.text(ev),target)
        self.assertEqual(ev[-1].kind,'EOT')

    def test_sample_clock_mismatch_500ppm(self):
        target='The quick brown fox jumps.'
        waveform=LiveRx().make_wave(target,1)
        for ppm in (-500.,500.):
            with self.subTest(ppm=ppm):
                sample_times=np.arange(0,len(waveform)-1,1+ppm*1e-6)
                resampled=np.interp(sample_times,np.arange(len(waveform)),waveform)
                # Simulate continuing receiver samples after transmitter stops.
                resampled=np.pad(resampled,(0,600))
                _,ev=self.feed(resampled,cfo_limit=8)
                self.assertEqual(self.text(ev),target)
                self.assertEqual(ev[-1].kind,'EOT')

    def test_erased_frame_not_accepted_as_nul_data(self):
        target='abcdefghijklmnopqrstuvwxyz0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
        waveform=LiveRx().make_wave(target,2)
        s=512+len(PREAMBLE)*SPS
        damaged=waveform.copy()
        damaged[s+3*20*SPS:s+4*20*SPS]=0
        _,ev=self.feed(damaged)
        self.assertEqual(ev[3].kind,'LOSS')
        self.assertNotIn('\x00', ''.join(e.text for e in ev))
        self.assertEqual(ev[-1].kind,'EOT')
        self.assertEqual(self.text(ev),'abcdefghi'+target[12:])

    def test_extended_erasure_reports_lock_loss(self):
        target='abcdefghijklmnopqrstuvwxyz0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
        waveform=LiveRx().make_wave(target,2)
        s=512+len(PREAMBLE)*SPS
        damaged=waveform.copy()
        damaged[s+3*20*SPS:s+9*20*SPS]=0
        rx,ev=self.feed(damaged)
        self.assertTrue(any(e.kind=='LOCK_LOST' for e in ev))
        self.assertFalse(any(e.kind=='EOT' for e in ev))
        self.assertEqual(rx.state,'IDLE_RX')

    def test_acquisition_does_not_invent_text_without_preamble(self):
        waveform=LiveRx().make_wave('Hi',0)
        damaged=waveform.copy()
        damaged[:512+len(PREAMBLE)*SPS]=0
        _,ev=self.feed(damaged)
        self.assertFalse(any(e.kind=='DATA' for e in ev))

if __name__=='__main__':unittest.main()
