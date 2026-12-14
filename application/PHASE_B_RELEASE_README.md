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

# nGFSK-Chat 0.2.0 — Phase B Freeze 02 source release candidate
**Not authorized for physical operation. Owner final Phase B acceptance pending.** Receiver build `phase-b-closure-02`, on-air `E1-UTF8`. This file supersedes historical release/version descriptions in the inherited README, validation and older checksum files. Those files are retained for provenance, not current certification. The current SHA256 manifest governs this delivered tree.

Install separately from original, never overwrite the baseline or its logs. Use a compatible Python/Tk environment; install `python -m pip install -r requirements.txt`. Software test host Python 3.13.5, NumPy 2.3.5, SciPy 1.17.0, Linux. Windows target installation and actual QDX-M hardware remain unqualified. Hardware-free GUI: `python launch.py --qdx-simulation`; headless: `python sim_two_station_demo.py`. Use only simulation until explicit physical authorization. Historical launcher scripts default to GUI; select simulation intentionally. Existing bench safety controls remain in force; no authorization or instructions here to bypass them.

Key improvements: complex Gaussian-memory detection, amplitude-invariant metrics, bounded predictive tracking, interference cancellation, UTF-8 loss reporting, unique candidate processing, SNR validity restriction and explicit queue overload fault/dekey attempt. Application version remains 0.2.0 for compatibility; receiver build label distinguishes the code. Sync setting now represents a complex correlation algorithm and numeric values are not the old discriminator measure. Default preserved; do not tune against held-out qualification evidence. Operational SNR is unavailable when model applicability cannot be established; lab estimates are in `awgn_model_*` diagnostics only. No calibrated RF sensitivity or absolute input voltage claim. Use known text and inspect raw-frame diagnostics for integrity; CRC is not a guarantee. No ARQ/new wire format. See final report, acceptance record and proposed Phase C plan in full engineering archive.

No installer or target hardware release is provided. This is the complete source candidate for review and software simulation; further physical deployment needs the owner's explicit approval. No background tests are active.
