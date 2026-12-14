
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
from sim_two_station_demo import wait
from prototype_engine import PrototypeEngine,PrototypeSettings
from qdx_sim import SimBus,make_sim_factories
import time,sys

def run():
 bus=SimBus(realtime=True)
 s=PrototypeSettings(mode='qdx_sim',ptt_line='CAT',ptt_port='VIRTUAL',guard_s=0)
 a=PrototypeEngine(s,audio_factory=make_sim_factories(bus,'A')[0],ptt_factory=make_sim_factories(bus,'A')[1])
 b=PrototypeEngine(s,audio_factory=make_sim_factories(bus,'B')[0],ptt_factory=make_sim_factories(bus,'B')[1])
 try:
  for e in (a,b):e.connect()
  for e in (a,b):wait(e,lambda k,v,_:k=='state' and v=='RX',5)
  for src,dst,label in [(a,b,'A'),(b,a,'B')]:
   message=f'HELLO FROM {label} 73'
   src.command('begin',message);src.command('end')
   print('BEGIN',label,flush=True)
   got=''; ev=[]
   t=time.monotonic()+25
   while time.monotonic()<t and got!=message:
    try:k,v=dst.events.get(timeout=.2)
    except Exception:continue
    if k=='rx':got+=v
    if k in ('rx','rx_erasure','state','notice','fault'):ev.append((k,v))
    if k=='fault':break
   print('RX',label,'got',repr(got),'events',ev[-25:],flush=True)
   if got!=message:raise AssertionError(label+' missing '+repr(got))
   wait(dst,lambda k,v,_:k=='notice' and v=='Remote EOT received',8)
   wait(src,lambda k,v,_:k=='state' and v=='RX',8)
   time.sleep(.5)
  print('PASS BOTH',flush=True)
 finally:
  for e in (a,b):e.disconnect()
if __name__=='__main__':run()
