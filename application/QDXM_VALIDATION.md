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

# QDX-M integration validation record — 2026-11-10

**Software implementation status:** completed in this build. **Hardware qualification:** not performed; no QDX-M or RF test instrument is connected to this execution environment.

## Executed checks

- Inherited modem/controller tests: **33/33 passed**.
- QDX-M CAT simulator, sample-rate adapter and controller tests: **12/12 passed**.
- Combined suite: **45/45 passed**, run with `python -m unittest test_prototype test_ngfsk test_streaming test_receiver_dsp test_qdxm test_qdx_integration -q`.
- Tkinter GUI launched in a virtual display. QDX mode, CAT auto-selection, dial-frequency entry and command controls instantiated successfully.
- Frozen modem files compared byte-for-byte to Acoustic Baseline 1: **ngfsk.py**, **streaming.py**, **receiver_dsp.py** were all unchanged.

## What these tests cover

The CAT simulator asserts exact semicolon-terminated commands, firmware validation, readback of 11-digit Hz frequencies, startup RX dekey, verified USB mode, watchdog/VOX checks, TX/RX readback, watchdog polling, out-of-band frequency rejection and failure on mismatched frequency. The controller tests verify CAT diagnostic commands, normal TX-to-RX sequencing and best-effort dekey following both audio and CAT faults.

The 48-kHz audio adapter tests verify exact 6:1 sample counts, chunk-invariant causal interpolation, chunk-invariant decimation, correct 48-kHz PortAudio stream parameters and final-filter-tail drain. These tests do not establish physical 24-bit USB host conversion or RF signal accuracy.

## Physical acceptance tests still required

1. Confirm QDX-M firmware 1.08 and its actual `VN;`, `FA;`, `MD;`, `Q3;`, `QB;`, `QC;`, `TQ;` responses.
2. Confirm QDX audio input/output at 48 kHz mono through sounddevice/PortAudio on the user's OS and driver.
3. Connect a 50-ohm dummy load; verify the selected band name/filter configuration for the QDX-M's 630m hardware.
4. CAT PTT test and independent observation that QDX reliably returns to RX after completion and after faults/disconnect.
5. Measure QDX audio input threshold behavior with the adapter's level parameter and verify that system sounds cannot key TX.
6. Measure **RF** frequency transition accuracy, phase/frequency shaping, occupied bandwidth, keying transient, and decode with a separate receiver. QDX frequency-measurement synthesizer may alter the Gaussian CPFSK waveform.
7. Verify QDX's own CAT timeout behavior with the host connection interrupted while TX is active, under controlled dummy-load conditions.
8. Test two radio systems at safe attenuation before any over-the-air operation.

**Do not mark any of these physical acceptance checks as passed without observed equipment data.**
