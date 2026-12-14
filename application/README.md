# Copyright Notice

Copyright (c) 2026 Michael J. Polia

Permission is granted to use, copy, and modify this software for any purpose,
including commercial internal use (use within an organization without selling
or distributing the software), provided that you do not sell, license, charge
for, or otherwise commercially distribute the software or any derivative work.

Redistribution of the original or modified software is permitted only if it is
provided free of charge, includes this license notice, and is not bundled with
any paid product, service, or monetized distribution channel. You may not offer
the software as part of a paid product or service without the express written
permission of the copyright holder.

THE SOFTWARE IS PROVIDED “AS IS”, WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED. IN NO EVENT SHALL THE AUTHORS BE LIABLE FOR ANY CLAIM, DAMAGES, OR
OTHER LIABILITY ARISING FROM THE USE OF THE SOFTWARE.

For commercial redistribution or licensing inquiries, contact:
  ab1aw@yahoo.com

# nGFSK-Chat v0.1.1 — QDX-M Maintenance + Full-System Simulation

**Start here:** [QDXM_MAINTENANCE_RELEASE.md](QDXM_MAINTENANCE_RELEASE.md).

This build corrects the QDX-M GUI/controller integration and adds a fully simulated
QDX CAT + 48 kHz USB audio path with **two independent virtual stations**.
No speaker, microphone, serial port or transmitter is required to run its simulation.

Install: `python -m pip install -r requirements.txt`

Run GUI: `python launch.py --qdx-simulation`

Run headless two-station demo: `python sim_two_station_demo.py`

Run all acceptance tests: `python run_all_tests.py`

**Protocol and frozen acoustic baseline are unchanged. Physical QDX-M RF operation is NOT certified.**

---

# nGFSK-Chat — Experimental Conversational Terminal Prototype

**Release:** Demonstrable terminal prototype, protocol **v0.1.1**.  
**DSP baseline:** the Milestone 3 **adaptive stationary-tone** receiver, frozen without incorporating the unsuccessful fading-estimator experiment.

This is a Python/Tkinter half-duplex terminal with optional live sound-card I/O and serial RTS/DTR PTT. A built-in **Simulated loopback** mode makes the same transmitted waveform and receiver usable without a radio or sound card.

**Not a qualified 630-meter weak-signal modem or a certified radio-control application.** Do initial live tests with attenuated audio or a dummy load. Regulatory permissions and safe transmitter sequencing are the operator's responsibility.

## Start in three steps

1. Install Python 3.10 or later (Python 3.13 also tested) with Tkinter, and install dependencies:

   ```bash
   python -m pip install -r requirements.txt
   ```

   On some Linux distributions, install the OS packages providing `python3-tk` and `libportaudio2`. `sounddevice` and `pyserial` are optional **for demo mode only**, but recommended if using live audio and PTT.

2. Start the application:

   ```bash
   python launch.py
   ```

3. Leave **Simulated loopback** selected. Click **Connect**, type `Hello 630m!`, then click **Start TX / Send**. The decoded text appears in **Received text**; activity shows DATA and turnaround progression. You can click **End TX** to finish without waiting for the default 2-second idle timeout.

### Command-line (no GUI)

```bash
python loopback_demo.py 'CQ CQ DE TEST 73'
python -m unittest test_prototype test_ngfsk test_streaming test_receiver_dsp -v
```

## Two-computer audio hookup

1. On both computers, select **Sound card**, and select the appropriate input and output audio devices. This prototype uses **8 kHz mono** input/output directly, with no automatic sample-rate conversion. The chosen audio devices/driver must support it.
2. Connect each computer's audio output to the radio's audio input and its audio input to the receiver's audio output, observing levels and isolation. These are **audio** signals centered at 1500 Hz; RF conversion is provided by your radio.
3. Configure PTT **Off** for manual PTT/VOX, or select a verified serial port and RTS/DTR with the tested active polarity. **PTT is Off by default.** An external interlock or timeout is recommended.
4. Click **Connect** at each end. On one end, enter a short message and click **Start TX / Send**. Additional text can be added by **Queue text** or by enabling **Stream typed characters while TX**. Click **End TX / Return to RX** to finish, or allow the idle timeout to expire.
5. Confirm that your radio is unkeyed after EOT and that the remote station returns to RX. Use a dummy load and verified transmitter sequencing for the first powered tests.

> **Hardware testing limitation:** This release has been executed with simulated loopback and synthetic audio-device input. Actual sound-card recording/playback, serial PTT electrical polarity, and two-computer/radio interoperability have **not** been physically verified in this environment.

## User controls

- **Connect / Disconnect:** open or close the audio session; selects whether the application uses loopback or sound-card devices.
- **Start TX / Send:** initiate transmission, optionally queuing the current compose text.
- **Queue text:** add text during an active TX. The queue is bounded; attempts that exceed capacity are rejected.
- **Stream typed characters while TX:** optional direct keyboard streaming, active only while transmitting. Backspace edits in already queued transmitted text are not supported; switch it off to compose and edit before sending.
- **End TX / Return to RX:** drain queued text, send EOT, unkey, then wait the hardware guard interval.
- **Idle timeout:** default 2.0 s, configurable. The mode sends protected IDLE frames while it waits.
- **RX guard:** default 0.2 s after PTT release, configurable.
- **PTT Off/RTS/DTR:** default Off. Active-high check box must match your interface, not necessarily your radio's logic.
- **Received text:** displays CRC-validated text, `�` for lost frames. Confidence is an uncalibrated receiver score, **not** a probability of correctness.
- **Transmitted / queued text:** shows text accepted by the local software queue; it does **not** prove the remote station received it.

## Architecture and future development

The physical protocol and baseline DSP are kept separate from the terminal:

| File | Responsibility |
|---|---|
| `ngfsk.py` | Unmodified v0.1.1 protocol constants, GF(7) mapping, RS(5,3), CRC, Gaussian waveform reference |
| `streaming.py` | Unmodified streaming transmitter and approved frame scheduling/half-duplex state controller |
| `receiver_dsp.py` | Frozen Milestone 3 causal adaptive-tone receive DSP |
| `prototype_io.py` | Replaceable PortAudio, simulation, and serial-PTT drivers |
| `prototype_engine.py` | Worker-thread orchestration, bounded queues, TX/RX/PPT sequencing, event delivery |
| `terminal.py` | Tkinter GUI, runs all GUI updates on its main thread |
| `launch.py` | Desktop entry point |
| `loopback_demo.py` | Headless end-to-end demonstration |
| `test_prototype.py` | Application integration, hardware-adapter mock, and safety regression tests |

**Receiver improvements later:** substitute or subclass `CausalStreamingReceiver` with the same `push(samples)->list[DSPEvent]` method; the GUI and audio drivers do not need changes. Keep the transmitted v0.1.1 format unless a future explicitly versioned protocol revision is approved. See `ARCHITECTURE.md`.

## Known limitations

- Milestone 3 receiver remains experimental; severe slow fading and some interference patterns cause frame loss.
- Current DSP uses frame-sized buffering and a two-symbol lookahead. It decodes incrementally, not character-by-character in real-time without delay.
- The 250 ms flush scheduler is honored at frame boundaries, not as an independent 250 ms airborne deadline.
- The work queue is bounded, but a slow operator or device may still experience queueing delays.
- No automatic ARQ/retransmission, message persistence, remote acknowledgments, or perfect error detection. CRC-8 collisions remain possible.
- Frequency tuning in this GUI is through the radio/audio device; it does not yet provide a graphical waterfall or a continuously adjustable software frequency-offset knob. DSP handles a bounded CFO automatically.
- Audio I/O is direct 8 kHz; other sound-card rates require a future sample-rate-conversion adapter.
- A PortAudio stream may block longer than a normal close timeout. Emergency PTT release is attempted, but hardware interlocks are required for fail-safe radio keying.
- No real 630-meter contact, audio-interface interoperability, spectrum mask or RF safety qualification has been performed.

## Reproducibility

The included protocol and DSP modules are byte-for-byte taken from the frozen Milestone 3 adaptive-tone receiver release. The prototype's new modules do not alter the on-air format. See `VALIDATION.md` for exactly what was exercised and what was not.
