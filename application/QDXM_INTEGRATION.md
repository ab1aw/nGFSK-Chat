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

# nGFSK-Chat v0.1.1 — QDX-M integration release

**Target:** QRP Labs QDX-M running firmware **1.08**. **Status:** software-validated integration, **NOT physically QDX-M/RF verified**.

The original `ngfsk.py`, `streaming.py`, and `receiver_dsp.py` are byte-for-byte identical to **Acoustic Baseline 1**. Do not modify that frozen baseline. QDX-M integration is kept in `qdxm.py` and small GUI/controller adaptations.

## Install and launch

1. Extract this release into a **new folder** on each laptop; keep the frozen Acoustic Baseline 1 archive separate.
2. Install Python 3.10+ with Tkinter; execute `python -m pip install -r requirements.txt`.
3. Connect the QDX-M over USB and power it from the **manufacturer-approved regulated supply**; for initial transmitter tests attach a suitable **50-ohm dummy load** to the QDX-M RF connector.
4. Ensure the QDX-M reports an input and output sound device (usually **QRP Labs QDX Transceiver**) and a virtual serial port (e.g. `COMx` on Windows or `/dev/ttyACMx` on Linux).
5. Stop WSJT-X and all other CAT/serial users before connecting nGFSK-Chat. **One application at a time can own the QDX-M COM port.** On Linux, background modem-detection services can interfere with QDX CAT; consult the manual before modifying system services.
6. Start `python launch.py` and select **QDX-M (USB + CAT)**. Choosing that mode automatically changes the PTT selector to **CAT** and tries to select QDX-labeled audio devices.
7. Select the *actual* QDX input and output audio devices. Select the QDX virtual COM port; it may be unnamed, so verify in your OS device manager or by unplug/replug. Enter a dial frequency in Hz; default `474000` produces nominal RF GFSK states from **475440 to 475560 Hz** (USB upper sideband).
8. Click **Connect**. The application commands `RX;`, verifies `TQ0;`, requests firmware (`VN;`, accepting firmware 1.08), checks/sets USB (`MD2;`), verifies VOX is off (`Q3;`), confirms CAT timeout enabled (`QB;`), reads timeout (`QC;`), and sets/reads back the dial (`FA...;` then `FA;`). Connection fails if requirements are not met.
9. Use **Test CAT / Read** to verify the frequency and status without transmitting.
10. With a dummy load, click **Test PTT**, acknowledge its explicit warning, and watch for the QDX-M state to switch TX then RX. This keys CAT **without generating modem audio** for approximately 0.35 seconds. Confirm with independent hardware observation. Do not conduct first tests on an antenna.
11. For the first audio/RF test, enter `TEST 123` and click **Start TX / Send**. Confirm TX audio reaches the QDX, the transmitter dekeys, and the RF waveform has been safely measured. Avoid on-air transmission until its RF frequency trajectory and occupied bandwidth have been checked.
12. Only after bench tests, try a second QDX-M or compatible receiver at appropriate RF attenuation. `End TX / Return to RX` requests EOT and audio drain followed by CAT `RX;` and a guard interval.

### QDX specifics and safety

- QDX USB audio uses **48,000 samples/s**. The unchanged modem uses **8,000 samples/s**. `StatefulResampler` in `qdxm.py` handles *causal* factor-six FIR interpolation/decimation with state retained across frames. No external software resampler is required. The device is opened as float32 mono through PortAudio; the USB interface may physically be 24-bit stereo, with conversion handled by the driver.
- `QDXCAT` uses only documented Kenwood-style commands. CAT is ASCII with **semicolon terminators and no CR/LF**; a carriage return enters QDX terminal-app mode, where normal CAT will stop working.
- The QDX-M must be configured for the **630-meter hardware/band definition** and appropriate filtering. The manual notes the band name `630` triggers special low-frequency oscillator treatment. The frequency guard checks the entire 1440–1560 Hz GFSK audio-derived RF span within 472–479 kHz; this is not a substitute for local licensing or spectral-emission compliance.
- QDX's onboard **CAT TX timeout MUST remain enabled** and at least 3 s. `QDXCAT` polls `TQ;` from a separate watchdog thread during transmission so the radio sees recurring CAT traffic. A lost CAT response produces a fault and an attempted `RX;`. Polling is independent of Tkinter; if the host freezes completely, the QDX hardware timeout remains the last resort.
- The initial QDX output-level multiplier is **1.0**, and the adapter scales the modem's usual ~0.5 amplitude toward ~0.95 to cross QDX's transmit-audio detection threshold. It is configurable from **0.1 to 1.0** in the GUI. This adapter-level scaling changes **no modem bits or DSP waveform timing**. QDX has a frequency-controlled synthesizer and is not a normal linear SSB transmitter. Do not infer RF modulation fidelity from audio connection alone.
- QDX RX/ TX commands are `RX;` and `TX;`; `TQ;` confirms state. `RX;` is used on connect, EOT, disconnect and error. If USB CAT fails, successful dekey cannot be guaranteed; **turn off DC power or use a hardware cutoff if the transceiver remains transmitting**. Check the indicator and RF output, not merely the GUI status.
- QDX default audio-measurement minimum of 480 samples at 48 kHz corresponds to 10 ms. The 32 ms nGFSK symbol is longer, but transition fidelity is **not** established. Assess RF with an SDR/frequency-measuring receiver and dummy load before on-air tests.
- **DO NOT route operating-system notification audio** to QDX USB output. Keep QDX VOX disabled. `Q3;` must report `Q30;`.
- A COM port already opened by WSJT-X cannot be opened simultaneously by nGFSK-Chat. You do not create a COM port; QDX-M enumerates its own virtual COM port.

## QDX CAT quick reference

| Operation | Command / response |
|---|---|
| Request receive | `RX;` then `TQ;` → `TQ0;` |
| Request transmit | `TX;` then `TQ;` → `TQ1;` |
| Query frequency | `FA;` → `FA` + **11 decimal digits** + `;` |
| Set frequency (474,000 Hz) | `FA00000474000;` then readback |
| Select USB | `MD2;` then `MD;` → `MD2;` |
| Query firmware | `VN;` → `VN1_08;` (or version suffix) |
| CAT watchdog | `QB;` → `QB1;`, `QC;` → `QC` + seconds + `;` |
| Check VOX disabled | `Q3;` → `Q30;` |

The `9600` setting is used when opening the virtual serial port, although its baud rate is not significant for USB CDC. No terminal-mode commands, EEPROM updates, or undocumented CAT commands are used.

## Automated tests and intended limitations

```bash
python -m unittest test_prototype test_ngfsk test_streaming test_receiver_dsp test_qdxm test_qdx_integration -v
```

These tests cover the original 33 tests plus 12 new QDX/CAT/resampling/controller tests, with simulated serial and audio devices. A Tkinter GUI smoke test also runs in a virtual display. This release has **not** been run with a physical QDX-M: USB device behavior, transmit timing, firmware actual response details, RF fidelity, and 630-meter spectral/emissions compliance remain to be measured. Continue with manufacturer documentation and controlled hardware testing.

## Extensibility

- `qdxm.py`: replaceable `QDXCAT`, `QDXAudio`, `StatefulResampler`.
- `prototype_io.py`: unchanged acoustic/demo interfaces.
- `prototype_engine.py`: application state machine and adapter selection; receiver stays replaceable.
- `terminal.py`: QDX CAT/frequency/PTT controls.
- `ngfsk.py`, `streaming.py`, `receiver_dsp.py`: frozen reference modem, no QDX-specific code.

The QDX-M integration is intentionally a **separate release**; do not overwrite Acoustic Baseline 1.
