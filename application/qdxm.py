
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
"""QDX-M (firmware 1.08 / 1.10) guarded CAT control and streaming 48k/8k audio.

Only documented QRP Labs firmware 1.08 / 1.10 semicolon-terminated CAT commands.
No CR/LF is ever sent. No EEPROM-changing commands are used.
"""
from __future__ import annotations
import re
import threading
import time
import numpy as np
from scipy.signal import firwin, lfilter

QDX_RATE = 48000
DSP_RATE = 8000
FACTOR = 6
MIN_DIAL_HZ = 472000
MAX_DIAL_HZ = 479000
AUDIO_CENTER_HZ = 1500
# The 7-GFSK tone states run from 1440 to 1560 Hz.
MIN_AUDIO_HZ = 1440
MAX_AUDIO_HZ = 1560
RF_GUARD_HZ = 100  # conservative software-only occupied-spectrum clearance


class CATError(RuntimeError):
    pass


class QDXCAT:
    """Thread-safe USB CAT radio controller with independent TX watchdog keepalives."""
    def __init__(self, port: str, *, baudrate=9600, serial_factory=None,
                 strict_firmware=True):
        if not port:
            raise ValueError('QDX-M virtual serial port is required')
        if serial_factory is None:
            try:
                import serial
            except ImportError as exc:
                raise RuntimeError('Install pyserial to use QDX-M CAT') from exc
            serial_factory = serial.Serial
        self._serial = serial_factory(port=port, baudrate=baudrate, timeout=.5,
                                      write_timeout=.5, rtscts=False, dsrdtr=False)
        self._lock = threading.RLock()
        self._watchdog_stop = threading.Event()
        self._watchdog_thread = None
        self._watchdog_fault = None
        self._tx = False
        self.firmware = ''
        self.frequency_hz = None
        self.cat_timeout_s = None
        self.strict_firmware = bool(strict_firmware)
        try:
            # Fail safe on connection; do not assume prior state was RX.
            self.release()
            self._check_receive()
            v = self.query('VN')
            if not re.fullmatch(r'VN1_(?:08|10)(?:_[A-Za-z0-9]+)?;', v):
                if self.strict_firmware:
                    raise CATError(f'Expected QDX firmware 1.08 or 1.10, radio reports {v!r}')
            self.firmware = v[2:-1]
            self._check_usb()
            self._enforce_simplex()
            vox = self.query('Q3')
            # Decode the documented 0/1 value, not a single hard-coded reply string.
            # Some hosts/firmware may zero-pad numeric CAT fields. Never treat
            # malformed/unknown responses as VOX OFF.
            if self.parse_vox_reply(vox) != 0:
                raise CATError(f'QDX VOX is enabled (Q3 reply {vox!r}); disable VOX before CAT operation')
            watchdog = self.query('QB')
            if watchdog != 'QB1;':
                raise CATError(f'QDX CAT transmit timeout must remain enabled: {watchdog!r}')
            timeout_result = self.query('QC')
            match = re.fullmatch(r'QC(\d+);', timeout_result)
            if not match or int(match.group(1)) < 3:
                raise CATError(f'QDX CAT timeout is missing or too short: {timeout_result!r}')
            self.cat_timeout_s = int(match.group(1))
            self.frequency_hz = self.read_frequency()
        except Exception:
            try:
                self.release()
            finally:
                self._serial.close()
            raise

    @staticmethod
    def parse_vox_reply(response):
        """Parse Q3 numeric 0/1 conservatively; report raw response on failure.

        A Q3-prefixed zero-padded decimal 0 is OFF, 1 is ON.
        Unexpected characters or values are errors, never silently allowed.
        """
        match = re.fullmatch(r'Q3(\d+);', response)
        if not match:
            raise CATError(f'Invalid QDX VOX CAT reply {response!r}; expected Q3<0|1>;')
        value = int(match.group(1))
        if value not in (0, 1):
            raise CATError(f'Invalid QDX VOX setting {value} from {response!r}')
        return value

    def _exchange(self, command, expected=None):
        if not re.fullmatch(r'[A-Z0-9]+;', command):
            raise ValueError('Invalid CAT command: no whitespace, CR, or LF permitted')
        with self._lock:
            if self._watchdog_fault is not None:
                # RX release is still allowed on failure.
                if command not in ('RX;', 'TQ;'):
                    raise CATError('CAT watchdog failed: '+str(self._watchdog_fault))
            self._serial.reset_input_buffer()
            self._serial.write(command.encode('ascii'))
            self._serial.flush()
            if expected is None:
                return ''
            buffer = bytearray()
            deadline = time.monotonic() + 1.25
            while time.monotonic() < deadline and len(buffer) < 128:
                part = self._serial.read(1)
                if not part:
                    continue
                buffer.extend(part)
                if part == b';':
                    # QDX-M firmware 1.10 has been observed to place one NUL
                    # immediately before the semicolon for Q3/QB/QC replies.
                    # Keep strict ASCII and reject NUL elsewhere or repeated NUL.
                    raw = bytes(buffer)
                    if raw.endswith(b'\x00;'):
                        raw = raw[:-2] + b';'
                    if b'\x00' in raw:
                        raise CATError(f'Unexpected NUL in QDX response to {command!r}: {bytes(buffer)!r}')
                    try:
                        result = raw.decode('ascii', errors='strict')
                    except UnicodeDecodeError as exc:
                        raise CATError(f'Non-ASCII QDX response to {command!r}: {bytes(buffer)!r}') from exc
                    if result == '?;':
                        raise CATError(f'QDX rejected {command!r}')
                    if not result.startswith(expected):
                        raise CATError(f'Unexpected QDX response to {command!r}: {result!r}')
                    return result
            raise CATError(f'QDX CAT response timeout: {command!r}')

    def query(self, name):
        return self._exchange(name+';', expected=name)

    def _check_usb(self):
        mode = self.query('MD')
        if mode != 'MD2;':
            self._exchange('MD2;')
            if self.query('MD') != 'MD2;':
                raise CATError('Unable to select QDX upper sideband mode')

    def _enforce_simplex(self):
        """QDX 1.08/1.10: explicitly select VFO-A simplex; never TX in split/RIT."""
        # Both FR and FT set VFO operating mode on this radio.
        for setter in ('FR0;', 'FT0;', 'SP0;'):
            self._exchange(setter)
        self._check_simplex()

    def _check_simplex(self):
        status = {name:self.query(name) for name in ('FR','FT','SP','RT')}
        expected = {'FR':'FR0;', 'FT':'FT0;', 'SP':'SP0;', 'RT':'RT0;'}
        for name, reply in status.items():
            if reply != expected[name]:
                raise CATError(f'Unsupported active VFO/split/RIT state {name}: {reply!r}')

    def _check_receive(self):
        result = self.query('TQ')
        if result != 'TQ0;':
            raise CATError(f'QDX did not confirm receive mode: {result!r}')

    def read_frequency(self):
        reply = self.query('FA')
        match = re.fullmatch(r'FA(\d{11});', reply)
        if not match:
            raise CATError(f'Invalid QDX frequency response: {reply!r}')
        self.frequency_hz = int(match.group(1))
        return self.frequency_hz

    @staticmethod
    def _check_frequency(freq):
        freq = int(freq)
        if not (MIN_DIAL_HZ <= freq <= MAX_DIAL_HZ):
            raise ValueError('QDX-M dial must be within 472000–479000 Hz')
        if not (MIN_DIAL_HZ+RF_GUARD_HZ <= freq + MIN_AUDIO_HZ and
                freq + MAX_AUDIO_HZ <= MAX_DIAL_HZ-RF_GUARD_HZ):
            raise ValueError('7-GFSK frequencies plus 100 Hz guard must remain inside 472–479 kHz')
        return freq

    def set_frequency(self, freq):
        freq = self._check_frequency(freq)
        if self._tx:
            raise CATError('Frequency cannot be changed while transmitting')
        self._exchange(f'FA{freq:011d};')
        actual = self.read_frequency()
        if actual != freq:
            raise CATError(f'QDX frequency readback mismatch: expected {freq}, got {actual}')
        return actual

    def _watchdog_loop(self):
        interval = max(.5, min(3., self.cat_timeout_s / 3.))
        while not self._watchdog_stop.wait(interval):
            if not self._tx:
                return
            try:
                status = self.query('TQ')
                if self._watchdog_stop.is_set():
                    return
                if status != 'TQ1;':
                    raise CATError('QDX unexpectedly dekeyed during TX: '+status)
            except Exception as exc:
                if self._watchdog_stop.is_set():
                    return
                self._watchdog_fault = exc
                self._tx = False
                try:
                    self._exchange('RX;')
                except Exception:
                    pass
                return

    def assert_tx(self):
        if self._tx:
            return
        if self._watchdog_fault:
            raise CATError('Unresolved CAT watchdog fault: '+str(self._watchdog_fault))
        if self.frequency_hz is None:
            raise CATError('Radio frequency has not been read/verified')
        self._check_frequency(self.frequency_hz)
        expected_frequency = self.frequency_hz
        if self.read_frequency() != expected_frequency:
            raise CATError('Frequency changed before TX')
        self._check_usb()
        self._check_simplex()
        self._check_receive()
        self._exchange('TX;')
        if self.query('TQ') != 'TQ1;':
            self._exchange('RX;')
            raise CATError('QDX did not confirm transmit state')
        self._tx = True
        self._watchdog_stop.clear()
        self._watchdog_thread = threading.Thread(target=self._watchdog_loop,
                                                  name='qdx-cat-watchdog', daemon=True)
        self._watchdog_thread.start()

    def test_ptt(self, duration=.35):
        """Key briefly only after all normal TX interlocks; dekey in finally."""
        if not (0.05 <= duration <= 1.0):
            raise ValueError('PTT test duration must be 0.05–1.0 s')
        try:
            self.assert_tx()
            time.sleep(duration)
        finally:
            self.release()
        self._check_receive()
        return True

    def check_health(self):
        if self._watchdog_fault is not None:
            raise CATError('QDX CAT watchdog failed: '+str(self._watchdog_fault))
        if not self._tx:
            raise CATError('QDX is no longer in verified transmit state')

    def release(self):
        self._tx = False
        self._watchdog_stop.set()
        # Never join watchdog while holding serial lock. Do not suppress failures.
        self._exchange('RX;')
        self._check_receive()

    def close(self):
        try:
            self.release()
        finally:
            if self._watchdog_thread is not None:
                self._watchdog_thread.join(timeout=1.5)
            self._serial.close()


class StatefulResampler:
    """Causal streaming FIR interpolator/decimator, exact rational factor 6.

    The filter state and decimation clock persist across API calls, avoiding
    boundary artifacts when frames and PortAudio buffers are split differently.
    """
    def __init__(self):
        self.taps = firwin(97, 3300, fs=QDX_RATE, window=('kaiser', 8.0))
        self._tx_state = np.zeros(len(self.taps)-1, dtype=float)
        self._rx_state = np.zeros(len(self.taps)-1, dtype=float)
        self._rx_phase = 0

    def upsample(self, samples):
        samples=np.asarray(samples, dtype=float).reshape(-1)
        if not samples.size:
            return np.empty(0, dtype=np.float32)
        up=np.zeros(samples.size*FACTOR, dtype=float)
        up[::FACTOR]=samples
        result,self._tx_state=lfilter(self.taps*FACTOR, [1.], up, zi=self._tx_state)
        return result.astype(np.float32)

    def downsample(self, samples):
        samples=np.asarray(samples, dtype=float).reshape(-1)
        if not samples.size:
            return np.empty(0, dtype=float)
        filtered,self._rx_state=lfilter(self.taps,[1.],samples,zi=self._rx_state)
        start=(-self._rx_phase)%FACTOR
        result=filtered[start::FACTOR]
        self._rx_phase=(self._rx_phase+samples.size)%FACTOR
        return result

    def flush_tx(self):
        result,self._tx_state=lfilter(self.taps*FACTOR,[1.],
                         np.zeros(len(self.taps)-1),zi=self._tx_state)
        return result.astype(np.float32)


class QDXAudio:
    """48kHz PortAudio duplex adapter around existing 8kHz modem samples."""
    def __init__(self,input_device=None,output_device=None, *, level=1.0, sd_module=None, raw_rx_callback=None):
        if not 0.1<=level<=1.0:
            raise ValueError('QDX output amplitude factor must be 0.1–1.0')
        if sd_module is None:
            try:import sounddevice as sd_module
            except ImportError as exc:raise RuntimeError('Install sounddevice') from exc
        self.sd=sd_module
        self.input_device=input_device
        self.output_device=output_device
        self.level=level
        self.raw_rx_callback=raw_rx_callback
        self.rx=None
        self.tx=None
        self._resampler=StatefulResampler()
        # Validate both 48 kHz channels before CAT PTT can be asserted.
        if hasattr(self.sd,'check_input_settings'):
            self.sd.check_input_settings(device=self.input_device,
                                         samplerate=QDX_RATE,channels=1,dtype='float32')
        if hasattr(self.sd,'check_output_settings'):
            self.sd.check_output_settings(device=self.output_device,
                                          samplerate=QDX_RATE,channels=1,dtype='float32')

    def open_rx(self):
        self.close_rx()
        self._resampler=StatefulResampler()
        self.rx=self.sd.InputStream(samplerate=QDX_RATE,channels=1,dtype='float32',
                                     blocksize=6144,device=self.input_device)
        self.rx.start()

    def read_rx(self):
        if self.rx is None:raise RuntimeError('QDX receive stream is closed')
        data,overflow=self.rx.read(6144)
        if self.raw_rx_callback is not None:
            self.raw_rx_callback(data[:,0],bool(overflow))
        return self._resampler.downsample(data[:,0]),bool(overflow)

    def close_rx(self):
        if self.rx is not None:
            stream,self.rx=self.rx,None
            try:stream.stop()
            finally:stream.close()

    def open_tx(self):
        self._resampler=StatefulResampler()
        self.tx=self.sd.OutputStream(samplerate=QDX_RATE,channels=1,dtype='float32',
                                      blocksize=6144,device=self.output_device)
        self.tx.start()

    def write_tx(self,audio,receiver=None):
        if self.tx is None:raise RuntimeError('QDX output is closed')
        block=np.asarray(audio,dtype=float).reshape(-1)
        if self.level != 1.:
            block=block*self.level
        # The approved modem normally peaks at 0.5; scale toward 0.95 for QDX
        # threshold detection without clipping and without touching DSP code.
        up=self._resampler.upsample(block*1.9)
        self.tx.write(up.reshape(-1,1))
        return []

    def close_tx(self):
        if self.tx is not None:
            stream,self.tx=self.tx,None
            try:
                tail=self._resampler.flush_tx()
                if len(tail):stream.write(tail.reshape(-1,1))
                stream.stop()
            finally:stream.close()

    def close(self):
        try:self.close_tx()
        finally:self.close_rx()
