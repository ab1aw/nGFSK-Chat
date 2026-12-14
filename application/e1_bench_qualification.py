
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
"""Controlled physical QDX-M bench-runner. Default: no TX, no CAT writes.

Read-only mode prints CAT state; TX mode must be intentionally requested with
--bench-transmit and typed operator acknowledgment at runtime. A physical RF
power meter and 50-ohm dummy load must be connected before arming.

This tool does not run itself, and never automatically authorizes GUI RF TX.
"""
from __future__ import annotations
import argparse, datetime, json, sys, time
from pathlib import Path
from dataclasses import replace
from e1_bench_authorization import BenchPermit
from prototype_engine import PrototypeEngine, PrototypeSettings
from qdx_cat_readonly_probe import probe

BENCH_MESSAGE = 'send a fairly long sentence for testing RX at the other device.'
ACK = 'DUMMY LOAD CONNECTED; AUTHORIZE ONE E1 BENCH TRANSMISSION'

def event_record(event):
    kind, value=event
    return {'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'monotonic_s':round(time.monotonic(),6), 'kind':kind, 'value':value}

def log_event(f, event):
    row=event_record(event)
    f.write(json.dumps(row, ensure_ascii=False, default=str)+'\n')
    f.flush()
    return row

def run_one_bench_tx(args):
    if not args.log:
        raise SystemExit('Bench transmit requires --log PATH')
    if args.timeout_s<10 or args.timeout_s>60:
        raise SystemExit('Timeout must be between 10 and 60 seconds')
    if args.guard_s<0 or args.guard_s>5:
        raise SystemExit('guard-s must be 0..5')
    print('READ BEFORE ARMING: RF output can occur. Confirm proper 50-ohm dummy load,')
    print('power meter, safe power level, receiver isolation, QDX 630m settings,')
    print('licensed/control responsibility, and immediate power-disconnect access.')
    print('This is a bench-only unqualified E1 development build.')
    answer=input('Type exact confirmation to authorize ONE message: ').strip()
    if answer!=ACK:raise SystemExit('Arming refused; no CAT TX requested')
    permit=BenchPermit(expires_at_monotonic=time.monotonic()+90,
                       max_tx_s=25., max_payload_bytes=72)
    settings=PrototypeSettings(mode='qdx',ptt_line='CAT',ptt_port=args.port,
                               input_device=args.input_device,
                               output_device=args.output_device,
                               dial_frequency_hz=args.dial_hz,
                               guard_s=args.guard_s, idle_timeout_s=2.,
                               bench_permit=permit)
    path=Path(args.log)
    if path.exists():raise SystemExit('Refusing to overwrite existing event log')
    path.parent.mkdir(parents=True,exist_ok=True)
    engine=PrototypeEngine(settings)
    started=False; finished=False; rejected=False; fault=False
    with path.open('x',encoding='utf-8') as out:
        out.write(json.dumps({'kind':'RUN_METADATA','date':datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'mode':'controlled-E1-QDX-dummy-load-single-TX', 'port':args.port,
            'dial_hz':args.dial_hz,'input_device':args.input_device,
            'output_device':args.output_device,'text':BENCH_MESSAGE})+'\n')
        engine.connect()
        try:
            deadline=time.monotonic()+args.timeout_s
            state_ready=False
            while time.monotonic()<deadline and not state_ready:
                try: event=engine.events.get(timeout=.15)
                except Exception:continue
                row=log_event(out,event)
                if row['kind']=='fault':fault=True;break
                if event==('state','RX'):state_ready=True
            if not state_ready:raise RuntimeError('Radio startup failed or timed out; TX not requested')
            engine.command('begin',BENCH_MESSAGE)
            engine.command('end')
            started=True
            while time.monotonic()<deadline:
                try:event=engine.events.get(timeout=.15)
                except Exception:continue
                row=log_event(out,event)
                if row['kind']=='fault':fault=True;break
                if row['kind']=='rejected':rejected=True;break
                if event==('status','RX — ready'):
                    finished=True;break
            if not finished:raise RuntimeError('Bench exchange incomplete; immediate disconnect/dekey requested')
        finally:
            ok=engine.disconnect(timeout=6.)
            while not engine.events.empty():log_event(out,engine.events.get_nowait())
            log_event(out,('BENCH_END',{'started':started,'completed':finished,
                'fault':fault,'rejected':rejected,'worker_stopped':ok}))
            if not ok:print('WARNING: worker did not stop. REMOVE QDX DC POWER AND CHECK PTT.',file=sys.stderr)
    if fault or rejected or not finished:raise SystemExit('BENCH FAILED: inspect event log')
    print('Bench TX completed; review event log and independent RF wattmeter readings.')

def run_receive_only(args):
    if not args.log:raise SystemExit('Receive-only requires --log PATH')
    if args.input_device is None or args.output_device is None:
        raise SystemExit('Receive-only requires explicit USB audio input/output indices')
    path=Path(args.log)
    if path.exists():raise SystemExit('Refusing to overwrite existing log')
    path.parent.mkdir(parents=True,exist_ok=True)
    settings=PrototypeSettings(mode='qdx',ptt_line='CAT',ptt_port=args.port,
      input_device=args.input_device,output_device=args.output_device,
      dial_frequency_hz=args.dial_hz,guard_s=args.guard_s,diagnostics_dir=args.diagnostics_dir)
    engine=PrototypeEngine(settings)
    received=[];eot=0;erasure=0;fault=False
    with path.open('x',encoding='utf-8') as out:
        out.write(json.dumps({'kind':'RUN_METADATA','mode':'qdx-receive-only',
          'date':datetime.datetime.now(datetime.timezone.utc).isoformat(),
          'port':args.port,'dial_hz':args.dial_hz})+'\n')
        engine.connect()
        try:
            deadline=time.monotonic()+args.timeout_s
            while time.monotonic()<deadline:
                try:event=engine.events.get(timeout=.2)
                except Exception:continue
                row=log_event(out,event)
                if row['kind']=='status' and 'ready' in str(row['value']).lower(): print('RECEIVER READY:',row['value'],flush=True)
                if row['kind']=='rx':print('RX:',repr(row['value']),flush=True)
                if row['kind']=='fault':print('RX FAULT:',row['value'],flush=True)
                if row['kind']=='rx':received.append(str(row['value']))
                if row['kind']=='rx_erasure':erasure+=1
                if row['kind']=='notice' and 'Remote EOT received' in str(row['value']):eot+=1
                if row['kind']=='fault':fault=True;break
        finally:
            ok=engine.disconnect(timeout=6.)
            while not engine.events.empty():log_event(out,engine.events.get_nowait())
            log_event(out,('RECEIVE_SUMMARY',{'text':''.join(received),
                 'eot_count':eot,'erasure_count':erasure,'fault':fault,
                 'worker_stopped':ok}))
            if not ok:print('WARNING: worker did not stop; remove radio DC power if necessary.',file=sys.stderr)
    print('Received:',repr(''.join(received)),'EOTs:',eot,'erasures:',erasure)
    if fault:raise SystemExit('Receiver fault; inspect JSONL log')

def main(argv=None):
    parser=argparse.ArgumentParser(description='QDX-M E1 hardware qualification preparation')
    parser.add_argument('--port',required=True,help='COM port or /dev/ttyACM path')
    parser.add_argument('--bench-transmit',action='store_true',help='requires operator typed acknowledgment')
    parser.add_argument('--receive-only',action='store_true',help='capture RX events; never requests TX')
    parser.add_argument('--input-device',type=int)
    parser.add_argument('--output-device',type=int)
    parser.add_argument('--dial-hz',type=int,default=474000)
    parser.add_argument('--guard-s',type=float,default=.2)
    parser.add_argument('--timeout-s',type=float,default=55.)
    parser.add_argument('--log',help='new JSONL path, required for bench TX')
    parser.add_argument('--diagnostics-dir',help='optional directory for raw 48kHz WAV + frame diagnostics')
    args=parser.parse_args(argv)
    if args.receive_only and args.bench_transmit:parser.error('choose only one active mode')
    if args.receive_only:
        run_receive_only(args)
        return 0
    if not args.bench_transmit:
        print('Read-only CAT preflight: no TX/frequency/configuration commands are sent.')
        probe(args.port)
        return 0
    if args.input_device is None or args.output_device is None:
        parser.error('bench TX requires explicit USB audio input/output device indices')
    run_one_bench_tx(args)
    return 0
if __name__=='__main__':raise SystemExit(main())
