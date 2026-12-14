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

# QDX-M firmware 1.10 NUL-before-semicolon correction

Observed hardware capture:

```
VN; -> b'VN1_10;'
Q3; -> b'Q30\x00;' (VOX off)
QB; -> b'QB1\x00;' (CAT timeout enabled)
QC; -> b'QC120\x00;' (timeout 120 s)
MD; -> b'MD2;'
TQ; -> b'TQ0;'
FA; -> b'FA00007074000;' (7,074,000 Hz)
```

Transport parser now strips exactly one NUL immediately preceding the semicolon and rejects other NUL placement, malformed ASCII, or missing terminator. VOX and watchdog interlocks remain enforced. Six firmware versions are not assumed: 1.08 and 1.10 remain the supported versions.

**Important 630m warning:** The radio reported 7,074,000 Hz (40m). It is not ready to transmit on 630m. The 630m hardware and radio band configuration must be checked and a supported 630m dial frequency set/read back before TX. The application transmit guard prevents an out-of-band frequency from keying.

These checks are simulated; the corrected software has not yet been connected to the user's actual QDX-M.
