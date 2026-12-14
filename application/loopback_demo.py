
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
"""Headless end-to-end demonstrator; no audio/PTT devices required."""
from __future__ import annotations
import argparse,time
from prototype_engine import PrototypeEngine,PrototypeSettings

def demo(text='Hello 630m! 73',timeout=20):
    engine=PrototypeEngine(PrototypeSettings(mode='demo',loopback_realtime=False,idle_timeout_s=.4,guard_s=0.))
    engine.connect()
    end=time.monotonic()+timeout
    collected=[];events=[]
    try:
        engine.command('begin',text)
        engine.command('end')
        while time.monotonic()<end:
            kind,value=engine.events.get(timeout=.5)
            events.append((kind,value))
            if kind=='rx':collected.append(value)
            if kind=='status' and value=='RX — ready' and collected:break
            if kind=='fault':raise RuntimeError(value)
        result=''.join(collected)
        print('Sent:   ',repr(text))
        print('Decoded:',repr(result))
        print('Result: ', 'PASS' if result==text else 'FAIL')
        return result==text
    finally:engine.disconnect()

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('text',nargs='?',default='Hello 630m! 73')
    args=ap.parse_args()
    raise SystemExit(0 if demo(args.text) else 1)
