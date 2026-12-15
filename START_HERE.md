# nGFSK-Chat 0.2.0 — Freeze 02 scoped hardware release guide
Revision 1.0 | 2026-12-12 | Final owner acceptance pending

This guide is controlling for current release status and supersedes historical status statements in the unchanged candidate README, release notes, checksums and GUI title. The GUI still says `unqualified RF` intentionally: calibrated RF performance and general RF operation remain unqualified. The qualified configuration is the owner's existing COM24 TX → COM5 RX QDX-M arrangement, firmware 1_10, nominal 474000 Hz. Do not infer reverse physical support. No code, version or protocol changes have been made since Freeze 02.

## Install or retain existing Freeze 02
If the approved Freeze 02 is already installed, no reinstall is necessary. Otherwise extract this ZIP in a separate directory, retain original baseline and logs, and work inside `candidate/`. Use a compatible Python/Tk environment; `python -m pip install -r requirements.txt`, then `python -m pip check`. Verify identity in `app_version.py`: 0.2.0 / E1-UTF8 / phase-b-closure-02. From the extracted root, the supplied manifest verifier can verify the ZIP: `python verification/verify_archive.py <path-to-release.zip>`. The new delivery manifest governs the package; historical manifests remain unchanged. `CANDIDATE_SHA256.json` identifies the frozen candidate tree.

## Operation
From within a Windows PowerShell:
 - python -m pip install -r .\requirements.txt
 - python launch.py

Select QDX-M (USB + CAT), actual audio device indices and COM port, CAT PTT, authorized dial and Connect. Verify the existing approved load/antenna arrangement, legal authority, VOX off, watchdog enabled, readback and simplex, and emergency dekey before any deliberate TX.

Use Start TX / Send Text, Send More Text, End TX (Return to RX) only as applicable; verify PTT release. Stop/dekey on unexpected TX, overload, fault or incorrect text. Never bypass existing bench authorization or safety checks.

Receiver Monitor RMS is audio dBFS, not calibrated RF sensitivity. Complex correlation is not directly comparable to the original discriminator correlation; retain default settings. Operational SNR may be unavailable by design. Explicit loss indication is not recovered data; CRC is not a guarantee. E1 has no ARQ or guaranteed delivery. Automatic diagnostics in `e1_diagnostics/<UTCSTAMP>_<PORT>/` include raw 48 kHz PCM WAV and JSONL. Preserve them with independently saved transmitted text when investigating issues. Capture covers local RX periods only; files may grow. Offline replay: `python e1_replay_wav.py <path-to-wav> --out <new-jsonl-path>`; use a fresh output file. Review diagnostics on unexpected behavior.

## Release evidence and limitations
Phase B software gain ~6.5 dB in defined synthetic AWGN tests, not measured RF gain. Phase C 391/391 observable reference frames, 1039 TX-corroborated bytes, no observed incorrect/spurious candidate frames; physical reverse direction, general SNR, calibrated RF and exhaustive rare-error reliability not established. Read the final Phase C report and consolidated acceptance record. No new executable installer is provided; this is source distribution. Keep the historical source archive for rollback. Stop operation and restore the previous separate installation if needed; preserve evidence and revalidate configuration before physical use.
