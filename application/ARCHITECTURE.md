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

# Terminal Prototype — Architecture and Extension Points

## Objective

Demonstrate a **simple, extensible, robustly structured** half-duplex nGFSK-Chat terminal while retaining the approved **v0.1.1 over-the-air waveform and framing**. The receiver is frozen at the Milestone 3 adaptive-tone baseline for this prototype; future receiver development is deliberately supported without rewriting the user interface or radio/audio drivers.

## Processing graph

```text
Keyboard → Tkinter main thread → bounded command queue → worker thread
                                                        │
            ┌───────────────────────────────────────────┤
            │                                           │
        TX: StreamingTransmitter                  RX: CausalStreamingReceiver
            │                                           ▲
          7-GFSK audio                                 │
            │                                           │
        SoundCardAudio or LoopbackAudio  ─────── SoundCardAudio or LoopbackAudio
            │
        NoPTT or SerialLinePTT

Worker → bounded event queue → Tkinter main thread → text/status/metrics
```

### Thread boundaries

- Only the worker operates PortAudio, modem DSP, or serial PTT. Tkinter widget updates occur on the Tk main thread.
- Worker commands are nonblocking enqueues; event queue is bounded. A full queue results in lost low-priority RX UI events or a surfaced diagnostic, never unlimited memory growth.
- The worker switches between RX and TX: input stream closes before TX, output stream closes before PTT release, then RX resumes after a configurable guard.
- Loopback mode runs the **same** waveform generator and causal receiver, but intentionally feeds generated samples directly to the detector. It is clearly labeled simulated and does not test the audio interface.

### Stable extension points

1. **Receiver:** replace `CausalStreamingReceiver` behind a `push(audio_chunk)` → `DSPEvent` iterator and `state` attribute. Keep timing/lock telemetry optional.
2. **Audio:** implement `open_rx`, `read_rx`, `close_rx`, `open_tx`, `write_tx`, `close_tx`, `close`; inject through `PrototypeEngine._make_audio` (prefer a future public factory injection).
3. **PTT:** implement `assert_tx`, `release`, `close` with failed release reported as a serious fault. Extend for CAT control or GPIO after hardware validation.
4. **User interface:** subscribe to queue events `status`, `txtext`, `rx`, `metrics`, `notice`, `fault`. Do not call DSP from GUI callbacks.
5. **Config:** `PrototypeSettings` is an immutable dataclass; optional later JSON persistence can be added without changing the protocol.

## TX state behavior

1. Operator explicitly requests TX. RX stream closes. PTT asserts if configured; output stream starts.
2. Transmitter sends the 20-symbol acquisition preamble (and Gaussian lead-in), then consecutive 20-symbol streaming frames.
3. A frame carries up to three UTF-8 bytes and CRC-8, with the approved GF(7) RS(5,3) coding and depth-two interleaving. Protected IDLE is transmitted during pauses.
4. Operator chooses End TX, or the 2-second idle timeout elapses. Current queued bytes drain before the protected EOT frame.
5. TX completes waveform tail and normal audio stream drain, then deasserts PTT. Only after the guard does RX reopen.
6. Fault/Disconnect interrupts normal EOT and attempts PTT release; this is an emergency abort, not an orderly RF protocol turnaround.

## Safety and limitations

- Serial PTT starts in a requested inactive condition, but some OS/USB-serial drivers can glitch RTS/DTR during open. **Never rely on software alone for RF safety.**
- Backend errors are surfaced to the GUI and trigger independent audio shutdown and PTT-release attempts.
- Ordinary live audio uses 8 kHz 32-bit float mono via PortAudio (`sounddevice`); device/driver compatibility must be confirmed by the user.
- Receiver confidence metrics are heuristic, not calibrated probabilities. Loopback success does not qualify fading, interference, or RF operation.
