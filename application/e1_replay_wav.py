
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
"""Reproduce the physical E1 receiver signal chain offline from recorded USB audio.

Usage: python e1_replay_wav.py path/to/qdx_rx_raw_48000.wav --out replay.jsonl
This does not open serial/audio devices and cannot key a transmitter.
"""
import argparse,json,wave
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
from qdxm import StatefulResampler
from e1_receiver import E1StreamingReceiver

def replay(input_wav,out_file):
    resample=StatefulResampler();rx=E1StreamingReceiver()
    counts={};transcript=[]
    with wave.open(str(input_wav),'rb') as wav,Path(out_file).open('x',encoding='utf8') as out:
        if (wav.getframerate(),wav.getnchannels(),wav.getsampwidth())!=(48000,1,2):
            raise ValueError('Expected mono 48kHz 16-bit PCM WAV from E1 diagnostic capture')
        def record(kind,data):
            out.write(json.dumps({'kind':kind,'value':data},default=str,ensure_ascii=False)+'\n')
        record('replay_start',{'wav':str(input_wav)})
        while True:
            pcm=wav.readframes(6144)
            if not pcm:break
            block=np.frombuffer(pcm,dtype='<i2').astype(np.float64)/32767.
            for ev in rx.push(resample.downsample(block)):
                counts[ev.kind]=counts.get(ev.kind,0)+1
                if ev.kind=='DATA':transcript.append(ev.text)
                record('receive_event',{'kind':ev.kind,'text':ev.text,'timestamp_s':ev.timestamp_s,
                    'confidence':ev.confidence,'cfo_hz':ev.frequency_hz})
            for item in rx.pop_diagnostics():record('frame_candidate',item)
        record('replay_summary',{'counts':counts,'text':''.join(transcript)})
    return counts,''.join(transcript)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('wav');ap.add_argument('--out',required=True)
    args=ap.parse_args();print(replay(args.wav,args.out))
