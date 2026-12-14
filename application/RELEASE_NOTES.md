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

# nGFSK-Chat v0.1.1 — Demonstrable Terminal Prototype

## Delivered

- Frozen Milestone 3 **adaptive-tone** receiver and approved protocol/transmitter unchanged (source SHA-256 matches the selected baseline archive).
- Separate GUI, controller, audio, and PTT modules with no DSP code inside Tkinter callbacks.
- Simulated loopback works out-of-the-box when NumPy, SciPy and Tkinter are present.
- Optional PortAudio sound-card backend (8 kHz, mono) and optional serial RTS/DTR PTT backend.
- TX/RX text panes, device selection, explicit start/queue/end buttons, optional streaming live typing, bounded queues and fault reporting.
- RX and TX state scheduling, idle/EOT frames, PTT release sequencing, configurable 2.0 s idle and 0.2 s RX guard.
- Headless software demonstration and integration regression suite.

## Verification

- 33/33 targeted protocol, streaming, causal DSP and integration tests passed.
- Actual Tkinter window exercised in a virtual X display (Connect, transmit, decode into RX text pane).
- Real hardware audio and serial electrical PTT behavior **not tested in this environment**.
- Weak-signal fading and in-band interference limitations are unchanged from the frozen receiver.

## Safety

PTT is **OFF by default**. Serial keying must be verified for the selected adapter, driver, polarity and radio. A serial driver may glitch during port opening; use a hardware watchdog/interlock and a dummy load for initial tests. Emergency-stop logic is best-effort, not fail-safe RF certification.
