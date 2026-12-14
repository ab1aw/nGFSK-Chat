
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
"""Run two independent QDX-M simulated stations without speaker, mic, CAT or GUI.

Uses production CAT controller, audio resamplers, controller, modem and receiver.
"""
from __future__ import annotations
import time
from queue import Empty
from prototype_engine import PrototypeEngine,PrototypeSettings
from qdx_sim import SimBus,make_sim_factories


def wait(engine, predicate, timeout=15):
    deadline=time.monotonic()+timeout
    matched=[]
    while time.monotonic()<deadline:
        try:kind,val=engine.events.get(timeout=.15)
        except Empty:continue
        matched.append((kind,val))
        if kind=='fault':raise RuntimeError('Simulation fault: '+str(val))
        if predicate(kind,val,matched):return matched
    raise TimeoutError('Simulation timed out; last events: '+repr(matched[-8:]))


def transmit(src,dst,message):
    src.command('begin',message)
    src.command('end')
    acc=''
    def arrived(kind,value,events):
        nonlocal acc
        if kind=='rx':acc+=value
        return acc==message
    wait(dst,arrived,18)
    wait(dst,lambda kind,value,_:kind=='notice' and value=='Remote EOT received',8)
    wait(src,lambda kind,value,_:kind=='state' and value=='RX',8)
    if acc!=message:raise AssertionError(f'Received {acc!r}, expected {message!r}')
    print('PASS:',message)


def main():
    bus=SimBus(realtime=True)
    s=PrototypeSettings(mode='qdx_sim',ptt_line='CAT',ptt_port='VIRTUAL',guard_s=0)
    engines=[]
    for name in ('A','B'):
        audio,radio=make_sim_factories(bus,name)
        engines.append(PrototypeEngine(s,audio_factory=audio,ptt_factory=radio))
    a,b=engines
    try:
        a.connect();b.connect()
        for e in engines:wait(e,lambda k,v,_:k=='state' and v=='RX',5)
        transmit(a,b,'HELLO FROM A 73')
        # A real operator pauses before handing the channel to the other
        # station; allow virtual USB receive stream/filter initialization.
        time.sleep(.5)
        transmit(b,a,'HELLO FROM B 73')
        print('PASS: virtual CAT, QDX 48 kHz audio, RX/TX turnaround, two stations')
    finally:
        for e in engines:e.disconnect()

if __name__=='__main__':main()
