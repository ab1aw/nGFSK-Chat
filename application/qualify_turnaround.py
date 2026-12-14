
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
"""Bounded alternating E1 virtual QDX qualification; hardware-free."""
import argparse,json,time,traceback,sys
from queue import Empty
from pathlib import Path
from prototype_engine import PrototypeEngine,PrototypeSettings,E1_HARDWARE_TX_INTERLOCK
from qdx_sim import SimBus,make_sim_factories

def main():
 p=argparse.ArgumentParser();p.add_argument('--rounds',type=int,default=5);p.add_argument('--guard',type=float,default=.2);p.add_argument('--result',default='turnaround_results.json');p.add_argument('--timeout',type=float,default=24.)
 args=p.parse_args(); bus=SimBus(realtime=True); settings=PrototypeSettings(mode='qdx_sim',ptt_line='CAT',ptt_port='VIRTUAL',guard_s=args.guard)
 engines=[];rows=[];failures=[];start=time.monotonic()
 for name in ('A','B'):
  audio,cat=make_sim_factories(bus,name)
  engines.append(PrototypeEngine(settings,audio_factory=audio,ptt_factory=cat))
 a,b=engines
 def wait(e,pred,timeout):
  end=time.monotonic()+timeout;collected=[]
  while time.monotonic()<end:
   try:k,v=e.events.get(timeout=min(.16,max(.01,end-time.monotonic())))
   except Empty:continue
   collected.append((k,v))
   if k=='fault':raise RuntimeError('Controller fault '+str(v))
   if pred(k,v):return collected
  raise TimeoutError(f'wait timeout, last events={collected[-8:]}')
 def transfer(src,dst,sname,dname,msg,r):
  begin=time.monotonic();src.command('begin',msg);src.command('end');got='';erasures=[];first=None
  end=time.monotonic()+args.timeout
  while time.monotonic()<end and got!=msg:
   try:k,v=dst.events.get(timeout=.2)
   except Empty:continue
   if k=='fault':raise RuntimeError(dname+' fault '+str(v))
   if k=='rx':
    if first is None:first=round(time.monotonic()-begin,3)
    got+=v
    if not msg.startswith(got):break
   elif k=='rx_erasure':erasures.append(v)
  if got!=msg:raise AssertionError(f'{sname}->{dname} expected {msg!r}; got {got!r}; erasures={erasures}')
  wait(dst,lambda k,v:k=='notice' and v=='Remote EOT received',8)
  wait(src,lambda k,v:k=='state' and v=='RX',8)
  rx=dst._receiver;accepted=list(rx.frame_telemetry)
  if not accepted or accepted[0]['kind']!='DATA':raise AssertionError('missing first accepted DATA frame')
  if erasures:raise AssertionError('unexpected reception erasure')
  if bus.radios[sname].tx:raise AssertionError('PTT remains asserted')
  row={'round':r,'direction':sname+'->'+dname,'message':msg,'received':got,'elapsed_s':round(time.monotonic()-begin,3),'first_rx_latency_s':first,'accepted_frames':len(accepted),'first_frame_kind':accepted[0]['kind'],'first_frame_confidence':accepted[0]['confidence'],'first_frame_sample_position':accepted[0]['start_sample'],'erasure_events':len(erasures),'PTT_released':True}
  rows.append(row);print('PASS',r,row['direction'],f'{row["elapsed_s"]:.2f}s',flush=True)
 try:
  for e in engines:e.connect()
  for e in engines:wait(e,lambda k,v:k=='state' and v=='RX',6)
  for i in range(args.rounds):
   transfer(a,b,'A','B',f'A{i} QDX 73',i+1)
   transfer(b,a,'B','A',f'B{i} QDX 73',i+1)
 except Exception as exc:
  failures.append({'type':type(exc).__name__,'error':str(exc),'traceback':traceback.format_exc()});print('FAIL',type(exc).__name__,str(exc),flush=True)
 finally:
  for e in engines:
   try:e.disconnect()
   except Exception as exc:failures.append({'disconnect':str(exc)})
  result={'rounds_requested':args.rounds,'exchanges_expected':args.rounds*2,'exchanges_passed':len(rows),'passed':not failures and len(rows)==args.rounds*2,'elapsed_s':round(time.monotonic()-start,3),'guard_s':args.guard,'hardware_interlock':E1_HARDWARE_TX_INTERLOCK,'transfers':rows,'failures':failures}
  Path(args.result).write_text(json.dumps(result,indent=2));print('SUMMARY',len(rows),'/',args.rounds*2,flush=True)
 if failures:sys.exit(1)
if __name__=='__main__':main()
