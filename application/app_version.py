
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
"""Single source of truth for the application release identity.

Application versioning is independent of the on-air E1-UTF8 protocol.
"""
VERSION = '0.3.0'
APP_NAME = 'nGFSK-Chat'
PROTOCOL = 'E1-UTF8'
RECEIVER_BUILD = 'Phase_C'
WINDOW_TITLE = f'{APP_NAME} {VERSION} — {PROTOCOL} ({RECEIVER_BUILD}; Limited Experimental Release)'
