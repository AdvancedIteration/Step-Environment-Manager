"""Per-key output editor and read-only live verification (never acquires vJoy)."""
import copy
import json
import time
import tkinter as tk
from tkinter import ttk
import setup_messages as messagebox
import setup_i18n
import keypad_output as model

TEXT={
 'modifier_hint':('Shiftは押している間だけ有効になり、受付停止時やゲームが最前面でなくなった際にも自動解除されます。Ctrl+Backspaceは標準選曲画面での曲削除確認用キーです（削除許可が有効な場合のみ動作し、A3 AIの独自選曲画面には対応していません）。','Shift stays held until release, reception stop, or OutFox loses focus. Ctrl+Backspace requests song deletion in native music selection with AllowSongDeletion enabled; it is not supported by this theme\'s custom selection screen.','Shift는 누르는 동안 유지되며 키 해제, 접수 중지 또는 OutFox 포커스 해제 시 해제됩니다. Ctrl+Backspace는 곡 삭제 허용이 켜진 기본 선곡 화면용이며 이 테마의 사용자 정의 선곡 화면에서는 지원되지 않습니다.'),
 'diagnostics':('診断情報を保存','Save diagnostic report','진단 정보 저장'),
 'vjoy_mode':('vJoy出力','vJoy output','vJoy 출력'),
 'keyboard_mode':('ゲーム本体へFキー送信','Send function key to OutFox','OutFox에 기능 키 전송'),
 'shift':('Shiftを同時に送信','Send with Shift','Shift와 함께 전송'),
 'keyboard_hint':('Fキー送信はゲーム本体が最前面のときのみ動作します（1回押すごとに1回送信）。効果は本体のバージョンや画面に従います。F11/F12は判定タイミング設定を書き換えるため、必要な場合のみ割り当ててください。','Function keys are sent only while OutFox is in the foreground, once per press. Their effect depends on the engine version and screen. F11/F12 change timing settings: assign only the keys you need.','기능 키는 OutFox가 전면일 때만 누를 때마다 한 번 전송합니다. 기능은 본체 버전과 화면에 따릅니다. F11/F12는 타이밍 설정을 변경하므로 필요한 키만 지정하세요.'),
 'verify_game':('動作はゲーム内で確認','Verify function-key action in OutFox','기능 키 동작은 OutFox에서 확인'),
 'title':('テンキー出力の設定・確認','Keypad output settings and test','텐키 출력 설정 및 확인'),
 'guide':('物理テンキーの入力とWindows側のvJoy受信状態を個別に確認できます。vJoy受信のテストには、先に「起動・セーブ共有」タブで「受付のみ開始」を実行しておく必要があります（ゲーム内のKeyConfig反応までは判定しません）。','Physical keys and Windows vJoy reception are checked separately. Start reception for output testing. This does not verify reception inside OutFox.','물리 키 입력과 Windows vJoy 수신을 따로 확인합니다. 출력 확인에는 접수를 시작해야 합니다. OutFox 내부 반응은 판정하지 않습니다.'),
 'side':('側','Side','측'),'key':('キー','Key','키'),'route':('出力先','Outputs','출력 대상'),
 'input':('物理入力','Physical input','물리 입력'),'receive':('vJoy受信','vJoy received','vJoy 수신'),
 'device':('vJoy機器','vJoy device','vJoy 장치'),'button':('ボタン番号','Button number','버튼 번호'),
 'extra':('追加出力を使用','Additional output','추가 출력 사용'),
 'assign':('選択キーへ設定','Set selected key','선택한 키에 설정'),
 'standard':('標準割当を読み込む','Load standard preset','표준 할당 불러오기'),
 'compat':('互換割当を読み込む','Load compatibility preset','호환 할당 불러오기'),
 'previous':('直前の設定を読み込む','Load previous settings','직전 설정 불러오기'),
 'refresh':('vJoy確認を開始／更新','Start / refresh vJoy monitoring','vJoy 확인 시작 / 새로 고침'),
 'save':('保存','Save','저장'),'close':('閉じる','Close','닫기'),
 'saved':('設定を保存しました。入力受付を一度停止して再開すると反映されます。vJoy出力先を変更したキーはゲーム側のKeyConfigでも再登録してください（Fキー送信はKeyConfig登録不要です）。','Saved. Stop and restart reception to apply. Remap changed vJoy outputs in KeyConfig. Function-key outputs do not need KeyConfig mapping.','저장했습니다. 접수를 중지 후 다시 시작하면 반영됩니다. vJoy 출력을 변경한 키만 KeyConfig에서 다시 등록하세요. 기능 키 전송은 KeyConfig 등록이 필요하지 않습니다.'),
 'draft':('未保存の変更があります。「保存」を押して受付を再開するまで実際の出力は変わりません。','Unsaved draft. Reception outputs remain unchanged until saved and restarted.','변경안입니다. 저장하고 접수를 다시 시작하기 전에는 출력이 바뀌지 않습니다.'),
 'ready':('保存済みの設定を表示しています（受信テストは保存済みの出力先に対して行われます）。','Showing saved settings. Live tests use the saved output routes.','저장된 설정을 표시합니다. 실시간 확인은 저장된 출력 대상을 기준으로 합니다.'),
 'observed':('押下を受信','Press received','누름 수신'),'yes':('受信済み','Received','수신됨'),
 'pending':('未確認（受付・接続を確認）','Unconfirmed: check reception / connection','미확인: 접수 및 연결 확인'),
 'none':('未確認','Not tested','미확인'),'error':('設定を確認してください','Check settings','설정을 확인하세요'),
 'select':('キーを選択してください。','Select a key.','키를 선택하세요.'),
 'hint':('※互換割当ではP2の「9」と「.」を vJoy 2 のボタン 17・18 にも追加出力します。1P・2P間で同じ出力先を重複設定することはできません。','Compatibility preset also sends P2 9 / decimal to vJoy 2 buttons 17 / 18. Duplicate outputs cannot be saved.','호환 할당은 P2의 9 / 소수점을 vJoy 2 버튼 17 / 18에도 출력합니다. 중복 출력은 저장할 수 없습니다.'),
}
def tr(key):
    return TEXT[key][{'ja':0,'en':1,'ko':2}.get(setup_i18n.language(),1)]

class KeypadOutputDialog:
    def __init__(self,parent):
        self.window=tk.Toplevel(parent);self.window.title(tr('title'));self.window.geometry('1040x690');self.window.minsize(640,420)
        self.window.transient(parent);self.parent=parent;self.monitors={};self.pressed={};self.pending={};self.timer=None
        self.saved=model.load();self.draft=copy.deepcopy(self.saved)
        # Reserve the action area before allocating the scrollable content.
        # At high DPI the natural content height can exceed the work area.
        footer=ttk.Frame(self.window,padding=12);footer.pack(side='bottom',fill='x')
        self.status=tk.StringVar(value=tr('ready'))
        status_label=ttk.Label(footer,textvariable=self.status,wraplength=970)
        status_label.pack(fill='x',pady=(0,6))
        actions=ttk.Frame(footer);actions.pack(fill='x')
        ttk.Button(actions,text=tr('close'),command=self.close).pack(side='right')
        self.save_button=ttk.Button(actions,text=tr('save'),command=self.save)
        self.save_button.pack(side='right',padx=8)
        ttk.Button(actions,text=tr('diagnostics'),command=self.diagnostics).pack(side='left')
        viewport=ttk.Frame(self.window);viewport.pack(fill='both',expand=True)
        self.content_canvas=tk.Canvas(viewport,highlightthickness=0)
        body_scroll=ttk.Scrollbar(viewport,orient='vertical',command=self.content_canvas.yview)
        self.content_canvas.configure(yscrollcommand=body_scroll.set)
        body_scroll.pack(side='right',fill='y');self.content_canvas.pack(fill='both',expand=True)
        frame=ttk.Frame(self.content_canvas,padding=12)
        self.content_frame=frame
        content_id=self.content_canvas.create_window(0,0,window=frame,anchor='nw')
        frame.bind('<Configure>',lambda e:self.content_canvas.configure(scrollregion=self.content_canvas.bbox('all')))
        def resize_content(event):
            self.content_canvas.itemconfigure(content_id,width=event.width)
            for widget in frame.winfo_children():
                if isinstance(widget,ttk.Label):widget.configure(wraplength=max(200,event.width-28))
        self.content_canvas.bind('<Configure>',resize_content)
        footer.bind('<Configure>',lambda e:status_label.configure(wraplength=max(200,e.width-24)))
        ttk.Label(frame,text=tr('guide'),wraplength=970).pack(anchor='w')
        bar=ttk.Frame(frame);bar.pack(fill='x',pady=8)
        self.previous_button=None
        for n,(label,command) in enumerate([('standard',lambda:self.preset(False)),('compat',lambda:self.preset(True)),('previous',self.previous),('refresh',self.refresh)]):
            button=ttk.Button(bar,text=tr(label),command=command);button.grid(row=n//2,column=n%2,sticky='ew',padx=(0,5),pady=2)
            if label=='previous':self.previous_button=button
        bar.columnconfigure((0,1),weight=1)
        area=ttk.Frame(frame);area.pack(fill='both',expand=True)
        self.table=ttk.Treeview(area,columns=('side','key','route','input','receive'),show='headings',selectmode='browse',height=8)
        for name,width in [('side',48),('key',115),('route',330),('input',105),('receive',240)]:
            self.table.heading(name,text=tr(name));self.table.column(name,width=width,stretch=name=='route')
        scroll=ttk.Scrollbar(area,command=self.table.yview)
        horizontal=ttk.Scrollbar(area,orient='horizontal',command=self.table.xview)
        self.table.configure(yscrollcommand=scroll.set,xscrollcommand=horizontal.set)
        horizontal.pack(side='bottom',fill='x');scroll.pack(side='right',fill='y');self.table.pack(fill='both',expand=True)
        self.table.tag_configure('received',foreground='#167347');self.table.tag_configure('pending',foreground='#996000')
        self.table.bind('<<TreeviewSelect>>',self.selected)
        self.devices=[];self.buttons=[];self.vjoy_widgets=[];self.extra=tk.BooleanVar()
        self.mode=tk.StringVar(value=tr('vjoy_mode'));self.function_key=tk.StringVar(value='F8');self.shift=tk.BooleanVar()
        editor=ttk.LabelFrame(frame,text=tr('route'),padding=8);editor.pack(fill='x',pady=8)
        modebar=ttk.Frame(editor);modebar.pack(fill='x')
        ttk.Combobox(modebar,textvariable=self.mode,values=(tr('vjoy_mode'),tr('keyboard_mode')),state='readonly',width=27).pack(side='left')
        self.key_box=ttk.Combobox(modebar,textvariable=self.function_key,values=model.FUNCTION_KEYS,state='readonly',width=18);self.key_box.pack(side='left',padx=8)
        self.shift_box=ttk.Checkbutton(modebar,text=tr('shift'),variable=self.shift);self.shift_box.pack(side='left')
        for i in range(2):
            row=ttk.Frame(editor);row.pack(fill='x',pady=2)
            if i:
                checkbox=ttk.Checkbutton(row,text=tr('extra'),variable=self.extra);checkbox.pack(side='left',padx=(0,12));self.vjoy_widgets.append((checkbox,'normal'))
            ttk.Label(row,text=tr('device')).pack(side='left');d=tk.StringVar(value='1');self.devices.append(d)
            box=ttk.Combobox(row,textvariable=d,values=('1','2'),width=4,state='readonly');box.pack(side='left',padx=8);self.vjoy_widgets.append((box,'readonly'))
            ttk.Label(row,text=tr('button')).pack(side='left');b=tk.StringVar(value='1');self.buttons.append(b)
            spin=ttk.Spinbox(row,textvariable=b,from_=1,to=64,width=5);spin.pack(side='left',padx=8);self.vjoy_widgets.append((spin,'normal'))
        ttk.Button(editor,text=tr('assign'),command=self.assign).pack(anchor='e')
        ttk.Label(frame,text=tr('hint'),wraplength=970).pack(anchor='w')
        ttk.Label(frame,text=tr('keyboard_hint'),wraplength=970).pack(anchor='w')
        ttk.Label(frame,text=tr('modifier_hint'),wraplength=970).pack(anchor='w')
        def wheel(event):
            if event.delta:self.content_canvas.yview_scroll(-1 if event.delta>0 else 1,'units')
            return 'break'
        self.content_canvas.bind('<MouseWheel>',wheel)
        def bind_body(widget):
            if isinstance(widget,(ttk.Frame,ttk.LabelFrame,ttk.Label)):
                widget.bind('<MouseWheel>',wheel)
                for child in widget.winfo_children():bind_body(child)
        bind_body(frame)
        self.mode.trace_add('write',lambda *_:self.update_mode());self.update_mode()
        self.function_key.trace_add('write',lambda *_:self.update_mode())
        self.populate();self.window.protocol('WM_DELETE_WINDOW',self.close)
        self.timer=self.window.after(40,self.poll)
        from setup_windows import center_on_workarea
        def position():
            self.position_timer=None
            if self.alive():center_on_workarea(self.window,1040,690)
        self.position_timer=self.window.after_idle(position)

    def alive(self):return bool(self.window.winfo_exists())
    def diagnostics(self):
        try:
            from diagnostic_report import collect
            report=collect()
            messagebox.showinfo(tr('diagnostics'),str(report),parent=self.window)
        except Exception as exc:messagebox.showerror(tr('error'),str(exc),parent=self.window)
    def update_mode(self):
        keyboard=self.mode.get()==tr('keyboard_mode')
        for widget,state in self.vjoy_widgets:widget.configure(state='disabled' if keyboard else state)
        self.key_box.configure(state='readonly' if keyboard else 'disabled')
        chord=self.function_key.get() not in ('Shift','Ctrl+Backspace')
        self.shift_box.configure(state='normal' if keyboard and chord else 'disabled')
        if not chord:self.shift.set(False)
    def populate(self):
        self.table.delete(*self.table.get_children())
        for side in ('P1','P2'):
            for name,key in model.KEYS.items():
                identity=f'{side}:{key}'
                self.table.insert('', 'end',iid=identity,values=(side,name,self.output_text(identity),tr('none'),tr('none')))
        self.update_buttons()
    def output_text(self,identity):
        shortcut=self.draft.get('shortcuts',{}).get(identity)
        return ('Shift+' if shortcut['shift'] else '')+shortcut['key'] if shortcut else model.format_outputs(self.draft['routes'][identity])
    def update_buttons(self):
        dirty=self.draft!=self.saved
        self.save_button.configure(state='normal' if dirty else 'disabled',style='Accent.TButton' if dirty else 'TButton')
        self.previous_button.configure(state='normal' if model.path().with_suffix('.previous.json').exists() else 'disabled')
    def selected(self,event=None):
        selected=self.table.selection()
        if not selected:return
        outputs=self.draft['routes'][selected[0]];self.extra.set(len(outputs)==2)
        shortcut=self.draft.get('shortcuts',{}).get(selected[0]);self.mode.set(tr('keyboard_mode') if shortcut else tr('vjoy_mode'))
        self.function_key.set(shortcut['key'] if shortcut else 'F8');self.shift.set(shortcut['shift'] if shortcut else False)
        for i in range(2):
            output=outputs[i] if i<len(outputs) else {'device':2,'button':1}
            self.devices[i].set(str(output['device']));self.buttons[i].set(str(output['button']))
    def assign(self):
        try:
            if not self.table.selection():raise ValueError(tr('select'))
            identity=self.table.selection()[0]
            draft=copy.deepcopy(self.draft)
            if self.mode.get()==tr('keyboard_mode'):draft['shortcuts'][identity]={'key':self.function_key.get(),'shift':self.shift.get()}
            else:
                outputs=[{'device':int(self.devices[i].get()),'button':int(self.buttons[i].get())} for i in range(2 if self.extra.get() else 1)]
                draft['shortcuts'].pop(identity,None);draft['routes'][identity]=outputs
            model.validate(draft)
            self.draft=draft;self.table.set(identity,'route',self.output_text(identity));self.status.set(tr('draft'));self.update_buttons()
        except Exception as exc:messagebox.showerror(tr('error'),str(exc),parent=self.window)
    def preset(self,compat):self.draft=model.defaults(compat);self.populate();self.status.set(tr('draft'))
    def previous(self):
        try:
            self.draft=model.validate(json.loads(model.path().with_suffix('.previous.json').read_text(encoding='utf-8-sig')))
            self.populate();self.status.set(tr('draft'))
        except Exception as exc:messagebox.showerror(tr('error'),str(exc),parent=self.window)
    def save(self):
        try:
            if model.load()!=self.saved:raise ValueError('別の画面で設定が更新されました。一度このウィンドウを閉じて開き直してください。')
            model.save(self.draft);self.saved=copy.deepcopy(self.draft);self.pending.clear();self.populate();self.status.set(tr('saved'))
        except Exception as exc:messagebox.showerror(tr('error'),str(exc),parent=self.window)
    def raw(self,side,key,down):
        if not down or key not in model.KEYS:return
        identity=f'{side}:{model.KEYS[key]}'
        self.table.set(identity,'input',tr('observed'));self.table.set(identity,'receive',tr('none'))
        if identity in self.saved.get('shortcuts',{}):self.table.set(identity,'receive',tr('verify_game'));return
        self.pending[identity]={'until':time.monotonic()+.4,'seen':set()}
        self.table.see(identity)
    def refresh(self):
        for monitor in self.monitors.values():monitor.close()
        self.monitors={};self.pressed={}
        try:
            from directinput_inventory import inventory
            from button_monitor import ButtonMonitor
            self.window.update_idletasks()
            for item in inventory():
                if item['name']!='vJoy Device' or item['report_ids'] not in ([1],[2]):continue
                device=item['report_ids'][0]
                if device in self.monitors:raise ValueError('Ambiguous vJoy device '+str(device))
                self.monitors[device]=ButtonMonitor(item['instance_guid'],self.window.winfo_id())
            self.status.set(' / '.join('vJoy '+str(d)+': OK' for d in self.monitors) or tr('pending'))
        except Exception as exc:self.status.set(str(exc))
    def poll(self):
        now=time.monotonic()
        for device,monitor in list(self.monitors.items()):
            try:self.pressed[device]=set(monitor.read())
            except Exception as exc:
                monitor.close();del self.monitors[device];self.pressed[device]=set();self.status.set(str(exc))
        for identity,test in list(self.pending.items()):
            outputs=self.saved['routes'][identity]
            for output in outputs:
                if output['button'] in self.pressed.get(output['device'],set()):test['seen'].add((output['device'],output['button']))
            count=len(test['seen']);complete=count==len(outputs)
            if complete or now>=test['until']:
                received=model.format_outputs([{'device':d,'button':b} for d,b in sorted(test['seen'])])
                self.table.set(identity,'receive',(tr('yes')+' '+received) if complete else (received+' '+tr('pending')))
                self.table.item(identity,tags=('received' if complete else 'pending',));del self.pending[identity]
        self.timer=self.window.after(40,self.poll)
    def close(self):
        if self.position_timer:self.window.after_cancel(self.position_timer)
        if self.timer:self.window.after_cancel(self.timer)
        for monitor in self.monitors.values():monitor.close()
        self.window.destroy()
