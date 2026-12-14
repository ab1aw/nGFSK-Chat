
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
"""E1-UTF8 Phase 3 software qualification runner.

Historical v0.1.1-only framing and DSP tests are deliberately not part of the
new-protocol acceptance suite; run them in the frozen Hardware Baseline 1.
"""
from __future__ import annotations
import shutil,subprocess,sys,os

MODULES=('test_e1_phase2','test_e1_phase3','test_ngfsk',
         'test_qdxm','test_qdx_nul','test_qdx_firmware110')

def main():
    cmd=[sys.executable,'-m','unittest',*MODULES,'-q']
    checks=[('E1 backend and unchanged CAT',cmd)]
    gui=[sys.executable,'-m','unittest','test_gui_acceptance','-q']
    if sys.platform.startswith('linux'):
        xvfb=shutil.which('xvfb-run')
        if xvfb:gui=[xvfb,'-a',*gui]
        elif not os.environ.get('DISPLAY'):
            print('GUI tests require Xvfb or DISPLAY',file=sys.stderr)
            return 2
    checks += [('Tk GUI acceptance',gui),
               ('virtual QDX single-direction tests',[sys.executable,'e1_two_station_fresh_links.py']),
               ('sequential two-station turnaround stress',[sys.executable,'sim_two_station_demo.py']),
               ('local end-to-end loopback',[sys.executable,'loopback_demo.py'])]
    results=[]
    for name,argv in checks:
        print('\n==',name,'==',flush=True)
        try:status=subprocess.run(argv,check=False,timeout=150).returncode
        except subprocess.TimeoutExpired:status=124
        results.append((name,status))
    print('\nRESULTS:',', '.join(f'{n}: {"PASS" if code==0 else "FAIL"}' for n,code in results),flush=True)
    return 0 if all(code==0 for _,code in results) else 1
if __name__=='__main__':raise SystemExit(main())
