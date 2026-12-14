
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
"""End-to-end E1 UTF-8 waveform/receiver regression tests (no actual RF hardware)."""
from __future__ import annotations
import unittest
import numpy as np
from scipy import signal
from ngfsk import FS, PAD, EOT, IDLE, modulate
from e1_protocol import unit_symbols_e1, frame_symbols_e1, crc8_e1
from e1_receiver import E1StreamingReceiver, _decode_e1
from prototype_engine import PrototypeEngine,PrototypeSettings,OperatorReject

TEXT='The weather is improving. Please confirm that the receiver decodes after a signal fade. '

def make_audio(text,*,idles=0,eot=True):
    data=text.encode('utf-8')
    values=[]
    for k in range(0,len(data),3):
        part=list(data[k:k+3]);part.extend([PAD]*(3-len(part)))
        values.append(tuple(part))
    values.extend([(IDLE,PAD,PAD)]*idles)
    if eot:values.append((EOT,PAD,PAD))
    return modulate([s for vals in values for s in unit_symbols_e1(vals)])

def receive(audio,chunk=4096,indicator='?'):
    rx=E1StreamingReceiver(loss_indicator=indicator)
    events=[]
    for p in range(0,len(audio),chunk):
        events.extend(rx.push(audio[p:p+chunk]))
    return rx,events

class E1ReceiveIntegration(unittest.TestCase):
    def test_crc_e1_is_not_legacy_crc(self):
        from ngfsk import crc8
        self.assertEqual(crc8_e1((65,66,67)),0xC2)
        self.assertNotEqual(crc8((65,66,67)),crc8_e1((65,66,67)))

    def test_exact_20_symbols_decode_under_e1_crc(self):
        from ngfsk import hard_metrics
        symbols=frame_symbols_e1((65,66,67))
        kind,payload,_=_decode_e1(hard_metrics(symbols))
        self.assertEqual((kind,payload),('DATA',b'ABC'))

    def test_clean_receiver_from_uneven_chunks(self):
        message=TEXT+' E1 ready.'
        for size in (1024,4096,7777):
            with self.subTest(chunk=size):
                rx,events=receive(make_audio(message),chunk=size)
                self.assertEqual(''.join(e.text for e in events if e.kind=='DATA'),message)
                self.assertEqual([e.kind for e in events].count('EOT'),1)
                self.assertEqual(rx.state,'IDLE_RX')

    def test_late_start_does_not_need_original_preamble(self):
        wave=make_audio(TEXT*2)
        wave[:int(8*FS)]=0.
        rx,events=receive(wave)
        text=''.join(e.text for e in events if e.kind=='DATA')
        self.assertGreater(len(text),40)
        self.assertIn('receiver decodes',text)
        self.assertNotIn(TEXT[:9],text[:9])

    def test_two_second_blackout_reacquires_and_marks_erasure(self):
        text=TEXT*3
        wave=make_audio(text)
        t=np.arange(len(wave))/FS
        wave[((t-5)%15)<2.]=0.
        rx,events=receive(wave)
        got=''.join(e.text for e in events if e.kind=='DATA')
        self.assertGreater(len(got),100)
        self.assertIn('receiver decodes',got)
        self.assertTrue(any(e.kind in ('LOSS','LOCK_LOST') for e in events))

    def test_short_fade_recovery_without_transmission_restart(self):
        wave=make_audio(TEXT*2)
        t=np.arange(len(wave))/FS
        wave[((t-3)%9)<.65]=0
        rx,events=receive(wave)
        got=''.join(e.text for e in events if e.kind=='DATA')
        self.assertIn('Please confirm',got)
        self.assertGreater(len(got),90)

    def test_cfo_plus_six_hz(self):
        wave=make_audio(TEXT)
        t=np.arange(len(wave))/FS
        shifted=np.real(signal.hilbert(wave)*np.exp(2j*np.pi*6*t))
        rx,events=receive(shifted)
        got=''.join(e.text for e in events if e.kind=='DATA')
        self.assertEqual(got,TEXT)

    def test_unicode_and_literal_question_mark(self):
        message='Is it ready? é Ω 🎛 73'
        rx,events=receive(make_audio(message))
        got=''.join(e.text for e in events if e.kind=='DATA')
        self.assertEqual(got,message)
        self.assertFalse(any(e.kind=='LOSS' for e in events))

    def test_utf8_multibyte_continuity_is_cleared_after_frame_erasure(self):
        # The first frame finishes with the lead byte of a multibyte codepoint.
        # Losing it must not poison the next correct DATA frame.
        text='ABéXYZ hello next frame'
        wave=make_audio(text)
        # First 26-symbol unit is erased; decoder starts on remaining DATA.
        wave[:512+26*256]=0
        rx,events=receive(wave)
        got=''.join(e.text for e in events if e.kind=='DATA')
        self.assertIn('hello next frame',got)
        self.assertNotIn('�',got)
        self.assertEqual(sum(e.kind=='EOT' for e in events),1)

    def test_idle_is_an_independently_decodable_control_unit(self):
        wave=make_audio('OK',idles=3)
        rx,events=receive(wave)
        self.assertEqual(''.join(e.text for e in events if e.kind=='DATA'),'OK')
        self.assertEqual(sum(e.kind=='IDLE' for e in events),3)
        self.assertEqual(sum(e.kind=='EOT' for e in events),1)

    def test_loss_indicator_is_user_configurable(self):
        rx=E1StreamingReceiver(loss_indicator='!')
        self.assertEqual(rx._loss(0).text,'!')
        rx.set_loss_indicator('?')
        self.assertEqual(rx._loss(0).text,'?')
        with self.assertRaises(ValueError):rx.set_loss_indicator('long')

    def test_no_false_text_from_noise_or_random_tones(self):
        rng=np.random.default_rng(20261129)
        stimuli=(np.zeros(12*FS),rng.normal(0,.2,12*FS),
                 modulate(rng.integers(0,7,12*31,dtype=int)))
        for i,w in enumerate(stimuli):
            with self.subTest(stimulus=i):
                rx,events=receive(w)
                self.assertEqual([e for e in events if e.kind=='DATA'],[])

    def test_bounded_history_and_independent_acquisition(self):
        rx=E1StreamingReceiver(max_buffer_s=9.)
        wave=make_audio(TEXT*3)
        for i in range(0,len(wave),4096):rx.push(wave[i:i+4096])
        self.assertLessEqual(len(rx._buffer),9*FS)
        self.assertGreater(rx.good_frames,30)

    def test_operator_enabled_qdx_mode_and_simulation(self):
        from prototype_engine import E1_HARDWARE_TX_INTERLOCK
        self.assertFalse(E1_HARDWARE_TX_INTERLOCK)
        hw=PrototypeEngine(PrototypeSettings(mode='qdx',input_device=0,output_device=1,ptt_line='CAT'))
        self.assertIsNone(hw.settings.bench_permit)
        sim=PrototypeEngine(PrototypeSettings(mode='demo'))
        self.assertEqual(sim.settings.loss_indicator,'?')

if __name__=='__main__':unittest.main()
