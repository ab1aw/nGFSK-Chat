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

# nGFSK-Chat v0.1.1 — Maintenance Integration Acceptance Record

**Date:** 2026-11-11. **Target:** QRP Labs QDX-M firmware 1.08.

## Results from current execution environment

| Check | Result | Method / limitation |
|---|---|---|
| Original protocol and receiver unchanged | PASS | SHA-256 equality of `ngfsk.py`, `streaming.py`, `receiver_dsp.py` against frozen Acoustic Baseline 1 ZIP |
| Backend tests | **60 / 60 passed** | `python -m unittest test_ngfsk test_streaming test_receiver_dsp test_prototype test_qdxm test_qdx_integration test_maintenance -v` |
| Actual Tk GUI acceptance tests | **7 / 7 passed** | Tkinter run with Xvfb using `run_all_tests.py`, in separate interpreter to avoid Tk/watchdog finalization interference |
| Full acceptance suite | **67 / 67 passed** | `python run_all_tests.py` (separate backend and GUI processes), exit status 0 |
| A→B and B→A independent virtual stations | PASS | `python sim_two_station_demo.py` printed both transmissions correctly; no physical hardware used |
| CAT driver with simulated firmware 1.08 | PASS | Startup `RX`, firmware, mode, VOX, timeout, simplex VFO, frequency readback, TX and RX query sequences |
| 8↔48 kHz stateful resampling | PASS | Chunk-boundary invariance, device-stream emulation, full two-station path |
| GUI text handling | PASS | Draft preserved on command rejection/fault; clear only after accepted request; live-typing echoes |
| GUI state/controls | PASS | RX/TX control state, CAT lock, simulated peer button, actual `Test PTT` dispatch |
| Error and fault handling | PASS for injected cases | CAT disconnect, audio failure, queue overflow, RX overflow, VFO/RIT/split mismatch, bad frequency, unverified dekey |
| Physical QDX-M USB connectivity and RF | **NOT TESTED** | Requires a real QDX-M firmware 1.08, its USB device drivers and an RF dummy-load setup |

## How to reproduce

```bash
python -m pip install -r requirements.txt
python run_all_tests.py
python sim_two_station_demo.py
python launch.py --qdx-simulation
```

`run_all_tests.py` reports an incomplete run if no virtual or physical GUI display is available. On headless Linux install `xvfb-run` for graphical acceptance tests. `python -m unittest discover` inside one process is **not** the recommended acceptance path because Tk objects and the CAT watchdog must be lifetime-isolated across interpreters.

## Explicit limits of verification

The simulator **models** QDX firmware CAT and 48 kHz audio devices, but cannot establish actual USB enumeration, real sounddevice buffering, QDX-M audio-frequency estimation fidelity, RF Gaussian-frequency transition tracking, RF spectral occupancy, power output, shutdown after physical USB disconnection, or 630-meter weak-signal performance. Those remain separate dummy-load and RF qualification requirements.

The software-only guard of 100 Hz inside the amateur band is not a measured occupied bandwidth. Operators remain responsible for lawful frequencies, transmissions and power levels.

## Frozen components

- `ngfsk.py` SHA-256: `8533fcf43e33f90dd55eeb06aac0985ad3fe32e1dfc7750e6edeae02aba68609`
- `streaming.py` SHA-256: `f6c5b20fbf4646ac55f357dffa6cde4072d0c0d417b320bc21b46e47d8766cfd`
- `receiver_dsp.py` SHA-256: `0d53b3b2de4c151892babd8ca1c2bfc8113c7ea5ad4974c7accb91dd731ca55e`

These hashes match the frozen Acoustic Baseline 1 file contents exactly. No approved on-air protocol change was made.
