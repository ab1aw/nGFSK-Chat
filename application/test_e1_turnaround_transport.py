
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
"""Regression for virtual QDX USB stream integrity across paced write boundaries."""
from __future__ import annotations
import threading,time,unittest
import numpy as np
from qdx_sim import SimBus,SimStream

class VirtualAudioContinuity(unittest.TestCase):
    def test_delayed_paced_usb_writes_do_not_insert_silence_mid_signal(self):
        bus=SimBus(realtime=True)
        tx_radio,_=bus.endpoint('A')
        bus.endpoint('B')
        tx_radio.tx=True
        rng=np.random.default_rng(2718)
        source=rng.uniform(-.4,.4,size=6144*6).astype(np.float32)
        writer=SimStream(bus,'A','output')
        reader=SimStream(bus,'B','input')
        writer.start();reader.start()
        # An injected delay between PortAudio write chunks must not be
        # represented as RF silence by the virtual USB receiver.
        original=bus.send
        def send_delayed(name,chunk):
            original(name,chunk)
            time.sleep(.015)
        bus.send=send_delayed
        thread=threading.Thread(target=lambda:writer.write(source),daemon=True)
        thread.start()
        received=[]
        for _ in range(6):
            block,overflow=reader.read(6144)
            self.assertFalse(overflow)
            received.append(block[:,0])
        thread.join(3)
        self.assertFalse(thread.is_alive())
        np.testing.assert_array_equal(np.concatenate(received),source)

if __name__=='__main__':unittest.main()
