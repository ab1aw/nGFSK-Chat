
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
"""Regression tests for firmware 1.10 and Q3 reply interpretation."""
import unittest
from qdxm import QDXCAT, CATError
from test_qdxm import FakeSerial

class Replies(FakeSerial):
    firmware_reply = 'VN1_10;'
    vox_reply = 'Q30;'
    def write(self,data):
        before=len(self.commands)
        super().write(data)
        if data==b'VN;': self.rx[:]=self.firmware_reply.encode('ascii')
        if data==b'Q3;': self.rx[:]=self.vox_reply.encode('ascii')

class Tests(unittest.TestCase):
    def make(self,firmware='VN1_10;',vox='Q30;'):
        devices=[]
        def factory(**kw):
            d=Replies(**kw);d.firmware_reply=firmware;d.vox_reply=vox;devices.append(d);return d
        return factory,devices
    def test_110_disabled(self):
        factory,ds=self.make()
        c=QDXCAT('COM99',serial_factory=factory);self.assertEqual(c.firmware,'1_10');c.close()
    def test_108_still_compatible(self):
        factory,ds=self.make('VN1_08;')
        c=QDXCAT('COM99',serial_factory=factory);self.assertEqual(c.firmware,'1_08');c.close()
    def test_zero_padded_off(self):
        factory,ds=self.make(vox='Q300;')
        c=QDXCAT('COM99',serial_factory=factory);c.close()
    def test_vox_on_rejected(self):
        factory,ds=self.make(vox='Q31;')
        with self.assertRaisesRegex(CATError,'VOX is enabled'):
            QDXCAT('COM99',serial_factory=factory)
        self.assertTrue(ds[0].closed);self.assertNotIn('TX;',ds[0].commands)
    def test_unknown_reply_rejected(self):
        for reply in ('Q3;', 'Q3OFF;', 'Q32;', 'Q3\r0;', 'Q3 0;'):
            with self.subTest(reply=reply):
                factory,ds=self.make(vox=reply)
                with self.assertRaises(CATError):QDXCAT('COM99',serial_factory=factory)
                self.assertTrue(ds[0].closed);self.assertNotIn('TX;',ds[0].commands)
    def test_parse(self):
        self.assertEqual(QDXCAT.parse_vox_reply('Q30;'),0)
        self.assertEqual(QDXCAT.parse_vox_reply('Q300;'),0)
        self.assertEqual(QDXCAT.parse_vox_reply('Q31;'),1)
if __name__=='__main__': unittest.main()
