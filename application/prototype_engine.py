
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
"""Threaded half-duplex application controller; independent of Tkinter.

The wire format lives in ngfsk.py/streaming.py; the detector in receiver_dsp.py.
Only this module owns audio/PTT switching, scheduling and fault handling.
"""
from __future__ import annotations
from dataclasses import dataclass
from e1_diagnostics import DiagnosticSession
from e1_monitor import AudioLevelMonitor, FrameMonitor
from app_version import VERSION, PROTOCOL
from e1_bench_authorization import BenchPermit, permit_is_valid
from queue import Queue,Empty,Full
import itertools
import threading,time,traceback
from streaming import StreamingTransmitter,HalfDuplexController
from e1_receiver import E1StreamingReceiver
from prototype_io import LoopbackAudio,SoundCardAudio,NoPTT,SerialLinePTT
from qdxm import QDXCAT, QDXAudio, CATError

@dataclass(frozen=True)
class PrototypeSettings:
    mode:str='demo'  # demo | soundcard | qdx | qdx_sim
    input_device:int|None=None
    output_device:int|None=None
    ptt_port:str=''
    ptt_line:str='Off'  # Off | RTS | DTR
    ptt_active_high:bool=True
    idle_timeout_s:float=2.
    guard_s:float=.2
    queue_limit:int=512
    loopback_realtime:bool=True
    dial_frequency_hz:int=474000
    qdx_output_level:float=1.0
    loss_indicator:str="?"
    correlation_threshold:float=.82  # E1 sync acceptance; GUI setting, not RF-calibrated
    bench_permit:BenchPermit|None=None  # optional extra restrictions for bench mode
    diagnostics_dir:str|None=None  # optional path for RF RX 48-kHz WAV + frame JSONL

class OperatorReject(Exception):
    """A normal rejected operator request must not disconnect the radio."""

# Experimental E1 hardware is not yet qualified; normal operator-triggered TX is
# enabled as explicitly requested. CAT interlocks, watchdog and PTT release remain.
E1_HARDWARE_TX_INTERLOCK = False

class PrototypeEngine:
    def __init__(self,settings:PrototypeSettings, *, audio_factory=None, ptt_factory=None):
        if settings.mode not in ('demo','soundcard','qdx','qdx_sim'):raise ValueError('mode')
        if not .1<=settings.idle_timeout_s<=30:raise ValueError('idle timeout')
        if not 0<=settings.guard_s<=5:raise ValueError('guard time')
        if settings.mode in ('qdx','qdx_sim') and settings.ptt_line!='CAT':
            raise ValueError('QDX-M requires CAT PTT')
        if settings.mode=='qdx' and (settings.input_device is None or settings.output_device is None):
            raise ValueError('Select explicit QDX USB audio input and output devices')
        if settings.mode=='soundcard' and settings.ptt_line=='CAT':
            raise ValueError('CAT PTT is available only with QDX-M mode')
        if settings.mode=='demo' and settings.ptt_line!='Off':
            raise ValueError('hardware PTT is unavailable in simulated mode')
        if len(settings.loss_indicator)!=1:raise ValueError("Loss indicator must be one character")
        if not 0.65 <= settings.correlation_threshold <= 0.95:
            raise ValueError("E1 correlation threshold must be between 0.65 and 0.95")
        if settings.bench_permit is not None and settings.mode!='qdx':
            raise ValueError('Bench permit applies only to QDX hardware mode')
        self.settings=settings
        self.audio_factory=audio_factory
        self.ptt_factory=ptt_factory
        self._request_sequence=itertools.count(1)
        self._fault_latched=False
        self._event_overload_latched=False
        self._event_lock=threading.Lock()
        self.commands=Queue(maxsize=256)
        self.events=Queue(maxsize=4096)
        self.thread=None
        self.stopping=threading.Event()
        self._audio=None;self._ptt=None
        self._controller=HalfDuplexController(guard_s=settings.guard_s)
        self._receiver=E1StreamingReceiver(acquire_threshold=self.settings.correlation_threshold,
                loss_indicator=self.settings.loss_indicator)
        self._transmitter=None
        self._tx_epoch=None
        self._tx_active=False
        self._bench_tx_count=0
        self._diagnostics=None
        self._telemetry_cursor=0
        self._audio_monitor=AudioLevelMonitor()
        self._frame_monitor=FrameMonitor()
        self._report('status','Disconnected')
        self._report('state','DISCONNECTED')

    def _report(self,kind,value):
        if self._diagnostics and kind in ('rx','rx_erasure','notice','state','status','metrics','radio','fault','txtext'):
            self._diagnostics.event(kind,value)
        # An overloaded event queue means application delivery is incomplete,
        # including possible lost RX text. Latch a visible fault and stop rather
        # than silently drop text or continue to transmit with a stalled UI.
        reason=None
        with self._event_lock:
            if self._event_overload_latched:
                if kind=='fault':
                    try:self.events.put_nowait((kind,value))
                    except Full:pass  # preserve the already queued overload fault
                return
            try:self.events.put_nowait((kind,value))
            except Full:
                self._event_overload_latched=True
                self._fault_latched=True
                self.stopping.set()
                reason='Application event queue overloaded; delivery incomplete; stopping and releasing PTT'
                try:self.events.get_nowait()
                except Empty:pass
                # Only this locked producer can add items; consumers only remove.
                self.events.put_nowait(('fault',reason))
        if reason and self._diagnostics:self._diagnostics.event('fault',reason)

    def connect(self):
        if self.thread and self.thread.is_alive():raise RuntimeError('already connected')
        self.stopping.clear()
        self._fault_latched=False
        self._event_overload_latched=False
        self._report('state','CONNECTING')
        self.thread=threading.Thread(target=self._run,name='ngfsk-terminal',daemon=True)
        self.thread.start()

    def command(self,kind,text=''):
        if kind not in ('begin','append','end','stop','test_cat','set_frequency','radio_status','test_ptt'):
            raise ValueError('command')
        if not self.thread or not self.thread.is_alive() or self.stopping.is_set():
            raise RuntimeError('Not connected or shutting down')
        request_id=next(self._request_sequence)
        try:self.commands.put_nowait((request_id,kind,str(text)))
        except Full:raise BufferError('control command queue full')
        return request_id

    def disconnect(self,timeout=4.):
        self.stopping.set()
        if self.thread and self.thread.is_alive() and threading.current_thread()!=self.thread:
            self.thread.join(timeout=timeout)
        finished=not (self.thread and self.thread.is_alive())
        if not finished and self._ptt is not None:
            # Emergency best-effort dekey even if a sound-card write blocks.
            # Not a substitute for an external hardware PTT timeout.
            try:self._ptt.release()
            except Exception as exc:self._report('fault',f'Emergency PTT release failed: {exc}')
        return finished

    def _on_raw_audio(self, data, overflow=False):
        if self._diagnostics is not None:
            self._diagnostics.raw_rx(data, overflow)
        measurement=self._audio_monitor.push(data)
        if measurement is not None:
            self._report('monitor_audio', measurement)

    def _make_audio(self):
        if self.audio_factory is not None:return self.audio_factory()
        if self.settings.mode=='demo':return LoopbackAudio(realtime=self.settings.loopback_realtime)
        if self.settings.mode=='qdx':
            return QDXAudio(input_device=self.settings.input_device,
                            output_device=self.settings.output_device,
                            level=self.settings.qdx_output_level,
                            raw_rx_callback=self._on_raw_audio)
        return SoundCardAudio(input_device=self.settings.input_device,
                              output_device=self.settings.output_device)

    def _make_ptt(self):
        if self.ptt_factory is not None:return self.ptt_factory()
        s=self.settings
        if s.mode=='qdx':
            radio=QDXCAT(s.ptt_port)
            try:
                radio.set_frequency(s.dial_frequency_hz)
            except Exception:
                radio.close()
                raise
            self._report('radio',{'firmware':radio.firmware,
                                  'frequency':radio.frequency_hz,
                                  'timeout':radio.cat_timeout_s,
                                  'tx':False})
            return radio
        if s.ptt_line=='Off':return NoPTT()
        return SerialLinePTT(s.ptt_port,s.ptt_line,s.ptt_active_high)

    def _start_tx(self,initial):
        if self.stopping.is_set():raise OperatorReject('Stopping; transmission inhibited')
        if self.settings.mode=='qdx' and self.settings.bench_permit is not None:
            if not permit_is_valid(self.settings.bench_permit):
                raise OperatorReject('E1 hardware TX inhibited: use separately armed controlled bench runner')
            if self._bench_tx_count>=1:
                raise OperatorReject('Bench permit is single-use; restart and rearm for another TX')
            if len(initial.encode('utf-8'))>self.settings.bench_permit.max_payload_bytes:
                raise OperatorReject('Bench TX payload exceeds authorized byte limit')
            self._bench_tx_count+=1
        if len(initial.encode('utf-8'))>self.settings.queue_limit:
            raise OperatorReject('Text exceeds TX queue limit; shorten before sending')
        try:self._controller.request_tx()
        except RuntimeError as exc:raise OperatorReject(str(exc)) from exc
        self._report('state','TX_START')
        if self.stopping.is_set():raise RuntimeError('Stopped before TX audio open')
        self._audio.close_rx()
        # Prove the audio output can start BEFORE keying CAT PTT.
        self._audio.open_tx()
        if self.stopping.is_set():raise RuntimeError('Stopped before PTT assertion')
        self._ptt.assert_tx()
        self._transmitter=StreamingTransmitter(idle_s=self.settings.idle_timeout_s,
                                               queue_limit=self.settings.queue_limit)
        self._tx_epoch=time.monotonic()
        if initial:
            self._transmitter.type_text(initial,0.)
            self._report('txtext',initial)
        first=self._transmitter.start(0.)
        self._controller.tx_started(bool(initial))
        self._tx_active=True
        self._report('status','TX — transmitting E1 synchronization')
        self._report('state','TX')
        self._play(first)

    def _play(self,audio):
        if self.stopping.is_set():return
        received=self._audio.write_tx(audio, self._receiver if self.settings.mode=='demo' else None)
        for event in received:self._receive_event(event)
        if self.settings.mode=='demo':
            records=self._receiver.pop_diagnostics()
            if records:self._report('monitor_frame',self._frame_monitor.observe(records))
        if self.settings.mode in ('qdx','qdx_sim'):self._ptt.check_health()

    def _receive_event(self,event):
        if event.kind=='DATA' and event.text:self._report('rx',event.text)
        elif event.kind=='LOSS':
            self._report('monitor_frame',self._frame_monitor.loss())
            self._report('rx_erasure',{'glyph':event.text,'is_erasure':True,'timestamp_s':event.timestamp_s})
        elif event.kind=='EOT':
            self._report('notice','Remote EOT received')
            if self._controller.state in ('ACQUIRE','RECEIVE_DATA'):
                self._controller.receiver_complete()
                self._report('state','RX')
        elif event.kind=='LOCK_LOST':
            self._report('monitor_frame',self._frame_monitor.loss())
            self._report('rx_erasure',{'glyph':event.text,'is_erasure':True,'timestamp_s':event.timestamp_s})
            self._report('notice','Receiver lost synchronization; E1 compact-sync search continues')
            if self._controller.state in ('ACQUIRE','RECEIVE_DATA'):
                self._controller.receiver_complete()
                self._report('state','RX')
        self._report('metrics',{'kind':event.kind,
                                'confidence':event.confidence,
                                'lock':getattr(event,'lock_confidence',None),
                                'frequency':event.frequency_hz})

    def _radio_report(self,frequency):
        self._report('radio',{'firmware':self._ptt.firmware,
                'frequency':frequency,'timeout':self._ptt.cat_timeout_s,
                'tx':False})

    def _process_command(self,kind,text):
        if kind in ('test_cat','set_frequency','radio_status','test_ptt'):
            if self.settings.mode not in ('qdx','qdx_sim'):
                raise OperatorReject('CAT diagnostics require QDX-M or QDX-M Simulation mode')
            if self._tx_active:
                raise OperatorReject('CAT diagnostics unavailable while transmitting')
            if kind=='set_frequency':
                try:frequency=int(text)
                except ValueError as exc:raise OperatorReject('Frequency must be an integer in Hz') from exc
                try:frequency=self._ptt.set_frequency(frequency)
                except ValueError as exc:raise OperatorReject(str(exc)) from exc
            elif kind=='test_ptt':
                self._report('state','PTT_TEST')
                if self.stopping.is_set():raise RuntimeError('Stopped before PTT test')
                try:self._ptt.test_ptt(.35)
                finally:self._report('state','RX')
                self._report('notice','PTT test passed: TX confirmed and RX confirmed')
                frequency=self._ptt.read_frequency()
            else:frequency=self._ptt.read_frequency()
            self._radio_report(frequency)
            self._report('notice','QDX CAT communication verified')
            return
        if kind=='stop':self.stopping.set();return
        if kind=='begin':
            if self._tx_active:
                raise OperatorReject('Already transmitting; use Send More Text')
            self._start_tx(text)
        elif kind=='append':
            if self.settings.mode=='qdx' and self.settings.bench_permit is not None:
                raise OperatorReject('Bench authorization allows one fixed text only; no append')
            if not self._tx_active:raise OperatorReject('Start TX before sending more text')
            try:
                age=time.monotonic()-self._tx_epoch
                self._transmitter.type_text(text,age)
            except (RuntimeError,BufferError) as exc:raise OperatorReject(str(exc)) from exc
            self._report('txtext',text)
            self._report('notice',f'Queued {len(text.encode("utf-8"))} byte(s)')
        elif kind=='end':
            if not self._tx_active:raise OperatorReject('Not transmitting')
            self._transmitter.manual_turnaround()
            self._report('state','TX_END')
            self._report('status','TX — turnaround requested, draining queue')

    def _handle_request(self,request_id,kind,text):
        try:
            self._process_command(kind,text)
        except OperatorReject as exc:
            self._report('rejected',{'id':request_id,'kind':kind,'text':text,'reason':str(exc)})
            self._report('notice','Rejected '+kind+': '+str(exc))
        else:
            self._report('accepted',{'id':request_id,'kind':kind,'text':text})

    def _drain_commands(self,block=False):
        if self.stopping.is_set():return
        if block:
            try:
                rid,kind,value=self.commands.get(timeout=.03)
                self._handle_request(rid,kind,value)
            except Empty:return
        while not self.stopping.is_set():
            try:rid,kind,value=self.commands.get_nowait()
            except Empty:break
            self._handle_request(rid,kind,value)

    def _finish_tx(self):
        # Stop audio and release PTT in a finally block; never report RX ready
        # until the guard interval has passed.
        try:
            self._audio.close_tx()
            self._controller.audio_drained()
        finally:
            # A close/drain error must not leave QDX keyed.
            self._ptt.release()
        release_at=time.monotonic()
        self._controller.ptt_released(release_at)
        while not self.stopping.is_set() and not self._controller.rx_ready(time.monotonic(),True):
            time.sleep(.01)
        self._tx_active=False;self._transmitter=None
        self._report('notice','TX audio drained; PTT release verified')
        if not self.stopping.is_set():
            self._receiver=E1StreamingReceiver(acquire_threshold=self.settings.correlation_threshold,
                loss_indicator=self.settings.loss_indicator)
            self._audio.open_rx()
            self._report('status','RX — ready')
            self._report('state','RX')

    def _run(self):
        try:
            if self.settings.mode=='qdx' and self.settings.diagnostics_dir:
                self._diagnostics=DiagnosticSession(self.settings.diagnostics_dir,
                    port=self.settings.ptt_port,input_device=self.settings.input_device,
                    dial_hz=self.settings.dial_frequency_hz)
                self._report('notice','Receiver diagnostics: '+str(self._diagnostics.directory))
            self._audio=self._make_audio()
            self._ptt=self._make_ptt()
            self._audio.open_rx()
            self._report('notice',f'{VERSION} · {PROTOCOL} · E1 sync setting: {self.settings.correlation_threshold:.3f}; complex correlation gate {max(.45,min(.90,self.settings.correlation_threshold-.16)):.3f} (experimental)')
            self._report('status',f'RX — ready ({self.settings.mode}); {PROTOCOL} {VERSION}')
            self._report('notice','E1 experimental RF mode: normal manual TX/RX enabled; NOT hardware-qualified')
            self._report('state','RX')
            while not self.stopping.is_set():
                self._drain_commands()
                if self.stopping.is_set():break
                if self._tx_active:
                    now=time.monotonic()-self._tx_epoch
                    if self.settings.mode=='qdx' and self.settings.bench_permit is not None:
                        if now>self.settings.bench_permit.max_tx_s:
                            raise RuntimeError('Bench TX duration cap reached; forced safety dekey')
                    kind,audio=self._transmitter.next_frame(now)
                    self._controller.tx_frame(kind)
                    self._report('status',f'TX — {kind.lower()}')
                    self._play(audio)
                    if kind=='EOT':self._finish_tx()
                else:
                    samples,overflow=self._audio.read_rx()
                    if self.stopping.is_set():break
                    if overflow:
                        if self._diagnostics:self._diagnostics.event('audio_overflow',{})
                        self._report('notice','Audio input overflow: RX synchronization reset')
                        self._receiver=E1StreamingReceiver(acquire_threshold=self.settings.correlation_threshold,
                loss_indicator=self.settings.loss_indicator)
                        self._controller.receiver_complete()
                        self._report('state','RX')
                    if len(samples):
                        for event in self._receiver.push(samples):self._receive_event(event)
                        records=self._receiver.pop_diagnostics()
                        if records:
                            if self._diagnostics:
                                for telemetry in records:
                                    self._diagnostics.frame(telemetry)
                            self._report('monitor_frame',self._frame_monitor.observe(records))
                        if self._receiver.state=='RECEIVE_DATA' and self._controller.state=='IDLE_RX':
                            self._controller.receive_detected();self._controller.receiver_locked()
                            self._report('status','RX — locked')
                            self._report('state','RX_LOCKED')
                        elif self._receiver.state=='IDLE_RX' and self._controller.state in ('ACQUIRE','RECEIVE_DATA'):
                            self._controller.receiver_complete()
                            self._report('state','RX')
        except Exception as exc:
            if self._diagnostics:self._diagnostics.event('exception',{'type':type(exc).__name__,'detail':str(exc)})
            self._fault_latched=True
            self._report('state','FAULT')
            self._report('fault',f'{type(exc).__name__}: {exc}')
            self._report('debug',traceback.format_exc())
        finally:
            # Attempt all release paths independently, even if another raises.
            if self._audio:
                try:self._audio.close()
                except Exception as exc:self._report('fault',f'Audio close: {exc}')
            if self._ptt:
                try:self._ptt.release()
                except Exception as exc:self._report('fault',f'PTT release: {exc}')
                try:self._ptt.close()
                except Exception as exc:self._report('fault',f'PTT close: {exc}')
            self._tx_active=False
            # Final status/state belong in the diagnostics log.  The former
            # order closed the file first, so _report() raised ValueError:
            # I/O operation on closed file during every instrumented disconnect.
            self._report('status','Disconnected')
            if not self._fault_latched:self._report('state','DISCONNECTED')
            # Detach before closing: an error during close must not cause the
            # fault reporter to write back through a closed/partially closed log.
            diagnostics=self._diagnostics
            self._diagnostics=None
            if diagnostics is not None:
                try:diagnostics.close()
                except Exception as exc:self._report('fault',f'Diagnostic file close: {exc}')
