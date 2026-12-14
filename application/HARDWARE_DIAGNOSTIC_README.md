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

# QDX-M firmware 1.10 / VOX diagnostic candidate

This is an **investigation build**, not a hardware-qualified release. The frozen v0.1.1 modem is unchanged.

## What changed
- Both firmware 1.08 and 1.10 are recognized. Firmware 1.10 is the simulator default.
- Q3 VOX response is decoded conservatively as a numeric 0=OFF / 1=ON; zero-padded OFF is accepted. Unknown replies fail closed with the exact raw response.
- A dedicated read-only `qdx_cat_readonly_probe.py` collects raw CAT responses on actual hardware.
- New tests verify firmware compatibility, disabled/enabled VOX, padding, and malformed-reply rejection.

## Critical first diagnostic
1. Quit nGFSK-Chat, WSJT-X, and serial terminal programs.
2. Connect QDX-M to laptop via USB and power it.
3. Identify its COM port.
4. Run `python qdx_cat_readonly_probe.py COM5` with your actual COM port.
5. Share the complete output, especially the `Q3;` line.

No transmitter is keyed by this diagnostic. No settings are written.

## Interpretation
- `Q30;` = VOX disabled, standard response; if original app rejected this exact result, investigate timing/port selection and log.
- `Q300;` = zero-padded disabled numeric response; this investigation build accepts it. Whether QDX hardware emits this is not yet established.
- `Q31;` = VOX enabled; app correctly refuses to operate until disabled.
- `?;`, blank, or any other reply = parsing/protocol/port problem; do not bypass the safety gate.

Note that host VOX setting and QDX firmware CAT Q3 are separate. Q3 is authoritative for firmware VOX status when properly answered.
