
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
"""nGFSK-Chat experimental terminal (Tkinter; no TX without explicit action)."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from qdx_sim import SimBus, make_sim_factories
import tkinter as tk
from tkinter import ttk,messagebox
from prototype_engine import PrototypeEngine,PrototypeSettings
from prototype_io import sound_devices,serial_ports
from app_version import VERSION, APP_NAME, PROTOCOL, WINDOW_TITLE

APP=WINDOW_TITLE
import os
PROFILE=Path.home()/'.ngfsk_chat_e1_phase3.json'

class Terminal(tk.Tk):
    def __init__(self,mode='demo'):
        super().__init__()
        self.title(APP)
        # Responsive laptop sizing: reserve room for OS decorations/taskbars.
        sw,sh=self.winfo_screenwidth(),self.winfo_screenheight()
        self.minsize(620,460)
        self.geometry(f'{min(920,max(620,sw-90))}x{min(680,max(460,sh-110))}')
        self.engine=None
        self.sim_peer=None;self.sim_bus=None
        self.oper_state='DISCONNECTED';self.fault_latched=False
        self.pending_submission=None
        self.mode=tk.StringVar(value=('QDX-M Simulation (2 stations)' if mode=='sim' else 'Simulated loopback' if mode=='demo' else 'Sound card'))
        self.ptt=tk.StringVar(value='Off')
        self.ptt_port=tk.StringVar()
        self.ptt_high=tk.BooleanVar(value=True)
        self.input_choice=tk.StringVar()
        self.output_choice=tk.StringVar()
        self.idle=tk.StringVar(value='2.0')
        self.guard=tk.StringVar(value='0.2')
        self.dial=tk.StringVar(value='474000')
        self.qdx_level=tk.StringVar(value='1.0')
        self.loss_indicator=tk.StringVar(value='?')
        self.correlation_threshold=tk.StringVar(value='0.82')
        self.sim_noise=tk.StringVar(value='0.0')
        self.sim_cfo=tk.StringVar(value='0.0')
        self.sim_fade=tk.StringVar(value='0.0')
        self.sim_drop=tk.StringVar(value='0.0')
        self.radio_status=tk.StringVar(value='QDX: not connected')
        self.status=tk.StringVar(value='Disconnected')
        self.quality=tk.StringVar(value='Receiver: no lock')
        self.monitor_fields={name:tk.StringVar(value='—') for name in
            ('rms','dbfs','peak','clipping','correlation','corr_average','cfo','snr2500','clock_ppm',
             'valid_data','rejected','other_rejected','erasures','eot','monitor_status')}
        for name in ('valid_data','rejected','other_rejected','erasures','eot'):
            self.monitor_fields[name].set('0')
        self._monitor_correlations=[]
        self._monitor_last_frame_at=None
        self._monitor_last_audio_at=None
        self.live_typing=tk.BooleanVar(value=False)
        self._input_devices=[];self._output_devices=[]
        self._load_profile()
        self._build()
        self._refresh_devices()
        self._mode_selected()
        self._set_controls()
        self.protocol('WM_DELETE_WINDOW',self._close)
        self._after_id=self.after(75,self._poll)

    def _scroll_tab(self,parent):
        """Vertical scrollbar for laptop-sized screens and enlarged text/scaling."""
        canvas=tk.Canvas(parent,highlightthickness=0,borderwidth=0)
        scrollbar=ttk.Scrollbar(parent,orient='vertical',command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right',fill='y')
        canvas.pack(side='left',fill='both',expand=True)
        inner=ttk.Frame(canvas,padding=7)
        window=canvas.create_window((0,0),window=inner,anchor='nw')
        inner.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>',lambda e:canvas.itemconfigure(window,width=e.width))
        # Scroll only the tab under the pointer, never another tab or a text box.
        def wheel(event):
            if event.delta:
                canvas.yview_scroll(-int(event.delta/120) or (-1 if event.delta>0 else 1),'units')
            elif event.num in (4,5):
                canvas.yview_scroll(-1 if event.num==4 else 1,'units')
        canvas.bind('<Enter>',lambda e:canvas.bind_all('<MouseWheel>',wheel))
        canvas.bind('<Leave>',lambda e:canvas.unbind_all('<MouseWheel>'))
        return inner

    def _build(self):
        style=ttk.Style()
        try:style.theme_use('clam')
        except tk.TclError:pass
        # Separate operator workflow from setup/diagnostics. The terminal stays
        # usable on a short laptop screen, and each tab scrolls independently.
        self.tabs=ttk.Notebook(self)
        self.tabs.pack(fill='both',expand=True)
        terminal_tab=ttk.Frame(self.tabs)
        settings_tab=ttk.Frame(self.tabs)
        monitor_tab=ttk.Frame(self.tabs)
        self.tabs.add(terminal_tab,text='  Terminal  ')
        self.tabs.add(settings_tab,text='  Radio / Simulation Setup  ')
        self.tabs.add(monitor_tab,text='  Receiver Monitor  ')
        shell=self._scroll_tab(terminal_tab)
        cfg_shell=self._scroll_tab(settings_tab)
        monitor_shell=self._scroll_tab(monitor_tab)
        self._build_monitor(monitor_shell)
        ttk.Label(shell,text=f'{APP_NAME} {VERSION}',font=('TkDefaultFont',16,'bold')).pack(anchor='w')
        ttk.Label(shell,text=f'{PROTOCOL} · 7-GFSK · 31.25 baud · RS(5,3) · CRC-8/0x2F',
                  foreground='#666666').pack(anchor='w',pady=(0,4))
        # Keep connection actions on the terminal tab too, so setup may remain
        # hidden during an ordinary QSO.
        quick=ttk.Frame(shell)
        quick.pack(fill='x',pady=(0,3))
        self.quick_connect_btn=ttk.Button(quick,text='Connect',command=self._connect)
        self.quick_connect_btn.pack(side='left')
        self.quick_disconnect_btn=ttk.Button(quick,text='Disconnect',command=self._disconnect)
        self.quick_disconnect_btn.pack(side='left',padx=6)
        ttk.Label(quick,textvariable=self.radio_status,foreground='#155e75',wraplength=480).pack(side='left',padx=8)
        cfg=ttk.LabelFrame(cfg_shell,text='Connection / QDX-M setup',padding=8)
        cfg.pack(fill='x')
        line1=ttk.Frame(cfg);line1.pack(fill='x',pady=2)
        ttk.Label(line1,text='Mode').pack(side='left')
        self.mode_box=ttk.Combobox(line1,textvariable=self.mode,values=['Simulated loopback','QDX-M Simulation (2 stations)','Sound card','QDX-M (USB + CAT)'],
                                   state='readonly',width=20)
        self.mode_box.pack(side='left',padx=7)
        self.mode_box.bind('<<ComboboxSelected>>',self._mode_selected)
        self.refresh_btn=ttk.Button(line1,text='Refresh devices',command=self._refresh_devices);self.refresh_btn.pack(side='left',padx=6)
        self.connect_btn=ttk.Button(line1,text='Connect',command=self._connect)
        self.connect_btn.pack(side='right',padx=6)
        self.disconnect_btn=ttk.Button(line1,text='Disconnect',command=self._disconnect)
        self.disconnect_btn.pack(side='right')
        line2=ttk.Frame(cfg);line2.pack(fill='x',pady=2)
        ttk.Label(line2,text='Input').pack(side='left')
        self.in_box=ttk.Combobox(line2,textvariable=self.input_choice,width=27,state='readonly')
        self.in_box.pack(side='left',padx=7)
        ttk.Label(line2,text='Output').pack(side='left',padx=(10,0))
        self.out_box=ttk.Combobox(line2,textvariable=self.output_choice,width=27,state='readonly')
        self.out_box.pack(side='left',padx=7)
        line3=ttk.Frame(cfg);line3.pack(fill='x',pady=2)
        ttk.Label(line3,text='PTT').pack(side='left')
        self.ptt_box=ttk.Combobox(line3,textvariable=self.ptt,values=['Off','RTS','DTR','CAT'],
                     state='readonly',width=6);self.ptt_box.pack(side='left',padx=7)
        ttk.Label(line3,text='Serial port').pack(side='left')
        self.port_box=ttk.Combobox(line3,textvariable=self.ptt_port,values=serial_ports(),width=19)
        self.port_box.pack(side='left',padx=7)
        self.high_box=ttk.Checkbutton(line3,text='Assert high',variable=self.ptt_high);self.high_box.pack(side='left')
        line3b=ttk.Frame(cfg);line3b.pack(fill='x',pady=2)
        ttk.Label(line3b,text='Idle timeout (s)').pack(side='left',padx=(0,0))
        self.idle_entry=ttk.Entry(line3b,textvariable=self.idle,width=6);self.idle_entry.pack(side='left',padx=4)
        ttk.Label(line3b,text='RX guard (s)').pack(side='left',padx=(8,0))
        self.guard_entry=ttk.Entry(line3b,textvariable=self.guard,width=6);self.guard_entry.pack(side='left',padx=4)
        qdx_line=ttk.Frame(cfg);qdx_line.pack(fill='x',pady=3)
        ttk.Label(qdx_line,text='QDX dial (Hz)').pack(side='left')
        self.dial_entry=ttk.Entry(qdx_line,textvariable=self.dial,width=11);self.dial_entry.pack(side='left',padx=5)
        self.frequency_btn=ttk.Button(qdx_line,text='Set Frequency',command=self._set_frequency);self.frequency_btn.pack(side='left',padx=3)
        self.cat_btn=ttk.Button(qdx_line,text='Test CAT / Read',command=self._test_cat);self.cat_btn.pack(side='left',padx=3)
        self.ptt_btn=ttk.Button(qdx_line,text='Test PTT',command=self._test_ptt);self.ptt_btn.pack(side='left',padx=3)
        loss_row=ttk.Frame(cfg);loss_row.pack(fill='x',pady=2)
        ttk.Label(loss_row,text='RX loss marker').pack(side='left')
        self.loss_entry=ttk.Entry(loss_row,textvariable=self.loss_indicator,width=4)
        self.loss_entry.pack(side='left',padx=5)
        ttk.Label(loss_row,text='Default ?; erasures are displayed with a distinct style').pack(side='left')
        sync_row=ttk.Frame(cfg);sync_row.pack(fill='x',pady=2)
        ttk.Label(sync_row,text='Synchronization Setting').pack(side='left')
        self.correlation_entry=ttk.Entry(sync_row,textvariable=self.correlation_threshold,width=7)
        self.correlation_entry.pack(side='left',padx=5)
        ttk.Label(sync_row,text='0.65–0.95 · default 0.82; complex gate = setting − 0.16').pack(side='left')
        qdx_line2=ttk.Frame(cfg);qdx_line2.pack(fill='x',pady=2)
        ttk.Label(qdx_line2,text='QDX TX level').pack(side='left')
        self.level_entry=ttk.Entry(qdx_line2,textvariable=self.qdx_level,width=6);self.level_entry.pack(side='left',padx=5)
        sim_cfg=ttk.LabelFrame(cfg,text='Simulation conditions (no hardware)',padding=4)
        sim_cfg.pack(fill='x',pady=3)
        self.sim_control_entries=[]
        for caption,variable in (('Noise σ',self.sim_noise),('CFO (Hz)',self.sim_cfo),
                                 ('Fade depth',self.sim_fade),('Drop probability',self.sim_drop)):
            ttk.Label(sim_cfg,text=caption).pack(side='left',padx=(7,2))
            entry=ttk.Entry(sim_cfg,textvariable=variable,width=7)
            entry.pack(side='left')
            self.sim_control_entries.append(entry)
        sim_fault_row=ttk.Frame(cfg);sim_fault_row.pack(fill='x',pady=3)
        self.sim_cat_fault=ttk.Button(sim_fault_row,text='Inject CAT Fault',command=self._inject_cat_fault)
        self.sim_cat_fault.pack(side='right',padx=4)
        self.sim_audio_fault=ttk.Button(sim_fault_row,text='Inject Audio Fault',command=self._inject_audio_fault)
        self.sim_audio_fault.pack(side='right',padx=4)
        self.sim_overflow=ttk.Button(sim_fault_row,text='Inject RX Overflow',command=self._inject_overflow)
        self.sim_overflow.pack(side='right',padx=4)
        ttk.Label(cfg,textvariable=self.radio_status,foreground='#155e75').pack(anchor='w',pady=(2,0))
        stat=ttk.Frame(shell);stat.pack(fill='x',pady=3)
        ttk.Label(stat,textvariable=self.status,font=('TkDefaultFont',11,'bold')).pack(side='left')
        ttk.Label(stat,textvariable=self.quality,foreground='#666666').pack(side='right')
        banner=ttk.Label(shell,text='Simulation uses NO physical radio, speaker or microphone. RF tests require a suitable dummy load.',
                         foreground='#755000',wraplength=650)
        banner.pack(anchor='w',pady=(0,3))
        rxframe=ttk.LabelFrame(shell,text='Received text',padding=7);rxframe.pack(fill='both',expand=True)
        self.rx=tk.Text(rxframe,height=5,wrap='word',font=('Courier',11),state='disabled')
        self.rx.tag_configure('erasure',foreground='#b42318',underline=True)
        self.rx.pack(fill='both',expand=True)
        sentframe=ttk.LabelFrame(shell,text='Transmitted / queued text (local log)',padding=6)
        sentframe.pack(fill='both',expand=False,pady=(3,0))
        self.tx_history=tk.Text(sentframe,height=2,wrap='word',font=('Courier',11),state='disabled')
        self.tx_history.pack(fill='x')
        txframe=ttk.LabelFrame(shell,text='Transmit / compose',padding=7);txframe.pack(fill='both',expand=False,pady=(3,0))
        self.compose=tk.Text(txframe,height=3,wrap='word',font=('Courier',11))
        self.compose.pack(fill='x')
        self.compose.bind('<KeyPress>',self._on_keypress)
        toolbar=ttk.Frame(txframe);toolbar.pack(fill='x',pady=(6,0))
        self.start_btn=ttk.Button(toolbar,text='Start TX / Send Text',command=self._start_tx);self.start_btn.pack(side='left')
        self.append_btn=ttk.Button(toolbar,text='Send More Text',command=self._queue_text);self.append_btn.pack(side='left',padx=6)
        self.end_btn=ttk.Button(toolbar,text='End TX (Return to RX)',command=self._end_tx);self.end_btn.pack(side='left')
        ttk.Checkbutton(txframe,text='Stream typed characters while TX',
                        variable=self.live_typing).pack(anchor='w',pady=(3,0))
        peerframe=ttk.LabelFrame(shell,text='Simulated peer (station B)',padding=6)
        peerframe.pack(fill='x',pady=(3,0))
        self.peer_rx=tk.Text(peerframe,height=2,width=22,wrap='word',state='disabled',font=('Courier',10))
        self.peer_rx.pack(side='left',fill='x',expand=True)
        self.peer_reply=tk.StringVar(value='HELLO FROM SIMULATED STATION B 73')
        self.peer_entry=ttk.Entry(peerframe,textvariable=self.peer_reply,width=22)
        self.peer_entry.pack(side='left',padx=4)
        self.peer_btn=ttk.Button(peerframe,text='Peer Reply',command=self._peer_send)
        self.peer_btn.pack(side='left',padx=4)
        footer=ttk.LabelFrame(shell,text='Activity and warnings',padding=6)
        footer.pack(fill='both',expand=False,pady=(3,0))
        self.log=tk.Text(footer,height=3,wrap='word',font=('TkDefaultFont',9),state='disabled')
        self.log.pack(fill='both',expand=True)
        self._log('Open in simulated loopback mode. Use Start TX / Send to demonstrate the modem.')
        self._log('Hardware PTT defaults to OFF; verify polarity and use a dummy load before RF transmission.')

    def _build_monitor(self, parent):
        """Third, read-only tab. All measurements arrive via the worker event queue."""
        ttk.Label(parent,text=f'{APP_NAME} {VERSION} — Receiver Monitor',
                  font=('TkDefaultFont',15,'bold')).pack(anchor='w',pady=(3,5))
        ttk.Label(parent,textvariable=self.monitor_fields['monitor_status'],
                  foreground='#155e75').pack(anchor='w',pady=(0,6))
        levels=ttk.LabelFrame(parent,text='48 kHz USB receive audio (normalized, not RF mV)',padding=12)
        levels.pack(fill='x',pady=4)
        self._monitor_line(levels,'Rolling RMS (0.5 s)','rms')
        self._monitor_line(levels,'RMS level (dBFS)','dbfs')
        self._monitor_line(levels,'Peak absolute amplitude','peak')
        self._monitor_line(levels,'Near-full-scale samples (0.5 s)','clipping')
        ttk.Label(levels,text='Available in physical QDX-M RX mode; values clear during TX/disconnect.',
                  foreground='#666666',wraplength=660).pack(anchor='w',pady=(6,1))
        sync=ttk.LabelFrame(parent,text='Validated E1 frame synchronization',padding=12)
        sync.pack(fill='x',pady=4)
        self._monitor_line(sync,'Last complex correlation','correlation')
        self._monitor_line(sync,'Recent mean correlation','corr_average')
        self._monitor_line(sync,'Frequency offset (Hz)','cfo')
        self._monitor_line(sync,'SNR (channel unverified)','snr2500')
        self._monitor_line(sync,'Estimated sample-clock ppm','clock_ppm')
        threshold_line=ttk.Frame(sync);threshold_line.pack(anchor='w',pady=(3,0))
        ttk.Label(threshold_line,text='Configured sync setting: ',foreground='#666666').pack(side='left')
        ttk.Label(threshold_line,textvariable=self.correlation_threshold,foreground='#666666').pack(side='left')
        ttk.Label(sync,text='Complex correlation/CFO from last validated frame; SNR assumes white audio noise. Unknown or stale values are cleared.',
                  foreground='#666666',wraplength=660).pack(anchor='w')
        frames=ttk.LabelFrame(parent,text='Per-connection receive statistics',padding=12)
        frames.pack(fill='x',pady=4)
        self._monitor_line(frames,'Valid DATA frames','valid_data')
        self._monitor_line(frames,'CRC/decoder-rejected candidates','rejected')
        self._monitor_line(frames,'Other rejected marker candidates','other_rejected')
        self._monitor_line(frames,'Reception-loss events','erasures')
        self._monitor_line(frames,'Received EOT frames','eot')
        ttk.Label(frames,text='Rejected candidates are search hypotheses, not confirmed lost transmitted frames.',
                  foreground='#666666',wraplength=660).pack(anchor='w',pady=(6,0))

    def _monitor_line(self,parent,caption,key):
        line=ttk.Frame(parent);line.pack(fill='x',pady=2)
        ttk.Label(line,text=caption,width=36).pack(side='left')
        ttk.Label(line,textvariable=self.monitor_fields[key],
                  font=('TkDefaultFont',11,'bold')).pack(side='left',padx=6)

    def _monitor_reset(self):
        self._monitor_correlations.clear()
        self._monitor_last_frame_at=None
        self._monitor_last_audio_at=None
        for key in ('rms','dbfs','peak','clipping','correlation','corr_average','cfo','snr2500','clock_ppm'):
            self.monitor_fields[key].set('—')
        for key in ('valid_data','rejected','other_rejected','erasures','eot'):
            self.monitor_fields[key].set('0')
        self.monitor_fields['monitor_status'].set('Waiting for receiver events')

    def _monitor_audio(self, value):
        self._monitor_last_audio_at=__import__('time').monotonic()
        self.monitor_fields['rms'].set(f"{value['rms']:.4f}")
        self.monitor_fields['dbfs'].set('−∞' if value['dbfs'] is None else f"{value['dbfs']:.1f} dBFS")
        self.monitor_fields['peak'].set(f"{value['peak']:.4f}")
        self.monitor_fields['clipping'].set(str(value['clipped']))

    def _monitor_frame(self,value):
        for field,source in (('valid_data','data'),('rejected','decoder_rejected'),
                             ('other_rejected','other_rejected'),('erasures','erasures'),('eot','eot')):
            self.monitor_fields[field].set(str(value[source]))
        timestamp=value.get('last_frame_at')
        if timestamp is not None and timestamp!=self._monitor_last_frame_at:
            self._monitor_last_frame_at=timestamp
            correlation=value.get('correlation')
            if correlation is not None:
                self._monitor_correlations.append(float(correlation))
                self._monitor_correlations=self._monitor_correlations[-10:]
                self.monitor_fields['correlation'].set(f'{correlation:.4f}')
                self.monitor_fields['corr_average'].set(f'{sum(self._monitor_correlations)/len(self._monitor_correlations):.4f}')
            cfo=value.get('cfo_hz')
            if cfo is not None:self.monitor_fields['cfo'].set(f'{cfo:+.2f} Hz')
            snr=value.get('snr2500_db') if value.get('snr_valid') else None
            self.monitor_fields['snr2500'].set('—' if snr is None else f'{snr:+.2f} dB')
            clock=value.get('clock_ppm') if value.get('clock_valid') else None
            self.monitor_fields['clock_ppm'].set('—' if clock is None else f'{clock:+.1f} ppm')

    def _monitor_staleness(self):
        import time
        now=time.monotonic()
        if self.oper_state not in ('RX','RX_LOCKED'):
            for key in ('rms','dbfs','peak','clipping','correlation','corr_average','cfo','snr2500','clock_ppm'):
                self.monitor_fields[key].set('—')
        else:
            if self._monitor_last_audio_at is None or now-self._monitor_last_audio_at>1.:
                for key in ('rms','dbfs','peak','clipping'):self.monitor_fields[key].set('—')
            if self._monitor_last_frame_at is None or now-self._monitor_last_frame_at>3.:
                for key in ('correlation','corr_average','cfo','snr2500','clock_ppm'):self.monitor_fields[key].set('—')
        self.monitor_fields['monitor_status'].set(f'{self.oper_state} · {PROTOCOL} · threshold {self.correlation_threshold.get()}')

    def _refresh_devices(self):
        ins,outs,error=sound_devices()
        self._input_devices=ins;self._output_devices=outs
        self.in_box['values']=[name for _,name in ins]
        self.out_box['values']=[name for _,name in outs]
        if not self.input_choice.get() or self.input_choice.get() not in self.in_box['values']:
            self.input_choice.set(ins[0][1])
        if not self.output_choice.get() or self.output_choice.get() not in self.out_box['values']:
            self.output_choice.set(outs[0][1])
        self.port_box['values']=serial_ports()
        if error:self._log('Sound-card backend not available: '+error)

    def _mode_selected(self,event=None):
        if self.mode.get() in ('QDX-M (USB + CAT)','QDX-M Simulation (2 stations)'):
            self.ptt.set('CAT')
            for options,variable in ((self._input_devices,self.input_choice),
                                     (self._output_devices,self.output_choice)):
                for _,label in options:
                    if 'QDX' in label.upper():
                        variable.set(label)
                        break
            self._log('QDX mode selected: choose its USB audio devices and virtual COM port; RF tests require a dummy load.')
        elif self.ptt.get()=='CAT':
            self.ptt.set('Off')

    def _device(self,options,selected):
        for index,label in options:
            if label==selected:return index
        raise ValueError(f'Unknown device: {selected}')

    def _load_profile(self):
        try:
            data=json.loads(PROFILE.read_text(encoding='utf-8'))
            for key in ('idle','guard','dial','qdx_level','ptt_port',
                        'sim_noise','sim_cfo','sim_fade','sim_drop','loss_indicator','correlation_threshold'):
                if key in data:getattr(self,key).set(str(data[key]))
        except (OSError,ValueError,TypeError):pass

    def _save_profile(self):
        data={key:getattr(self,key).get() for key in
              ('idle','guard','dial','qdx_level','ptt_port',
               'sim_noise','sim_cfo','sim_fade','sim_drop','loss_indicator','correlation_threshold')}
        try:PROFILE.write_text(json.dumps(data,indent=2),encoding='utf-8')
        except OSError:pass

    def _set_controls(self):
        state=self.oper_state
        connected=state not in ('DISCONNECTED','CONNECTING','FAULT')
        rx=state=='RX';tx=state=='TX'
        sim=self.mode.get()=='QDX-M Simulation (2 stations)'
        qdx=self.mode.get() in ('QDX-M (USB + CAT)','QDX-M Simulation (2 stations)')
        for control in (self.mode_box,self.in_box,self.out_box,self.ptt_box,
                        self.port_box,self.idle_entry,self.guard_entry,
                        self.level_entry,self.high_box,self.refresh_btn,self.loss_entry,
                        self.correlation_entry):
            control.configure(state='disabled' if connected or state=='CONNECTING' else
                              'readonly' if isinstance(control,ttk.Combobox) and control is not self.port_box else 'normal')
        self.connect_btn.configure(state='normal' if state in ('DISCONNECTED','FAULT') else 'disabled')
        self.quick_connect_btn.configure(state=str(self.connect_btn['state']))
        self.disconnect_btn.configure(state='normal' if state not in ('DISCONNECTED',) else 'disabled')
        self.quick_disconnect_btn.configure(state=str(self.disconnect_btn['state']))
        self.start_btn.configure(state='normal' if rx and not self.pending_submission else 'disabled')
        self.append_btn.configure(state='normal' if tx and not self.pending_submission else 'disabled')
        self.end_btn.configure(state='normal' if tx else 'disabled')
        ready_cat=rx and qdx
        for btn in (self.cat_btn,self.ptt_btn,self.frequency_btn):
            btn.configure(state='normal' if ready_cat else 'disabled')
        self.dial_entry.configure(state='normal' if ready_cat or state in ('DISCONNECTED','FAULT') else 'disabled')
        self.peer_btn.configure(state='normal' if sim and connected and self.sim_peer and
                                self.sim_peer._tx_active is False and
                                self.sim_peer._controller.state=='IDLE_RX' else 'disabled')
        self.peer_entry.configure(state='normal' if sim else 'disabled')
        for entry in self.sim_control_entries:
            entry.configure(state='normal' if sim and state in ('DISCONNECTED','FAULT') else 'disabled')
        for button in (self.sim_cat_fault,self.sim_audio_fault,self.sim_overflow):
            button.configure(state='normal' if sim and connected else 'disabled')

    def _connect(self):
        if self.engine and self.engine.thread and self.engine.thread.is_alive():
            self._log('Already connected');return
        try:
            selection=self.mode.get()
            mode=('demo' if selection=='Simulated loopback' else 'qdx_sim' if
                  selection=='QDX-M Simulation (2 stations)' else
                  'qdx' if selection=='QDX-M (USB + CAT)' else 'soundcard')
            if mode in ('qdx','qdx_sim') and self.ptt.get()!='CAT':
                raise ValueError('Set PTT to CAT for QDX modes')
            input_device=None if mode in ('demo','qdx_sim') else self._device(self._input_devices,self.input_choice.get())
            output_device=None if mode in ('demo','qdx_sim') else self._device(self._output_devices,self.output_choice.get())
            settings=PrototypeSettings(mode=mode,input_device=input_device,output_device=output_device,
                ptt_port=self.ptt_port.get().strip() or ('VIRTUAL' if mode=='qdx_sim' else ''),
                ptt_line=self.ptt.get(),ptt_active_high=self.ptt_high.get(),
                idle_timeout_s=float(self.idle.get()),guard_s=float(self.guard.get()),
                dial_frequency_hz=int(self.dial.get()),qdx_output_level=float(self.qdx_level.get()),
                loss_indicator=self.loss_indicator.get(),
                correlation_threshold=float(self.correlation_threshold.get()),
                diagnostics_dir=('e1_diagnostics' if mode=='qdx' else None))
            if mode=='qdx_sim':
                noise=float(self.sim_noise.get());cfo=float(self.sim_cfo.get())
                fade=float(self.sim_fade.get());drop=float(self.sim_drop.get())
                if not (0<=noise<=.5 and -20<=cfo<=20 and
                        0<=fade<=1 and 0<=drop<=1):
                    raise ValueError('Simulation conditions out of range: noise 0–0.5, CFO ±20, fade/drop 0–1')
                self.sim_bus=SimBus(noise_std=noise,frequency_offset_hz=cfo,
                                    fade_depth=fade,drop_probability=drop)
                af,bf=make_sim_factories(self.sim_bus,'A')
                self.engine=PrototypeEngine(settings,audio_factory=af,ptt_factory=bf)
                af,bf=make_sim_factories(self.sim_bus,'B')
                self.sim_peer=PrototypeEngine(settings,audio_factory=af,ptt_factory=bf)
                self.sim_peer.connect()
            else:self.engine=PrototypeEngine(settings)
            self.fault_latched=False
            self.oper_state='CONNECTING';self._set_controls()
            self._monitor_reset()
            self.engine.connect();self._save_profile()
            self._log('Connect requested: '+mode)
        except Exception as exc:
            self.oper_state='DISCONNECTED'
            self._set_controls()
            messagebox.showerror('Connection settings',str(exc))

    def _disconnect(self):
        if self.pending_submission:
            self.compose.configure(state='normal');self.pending_submission=None
        if self.engine:
            finished=self.engine.disconnect(timeout=3.)
            if self.sim_peer:self.sim_peer.disconnect(timeout=3.);self.sim_peer=None
            if not finished:
                self._log('Shutdown incomplete: PTT state UNKNOWN; check transmitter immediately')
                self.fault_latched=True;self.status.set('FAULT — PTT state UNKNOWN')
            self._set_controls()

    def _inject_cat_fault(self):
        if self.sim_bus:
            self.sim_bus.radios['A'].fail_serial=True
            self._log('SIMULATION: Virtual CAT USB port disconnected; restart simulation to restore')

    def _inject_audio_fault(self):
        if self.sim_bus:
            self.sim_bus.audio['A'].fail_write=True
            self.sim_bus.audio['A'].fail_read=True
            self._log('SIMULATION: Virtual audio I/O failure injected; restart simulation to restore')

    def _inject_overflow(self):
        if self.sim_bus:
            self.sim_bus.audio['A'].overflow=True
            self._log('SIMULATION: RX stream overflow flag injected')

    def _peer_send(self):
        if not self.sim_peer or not self.sim_peer.thread.is_alive():return
        if self.oper_state!='RX':
            self._log('Wait for station A to return to RX before peer reply');return
        try:
            self.sim_peer.command('begin',self.peer_reply.get())
            self.sim_peer.command('end')
        except Exception as exc:self._log('Peer send rejected: '+str(exc))

    def _test_cat(self):self._send('test_cat','')
    def _test_ptt(self):
        prompt=('This is a VIRTUAL CAT PTT test; no RF hardware is accessed. Continue?'
                if self.mode.get()=='QDX-M Simulation (2 stations)' else
                'This keys the transmitter briefly. Connect a suitable dummy load and verify frequency and radio safety. Continue?')
        if messagebox.askyesno('QDX-M test PTT',prompt):
            self._send('test_ptt','')
    def _set_frequency(self):self._send('set_frequency',self.dial.get())
    def _text(self):return self.compose.get('1.0','end-1c')
    def _clear(self):self.compose.delete('1.0','end')
    def _submit(self,kind,text):
        if self.pending_submission is not None:return
        request_id=self._send(kind,text)
        if request_id is not None:
            self.pending_submission=(request_id,text)
            self.compose.configure(state='disabled')
            self._set_controls()

    def _start_tx(self):
        self._submit('begin',self._text())
    def _queue_text(self):
        text=self._text()
        if text:self._submit('append',text)
    def _end_tx(self):self._send('end','')
    def _send(self,kind,text):
        if not self.engine:
            self._log('Connect first');return None
        try:return self.engine.command(kind,text)
        except (ValueError,BufferError,RuntimeError) as exc:
            self._log(f'Cannot queue {kind}: {exc}');return None
    def _on_keypress(self,event):
        if not self.live_typing.get() or self.oper_state!='TX':return None
        if event.state&0x4:return None
        if event.keysym=='Return':text='\n'
        elif event.keysym=='Tab':text='\t'
        elif event.char and ord(event.char)>=32:text=event.char
        else:return None
        if self._send('append',text) is not None:
            return 'break'
        return None

    def _append(self,widget,text):
        widget.configure(state='normal');widget.insert('end',text);
        if int(widget.index('end-1c').split('.')[0])>250:
            widget.delete('1.0','100.0')
        count=widget.count('1.0','end-1c','chars')
        if count and count[0]>24000:
            widget.delete('1.0',f'1.0+{count[0]-16000}c')
        widget.see('end');widget.configure(state='disabled')
    def _append_erasure(self,widget,value):
        glyph=value['glyph']
        widget.configure(state='normal')
        widget.insert('end',glyph,'erasure')
        widget.see('end')
        widget.configure(state='disabled')
        self._log('RX erasure (not transmitted text): '+repr(glyph))
    def _log(self,text):
        if hasattr(self,'log'):self._append(self.log,text+'\n')
    def _poll(self):
        if self.engine:
            for _ in range(200):
                try:kind,value=self.engine.events.get_nowait()
                except Exception:break
                if kind=='state':
                    if value=='FAULT':self.fault_latched=True
                    self.oper_state=value
                    self._set_controls()
                elif kind=='status':
                    if not self.fault_latched:self.status.set(value)
                    self._log(value)
                elif kind=='rx':self._append(self.rx,value)
                elif kind=='rx_erasure':self._append_erasure(self.rx,value)
                elif kind=='txtext':self._append(self.tx_history,value)
                elif kind=='radio':
                    self.radio_status.set('QDX firmware {} | dial {:,} Hz | watchdog {} s'.format(
                        value['firmware'],value['frequency'],value['timeout']))
                elif kind in ('accepted','rejected'):
                    if self.pending_submission and self.pending_submission[0]==value['id']:
                        _,submitted=self.pending_submission
                        self.compose.configure(state='normal')
                        if kind=='accepted':
                            current=self._text()
                            if current.startswith(submitted):self.compose.delete('1.0',f'1.0+{len(submitted)}c')
                        else:self._log('TEXT PRESERVED — '+value['reason'])
                        self.pending_submission=None
                        self._set_controls()
                elif kind=='notice':self._log(value)
                elif kind=='fault':
                    if self.pending_submission:
                        self.compose.configure(state='normal')
                        self.pending_submission=None
                    self.fault_latched=True
                    self._log('ERROR: '+value);self.status.set('FAULT — '+value)
                    self.oper_state='FAULT';self._set_controls()
                elif kind=='debug':self._log(value)
                elif kind=='monitor_audio':self._monitor_audio(value)
                elif kind=='monitor_frame':self._monitor_frame(value)
                elif kind=='metrics':
                    if value.get('lock') is not None:
                        self.quality.set(f'RX lock score {value["lock"]:.2f} (uncalibrated)')
        if self.sim_peer:
            for _ in range(200):
                try:kind,value=self.sim_peer.events.get_nowait()
                except Exception:break
                if kind=='rx':self._append(self.peer_rx,value)
                elif kind=='rx_erasure':self._append_erasure(self.peer_rx,value)
                elif kind=='fault':self._log('SIM PEER FAULT: '+value)
        self._monitor_staleness()
        self._set_controls()
        self._after_id=self.after(75,self._poll)

    def _close(self):
        if hasattr(self,'_after_id'):
            self.after_cancel(self._after_id)
        if self.sim_peer:self.sim_peer.disconnect(timeout=4.)
        if self.engine and not self.engine.disconnect(timeout=4.):
            messagebox.showwarning('PTT / audio shutdown',
                'Audio worker has not stopped. Emergency PTT release was attempted. '
                'Verify the transmitter is unkeyed before closing.')
            return
        self.destroy()

def main():
    ap=argparse.ArgumentParser(description=APP)
    ap.add_argument('--soundcard',action='store_true',help='Start GUI with sound-card mode selected')
    ap.add_argument('--qdx-simulation',action='store_true',help='Open in two-station QDX-M simulation mode')
    args=ap.parse_args()
    Terminal('sim' if args.qdx_simulation else 'soundcard' if args.soundcard else 'demo').mainloop()

if __name__=='__main__':main()
