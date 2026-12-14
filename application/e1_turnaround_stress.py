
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
"""Repeated strict bidirectional E1 virtual QDX exchanges in one continuous session."""
from __future__ import annotations
import time
from prototype_engine import PrototypeEngine, PrototypeSettings
from qdx_sim import SimBus,make_sim_factories
from sim_two_station_demo import wait,transmit

def main(rounds=4):
 bus=SimBus(realtime=True)
 settings=PrototypeSettings(mode='qdx_sim',ptt_line='CAT',ptt_port='VIRTUAL',guard_s=.2)
 engines=[]
 for name in ('A','B'):
  audio,radio=make_sim_factories(bus,name)
  engines.append(PrototypeEngine(settings,audio_factory=audio,ptt_factory=radio))
 a,b=engines
 try:
  a.connect();b.connect()
  for e in engines:wait(e,lambda k,v,_:k=='state' and v=='RX',5)
  for i in range(rounds):
   transmit(a,b,f'A{i} QDX 73')
   transmit(b,a,f'B{i} QDX 73')
   print('PASS bidirectional round',i+1,flush=True)
 finally:
  for e in engines:e.disconnect()
if __name__=='__main__':main()
