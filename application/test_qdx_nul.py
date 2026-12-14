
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
"""Regression tests based on exact QDX-M firmware 1.10 CAT capture."""
import unittest
from qdxm import QDXCAT, CATError
from test_qdxm import FakeSerial

class HardwareReplies(FakeSerial):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.overrides={
            'VN;':b'VN1_10;',
            'Q3;':b'Q30\x00;',
            'QB;':b'QB1\x00;',
            'QC;':b'QC120\x00;',
            'MD;':b'MD2;',
            'TQ;':b'TQ0;',
            'FA;':b'FA00007074000;',
        }
    def write(self,data):
        super().write(data)
        if data.decode('ascii') in self.overrides:
            self.rx[:]=self.overrides[data.decode('ascii')]

class Tests(unittest.TestCase):
    def make(self, changes=None):
        instances=[]
        def factory(**kw):
            x=HardwareReplies(**kw)
            if changes:x.overrides.update(changes)
            instances.append(x)
            return x
        return factory,instances
    def test_exact_capture_initializes_without_keying(self):
        factory,objs=self.make()
        c=QDXCAT('COM5',serial_factory=factory)
        self.assertEqual(c.firmware,'1_10')
        self.assertEqual(c.cat_timeout_s,120)
        self.assertEqual(c.frequency_hz,7074000)
        self.assertFalse(c._tx)
        self.assertNotIn('TX;',objs[0].commands)
        c.close()
    def test_vox_enabled_even_with_nul_is_rejected(self):
        factory,objs=self.make({'Q3;':b'Q31\x00;'})
        with self.assertRaisesRegex(CATError,'VOX is enabled'):
            QDXCAT('COM5',serial_factory=factory)
        self.assertNotIn('TX;',objs[0].commands)
    def test_watchdog_disabled_even_with_nul_is_rejected(self):
        factory,objs=self.make({'QB;':b'QB0\x00;'})
        with self.assertRaisesRegex(CATError,'timeout must remain enabled'):
            QDXCAT('COM5',serial_factory=factory)
        self.assertNotIn('TX;',objs[0].commands)
    def test_unexpected_nul_is_rejected(self):
        for response in (b'Q3\x000;',b'Q30\x00\x00;',b'Q3\xff0;'):
            with self.subTest(response=response):
                factory,objs=self.make({'Q3;':response})
                with self.assertRaises(CATError):QDXCAT('COM5',serial_factory=factory)
                self.assertNotIn('TX;',objs[0].commands)
    def test_timeout_invalid_even_with_nul(self):
        factory,objs=self.make({'QC;':b'QC2\x00;'})
        with self.assertRaisesRegex(CATError,'too short'):
            QDXCAT('COM5',serial_factory=factory)
        self.assertNotIn('TX;',objs[0].commands)

if __name__=='__main__':unittest.main()
