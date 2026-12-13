"""Integrated version save sharing, reception and minimal-click game launch."""
import json
import os
import time
import threading
import queue
import re
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog
from tkinter.scrolledtext import ScrolledText
import setup_messages as messagebox
from setup_windows import attach
from games import registry,save_registry,describe,game_path
import session_launcher as launcher
import save_sync_backend as saves

CONFIGS=['2台（通常）','物理1P → 1P','物理1P → 2P','物理2P → 1P','物理2P → 2P']


def sentence_lines(text):
    """Format translated prose at sentence ends, preserving decimal numbers."""
    from setup_i18n import translate
    return re.sub(r'(?<=。)\s*(?=\S)|(?<=[.!?])\s+(?=\S)', '\n', translate(text))


def explanation(parent,text,**kwargs):
    return ttk.Label(parent,text=sentence_lines(text),justify='left',**kwargs)

class LaunchPage:
    def __init__(self,app,page):
        outer=page
        bottom=ttk.Frame(outer)
        shell=ttk.Frame(outer);shell.pack(fill='both',expand=True)
        canvas=tk.Canvas(shell,highlightthickness=0,background=ttk.Style(app.window).lookup('TFrame','background'));self.canvas=canvas
        scroll=ttk.Scrollbar(shell,orient='vertical',command=canvas.yview);canvas.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');canvas.pack(side='left',fill='both',expand=True)
        page=ttk.Frame(canvas);item=canvas.create_window((0,0),window=page,anchor='nw')
        self.content=page
        def layout(event=None):
            canvas.itemconfigure(item,width=canvas.winfo_width())
            canvas.configure(scrollregion=(0,0,max(1,canvas.winfo_width()),max(page.winfo_reqheight(),canvas.winfo_height())))
        self.layout=layout;canvas.bind('<Configure>',layout);page.bind('<Configure>',layout)
        self.app=app;self.config=tk.StringVar(value=CONFIGS[0]);self.config_path=str((launcher.HERE/'devices.json').resolve())
        self.b2l=tk.BooleanVar(value=False);self.sync=tk.BooleanVar(value=False)
        parent=Path(app.path.get()).parent
        self.root04=tk.StringVar(value=str(parent/'OutFox 0.4.19 LTS Win64'));self.root05=tk.StringVar(value=str(parent/'OutFox 0.5.0 Alpha Win64'))
        self.status=tk.StringVar()
        self.settings_scope=tk.StringVar()
        self.b2l_toggle=ttk.Checkbutton(page,text='B2Lコントローラーを有効にする',variable=self.b2l,command=self.toggle_details);self.b2l_toggle.pack(anchor='w',pady=5)
        self.b2l_details=ttk.Frame(page);self.b2l_details.pack(fill='x')
        explanation(self.b2l_details,'対応するB2Lテンキー・カードリーダーを使用する場合のみONにします。一般的なコントローラーやフットパネルのみの場合はOFFのまま、ゲーム本体側のキー設定で使用できます。',wraplength=900).pack(anchor='w')
        row=ttk.Frame(self.b2l_details);row.pack(fill='x');ttk.Label(row,text='接続構成').pack(side='left')
        ttk.Combobox(row,textvariable=self.config,values=CONFIGS,state='readonly',width=24).pack(side='left',padx=8)
        ttk.Button(row,text='この構成を選択',command=self.choose_config).pack(side='left')
        ttk.Button(row,text='構成変更の同期案…',command=self.prepare).pack(side='left',padx=8)
        explanation(self.b2l_details,'起動時にコントローラーのJoy番号を確認して自動補正します。キー設定自体も変更されていた場合は同期案を確認してから起動します。',wraplength=900).pack(anchor='w',pady=3)
        explanation(self.b2l_details,'1台構成での1P↔2P切り替え時は、メニュー操作の5ボタンのみを移動します（2台構成へ戻す際に元の割り当て保護が必要な場合は自動解除しません）。',wraplength=900).pack(anchor='w',pady=6)
        self.sharing=tk.BooleanVar(value=False)
        self.share_toggle=ttk.Checkbutton(page,text='セーブ共有を設定する',variable=self.sharing,command=self.toggle_details);self.share_toggle.pack(anchor='w',pady=5)
        savesbox=ttk.LabelFrame(page,text='登録ゲームのセーブ共有グループ',padding=6);self.savesbox=savesbox;savesbox.pack(fill='x',pady=4)
        self.sync_choices=ttk.Frame(savesbox);self.sync_choices.pack(fill='x');self.sync_vars={}
        explanation(savesbox,'Saveフォルダ自体は分けたまま、各ゲームの保存形式・曲パスに合わせてスコアと記録を同期します。同じGUIDのプロフィールを同一プレイヤーとして扱い、カードID設定は各ゲームごとに保持します。',wraplength=880).pack(anchor='w',pady=2)
        actions=ttk.Frame(savesbox);actions.pack(fill='x')
        ttk.Button(actions,text='共有する変更案を確認',command=self.save_plan).pack(side='left')
        ttk.Button(actions,text='共有前へ復元…',command=self.restore_saves).pack(side='left',padx=6)
        ttk.Checkbutton(savesbox,text='起動前に選択した共有グループを同期する（初期OFF）',variable=self.sync).pack(anchor='w',pady=(4,0))
        bottom=ttk.Frame(page);bottom.pack(side='bottom',fill='x',pady=4)
        self.status_label=ttk.Label(page,textvariable=self.status,wraplength=900)
        def status_changed(*_):
            if self.status.get():self.status_label.pack(anchor='w',pady=2,before=self.readiness_label)
            else:self.status_label.pack_forget()
        self.status.trace_add('write',status_changed)
        self.start_button=ttk.Button(bottom,text='起動',command=self.start);self.start_button.pack(side='right')
        self.shortcut_button=ttk.Button(bottom,text='ショートカットを作成…',command=self.shortcut);self.shortcut_button.pack(side='right',padx=8)
        self.reception_button=ttk.Button(self.b2l_details,text='B2L入力受付を開始',command=lambda:self.start(True));self.reception_button.pack(side='left')
        self.stop_button=ttk.Button(self.b2l_details,text='B2L入力受付を停止',command=self.stop);self.stop_button.pack(side='left',padx=8)
        self.readiness=tk.StringVar()
        self.readiness_label=ttk.Label(page,textvariable=self.readiness,wraplength=900);self.readiness_label.pack(anchor='w',pady=2)
        messagebox.tooltip(self.shortcut_button,'現在の対象ゲーム・B2L連携・起動前同期の設定で起動するショートカットを作成します。B2L連携がONの場合は入力受付も開始します。')
        messagebox.tooltip(self.reception_button,'「受付のみ開始」で待機させた場合も、後から起動した対象ゲームを終了すると入力受付も自動停止します。')
        settings=launcher.HERE/'ui-launch-settings.json'
        if settings.exists():
            try:
                d=json.loads(settings.read_text(encoding='utf-8'));self.config.set(d.get('config_label',CONFIGS[0]));self.config_path=d.get('config',self.config_path);self.b2l.set(d.get('b2l',False));self.sync.set(d.get('sync',False));self.root04.set(d.get('root04',self.root04.get()));self.root05.set(d.get('root05',self.root05.get()))
            except (ValueError,OSError):pass
        from launch_setup import portable_config
        self.config_path=portable_config(self.config_path,launcher.HERE)
        os.environ['B2L_DEVICE_CONFIG']=self.config_path
        self.selected_label=self.config.get()
        self.load_target()
        def wheel(event):canvas.yview_scroll(-int(event.delta/120),'units');return 'break'
        def bind_wheel(widget):
            widget.bind('<MouseWheel>',wheel)
            for child in widget.winfo_children():bind_wheel(child)
        bind_wheel(page)
        self.refresh_readiness()

    def toggle_details(self):
        if self.b2l.get():self.b2l_details.pack(fill='x',after=self.b2l_toggle)
        else:self.b2l_details.pack_forget()
        if self.sharing.get():self.savesbox.pack(fill='x',pady=4,after=self.share_toggle)
        else:self.savesbox.pack_forget()
        self.canvas.yview_moveto(0);self.canvas.after_idle(self.layout)

    def rebuild_sync(self,selected=None):
        selected=set(selected if selected is not None else [k for k,v in self.sync_vars.items() if v.get()])
        for child in self.sync_choices.winfo_children():child.destroy()
        self.sync_vars={}
        for g in registry()['games']:
            v=tk.BooleanVar(value=g['id'] in selected);self.sync_vars[g['id']]=v
            ttk.Checkbutton(self.sync_choices,text=g['label']+' / '+Path(g['root']).name,variable=v).pack(anchor='w')

    def load_target(self):
        data=registry();g=next((g for g in data['games'] if Path(g['root'])==Path(self.app.path.get())),{})
        old={}
        try:old=json.loads((launcher.HERE/'ui-launch-settings.json').read_text(encoding='utf-8'))
        except (OSError,ValueError):pass
        legacy=old if Path(old.get('root','.'))==Path(self.app.path.get()) else {}
        p=g.get('launch',legacy)
        self.b2l.set(p.get('b2l',False));self.sync.set(p.get('sync',False));self.config.set(p.get('config_label',CONFIGS[0]))
        from launch_setup import portable_config
        self.config_path=portable_config(p.get('config',self.config_path));self.selected_label=self.config.get()
        os.environ['B2L_DEVICE_CONFIG']=self.config_path
        ids=p.get('sync_ids',[])
        if not ids and p.get('root04') and p.get('root05'):
            from games import register
            for r in (p['root04'],p['root05']):
                try:ids.append(register(r)['id'])
                except (ValueError,OSError):pass
        self.rebuild_sync(ids);self.sharing.set(bool(ids))
        from controller_profiles import load
        usage=load(self.app.path.get())
        if usage and not any(usage['features'].values()):
            self.b2l.set(False);self.b2l_toggle.pack_forget();self.reception_button.pack_forget()
        else:
            self.b2l_toggle.pack(anchor='w',pady=5,before=self.share_toggle)
            self.reception_button.pack(side='left',before=self.stop_button)
        # Repacking the toggle moves it in Tk's packing order. Anchor the
        # expanded frame only after the toggle's final visibility/position is set.
        self.toggle_details()

    def persist(self):
        p=dict(config=self.config_path,config_label=self.config.get(),b2l=self.b2l.get(),sync=self.sync.get(),sync_ids=[k for k,v in self.sync_vars.items() if v.get()])
        data=registry();g=next((g for g in data['games'] if Path(g['root'])==Path(self.app.path.get())),None)
        if g:g['launch']=p;save_registry(data)
        return p

    def refresh_readiness(self):
        if not self.app.window.winfo_exists():return
        try:
            selected=Path(self.app.path.get())
            self.start_button.configure(text=describe(selected)['label']+' を起動')
            self.settings_scope.set('使用する設定：'+selected.name+' の Save（プロフィール・テーマ設定・ショートカットはゲームごとに個別管理）')
            ready,reason=launcher.launch_readiness(self.app.path.get(),self.b2l.get(),self.config_path)
            if self.b2l.get() and self.config.get()!=self.selected_label:
                ready=False;reason='接続構成を変更したら「この構成を選択」を押し、必要に応じて同期案を確認してください。'
            enabled=ready and not self.app.busy and not getattr(self,'confirming_launch',False)
            self.start_button.configure(state='normal' if enabled else 'disabled',style='Accent.TButton' if enabled else 'TButton')
            self.reception_button.configure(state='normal' if enabled and self.b2l.get() else 'disabled',style='Accent.TButton' if enabled and self.b2l.get() else 'TButton')
            self.shortcut_button.configure(state='normal' if enabled else 'disabled')
            health=''
            path=game_path(self.app.path.get(),'Save/B2L-card-probe.txt')
            if self.b2l.get() and path.exists():
                try:
                    if time.time()-path.stat().st_mtime<3:
                        names={'ready':'受付中','initializing':'初期化中','reconnecting':'再接続中','stopped':'停止'}
                        states=[line.split(',') for line in path.read_text(encoding='utf-8').splitlines() if line.startswith('reader,')]
                        health='　カード：'+' ／ '.join(parts[1]+' '+names.get(parts[2],parts[2]) for parts in states if len(parts)==3)
                except OSError:pass
            self.readiness.set(reason+health);self.readiness_label.configure(foreground='#246747' if ready else '#965400')
        finally:self.app.window.after(1000,self.refresh_readiness)

    def choose_config(self):
        if self.app.busy:return
        self.config_path=launcher.select_configuration(self.config.get());os.environ['B2L_DEVICE_CONFIG']=self.config_path
        self.selected_label=self.config.get()
        self.app.invalidate_plan();self.status.set('選択：'+self.config.get()+'（1台構成を選んでも元の2台用設定は消えません。必要に応じて「構成変更の同期案…」を確認してください）')

    def profile(self,reception=False):
        if self.config_path!=launcher.select_configuration(self.config.get()):self.choose_config()
        saved=self.persist();p=dict(saved,root=self.app.path.get(),reception_only=reception,sync_roots=[g['root'] for g in registry()['games'] if g['id'] in saved['sync_ids']])
        if p['sync'] and len(p['sync_roots'])<2:raise ValueError('共有するゲームを2つ以上選択してください。')
        from material_transaction import replace
        replace(launcher.HERE/'ui-launch-settings.json',json.dumps(p,ensure_ascii=False,indent=2).encode('utf-8'));return p

    def show_plan(self,title,text,apply):
        popup=tk.Toplevel(self.app.window);popup.title(title);popup.geometry('850x490');attach(self.app,popup)
        popup.protocol('WM_DELETE_WINDOW',lambda:None if self.app.busy else popup.destroy())
        body=ScrolledText(popup,wrap='word');body.pack(fill='both',expand=True,padx=12,pady=12);body.insert('1.0',text);body.configure(state='disabled')
        def perform():
            if self.app.busy:return
            self.app.work(apply,lambda result:(popup.destroy(),self.status.set('設定を適用しました。バックアップ先：'+str(result)),self.app.refresh_backups()))
        ttk.Button(popup,text='変更を適用',style='Accent.TButton',command=perform).pack(side='right',padx=12,pady=10)
        ttk.Button(popup,text='閉じる',command=lambda:None if self.app.busy else popup.destroy()).pack(side='right')

    def prepare(self):
        if self.app.busy:return
        self.choose_config();root=self.app.path.get();config=self.config_path
        def done(p):
            data=p['plan'];lines=['対象：'+root,'構成：'+self.config.get(),'旧側：'+str(data.get('old_side',data.get('old_roles',''))),'新側：'+str(data.get('new_side',data.get('roles',''))),'既存のキーボード・フットパネル割当を保持します。','']
            if data.get('review_changed_keymap'):lines+=['前回同期後にキー設定が変更されています。現在の設定を基に、登録済みB2L／vJoyのJoy番号を変更します。変更前後をご確認ください。','']
            lines += [str(item.get('row',''))+'：'+str(item.get('before',''))+' → '+str(item.get('after','')) for item in data.get('changes',[])]
            self.show_plan('コントローラー構成の同期案','\n'.join(lines),lambda:launcher.apply_preparation(p))
        self.app.work(lambda:launcher.prepare(root,config),done)

    def save_plan(self):
        if self.app.busy:return
        ids=[k for k,v in self.sync_vars.items() if v.get()];roots=[g['root'] for g in registry()['games'] if g['id'] in ids];self.persist();self.status.set('実際のセーブデータは変更せず、作業用の一時コピー上で共有案を計算しています…')
        if len(roots)<2:return messagebox.showinfo('セーブ共有','共有するゲームを2つ以上選択してください。',parent=self.app.window)
        cancel=threading.Event();events=queue.SimpleQueue();started=time.monotonic()
        popup=tk.Toplevel(self.app.window);popup.title('セーブ共有の計算');attach(self.app,popup)
        body=ttk.Frame(popup,padding=16);body.pack(fill='both',expand=True);status=tk.StringVar(value='共有案の計算を開始しています（実際のセーブデータは変更されません）。')
        ttk.Label(body,textvariable=status,wraplength=500).pack(fill='x');bar=ttk.Progressbar(body,mode='indeterminate');bar.pack(fill='x',pady=10);bar.start()
        ttk.Button(body,text='計算を取り消す',command=cancel.set).pack(anchor='e');popup.protocol('WM_DELETE_WINDOW',cancel.set)
        phase=['開始準備']
        def tick():
            if not popup.winfo_exists():return
            while not events.empty():phase[0]=events.get()
            status.set(phase[0]+' / '+str(int(time.monotonic()-started))+'秒'+(' / 取消処理中'if cancel.is_set()else''))
            if not self.app.busy:bar.stop();popup.destroy();return
            popup.after(150,tick)
        def done(p):
            if popup.winfo_exists():bar.stop();popup.destroy()
            if cancel.is_set():return
            window=tk.Toplevel(self.app.window);window.title('セーブ共有の確認');window.geometry('850x520');attach(self.app,window)
            body=ttk.Frame(window,padding=14);body.pack(fill='both',expand=True)
            actions=ttk.Frame(body);actions.pack(side='bottom',fill='x')
            ttk.Label(body,text=f"共有対象：{len(roots)}ゲーム / 新規プロフィール：{len(p['created_profiles'])} / 更新：{len(p['changes'])}ファイル\n※自己ベストが下がる変換を検出した場合は安全のため中止します。適用前の記録はバックアップされます。",wraplength=800).pack(anchor='w')
            table=self.app.table(body,('profile','from','to'),('共有する記録','読込元ゲーム数','反映先ゲーム数'),(350,170,170),7)
            for r in p.get('summary',[]):table.insert('','end',values=(r['name'],r['participants'],r['destinations']))
            detail=ScrolledText(body,height=5,wrap='word');detail.insert('end','\n'.join(c['path']for c in p['changes']));detail.configure(state='disabled')
            ttk.Button(actions,text='ファイルの詳細を表示／非表示',command=lambda:detail.pack_forget()if detail.winfo_manager()else detail.pack(fill='x',pady=8)).pack(side='left')
            ttk.Button(actions,text='共有を適用',state='normal'if p['changes']else'disabled',command=lambda:self.app.work(lambda:saves.apply(p),lambda b:(window.destroy(),self.status.set('セーブ共有を適用しました。バックアップ先：'+str(b))))).pack(side='right')
        def calculate():
            try:return saves.plan_group(roots,progress=events.put,cancel=cancel)
            except InterruptedError:
                if not cancel.is_set():raise
                return None
        self.app.work(calculate,done);tick()

    def restore_saves(self):
        if self.app.busy:return
        choices=[]
        for p in saves.BACKUPS.glob('*/plan.json'):
            if (p.parent/'complete').exists() and not (p.parent/'restored').exists():
                data=json.loads(p.read_text(encoding='utf-8'))
                if any(Path(r).resolve()==Path(self.app.path.get()).resolve() for r in data['roots']):choices.append(p)
        popup=tk.Toplevel(self.app.window);popup.title('セーブ共有の復元');popup.geometry('850x320');attach(self.app,popup)
        box=tk.Listbox(popup);box.pack(fill='both',expand=True,padx=12,pady=12)
        for p in choices:
            d=json.loads(p.read_text(encoding='utf-8'));box.insert('end',p.parent.name+' / '+' ↔ '.join(d['roots']))
        def apply():
            selected=box.curselection()
            if selected:self.app.work(lambda:saves.restore(choices[selected[0]].parent),lambda _:(popup.destroy(),self.status.set('共有前へ復元しました。')))
        ttk.Button(popup,text='選択した共有処理を復元',command=apply).pack(pady=10)

    def start(self,reception=False):
        if self.app.busy:return
        p=self.profile(reception);self.status.set('機器の診断と入力受付を準備しています（初期化に数十秒かかる場合があります）…')
        self.app.work(lambda:launcher.attempt_start(p),lambda result:self.launch_result(p,result))

    def launch_result(self,profile,result):
        if isinstance(result,launcher.LaunchConfirmation):
            self.confirming_launch=True
            try:accepted=messagebox.askokcancel('コントローラーのJoy番号を同期して起動しますか？',launcher.launch_confirmation_text(result.preparation,profile),parent=self.app.window)
            finally:self.confirming_launch=False
            if not accepted:self.status.set('起動をキャンセルしました。Joy番号の同期は行っていません。');return
            self.status.set('確認したJoy番号を同期し、入力受付とゲーム起動の準備を続けています…')
            self.app.work(lambda:launcher.attempt_start(profile,approved=result.preparation),lambda value:self.launch_result(profile,value))
            return
        self.status.set('入力受付を開始しました。次に起動した対象ゲームの終了時に自動停止します。' if profile.get('reception_only') else 'ゲームを起動しました。ゲーム終了時に入力受付も自動停止します。' if profile['b2l'] else 'ゲームを起動しました。')
    def stop(self):
        if not self.app.busy:self.app.work(launcher.stop,lambda text:self.status.set(text))
    def shortcut(self):
        if self.app.busy:return
        p=self.profile()
        path=filedialog.asksaveasfilename(parent=self.app.window,title='起動ショートカット',defaultextension='.lnk',filetypes=[('Windowsショートカット','*.lnk')],initialfile=launcher.shortcut_info(p)['filename'])
        if path:
            self.app.work(lambda:launcher.shortcut(p,path),lambda value:self.status.set('作成しました：'+value))
