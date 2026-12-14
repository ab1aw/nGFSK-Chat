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

> **Legacy document from the preceding integration release.** Current instructions and verification are in [QDXM_MAINTENANCE_RELEASE.md](QDXM_MAINTENANCE_RELEASE.md) and [QDXM_MAINTENANCE_VALIDATION.md](QDXM_MAINTENANCE_VALIDATION.md).

# QDX-M USB Audio + CAT integration — experimental release

- Based on frozen `nGFSK-Chat v0.1.1 Acoustic Baseline 1`.
- Adds QDX-M firmware 1.08 CAT controller, separate watchdog thread, guarded frequency/PTT, USB mode, VOX and CAT timeout checks, and safe-fault dekey attempts.
- Adds 48kHz-to-8kHz causal streaming USB audio adapter with continuous FIR state and adjustable QDX transmit audio level.
- Adds QDX-M profile and CAT Test, PTT Test, frequency display/set, CAT configuration controls in GUI.
- Adds 12 regression tests and detailed operating/validation documents.
- **Not physically verified on a QDX-M; experimental bench integration, not RF-ready qualification.**
