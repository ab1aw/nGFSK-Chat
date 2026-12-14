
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
"""Development virtual-USB scheduling jitter: samples must remain contiguous."""
import threading,time,unittest
import numpy as np
from qdx_sim import SimBus,SimStream

class JitteredTransport(unittest.TestCase):
    def test_variable_write_delays_no_midburst_zero_insertion(self):
        for seed in (3,17,29):
            with self.subTest(seed=seed):
                bus=SimBus(realtime=True)
                bus.endpoint('B');radio,_=bus.endpoint('A');radio.tx=True
                rng=np.random.default_rng(seed)
                source=rng.uniform(-.3,.3,size=6144*5).astype(np.float32)
                wr=SimStream(bus,'A','output');rd=SimStream(bus,'B','input')
                wr.start();rd.start()
                original=bus.send
                def jitter_send(name,chunk):
                    original(name,chunk)
                    # Producer lag: some USB writes arrive slightly late.
                    time.sleep((seed%5+2)/1000.)
                bus.send=jitter_send
                errors=[]
                def producer():
                    try:wr.write(source)
                    except Exception as exc:errors.append(str(exc))
                thread=threading.Thread(target=producer,daemon=True)
                thread.start();received=[]
                for _ in range(5):
                    block,overflow=rd.read(6144)
                    self.assertFalse(overflow)
                    received.append(block[:,0])
                thread.join(3)
                self.assertFalse(thread.is_alive())
                self.assertEqual(errors,[])
                np.testing.assert_array_equal(np.concatenate(received),source)

if __name__=='__main__':unittest.main()
