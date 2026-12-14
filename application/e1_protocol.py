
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
"""E1-UTF8 wire encoder and CRC shared by Phase 3 TX and RX.

Implements the Phase 1 E1 specification. Physical RF transmission remains
interlocked in this unqualified software-development release.
"""
from __future__ import annotations
from ngfsk import PAD, IDLE, EOT, rs_encode, classify, interleave_pair

SYNC = (6, 1, 5, 0, 4, 2)
CRC_POLY = 0x2F
UNIT_SYMBOLS = 26
UNIT_SECONDS = 0.832


def crc8_e1(values):
    if len(values) != 3:
        raise ValueError('E1 CRC covers exactly three logical values')
    crc = 0
    for value in values:
        if not 0 <= int(value) <= 342:
            raise ValueError('invalid logical value')
        for octet in int(value).to_bytes(2, 'big'):
            crc ^= octet
            for _ in range(8):
                crc = ((crc << 1) ^ (CRC_POLY if crc & 0x80 else 0)) & 0xFF
    return crc


def frame_symbols_e1(values):
    values = tuple(values)
    if len(values) != 3:
        raise ValueError('E1 requires three logical values')
    classify(values)
    a, b, c, d = (rs_encode(v) for v in (*values, crc8_e1(values)))
    return interleave_pair(a, b) + interleave_pair(c, d)


def unit_symbols_e1(values):
    return SYNC + frame_symbols_e1(values)
