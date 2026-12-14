
# Copyright (c) 2026 Michael J. Polia
# 
# Permission is granted to use, copy, and modify this software for any purpose,
# including commercial internal use (use within an organization without selling
# or distributing the software), provided that you do not sell, license, charge
# for, or otherwise commercially distribute the software or any derivative work.
# 
# Redistribution of the original or modified software is permitted only if it is
# provided free of charge, includes this license notice, and is not bundled with
# any paid product, service, or monetized distribution channel. You may not offer
# the software as part of a paid product or service without the express written
# permission of the copyright holder.
# 
# THE SOFTWARE IS PROVIDED “AS IS”, WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED. IN NO EVENT SHALL THE AUTHORS BE LIABLE FOR ANY CLAIM, DAMAGES, OR
# OTHER LIABILITY ARISING FROM THE USE OF THE SOFTWARE.
# 
# For commercial redistribution or licensing inquiries, contact:
#   ab1aw@yahoo.com
"""Short-lived, single-use operator authorization for standalone E1 QDX bench tests.
Not a cryptographic security boundary; the hardware release remains unqualified.
"""
from dataclasses import dataclass
import time

@dataclass(frozen=True)
class BenchPermit:
    expires_at_monotonic: float
    max_tx_s: float = 25.0
    max_payload_bytes: int = 72

def permit_is_valid(permit):
    return (isinstance(permit, BenchPermit)
            and 0 < permit.max_tx_s <= 30
            and 0 < permit.max_payload_bytes <= 96
            and time.monotonic() < permit.expires_at_monotonic)
