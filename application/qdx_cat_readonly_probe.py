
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
"""Read-only QDX-M CAT diagnostic for real firmware 1.10 devices.

Usage: python qdx_cat_readonly_probe.py COM5
Requires pyserial. Close nGFSK-Chat, WSJT-X and terminal programs first.
This script does not send TX, RX, frequency changes or EEPROM writes.
"""
import argparse, time

def probe(port):
    try:
        import serial
    except ImportError:
        raise SystemExit('Install pyserial: python -m pip install pyserial')
    with serial.Serial(port=port, baudrate=9600, timeout=.4,
                       write_timeout=.5, rtscts=False, dsrdtr=False) as dev:
        for cmd in ('VN;', 'Q3;', 'QB;', 'QC;', 'MD;', 'TQ;', 'FA;'):
            dev.reset_input_buffer()
            dev.write(cmd.encode('ascii'))
            dev.flush()
            rx=bytearray(); deadline=time.monotonic()+1.5
            while time.monotonic()<deadline and len(rx)<128:
                b=dev.read(1)
                if b: 
                    rx.extend(b)
                    if b==b';':break
            print(f'{cmd:4} -> {bytes(rx)!r}  HEX={rx.hex(" ")}')
        print('No transmit or configuration commands were sent.')

if __name__=='__main__':
    a=argparse.ArgumentParser(description='Read-only QDX CAT probe')
    a.add_argument('port',help='QDX virtual COM port, e.g. COM5 or /dev/ttyACM0')
    probe(a.parse_args().port)
