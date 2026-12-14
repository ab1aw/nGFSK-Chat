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

# nGFSK-Chat v0.1.1 — QDX-M Maintenance + Two-Station Full-System Simulation

**Release type:** software-validated experimental integration, built from QDX-M USB/CAT Integration release. Protocol v0.1.1 frozen. **Not RF-qualified.**

**Target hardware:** QRP Labs QDX-M firmware 1.08, USB virtual COM and 48 kHz audio.

## Part A — GUI / controller / CAT corrections

- Three transmit controls retained, clarified as **Start TX / Send Text**, **Send More Text**, and **End TX (Return to RX)**. Enabled only in valid application states. Configuration inputs cannot change while connected; CAT/frequency changes are disabled during TX.
- Text is cleared from the compose widget **only after** the controller issues an identified `accepted` acknowledgment. `rejected` preserves the original draft, including for RX-locked starts, append before TX, full TX queues, and oversized initial messages. The composition widget temporarily locks while a request is pending.
- Stream-typed characters, if enabled during TX, are forwarded without inserting them into the compose area; accepted characters are visibly echoed in the **queued / transmitted (local log)** pane. If the request cannot enter the controller queue, the keystroke remains in compose instead. Do not interpret this pane as evidence of received RF.
- Common operator rejections are nonfatal. Worker errors and failed hardware operations latch the **FAULT** banner and perform best-effort dekey before disconnect. Failure to verify `TQ0;` is a fault, never a false RX confirmation.
- **Test PTT** now actually executes a short `TX;`/`TQ1;`/`RX;`/`TQ0;` sequence through the production radio driver, with `release()` in a `finally` block. On physical QDX-M, the GUI requires a dummy-load confirmation.
- QDX firmware 1.08 connection sets and verifies VFO-A simplex (`FR0;`, `FT0;`, `SP0;`) and checks `FR;`, `FT;`, `SP;`, `RT;` immediately before TX. RIT, split, or unexpected VFO state inhibits transmission.
- Dial frequency is confirmed before TX. A **100 Hz extra guard** is required inside the 472–479 kHz band in addition to the seven nominal RF tone centers. This is a safety margin, **not** a regulatory or spectral measurement.
- QDX timeout-enabled check and background watchdog remain active; no CR/LF is added to CAT. The radio is explicitly returned to RX at connection, normal shutdown, failure cleanup, and deliberate dekey.
- RX overflow resets receiver synchronization; activity and text panes are bounded to avoid unbounded growth. Simple settings (dial, audio level, timeout, simulation parameters, serial port) persist in `~/.ngfsk_chat_qdxm.json`. The app never auto-connects or auto-transmits.

## Part B — Full-system, no-hardware QDX-M simulation

**QDX-M Simulation (2 stations)** is a new GUI profile requiring **no external QDX, serial port, sound card, laptop speaker, or microphone**.

- Simulation uses the actual `PrototypeEngine`, streaming transmitter, v0.1.1 7-GFSK modem, production `QDXCAT` client, production `QDXAudio` 8↔48 kHz FIR adapter, and causal receiver. Only the external device behavior is emulated (`qdx_sim.py`).
- Two independent controllers A and B are connected by a 48 kHz in-memory audio channel. Station B receives through the normal `read_rx()` path, not by direct injection into station A's TX receiver.
- Virtual radio implements documented `RX;`, `TX;`, `TQ;`, `VN;`, `FA;`, `MD;`, `FR;`, `FT;`, `SP;`, `RT;`, `Q3;`, `QB;`, `QC;` plus VFO configuration and CAT timeout behavior. Unexpected commands yield `?;`.
- GUI includes simulated station B receive pane and **Peer Reply** control for a reverse-direction QSO. Simulation settings include noise standard deviation, CFO, fading, and drop probability. Simulation-only buttons can inject CAT disconnection, audio I/O failure, or receive overflow.
- Programmatic simulator additionally supports gain, clipping, interfering tone, simulated sample-clock mismatch, deterministic RNG seed, blocked audio writes, and CAT TX/dekey/frequency failures. These are behavior models, not claims of physical QDX fidelity.
- Legacy **Simulated loopback** remains available as a faster DSP-only demonstration.
- `sim_two_station_demo.py` performs a complete A→B and B→A exchange using the same production integration path without Tk.

## Quick start — no hardware

```bash
python -m pip install -r requirements.txt
python launch.py --qdx-simulation
```

1. Select **QDX-M Simulation (2 stations)** (preselected by `--qdx-simulation`).
2. Click **Connect**. The virtual radio identifies as firmware `1_08` and sets frequency to 474000 Hz.
3. Enter `HELLO TEST 73` in Compose; press **Start TX / Send Text**.
4. When TX begins press **End TX (Return to RX)**. Station B's pane should display the exact text.
5. Wait for Station A to return to RX and for station B to see EOT, then click **Peer Reply**. A should display B's message in Received text.
6. In RX, **Test CAT / Read** and **Test PTT** exercise the production CAT controller against the virtual radio. Testing PTT in simulator mode cannot key any physical hardware.
7. For recovery testing, disconnect/reconnect and change simulation noise/CFO/fading settings or inject one of the simulation failures.

For an automated, headless two-party demo:

```bash
python sim_two_station_demo.py
```

## Quick start — physical QDX-M firmware 1.08

1. Use a suitable 50-ohm dummy load for initial transmit tests. Ensure radio 630m band hardware and filters are correct.
2. Connect QDX-M USB. Select **QDX-M (USB + CAT)** and its actual USB input/output sound devices, serial COM port, USB/CAT PTT, desired dial frequency, and QDX audio level.
3. Click **Connect**. The app demands firmware `1_08`, VOX disabled, CAT timeout enabled, USB mode, verified VFO-A simplex and 48 kHz audio support.
4. First run **Test CAT / Read**; with the dummy load connected run **Test PTT**. Verify RX status and QDX indications.
5. Only then attempt short transmissions. Actual QDX-M RF tracking and spectral fidelity of Gaussian 7-GFSK **have not been qualified**.

**Important CAT restriction:** Never send a carriage return or newline to the QDX CAT interface; QDX interprets Enter as a request to enter its terminal application instead of CAT. One host process at a time owns the COM port. Never run WSJT-X and nGFSK-Chat CAT against the same port simultaneously.

## Testing

```bash
python run_all_tests.py
```

The runner executes backend tests in one interpreter and GUI tests in another, using `xvfb-run` on headless Linux when present; this isolates Tcl object lifetimes from the modem's background watchdog threads. A missing virtual display makes the full acceptance suite **incomplete**, rather than silently reporting a successful GUI test.

## Software tests and physical limitations

Software tests verify CAT protocol formatting and state, PTT sequencing, 48 kHz stream adapter and resampling, two-station message exchanges, error handling, GUI control state and text preservation, plus prior protocol/receiver regression tests.

The following **remain unverified on physical QDX-M hardware**: USB enumeration/driver timing, actual 48 kHz stream behavior, radio CAT latency and watchdog behavior, PTT state following complete USB loss, QDX frequency tracking of a 32 ms Gaussian CPFSK symbol, spectral purity/occupied bandwidth, 630 m over-the-air reception, and weak-signal qualification. Use dummy load and independent RF measurement before on-air testing.

## Modified source

- `prototype_engine.py`: request acknowledgments, recoverable control errors, RX/TX states, diagnostic PTT action, overflow handling and fault latching.
- `terminal.py`: explicit operator states, draft preservation, live typing feedback, two-station GUI and simulation controls, saved settings.
- `qdxm.py`: VFO/split/RIT safeguards, guarded PTT diagnostic, RF guard margin.
- `qdx_sim.py`: new fully virtual QDX CAT and USB 48 kHz audio hardware.
- `test_qdxm.py`: expanded mock for newly required CAT commands.
- `test_maintenance.py`, `test_gui_acceptance.py`: additional regression and GUI tests.
- `run_all_tests.py`, `sim_two_station_demo.py`: test and demonstration scripts.

**Frozen protocol modules:** `ngfsk.py`, `streaming.py`, `receiver_dsp.py` are not modified in this release. The pre-existing acoustic baseline is unchanged.
