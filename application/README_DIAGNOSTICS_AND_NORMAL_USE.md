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

# E1-UTF8 experimental normal-use / instrumented receiver build

**Not hardware-qualified.** The E1 format and receiver remain experimental. The
frozen v0.1.1 hardware-verified baseline is a separate immutable archive.

## What changed

- Ordinary QDX-M GUI Start TX / Send More Text / End TX, and Test PTT are
  restored for deliberate operator use. The extra E1-only blanket interlock is
  OFF; the single-use controlled bench runner still enforces its own permit.
- Existing QDX-M safety constraints remain in force: 472–479 kHz dial limits,
  readback and simplex checks, VOX disabled, enabled CAT watchdog, CAT/PTT
  verification and PTT release on fault, exit and turnaround.
- When the GUI runs in QDX-M USB+CAT mode, every received 48 kHz input block is
  captured automatically to `e1_diagnostics/<UTCSTAMP>_<PORT>/qdx_rx_raw_48000.wav`.
  The same directory contains `receiver_frames.jsonl` with timestamped audio
  levels, clipping counts, rejected sync candidates, decoder/CRC diagnostics,
  accepted DATA/IDLE/EOT frames, payloads, losses, and radio state events.
- The CLI receive-only command accepts `--diagnostics-dir qualification_logs/raw`.
  It also prints RECEIVER READY, decoded text, and faults live.
- `e1_replay_wav.py` replays a recorded WAV through the exact receiver-side
  48k->8k resampler and E1 receiver without hardware access.

## Normal operation

Install dependencies from requirements.txt. Launch `python launch.py`, select
`QDX-M (USB + CAT)` in setup, select the QDX input/output, COM port, CAT PTT,
474000 Hz dial, then Connect. TX is enabled only through explicit GUI controls.
For any physical TX, verify a suitable RF load or lawful antenna arrangement,
operator privileges, power, signal isolation and emergency shutdown first.
Do not trust decoded text as error-free before E1 hardware qualification.

Raw capture WAV stores 16-bit PCM derived from original sounddevice float32
samples **before resampling**; quantization may induce ±1 LSB error. Capture
only includes periods in RX, not audio while the local radio is transmitting.
The app does not capture the radio IF/RF and does not measure calibrated RF
power. Source and destination identities are not authenticated by E1 framing.

Per-frame rejection diagnostics describe candidates that passed marker
correlation; they do not imply every transmitted frame was detected. Correlation
threshold remains 0.82. The test outcome currently includes some misaccepted
radio text; treat the protocol as unqualified.

## Receive-only capture example

`python e1_bench_qualification.py --port COM5 --receive-only --input-device 1 --output-device 4 --dial-hz 474000 --timeout-s 90 --log qualification_logs/rx_COM5_next.jsonl --diagnostics-dir qualification_logs/raw`

## Offline replay example

`python e1_replay_wav.py qualification_logs/raw/<folder>/qdx_rx_raw_48000.wav --out replay_new.jsonl`

Replays should be run against a new output file (the replay tool refuses to
overwrite). Logs and WAV files may be large; archive them between tests.

## Bench tool

The original `--bench-transmit` mode remains a supervised one-message tool with
explicit authorization. Its independent restrictions are intentionally retained.
Do not confuse that mode with normal GUI operation.
