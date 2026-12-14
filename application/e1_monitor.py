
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
"""Read-only receiver monitor. Does not alter modem DSP or decoded symbols."""
from collections import deque
import math
import time
import numpy as np

class AudioLevelMonitor:
    """Half-second rolling 48-kHz RMS/peak, published at most four times/s.

    Values are normalized USB audio, NOT calibrated connector voltage.
    """
    def __init__(self, *, rate=48000, window_s=.5, update_s=.25, clock=None):
        self.max_samples=int(rate*window_s)
        self.update_s=update_s
        self.clock=clock if clock is not None else time.monotonic
        self.parts=deque()
        self.count=0
        self.last_publish=None
    def push(self, raw):
        a=np.asarray(raw,dtype=np.float32).reshape(-1)
        if not a.size:return None
        # Copy because PortAudio can recycle input buffers.
        self.parts.append(a.copy())
        self.count+=len(a)
        while self.count>self.max_samples and self.parts:
            excess=self.count-self.max_samples
            front=self.parts[0]
            if len(front)<=excess:
                self.parts.popleft();self.count-=len(front)
            else:
                self.parts[0]=front[excess:]
                self.count-=excess
        now=self.clock()
        if self.last_publish is not None and now-self.last_publish<self.update_s:
            return None
        self.last_publish=now
        window=np.concatenate(tuple(self.parts))
        absolute=np.abs(window)
        rms=float(np.sqrt(np.mean(window.astype(np.float64)**2)))
        peak=float(np.max(absolute))
        return {'rms':rms,'dbfs':20*math.log10(rms) if rms else None,
                'peak':peak,'clipped':int(np.count_nonzero(absolute>=.999)),
                'samples':len(window),'timestamp_s':now}

class FrameMonitor:
    """Per-connection counters; rejected candidates are not lost RF frames."""
    def __init__(self):
        self.data=0;self.eot=0;self.decoder_rejected=0
        self.other_rejected=0;self.erasures=0
        self.correlation=None;self.cfo_hz=None;self.last_frame_at=None
        self.correlation_metric=None;self.snr2500_db=None;self.snr_valid=False;self.clock_ppm=None;self.clock_valid=False
    def observe(self, records, *, clock=None):
        clock=clock or time.monotonic
        for record in records:
            if record.get('accepted'):
                kind=record.get('kind')
                if kind=='DATA':self.data+=1
                elif kind=='EOT':self.eot+=1
                if kind in ('DATA','IDLE','EOT'):
                    self.correlation=record.get('correlation')
                    self.cfo_hz=record.get('cfo_hz')
                    self.correlation_metric=record.get('correlation_metric','legacy_discriminator')
                    self.snr_valid=bool(record.get('snr_valid',False));self.snr2500_db=record.get('snr2500_db') if self.snr_valid else None
                    self.clock_valid=bool(record.get('clock_valid',False));self.clock_ppm=record.get('clock_ppm') if self.clock_valid else None
                    self.last_frame_at=clock()
            elif record.get('reason')=='no_valid_rs_crc_candidate' or (record.get('best_failure') or {}).get('decode_status') in ('crc_mismatch_or_invalid_crc_value','rs_decoder_error','invalid_metrics'):
                self.decoder_rejected+=1
            else:
                self.other_rejected+=1
        return self.snapshot()
    def loss(self):
        self.erasures+=1
        return self.snapshot()
    def snapshot(self):
        return {'data':self.data,'eot':self.eot,
                'decoder_rejected':self.decoder_rejected,
                'other_rejected':self.other_rejected,'erasures':self.erasures,
                'correlation':self.correlation,'cfo_hz':self.cfo_hz,
                'last_frame_at':self.last_frame_at, 'correlation_metric':self.correlation_metric,
                'snr2500_db':self.snr2500_db,'snr_valid':self.snr_valid,
                'clock_ppm':self.clock_ppm,'clock_valid':self.clock_valid}
