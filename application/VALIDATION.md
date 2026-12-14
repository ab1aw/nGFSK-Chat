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

# Prototype Validation Record

## Scope and freeze

Baseline: v0.1.1 protocol and the **Milestone 3 Adaptive Tone Receiver** archive. The archived `ngfsk.py`, `streaming.py`, and `receiver_dsp.py` are carried forward without source changes.

## Completed checks

- Python syntax compilation of all new modules.
- Headless software loopback: `Hello 630m! 73`, `CQ CQ DE TEST 73`, and UTF-8 `café – 73` recovered through the streaming waveform generator and causal receiver.
- Two sequential simulated transmissions recovered through the same application controller.
- GUI created and exercised under a virtual X display: Connect → Compose → Start TX / Send → Received text (simulated loopback).
- Hardware-independent integration tests: UI-independent loopback, config validation, hardware-PTT disabled in demo mode, decoder chunk boundaries, PTT release on a mocked audio failure, serial-port inactive initial state, and synthetic recorded audio through the sound-card receive-controller path.
- Inherited protocol, streaming and causal receiver regression tests retained.

## Not completed or claimed

- Physical PortAudio input/output on real sound-card devices.
- Serial PTT assertions measured electrically with a USB serial adapter.
- Radio-level two-computer operation, RF occupied-bandwidth or weak-signal qualification.
- 25–35 WPM sustained conversational usability and measured over-the-air latency.
- Strong confidence calibration or slow-fade improvement.

## Repeat these checks

```bash
python -m unittest test_prototype test_ngfsk test_streaming test_receiver_dsp -v
python loopback_demo.py 'Hello 630m! 73'
python loopback_demo.py 'café – 73'
python launch.py
```

Test the graphical UI in a desktop session with Tk support. In a headless environment, use an X virtual framebuffer or the command-line loopback test.

All hardware testing must be performed by an operator who can independently verify that the transmitter returns to an unkeyed receive condition. Use a dummy load and verified PTT polarity for initial tests.
