import setup_messages as messagebox
"""Physical side selection and live button visualization."""
import tkinter as tk
import queue
import json
import copy
from register_devices import CONFIG
from tkinter import ttk
from setup_i18n import ui_font
from setup_windows import center_on_workarea
from discover_devices import discover
from register_devices import config_hash,save_registration,validate
from button_monitor import ButtonMonitor
from keypad_monitor import KeypadMonitor

class DeviceDialog:
    def __init__(self,parent,on_saved):
        self.window=tk.Toplevel(parent);self.window.title('機器の登録・入力確認');self.window.geometry('840x740');self.window.minsize(620,400)
        self.window.transient(parent);self.window.grab_set();self.on_saved=on_saved;self.monitors={};self.labels={};self.boxes={};self.values={};self.current={};self.observed={};self.last={};self.candidates={};self.names={}
        self.key_text={};self.key_held={'P1':set(),'P2':set()};self.last_key={'P1':'なし','P2':'なし'};self.keypad=None;self.key_events=queue.Queue()
        self.layouts={};self.layout_buttons={};self.layout_wizard=None;self.output_dialog=None
        self.selection_job=None;self.refreshing=False
        footer=ttk.Frame(self.window,padding=(12,8));footer.pack(side='bottom',fill='x')
        shell=ttk.Frame(self.window);shell.pack(fill='both',expand=True)
        canvas=tk.Canvas(shell,highlightthickness=0,background=ttk.Style(self.window).lookup('TFrame','background'))
        scroll=ttk.Scrollbar(shell,orient='vertical',command=canvas.yview);scroll.pack(side='right',fill='y')
        canvas.pack(side='left',fill='both',expand=True);canvas.configure(yscrollcommand=scroll.set)
        frame=ttk.Frame(canvas,padding=12);item=canvas.create_window((0,0),window=frame,anchor='nw')
        canvas.bind('<Configure>',lambda e:canvas.itemconfigure(item,width=e.width))
        frame.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
        self.window.bind('<MouseWheel>',lambda e:canvas.yview_scroll(-int(e.delta/120),'units'),add='+')
        ttk.Style(self.window).configure('Device.TButton',anchor='center',padding=(12,9),font=ui_font(10))
        self.saved_data={}
        ttk.Label(frame,text='P1・P2で使用するコントローラーを選択し、実機の方向ボタン・決定ボタンを押して反応を確認してください。').pack(anchor='w')
        row=ttk.Frame(frame);row.pack(fill='x',pady=(8,10));ttk.Button(row,text='機器一覧を更新',command=self.refresh).pack(side='right')
        ttk.Button(row,text='テンキー出力の設定・確認…',command=self.configure_output).pack(side='right',padx=8)
        for side in ('P1','P2'):
            group=ttk.LabelFrame(frame,text=side+'側',padding=10);group.pack(fill='both',expand=True,pady=(0,10))
            value=tk.StringVar();self.values[side]=value
            selector=ttk.Frame(group);selector.pack(fill='x')
            box=ttk.Combobox(selector,textvariable=value,state='readonly');box.pack(side='left',fill='x',expand=True);self.boxes[side]=box
            self.layout_buttons[side]=ttk.Button(selector,text='配列を設定…',command=lambda s=side:self.configure_layout(s));self.layout_buttons[side].pack(side='right',padx=(8,0))
            box.bind('<<ComboboxSelected>>',lambda e:self.queue_selection(),add='+')
            value.trace_add('write',self.queue_selection)
            self.current[side]=tk.StringVar(value='未選択');ttk.Label(group,textvariable=self.current[side]).pack(anchor='w',pady=5)
            grid=ttk.Frame(group);grid.pack(fill='x');self.labels[side]=[]
            for i in range(32):
                label=tk.Label(grid,text=str(i+1),width=3,pady=2,relief='flat',bg='#e7e9ec',fg='#50565d')
                label.grid(row=i//16,column=i%16,padx=2,pady=2,sticky='ew');self.labels[side].append(label)
            for i in range(16):grid.columnconfigure(i,weight=1)
            self.observed[side]=tk.StringVar(value='直近の押下：なし');ttk.Label(group,textvariable=self.observed[side]).pack(anchor='w',pady=(5,0))
            self.key_text[side]=tk.StringVar(value='テンキー：なし　｜　直近：なし')
            ttk.Label(group,textvariable=self.key_text[side],wraplength=660).pack(anchor='w',pady=(5,0))
        self.status=tk.StringVar(value='登録はボタンの反応確認後に行ってください。')
        ttk.Label(footer,textvariable=self.status,wraplength=760).pack(anchor='w',pady=(0,6))
        buttons=ttk.Frame(footer);buttons.pack(fill='x');self.close_button=ttk.Button(buttons,text='閉じる',command=self.close,style='Device.TButton');self.close_button.pack(side='right')
        self.save_button=ttk.Button(buttons,text='登録内容を確認',command=self.save,style='Device.TButton');self.save_button.pack(side='right',padx=8)
        self.window.protocol('WM_DELETE_WINDOW',self.close)
        try:self.keypad=KeypadMonitor(lambda *event:self.key_events.put(event))
        except Exception as exc:self.status.set('テンキー監視を開始できません：'+str(exc))
        self.refresh();self.timer=self.window.after(35,self.poll)
        center_on_workarea(self.window,840,min(740,self.window.winfo_screenheight()-100))
        self.window.minsize(620,400)
        for keysym in ('<Return>','<KP_Enter>'):self.window.bind(keysym,lambda event:'break')
    def key_event(self,side,key,down):
        if self.output_dialog and self.output_dialog.alive():self.output_dialog.raw(side,key,down)
        if down:self.key_held[side].add(key);self.last_key[side]=key
        else:self.key_held[side].discard(key)
        pressed='・'.join(sorted(self.key_held[side])) or 'なし'
        self.key_text[side].set('テンキー：'+pressed+'　｜　直近：'+self.last_key[side])
    def configure_output(self):
        try:
            if self.output_dialog and self.output_dialog.alive():self.output_dialog.window.lift();return
            from keypad_output_ui import KeypadOutputDialog
            self.output_dialog=KeypadOutputDialog(self.window)
        except Exception as exc:messagebox.showerror('テンキー出力設定を開けません',str(exc),parent=self.window)
    def release(self,side):
        monitor=self.monitors.pop(side,None)
        if monitor:monitor.close()
    def configure_layout(self,side):
        if side not in self.monitors:return
        from layout_dialog import LayoutDialog
        identity=self.names.get(self.values[side].get())
        def done(buttons):
            self.layouts[side]={'controller':identity,'buttons':buttons};self.update_save()
            self.status.set(f'{side}のボタン配列を仮登録しました。「登録内容を確認」から保存してください。')
        self.layout_wizard=LayoutDialog(self.window,side,self.monitors[side],done)
    def queue_selection(self,*_):
        if self.refreshing or self.selection_job is not None:return
        self.selection_job=self.window.after_idle(self.selection_changed)
    def selection_changed(self):
        if self.selection_job is not None:
            self.window.after_cancel(self.selection_job);self.selection_job=None
        for side in ('P1','P2'):self.release(side)
        for side in ('P1','P2'):self.select(side)
        if self.keypad:
            selected={side:self.candidates[self.names[self.values[side].get()]] for side in ('P1','P2') if self.values[side].get() in self.names}
            if len({d['instance_id'] for d in selected.values()})!=len(selected):selected={}
            self.keypad.select(selected)
    def refresh(self):
        self.refreshing=True
        for side in ('P1','P2'):self.release(side)
        try:
            self.expected_hash=config_hash();data=discover(CONFIG);self.candidates={c['instance_id']:c for c in data['candidates']}
            self.saved_data=json.loads(CONFIG.read_text(encoding='utf-8-sig')) if CONFIG.exists() else {}
            self.layouts=copy.deepcopy(self.saved_data.get('button_layouts',{}))
            self.names={c['name'].strip()+'  ['+c['instance_id'].split('\\')[-1]+']':key for key,c in self.candidates.items()}
            for side in ('P1','P2'):
                self.boxes[side]['values']=['',*self.names]
                identity=self.saved_data.get('controllers',{}).get(side,'')
                selected=next((name for name,key in self.names.items()if key.upper()==identity.upper()),'')
                if identity and not selected:selected='未接続：'+identity
                self.values[side].set(selected)
            self.selection_changed()
            self.update_save()
        except Exception as exc:messagebox.showerror('機器一覧を取得できません',str(exc),parent=self.window)
        finally:self.refreshing=False
    def select(self,side):
        self.release(side);self.last[side]=[]
        for label in self.labels[side]:label.configure(bg='#e7e9ec',fg='#50565d')
        key=self.names.get(self.values[side].get())
        if not key:
            self.current[side].set('登録済みの機器が接続されていません。'if self.values[side].get().startswith('未接続：')else'未選択');return
        other='P2' if side=='P1' else 'P1'
        if self.names.get(self.values[other].get())==key:
            self.current[side].set('反対側のプレイヤーと同じ機器が選択されています。別の機器を選択してください。');self.update_save();return
        device=self.candidates[key]['interfaces']
        if len(device)!=1:self.current[side].set('1台の機器に複数の入力インターフェースがあるため、この画面でのボタン確認には対応していません。');self.update_save();return
        try:
            self.window.update_idletasks();self.monitors[side]=ButtonMonitor(device[0]['instance_guid'],self.window.winfo_id())
            self.current[side].set('押下中：なし');self.observed[side].set('直近の押下：なし')
            count=device[0]['buttons']
            for i,label in enumerate(self.labels[side]):label.configure(text=str(i+1) if i<count else '·')
        except Exception as exc:self.current[side].set('反応確認を開始できません：'+str(exc))
        self.update_save()
    def update_save(self):
        selection={side:self.names.get(self.values[side].get())for side in ('P1','P2')}
        selected={side:key for side,key in selection.items()if key}
        valid=bool(selected)and len(set(selected.values()))==len(selected)and not any(v.get()and v.get()not in self.names for v in self.values.values())
        for side,key in selection.items():
            ready=side in self.monitors
            layout=self.layouts.get(side,{})
            configured=ready and layout.get('controller','').upper()==(key or '').upper()
            self.layout_buttons[side].configure(state='normal'if ready else'disabled',style='Accent.TButton'if ready and not configured else'Device.TButton')
            if key and not configured:valid=False
        layouts={s:self.layouts.get(s)for s in selected}
        dirty=selected!=self.saved_data.get('controllers',{})or layouts!=self.saved_data.get('button_layouts',{})or not CONFIG.exists()
        self.save_button.configure(state='normal'if valid and dirty else'disabled',style='Accent.TButton'if valid and dirty else'Device.TButton')
        self.close_button.configure(style='Accent.TButton'if valid and not dirty else'Device.TButton')
        if valid and not dirty:self.status.set('登録済みです。閉じて「診断する」へ進んでください。\n'+str(CONFIG))
        elif any(v.get().startswith('未接続：')for v in self.values.values()):self.status.set('機器の登録は保存されています。USB接続を確認し、「機器一覧を更新」を押してください。\n'+str(CONFIG))
        elif valid:self.status.set('「登録内容を確認」で機器と配列を確認・保存してください。')
        elif selected:self.status.set('使用する機器を左右で重複せずに選び、「配列を設定…」で方向・決定ボタンを登録してください。')
        else:self.status.set('使用する側のコントローラーを選択してください。')
    def poll(self):
        try:
            while True:self.key_event(*self.key_events.get_nowait())
        except queue.Empty:pass
        if self.keypad:
            self.keypad.tick()
            if self.keypad.error:self.status.set('テンキー監視：'+self.keypad.error)
        for side,monitor in list(self.monitors.items()):
            try:
                pressed=monitor.read();self.current[side].set('押下中：'+('・'.join(map(str,pressed)) if pressed else 'なし'))
                for i,label in enumerate(self.labels[side]):label.configure(bg='#007c86' if i+1 in pressed else '#e7e9ec',fg='white' if i+1 in pressed else '#50565d')
                if pressed!=self.last.get(side) and pressed:self.observed[side].set('直近の押下：'+ '・'.join(map(str,pressed)))
                self.last[side]=pressed
            except Exception:
                self.release(side);self.current[side].set('USB接続を確認し、「機器一覧を更新」を押して再接続してください。');self.update_save()
        self.timer=self.window.after(35,self.poll)
    def save(self):
        selection={s:self.names[self.values[s].get()]for s in ('P1','P2')if self.values[s].get()in self.names}
        from controller_config import BUTTON_ROLES
        text='\n'.join(s+'：'+self.values[s].get()+'\n上/右/下/左/決定：'+'/'.join(str(self.layouts[s]['buttons'][r]) for r in BUTTON_ROLES) for s in selection)
        if not messagebox.askokcancel('機器とボタン配列を登録しますか？',f'{text}\n\n※ゲームのキー割り当てへ反映するには、このあと「診断する」から変更案を確認して適用してください。',parent=self.window):return
        try:
            folder=save_registration(selection,self.expected_hash,{s:self.layouts[s]for s in selection})
            self.status.set('登録済みの内容と同じです。変更はありません。' if folder is None else '登録しました。機器設定のバックアップを保存しました。')
            self.expected_hash=config_hash();self.saved_data=json.loads(CONFIG.read_text(encoding='utf-8-sig'));self.update_save();self.on_saved()
        except Exception as exc:messagebox.showerror('登録を中止しました',str(exc),parent=self.window)
    def dirty(self):
        selected={}
        for side,var in self.values.items():
            key=self.names.get(var.get())
            if not key and var.get().startswith('未接続：'):key=self.saved_data.get('controllers',{}).get(side)
            if key:selected[side]=key
        return selected!=self.saved_data.get('controllers',{})or{s:self.layouts.get(s)for s in selected}!=self.saved_data.get('button_layouts',{})
    def close(self):
        if self.dirty()and not messagebox.askokcancel('未保存の機器登録','機器・配列の変更は保存されていません。破棄して閉じますか？',parent=self.window):return
        if self.selection_job is not None:self.window.after_cancel(self.selection_job);self.selection_job=None
        self.window.after_cancel(self.timer)
        if self.output_dialog and self.output_dialog.alive():self.output_dialog.close()
        if self.keypad:self.keypad.close()
        for side in ('P1','P2'):self.release(side)
        self.window.destroy()
