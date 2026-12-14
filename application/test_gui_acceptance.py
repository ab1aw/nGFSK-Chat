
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
"""Automated Tk operator acceptance tests. Run under Xvfb on headless Linux.

Without a display, these skip rather than failing modem-only CI.
"""
import os,time,unittest,gc
if os.environ.get('DISPLAY') or os.name=='nt':
    from terminal import Terminal

@unittest.skipUnless(os.environ.get('DISPLAY') or os.name=='nt','Tk test requires display or xvfb-run')
class GUIAcceptanceTests(unittest.TestCase):
    def setUp(self):
        # A surprise modal error must fail the test rather than hang CI.
        from tkinter import messagebox
        self._messagebox=messagebox
        self._original_error=messagebox.showerror
        self._original_warning=messagebox.showwarning
        messagebox.showerror=lambda title,text: self.fail(f'Unexpected GUI error: {title}: {text}')
        messagebox.showwarning=lambda title,text: self.fail(f'Unexpected GUI warning: {title}: {text}')
        self.gui=Terminal('sim')
        self.gui.update()
        self.gui._connect()
        self.until(lambda:self.gui.oper_state=='RX',5)
    def tearDown(self):
        self.gui._close()
        self.gui=None
        self._messagebox.showerror=self._original_error
        self._messagebox.showwarning=self._original_warning
        gc.collect()

    def until(self,pred,seconds=10):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            self.gui.update()
            if pred():return
            time.sleep(.04)
        self.fail('GUI condition timeout: state='+self.gui.oper_state+' status='+self.gui.status.get())

    def test_compact_terminal_tabs_and_responsive_controls(self):
        # Connection controls remain accessible from the operating screen.
        self.assertEqual(self.gui.tabs.tab(0,'text').strip(),'Terminal')
        self.assertIn('Setup',self.gui.tabs.tab(1,'text'))
        self.assertEqual(str(self.gui.quick_connect_btn['state']),'disabled')
        self.assertEqual(str(self.gui.quick_disconnect_btn['state']),'normal')
        # Switching tabs must retain the same controller and operating state.
        self.gui.tabs.select(1)
        self.gui.update_idletasks()
        self.assertEqual(self.gui.oper_state,'RX')
        self.gui.tabs.select(0)
        self.gui.update_idletasks()
        self.assertEqual(str(self.gui.start_btn['state']),'normal')

    def test_operator_controls_and_preserve_rejected_text(self):
        self.assertEqual(str(self.gui.start_btn['state']),'normal')
        self.assertEqual(str(self.gui.append_btn['state']),'disabled')
        self.assertEqual(str(self.gui.end_btn['state']),'disabled')
        self.gui.compose.insert('1.0','DO NOT DISCARD')
        # Directly invoking the handler exercises the reject/ACK path, even
        # though the disabled button normally prevents this operator mistake.
        self.gui._queue_text()
        self.until(lambda:self.gui.pending_submission is None)
        self.assertEqual(self.gui._text(),'DO NOT DISCARD')
        self.assertTrue(self.gui.engine.thread.is_alive())

    def test_submit_ack_deletes_only_accepted_text_and_receives_at_peer(self):
        self.gui.compose.insert('1.0','GUI ACCEPTANCE 73')
        self.gui._start_tx()
        self.assertEqual(str(self.gui.compose['state']),'disabled')
        self.until(lambda:self.gui.pending_submission is None,5)
        self.assertEqual(self.gui._text(),'')
        self.until(lambda:self.gui.oper_state=='TX',5)
        self.assertEqual(str(self.gui.start_btn['state']),'disabled')
        self.assertEqual(str(self.gui.append_btn['state']),'normal')
        self.gui._end_tx()
        self.until(lambda:'GUI ACCEPTANCE 73' in self.gui.peer_rx.get('1.0','end'),13)
        self.until(lambda:self.gui.oper_state=='RX',10)
        self.assertIn('GUI ACCEPTANCE 73',self.gui.peer_rx.get('1.0','end'))

    def test_real_simulated_ptt_diagnostic_from_gui(self):
        self.assertEqual(str(self.gui.ptt_btn['state']),'normal')
        from tkinter import messagebox
        original=messagebox.askyesno
        messagebox.askyesno=lambda *args,**kwargs:True
        try:self.gui._test_ptt()
        finally:messagebox.askyesno=original
        self.until(lambda:'PTT test passed' in self.gui.log.get('1.0','end'),5)
        radio=self.gui.sim_bus.radios['A']
        self.assertFalse(radio.tx)
        self.assertIn('TX;',radio.commands)
        self.assertIn('RX;',radio.commands)

    def test_configuration_controls_lock_during_transmission(self):
        self.gui.compose.insert('1.0','LOCK TEST')
        self.gui._start_tx()
        self.until(lambda:self.gui.oper_state=='TX',5)
        self.assertEqual(str(self.gui.frequency_btn['state']),'disabled')
        self.assertEqual(str(self.gui.mode_box['state']),'disabled')
        self.assertEqual(str(self.gui.dial_entry['state']),'disabled')
        self.assertEqual(str(self.gui.end_btn['state']),'normal')
        self.gui._end_tx()
        self.until(lambda:self.gui.oper_state=='RX',10)
        self.assertEqual(str(self.gui.frequency_btn['state']),'normal')

    def test_live_typing_echoes_into_queue_history(self):
        self.gui._start_tx()
        self.until(lambda:self.gui.oper_state=='TX',5)
        self.gui.live_typing.set(True)
        class Key:
            char='Z';state=0;keysym='z'
        self.assertEqual(self.gui._on_keypress(Key()),'break')
        self.until(lambda:'Z' in self.gui.tx_history.get('1.0','end'),4)
        self.gui._end_tx()

    def test_peer_reply_dispatches_to_independent_engine(self):
        from unittest.mock import MagicMock,call
        self.assertIsNot(self.gui.engine,self.gui.sim_peer)
        self.assertEqual(self.gui.oper_state,'RX')
        self.gui.sim_peer.command=MagicMock()
        self.gui._peer_send()
        self.gui.sim_peer.command.assert_has_calls([
            call('begin','HELLO FROM SIMULATED STATION B 73'),call('end')])

    def test_e1_loss_glyph_is_visually_distinct_from_literal_question(self):
        self.assertEqual(self.gui.loss_indicator.get(),'?')
        self.gui._append(self.gui.rx,'literal?')
        self.gui._append_erasure(self.gui.rx,{'glyph':'?','is_erasure':True,'timestamp_s':1.0})
        self.assertTrue(self.gui.rx.tag_ranges('erasure'))
        a,b=self.gui.rx.tag_ranges('erasure')
        self.assertEqual(self.gui.rx.get(a,b),'?')
        self.assertEqual(self.gui.rx.get('1.0','end-1c'),'literal??')
        self.assertIn('RX erasure',self.gui.log.get('1.0','end'))

    def test_fault_is_latched_after_disconnect_and_draft_retained(self):
        self.gui.compose.insert('1.0','UNSENT DRAFT')
        self.gui.sim_bus.audio['A'].fail_write=True
        self.gui._start_tx()
        self.until(lambda:self.gui.fault_latched,6)
        self.until(lambda:self.gui.oper_state=='FAULT',6)
        self.assertIn('FAULT',self.gui.status.get())
        self.assertIn('UNSENT DRAFT',self.gui._text())
        self.until(lambda:self.gui.engine.thread and not self.gui.engine.thread.is_alive(),6)
        self.assertIn('FAULT',self.gui.status.get())

if __name__=='__main__':unittest.main()
