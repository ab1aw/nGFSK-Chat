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

# Laptop-Size GUI Maintenance Revision

This release changes **only** GUI presentation and adds an acceptance test.
The approved v0.1.1 modem, QDX-M CAT, 48 kHz audio, engine, and two-station simulation remain unchanged.

## Laptop layout
- Responsive initial window size based on the current screen, with a 620 × 460 minimum.
- **Terminal** tab: connection shortcuts, status, received/transmitted text, compose/TX buttons, simulated peer, and activity log.
- **Radio / Simulation Setup** tab: device selectors, CAT/PTT tests, radio frequency, and simulator faults.
- Independent vertical scrollbars let operators reach all controls on small screens or with large OS text scaling.
- Narrower audio-device fields and compact simulated-peer row prevent horizontal clipping.
- TX controls remain state-dependent, and text acceptance/error handling is unchanged.

## Start
`python launch.py --qdx-simulation` or `python launch.py`.

## Test
`python run_all_tests.py` (requires Tk and a display, or Xvfb on Linux).

## Scope
A GUI layout revision; **not** physical QDX-M/RF validation. No change to the frozen acoustic baseline.
