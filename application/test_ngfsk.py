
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
import unittest
import numpy as np
from ngfsk import *
class Protocol(unittest.TestCase):
 def test_mapping(self):
  for v in range(343):self.assertEqual(undigits(digits(v)),v)
 def test_rs_properties(self):
  c=codebook()
  self.assertEqual(len({tuple(x) for x in c}),343)
  for v in range(343):
   self.assertEqual(tuple(c[v][:3]),digits(v))
   for i in range(5):
    for wrong in range(7):
     if wrong==c[v][i]:continue
     r=c[v].copy();r[i]=wrong
     self.assertEqual(min(np.count_nonzero(c!=r,axis=1)),1)
     self.assertEqual(v,int(np.argmin(np.count_nonzero(c!=r,axis=1))))
 def test_vectors(self):
  cases=[([72,73,256],0x78,'11332351545213410332'),([65,256,256],0xA9,'15212410635313410435'),([257,256,256],0x48,'55115430235113420535'),([258,256,256],0xEE,'55116460135416400036'),([0,1,255],0x98,'00000103065310354444')]
  for vals,check,air in cases:
   self.assertEqual(crc8(vals),check)
   seq=frame_symbols(vals)
   self.assertEqual(''.join(map(str,seq)),air)
   decoded=decode_air_symbols(seq)[0]
   self.assertEqual(decoded.values,tuple(vals))
 def test_utf8(self):
  s='Hello ✓ 630m!'
  frames=decode_air_symbols([symbol for v in make_frames(s) for symbol in frame_symbols(v)])
  disp=StreamingDisplay();self.assertEqual(''.join(disp.push(f) for f in frames),s)
 def test_waveform(self):
  x=transmit_text('HI')
  self.assertEqual(len(x),512+(20+40)*256+512)
  self.assertEqual(x[0],0.)
  self.assertAlmostEqual(x[-1],0.,places=12)
  self.assertAlmostEqual(gaussian_taps().sum(),1,places=12)
  self.assertLessEqual(np.max(np.abs(x)),.5000001)
 def test_receiver_clean(self):
  x=transmit_text('HI')
  result=acquire_and_demodulate(np.pad(x,(93,0)),cfo_range=0)
  self.assertEqual(result['start_sample'],93)
  self.assertEqual(result['text'],'HI')
if __name__=='__main__':unittest.main()

class ChannelSmoke(unittest.TestCase):
 def test_awgn_0db_sample_snr(self):
  data='Hello 630m'
  x=transmit_text(data)
  r=acquire_and_demodulate(add_awgn(np.pad(x,(67,0)),0,seed=1234),cfo_range=0)
  self.assertEqual(r['start_sample'],67)
  self.assertEqual(r['text'],data)
 def test_frequency_offset_4hz(self):
  from scipy.signal import hilbert
  x=transmit_text('TEST')
  z=hilbert(x)*np.exp(2j*np.pi*4*np.arange(len(x))/FS)
  r=acquire_and_demodulate(np.pad(z.imag,(71,0)),cfo_range=6,cfo_step=2)
  self.assertEqual(r['text'],'TEST')
  self.assertEqual(r['start_sample'],71)
  self.assertEqual(r['cfo_hz'],4)
