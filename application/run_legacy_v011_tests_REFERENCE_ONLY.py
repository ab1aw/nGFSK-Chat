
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
"""Run 60 backend tests and 7 actual Tk GUI acceptance tests in isolated processes.

Isolation is deliberate: Tk must be created and destroyed on its owning thread,
not garbage-collected later by a background CAT watchdog thread.
"""
from __future__ import annotations
import os,sys,shutil,subprocess

TEST_MODULES=('test_ngfsk','test_streaming','test_receiver_dsp','test_prototype',
              'test_qdxm','test_qdx_integration','test_maintenance')

def main():
    base=[sys.executable,'-m','unittest']
    steps=[('backend',base+list(TEST_MODULES)+['-v'])]
    gui=base+['test_gui_acceptance','-v']
    if sys.platform.startswith('linux'):
        # A DISPLAY variable may point to an unavailable X server (e.g. :0).
        # Use our own dedicated virtual display whenever Xvfb is available.
        xvfb=shutil.which('xvfb-run')
        if xvfb:gui=[xvfb,'-a']+gui
        elif not os.environ.get('DISPLAY'):
            print('GUI tests need an X display or xvfb-run',file=sys.stderr)
            gui=None
    if gui:steps.append(('GUI',gui))
    results=[]
    for name,cmd in steps:
        print('\n== '+name+' acceptance tests ==',flush=True)
        ret=subprocess.run(cmd,check=False).returncode
        results.append((name,ret))
    print('\nRESULTS: '+', '.join(f'{n}={"PASS" if r==0 else "FAIL"}' for n,r in results))
    if len(results)!=2:
        print('GUI tests were NOT run: full release acceptance is incomplete',file=sys.stderr)
        return 2
    return 0 if all(r==0 for _,r in results) else 1

if __name__=='__main__':sys.exit(main())
