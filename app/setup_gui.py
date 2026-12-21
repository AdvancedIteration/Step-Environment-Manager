from games import game_path, describe
import setup_messages as messagebox
from setup_windows import attach,center_on_workarea
"""Desktop B2L setup: read-only diagnosis, reviewed plans and guarded transactions."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk, filedialog
from material_details import CATALOG

HERE=Path(__file__).resolve().parent

def invoke(script,*args):
    result=subprocess.run([sys.executable,'-X','utf8',str(HERE/script),*map(str,args)],
                          capture_output=True,text=True,encoding='utf-8',creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:raise RuntimeError((result.stderr or result.stdout).strip())
    return result.stdout.strip()

class SetupApp:
    def __init__(self,window,root,remember_target=False):
        import setup_i18n
        setup_i18n.install()
        import storage_policy
        storage_policy.session()
        report_error=window.report_callback_exception
        def callback_error(*args):storage_policy.failed(args[1]);report_error(*args)
        window.report_callback_exception=callback_error
        self.window=window;self.busy=False;self.jobs=set();self.deferred_transfer=None;self.plan=None;self.plan_path=None;self.events=queue.Queue();self.backups={}
        window.title('Step Environment Manager');window.geometry('1040x716');window.minsize(820,580)
        from ui_theme import install
        install(window)
        self.toolbar=ttk.Frame(window,padding=(12,8),style='Header.TFrame')
        language_bar=ttk.Frame(window,style='Header.TFrame');self.header_controls=language_bar;language_bar.pack(in_=self.toolbar,side='right')
        self.language=tk.StringVar(value=next(k for k,v in setup_i18n.LANGUAGES.items() if v==setup_i18n.language()))
        self.language_box=ttk.Combobox(language_bar,textvariable=self.language,values=list(setup_i18n.LANGUAGES),state='readonly',width=10);self.language_box.pack(side='left')
        self.language_box.bind('<<ComboboxSelected>>',lambda _:window.after_idle(self.change_language),add='+')
        from help_ui import open_help
        help_button=ttk.Button(language_bar,text='ヘルプ',width=8,command=lambda:open_help(self),style='Toolbar.TButton');help_button.pack(side='left',padx=(6,0));messagebox.tooltip(help_button,'ヘルプ')
        tabs=ttk.Notebook(window);self.tabs=tabs;tabs.pack(fill='both',expand=True,padx=16,pady=(0,12))
        themes=ttk.Frame(tabs,padding=10);tabs.add(themes,text='Theme設定');theme_tabs=ttk.Notebook(themes);theme_tabs.pack(fill='both',expand=True)
        assets=ttk.Frame(theme_tabs,padding=10);theme_tabs.add(assets,text='素材の確認・導入')
        preferences=ttk.Frame(theme_tabs,padding=10);theme_tabs.insert(0,preferences,text='推奨設定');theme_tabs.select(preferences)
        genres=ttk.Frame(tabs,padding=16);tabs.add(genres,text='ジャンル設定')
        b2l_page=ttk.Frame(tabs,padding=12);tabs.add(b2l_page,text='コントローラー');tabs.select(b2l_page)
        self.b2l_page=b2l_page
        # Reserve the workflow controls before allocating the scrollable body.
        self.b2l_footer=ttk.Frame(b2l_page);self.b2l_footer.pack(side='bottom',fill='x',pady=(8,0))
        scroll_body=ttk.Frame(b2l_page);scroll_body.pack(fill='both',expand=True)
        self.b2l_canvas=tk.Canvas(scroll_body,highlightthickness=0)
        vscroll=ttk.Scrollbar(scroll_body,orient='vertical',command=self.b2l_canvas.yview)
        self.b2l_canvas.configure(yscrollcommand=vscroll.set)
        vscroll.pack(side='right',fill='y');self.b2l_canvas.pack(side='left',fill='both',expand=True)
        page=ttk.Frame(self.b2l_canvas);self.b2l_content=page
        content_item=self.b2l_canvas.create_window((0,0),window=page,anchor='nw')
        self.b2l_canvas.bind('<Configure>',lambda event:self.b2l_canvas.itemconfigure(content_item,width=event.width))
        page.bind('<Configure>',lambda event:self.b2l_canvas.configure(scrollregion=self.b2l_canvas.bbox('all')))
        controller_parent=page;controller_legacy=ttk.Frame(page);controller_legacy.pack(fill='both',expand=True);page=controller_legacy
        self.path=tk.StringVar(value=str(root));self.del_back=tk.BooleanVar(value=False);self.status=tk.StringVar(value='対象ゲームを確認し、「診断する」を押してください。')
        pathrow=ttk.Frame(page);pathrow.pack(fill='x',pady=(6,16))
        self.entry=ttk.Entry(pathrow,textvariable=self.path,style='Mono.TEntry');self.entry.pack(side='left',fill='x',expand=True)
        self.browse=ttk.Button(pathrow,text='参照…',command=self.choose_root);self.browse.pack(side='left',padx=8)
        pathrow.pack_forget()
        self.diagnose=ttk.Button(self.b2l_footer,text='診断する',style='Accent.TButton',command=self.run_diagnosis);self.diagnose.pack(side='left')
        messagebox.tooltip(self.diagnose,'対応するテンキー・カードリーダーの接続状態を診断します（フットパネルのキー割り当てはゲーム本体側で設定します）。')
        heading=ttk.Frame(page);heading.pack(fill='x')
        ttk.Label(heading,text='接続・導入状態',style='Heading.TLabel').pack(side='left')
        self.register_button=ttk.Button(heading,text='機器を登録…',command=self.register_devices);self.register_button.pack(side='right')
        self.checks=self.table(page,('status','name','detail'),('状態','項目','詳細'),(65,230,560),5)
        self.checks.tag_configure('ok',foreground='#246747');self.checks.tag_configure('warning',foreground='#805300');self.checks.tag_configure('error',foreground='#a23531')
        self.checks.bind('<Double-1>',self.show_detail)
        ttk.Label(page,text='変更内容の確認',style='Heading.TLabel').pack(anchor='w',pady=(14,0))
        self.backcheck=ttk.Checkbutton(page,text='DELを「戻る」に追加する',variable=self.del_back,command=self.invalidate_plan);self.backcheck.pack(anchor='w',pady=5)
        self.changes=self.table(page,('row','before','after'),('対象','現在の割当','追加する割当'),(175,365,315),4)
        ttk.Label(page,text='現在のキー割り当てを維持したまま、空きスロットへ追加します。').pack(anchor='w',pady=(6,10))
        self.apply_button=ttk.Button(self.b2l_footer,text='変更を適用',command=self.confirm_apply,state='disabled');self.apply_button.pack(side='right')
        self.vjoy_link=ttk.Label(self.b2l_footer,text='vJoy公式配布ページ',foreground='#1768a0',cursor='hand2')
        def driver_link(_):
            import webbrowser
            from help_ui import VJOY_URL
            webbrowser.open(VJOY_URL)
        self.vjoy_link.bind('<Button-1>',driver_link)
        restore=ttk.LabelFrame(page,text='バックアップから復元',padding=10);restore.pack(fill='x',pady=(16,8))
        self.backup_name=tk.StringVar();self.backup_box=ttk.Combobox(restore,textvariable=self.backup_name,state='readonly');self.backup_box.pack(side='left',fill='x',expand=True)
        self.restore_button=ttk.Button(restore,text='復元内容を確認',command=self.confirm_restore);self.restore_button.pack(side='left',padx=(10,0))
        self.b2l_status_label=ttk.Label(self.b2l_footer,textvariable=self.status,wraplength=650)
        self.b2l_status_label.pack(side='left',fill='x',expand=True,padx=12)
        self.b2l_footer.bind('<Configure>',lambda event:self.b2l_status_label.configure(wraplength=max(120,event.width-self.diagnose.winfo_reqwidth()-self.apply_button.winfo_reqwidth()-30)))
        def bind_b2l_wheel(parent):
            for child in parent.winfo_children():
                if not isinstance(child,(ttk.Treeview,ttk.Combobox,ttk.Scrollbar)):
                    child.bind('<MouseWheel>',lambda event:self.b2l_canvas.yview_scroll(-int(event.delta/120),'units'),add='+')
                bind_b2l_wheel(child)
        bind_b2l_wheel(scroll_body)
        self.build_assets(assets);theme_tabs.select(preferences)
        from preferences_setup import build_page
        build_page(self,preferences)
        from preset_store import panel
        panel(self,preferences)
        from library_ui import LibraryPage
        self.library=LibraryPage(self,genres)
        self.library_page=genres;self.assets_page=assets
        tabs.tab(genres,text='楽曲・コース管理')
        if setup_i18n.language()=='ja':
            from skillattack_manager import build as build_skillattack
            skill=ttk.Frame(tabs,padding=16);tabs.add(skill,text='SkillAttack');build_skillattack(self,skill)
        launch=ttk.Frame(tabs,padding=16);tabs.add(launch,text='起動・セーブ共有')
        from launch_ui import LaunchPage
        self.launch=LaunchPage(self,launch)
        updates=ttk.Frame(tabs,padding=16);tabs.add(updates,text='楽曲アップデート')
        from song_update_ui import SongUpdatePage
        self.song_updates=SongUpdatePage(self,updates)
        from user_simfile_ui import startup as expire_user_songs
        window.after(3000,lambda:expire_user_songs(self))
        from theme_settings import install as install_theme_settings
        install_theme_settings(self,themes,theme_tabs,assets,preferences)
        tabs.insert(0,updates);tabs.insert(1,genres);tabs.insert('end',launch);tabs.select(updates)
        self.help_topics={str(themes):'preferences',str(assets):'materials',str(preferences):'preferences',str(genres):'library',str(b2l_page):'controllers',str(launch):'launch',str(updates):'updates'}
        self.help_topics[str(self.theme_author.page)]='theme_author'
        if setup_i18n.language()=='ja':self.help_topics[str(skill)]='skillattack'
        astra = os.environ.get('AIM_WORKSPACE') == 'astra'
        if astra:
            from astra_workspace import TargetSelector as GameSelector
        else:
            from games_ui import GameSelector
        self.games=GameSelector(self,window);self.games.toolbar.pack_configure(before=tabs);self.games.frame.pack_configure(before=tabs)
        from controller_profiles import install as install_controllers
        install_controllers(self,controller_parent,controller_legacy,self.b2l_footer)
        self.extra_busy_widgets=[]
        def gather_busy(parent):
            for child in parent.winfo_children():
                if isinstance(child,(ttk.Button,ttk.Entry,ttk.Combobox,ttk.Checkbutton,ttk.Radiobutton)) and not getattr(child,'_keep_enabled',False):self.extra_busy_widgets.append(child)
                gather_busy(child)
        gather_busy(genres);gather_busy(launch);gather_busy(updates);gather_busy(self.games.frame)
        if setup_i18n.language()=='ja':gather_busy(skill)
        self.path.trace_add('write',lambda *_:(self.invalidate_plan(),self.refresh_backups(),self.invalidate_assets()))
        if remember_target:
            from launch_setup import remember_root
            self.path.trace_add('write',lambda *_:remember_root(self.path.get()))
            remember_root(self.path.get())
        window.protocol('WM_DELETE_WINDOW',self.close);window.after(100,self.poll);self.refresh_backups()
        tabs.bind('<<NotebookTabChanged>>',self.library_entry,add='+')
        if astra:
            from astra_workspace import workspace
        else:
            from ui_theme import workspace
        workspace(self)
        window.after_idle(lambda:center_on_workarea(window,1280,740))

    def library_entry(self,_=None):
        if self.tabs.select()!=str(self.library_page)or self.library.scanned or self.library.prompting:return
        if self.busy and self.jobs!={'transfer'}:return
        self.library.prompting=True
        try:
            if messagebox.askokcancel('曲のスキャン','楽曲・コース管理に必要な曲スキャンを開始しますか？',parent=self.window,ok_text='OK',cancel_text='Cancel'):self.library.scan()
            else:self.select_assets()
        finally:self.library.prompting=False

    def change_language(self,_=None):
        import setup_i18n
        selected=setup_i18n.LANGUAGES[self.language.get()]
        if selected==setup_i18n.language():return
        if self.busy:
            self.language.set(next(k for k,v in setup_i18n.LANGUAGES.items()if v==setup_i18n.language()));messagebox.showinfo('処理中です','処理が完了してから言語を変更してください。',parent=self.window);return
        notices={
            'ja':'管理画面を再起動して表示言語を切り替えます。未適用の変更内容は破棄されますが、よろしいですか？',
            'en':'The Manager will restart to change the display language. Unapplied changes will be discarded. Continue?',
            'ko':'표시 언어를 변경하기 위해 관리 도구를 다시 시작합니다. 적용하지 않은 변경 사항은 삭제됩니다. 계속하시겠습니까?'}
        current=setup_i18n.language()
        notice=notices[current]+'\n\n────────────────────\n\n'+notices[selected]
        if not messagebox.askokcancel('表示言語の変更',notice,parent=self.window,ok_text='OK',cancel_text='Cancel',raw_text=True):
            self.language.set(next(k for k,v in setup_i18n.LANGUAGES.items()if v==setup_i18n.language()));return
        if hasattr(self,'theme_author')and not self.theme_author.confirm_exit():
            self.language.set(next(k for k,v in setup_i18n.LANGUAGES.items()if v==setup_i18n.language()));return
        previous=setup_i18n.load_language()
        try:
            setup_i18n.save_language(selected)
            pythonw=Path(sys.executable).with_name('pythonw.exe')
            subprocess.Popen([str(pythonw if pythonw.exists() else sys.executable),str(HERE/'launch_setup.py'),'--child','--root',self.path.get()],cwd=str(HERE),creationflags=subprocess.CREATE_NO_WINDOW)
        except Exception as error:
            setup_i18n.save_language(previous)
            messagebox.showerror('表示言語の変更',str(error),parent=self.window);return
        self.window.destroy()

    def table(self,parent,columns,headers,widths,height):
        frame=ttk.Frame(parent);frame.pack(fill='both',expand=True,pady=(6,0))
        tree=ttk.Treeview(frame,columns=columns,show='headings',height=height)
        if columns and columns[0]=='check':
            from table_helpers import range_checks
            range_checks(tree,busy=lambda:self.busy)
        for col,label,width in zip(columns,headers,widths):tree.heading(col,text=label);tree.column(col,width=width,minwidth=55)
        scroll=ttk.Scrollbar(frame,orient='vertical',command=tree.yview);tree.configure(yscrollcommand=scroll.set)
        tree.pack(side='left',fill='both',expand=True);scroll.pack(side='right',fill='y');return tree

    def choose_root(self):
        self.games.add()

    def build_assets(self,page):
        row=ttk.Frame(page);row.pack(fill='x',pady=(0,8))
        from theme_profile import default_mode
        self.asset_mode=tk.StringVar(value=default_mode(self.path.get()))
        mode=ttk.Combobox(row,textvariable=self.asset_mode,values=['素材の存在確認','テーマ素材の確認','A3 AI互換性確認'],state='readonly',width=23);mode.pack(side='left',padx=(0,8));mode.bind('<<ComboboxSelected>>',lambda _:self.asset_mode_changed())
        self.asset_entry=ttk.Entry(row,textvariable=self.path);self.asset_entry.pack(side='left',fill='x',expand=True)
        self.asset_browse=ttk.Button(row,text='参照…',command=self.choose_root);self.asset_browse.pack(side='left',padx=8)
        self.asset_entry.pack_forget();self.asset_browse.pack_forget()
        self.asset_check=ttk.Button(row,text='チェックする',style='Accent.TButton',command=self.check_assets);self.asset_check.pack(side='left')
        from archive_import import open_dialog
        self.asset_table=self.table(page,('item','state','detail'),('項目','状態','概要'),(240,160,455),4)
        self.asset_table.master.pack_configure(expand=False)
        for tag,color in (('ok','#246747'),('warning','#996000'),('error','#b02d24')):self.asset_table.tag_configure(tag,foreground=color)
        for key,item in CATALOG.items():
            self.asset_table.insert('','end',iid=key,values=(item['name'],'未確認',item['summary']))
        self.asset_table.insert('','end',iid='groups',values=('グループ構成','未確認','Songs・Coursesのフォルダ名とセーブデータ内の参照パスを一括整理します。'))
        self.asset_table.insert('','end',iid='selection-videos',values=('DDR SELECTION動画','未確認','詳細画面の「配布元・素材ZIP…」から不足している動画を追加できます。'))
        self.asset_table.insert('','end',iid='characters',values=('Characters','未確認','DanceStagesとは別にキャラクター素材を確認します。'))
        self.asset_table.configure(height=len(self.asset_table.get_children()))
        self.asset_patch=None
        self.asset_materials={}
        self.asset_table.bind('<Button-3>',self.asset_context_menu)
        self.asset_table.bind('<Double-1>',self.open_asset_details)
        self.asset_table.bind('<Return>',self.open_asset_details)
        self.asset_table.bind('<KP_Enter>',self.open_asset_details)
        ttk.Label(page,text='項目をダブルクリック（または選択してEnter）すると、詳しい説明と対処方法を表示します。').pack(anchor='w',pady=(4,0))
        self.asset_status=tk.StringVar()
        ttk.Label(page,textvariable=self.asset_status,wraplength=930).pack(anchor='w')
        ttk.Label(page,text='楽曲の追加機能',style='Heading.TLabel').pack(anchor='w',pady=(12,0))
        self.optional_table=self.table(page,('item','state','detail'),('項目','状態','概要'),(240,160,455),2)
        self.optional_table.master.pack_configure(expand=False)
        for tag,color in (('ok','#246747'),('warning','#996000')):self.optional_table.tag_configure(tag,foreground=color)
        for key,name,summary in (('tohoku','Tohoku EVOLVED','OutFox限定：最後の同時踏みの向きをランダム化'),('goldrush','GOLD RUSH','AC／CS／DXの音源・映像をセットで抽選')):
            self.optional_table.insert('','end',iid=key,values=(name,'未確認',summary))
        self.optional_results={}
        self.optional_table.bind('<Double-1>',self.optional_detail)
        self.optional_table.bind('<Return>',self.optional_detail)
        self.asset_mode_changed()

    def asset_mode_changed(self):
        generic=self.asset_mode.get()=='素材の存在確認'
        themed=self.asset_mode.get()=='テーマ素材の確認'
        self.asset_inventory={}
        for key in self.asset_table.get_children():
            if key.startswith('theme:'):self.asset_table.delete(key)
        if themed:
            for key in self.asset_table.get_children():self.asset_table.detach(key)
            try:
                from theme_profile import inspect
                for key,r in inspect(self.path.get()).items():self.asset_table.insert('','end',iid=key,values=(r['name'],'未確認',r['description']))
                self.asset_status.set('編集対象テーマの定義ファイルに基づき必要素材を確認します（設定の自動変更は行いません）。')
            except (ValueError,OSError,TypeError)as e:self.asset_status.set(str(e))
            self.asset_table.configure(height=max(1,len(self.asset_table.get_children())));return
        for key in ('sch','stage','announcer','characters'):
            self.asset_table.reattach(key,'','end')
            name={'sch':'NoteSkins','stage':'DanceStages','announcer':'Announcers','characters':'Characters'}[key]if generic else CATALOG[key]['name']if key in CATALOG else'Characters'
            self.asset_table.item(key,values=(name,'未確認','素材の有無を検査'if generic else CATALOG[key]['summary']if key in CATALOG else'キャラクター素材を確認'),tags=())
        for key in ('patch','groups','selection-videos'):
            if generic:self.asset_table.detach(key)
            else:self.asset_table.reattach(key,'','end')
        self.asset_table.configure(height=len(self.asset_table.get_children()));self.asset_status.set('素材の有無と配置場所のみを確認します（テーマとの互換性を保証する検査ではありません）。'if generic else'A3 AI向けの素材構成・互換修正を確認します。')

    def asset_color(self,key,result):
        if key=='patch':return 'ok' if result['state']=='applied' else 'error' if result['state']=='unapplied' else 'warning'
        if result['state']=='matched':return 'warning' if result.get('validation_note') else 'ok'
        return 'error' if key=='sch' and result['state']=='missing' else 'warning'

    def optional_detail(self,event=None):
        if self.busy:return 'break'
        key=self.optional_table.focus() if event is None or getattr(event,'keysym','')=='Return' else self.optional_table.identify_row(event.y)
        if key not in ('tohoku','goldrush'):return 'break'
        if key=='tohoku'and describe(self.path.get())['family']!='outfox':messagebox.showinfo('OutFox限定','Tohoku EVOLVEDの最終ステップランダム化はOutFox専用機能のため、他のゲーム本体には適用できません。',parent=self.window);return 'break'
        from tkinter.scrolledtext import ScrolledText
        popup=tk.Toplevel(self.window);popup.title(self.optional_table.item(key,'values')[0]+' の詳細');popup.geometry('720x500');attach(self,popup)
        popup.protocol('WM_DELETE_WINDOW',lambda:None if self.busy else popup.destroy())
        frame=ttk.Frame(popup,padding=16);frame.pack(fill='both',expand=True)
        text=ScrolledText(frame,wrap='word',height=8,font=('Yu Gothic UI',11));text.pack(fill='both',expand=True)
        value=self.optional_results.get(key)
        body='DDR A3 - Advanced Iterationでの追加機能\n・'+('最後の90度同時踏みをランダム化（BEGINNER除外）。' if key=='tohoku' else 'AC／CS／DXの音源と映像を同時に抽選。スコアは同じ曲へ記録。')
        body+='\n\n動作条件\n対応する曲データとテーマを組み合わせることで、プレイごとのランダム分岐を再現します。\n\nこのウィンドウでの操作\n・GOLD RUSH：「推奨構成にする」を押すと、現在の音源・動画ファイル名に合わせてLuaとSSCの参照を自動調整します（版表記のないファイルはAC版として扱い、CS／DXはファイル名から識別します）。\n・Tohoku EVOLVED：推奨版の曲フォルダを指定して必要ファイルを適用します（「適用前へ復元」で元に戻せます）。\n・テーマ側の対応ファイルに相違がある場合は「テーマを整える」から修正できます。対象曲が未検出の場合は、先に曲フォルダを導入してから再検査してください。\n\n現在の状態\n'
        body+=value['explanation']+'\n配置：'+value['folder'] if value else '未確認です。「チェックする」を押してください。'
        text.insert('1.0',body);text.configure(state='disabled')
        if value and value['folder']:
            from material_transaction import plan,apply as apply_files,restore as restore_files,latest
            folder=Path(value['folder']);transaction_key='goldrush-config' if key=='goldrush' else key;footer=ttk.Frame(frame);footer.pack(fill='x',pady=(10,0))
            def update_result(_):
                from optional_songs import inspect_optional
                def finished(results):
                    self.optional_results=results
                    for k,v in results.items():
                        values=list(self.optional_table.item(k,'values'));values[1]=v['label']
                        self.optional_table.item(k,values=values,tags=('ok' if v['state']=='matched' else 'warning',))
                    popup.destroy()
                self.work(lambda:inspect_optional(self.path.get()),finished)
            def change(undo=False):
                if self.busy:return
                if undo:
                    if messagebox.askokcancel('適用前へ復元','曲データを適用前へ戻します。適用後に編集された場合は中止します。',parent=popup):self.work(lambda:restore_files(folder,transaction_key),update_result)
                    return
                if key=='goldrush':
                    from goldrush_config import plan as generate_plan
                    def review_generated(p):
                        if not p['changes']:messagebox.showinfo('変更なし','既に構成済みです。',parent=popup);return
                        msg='音源・動画ファイル名に合わせてLuaを作成し、SSCの音源・背景参照を調整します（譜面のノーツやメディア自体は変更せず、変更前のファイルはバックアップします）。\n\n'+'\n'.join(i['path'] for i in p['changes'])
                        if messagebox.askokcancel('GOLD RUSHの構成確認',msg,parent=popup):self.work(lambda:apply_files(p),update_result)
                    self.work(lambda:generate_plan(folder),review_generated)
                    return
                source=filedialog.askdirectory(parent=popup,title='推奨版の曲フォルダを選択（OutFoxルートではありません）')
                if not source:return
                def reviewed(p):
                    if not p['changes']:messagebox.showinfo('変更なし','曲データは基準と一致しています。',parent=popup);return
                    msg='譜面・曲側スクリプト・音源・映像の対象ファイルを追加または置き換えます（現在のファイルはバックアップされます）。\n※譜面データが置き換わるため、別の譜面バージョンを使用している場合は適用しないでください。\n\n'+'\n'.join(i['path'] for i in p['changes'])
                    if messagebox.askokcancel('曲の推奨構成の適用確認',msg,parent=popup):self.work(lambda:apply_files(p),update_result)
                self.work(lambda:plan(folder,source,key),reviewed)
            ttk.Button(footer,text='推奨構成にする',command=change).pack(side='left')
            if latest(folder,transaction_key):ttk.Button(footer,text='適用前へ復元',command=lambda:change(True)).pack(side='left',padx=8)
            ttk.Label(frame,text='曲データの変更は適用前へ復元できます。',wraplength=650).pack(anchor='w')
            theme_root=Path(self.path.get()).resolve()
            def theme_change(undo=False):
                if self.busy:return
                theme_key=key+'-theme'
                if undo:
                    if messagebox.askokcancel('テーマの復元','対応ファイルを適用前へ戻します。',parent=popup):self.work(lambda:restore_files(theme_root,theme_key),update_result)
                    return
                source=filedialog.askdirectory(parent=popup,title='対応テーマのあるOutFoxフォルダを選択')
                if not source:return
                def reviewed(p):
                    if not p['changes']:messagebox.showinfo('変更なし','テーマは対応版と一致しています。',parent=popup);return
                    msg='以下のテーマ対応ファイルをバックアップした上で置き換えます。\n\n'+'\n'.join(i['path'] for i in p['changes'])
                    if messagebox.askokcancel('テーマの適用確認',msg,parent=popup):self.work(lambda:apply_files(p),update_result)
                self.work(lambda:plan(theme_root,source,theme_key),reviewed)
            if any(i.startswith('Themeの対応を要確認') for i in value['issues']):ttk.Button(footer,text='テーマを整える',command=theme_change).pack(side='left',padx=8)
            if latest(theme_root,key+'-theme'):ttk.Button(footer,text='テーマを復元',command=lambda:theme_change(True)).pack(side='left',padx=8)
            popup.protocol('WM_DELETE_WINDOW',lambda:None if self.busy else popup.destroy())
        def merge_preview():
            from song_consolidation_ui import open_dialog
            open_dialog(self,key,popup)
        ttk.Button(frame,text='推奨構成で新規作成',command=merge_preview).pack(anchor='w',pady=(6,0))
        ttk.Button(frame,text='閉じる',command=lambda:None if self.busy else popup.destroy()).pack(anchor='e',pady=(10,0))
        return 'break'

    def invalidate_assets(self):
        for key in ('selection-videos','characters'):
            values=list(self.asset_table.item(key,'values'));values[1]='未確認';self.asset_table.item(key,values=values,tags=())
        for key,item in CATALOG.items():
            self.asset_table.item(key,values=(item['name'],'未確認',item['summary']),tags=())
        self.asset_table.item('groups',values=('グループ構成','未確認','Songs・Coursesのフォルダ名とセーブデータ内の参照パスを一括整理します。'),tags=())
        self.asset_patch=None
        self.asset_materials={}
        self.optional_results={}
        for key in self.optional_table.get_children():
            values=list(self.optional_table.item(key,'values'));values[1]='未確認';self.optional_table.item(key,values=values,tags=())
        self.asset_status.set('')
        from theme_profile import default_mode
        self.asset_mode.set(default_mode(self.path.get()));self.asset_mode_changed()

    def check_assets(self):
        if self.busy:return
        root=self.path.get()
        if self.asset_mode.get()=='テーマ素材の確認':
            from theme_profile import inspect
            return self.work(lambda:inspect(root),self.show_inventory)
        if self.asset_mode.get()=='素材の存在確認':
            from asset_inventory import inspect
            return self.work(lambda:inspect(root),self.show_inventory)
        from theme_profile import compatible
        try:supported=compatible(self.path.get())
        except (ValueError,OSError,TypeError)as e:return messagebox.showerror('Theme定義',str(e),parent=self.window)
        if not supported:return messagebox.showinfo('A3 AI互換性確認','選択中のテーマにはA3 AI互換性確認の定義がありません。「素材の存在確認」モードをご利用ください。',parent=self.window)
        from engine_patch import inspect
        from material_check import inspect_materials
        root=str(Path(self.path.get()).resolve());self.asset_status.set('素材の内容と本体パッチを確認しています。しばらくお待ちください。')
        def check():
            materials=inspect_materials(root)
            try:patch=inspect(root)
            except OSError as exc:
                patch={'state':'unavailable','label':'EXEを確認できません','exe':str(Path(describe(Path(root))["exe"])),'sha256':'','error':str(exc)}
            from optional_songs import inspect_optional
            from group_layout import scan
            return materials,patch,inspect_optional(root),scan(root)
        self.work(check,self.show_assets)

    def show_inventory(self,rows):
        self.asset_inventory=rows
        for key,r in rows.items():
            self.asset_table.item(key,values=(self.asset_table.item(key,'values')[0],r['label'],'存在確認のみ。A3 AIの互換修正は適用しません。'),tags=('ok'if r['entries']else'warning',))
        self.asset_status.set('存在確認が完了しました。各項目を開くと検出した場所を確認できます。')
    def show_assets(self,result):
        self.asset_materials,patch=result[:2]
        from archive_import import inspect as inspect_imports
        extra=inspect_imports(self.path.get())
        for key,title,missing in [('selection-videos','DDR SELECTION動画',extra['selection']['missing']),('characters','Characters',[x for x in extra['stage']['missing'] if x=='Characters'])]:
            self.asset_table.item(key,values=(title,extra['characters']['label'] if key=='characters' else '不足 '+str(len(missing)) if missing else '導入あり','詳細画面の「配布元・素材ZIP…」から確認・導入できます。'),tags=('warning' if missing or key=='characters' and (extra['characters']['missing'] or extra['characters']['different']) else 'ok',))
        for key,item in self.asset_materials.items():
            self.asset_table.item(key,values=(CATALOG[key]['name'],item['label'],CATALOG[key]['summary']),tags=(self.asset_color(key,item),))
        if len(result)>2:
            self.optional_results=result[2]
            for key,item in self.optional_results.items():
                values=list(self.optional_table.item(key,'values'));values[1]=item['label']
                self.optional_table.item(key,values=values,tags=('ok' if item['state']=='matched' else 'warning',))
        self.show_asset_patch(patch)
        if len(result)>3:
            count=sum(r['selected'] or r['status']=='要確認' for r in result[3])
            self.asset_table.item('groups',values=('グループ構成','要確認' if count else '基準と一致','Songs・Coursesのフォルダ名とセーブデータ内の参照パスを一括整理します。'),tags=('warning' if count else 'ok',))

    def show_asset_patch(self,result):
        self.asset_table.item('patch',values=(CATALOG['patch']['name'],result['label'],CATALOG['patch']['summary']),tags=(self.asset_color('patch',result),))
        self.asset_patch=result
        self.asset_status.set('チェック完了。各項目の詳細で、役割・不足時の影響・対応方法を確認できます。')

    def open_asset_details(self,event=None):
        if self.busy:return 'break'
        key=self.asset_table.focus() if event is None or getattr(event,'keysym','') in ('Return','KP_Enter') else self.asset_table.identify_row(event.y)
        if self.asset_mode.get() in ('素材の存在確認','テーマ素材の確認'):
            r=getattr(self,'asset_inventory',{}).get(key)
            from material_details import open_inventory_details
            open_inventory_details(self,key,r);return 'break'
        if key in ('selection-videos','characters'):
            from archive_import import open_dialog
            open_dialog(self,'selection'if key=='selection-videos'else key);return 'break'
        if key=='groups':
            from group_layout_ui import open_dialog
            open_dialog(self);return 'break'
        if key in CATALOG:
            self.asset_table.selection_set(key);self.asset_table.focus(key)
            from material_details import open_details
            open_details(self,key)
        return 'break'

    def register_devices(self):
        if self.busy:return
        from device_dialog import DeviceDialog
        DeviceDialog(self.window,self.devices_registered)

    def devices_registered(self):
        self.invalidate_plan()
        from register_devices import CONFIG
        import os
        os.environ['B2L_DEVICE_CONFIG']=str(CONFIG.resolve())
        if hasattr(self,'launch'):
            from session_launcher import select_configuration
            try:self.launch.config_path=select_configuration(self.launch.config.get())
            except (ValueError,KeyError):
                data=json.loads(CONFIG.read_text(encoding='utf-8-sig'));sides=data.get('active_sides',['P1','P2'])
                self.launch.config.set({'P1':'物理1P → 1P','P2':'物理2P → 2P'}[sides[0]]if len(sides)==1 else'2台（通常）')
                self.launch.config_path=select_configuration(self.launch.config.get())
            self.launch.selected_label=self.launch.config.get()
            os.environ['B2L_DEVICE_CONFIG']=self.launch.config_path
            self.launch.persist()
        self.diagnose.configure(style='Accent.TButton')
        self.status.set('機器設定を保存しました。登録画面を閉じて「診断する」→「変更を適用」の順に進めてください。')

    def asset_context_menu(self,event):
        if self.busy:return
        key=self.asset_table.identify_row(event.y)
        if key not in CATALOG:return
        self.asset_table.selection_set(key);self.asset_table.focus(key)
        state=self.asset_patch['state'] if self.asset_patch else None
        menu=tk.Menu(self.window,tearoff=False)
        menu.add_command(label='詳細を開く',command=self.open_asset_details)
        if key=='patch':
            menu.add_separator()
            menu.add_command(label='パッチを適用',state='normal' if state=='unapplied' else 'disabled',command=lambda:self.confirm_engine_patch(False))
            menu.add_command(label='元のEXEへ復元',state='normal' if state=='applied' else 'disabled',command=lambda:self.confirm_engine_patch(True))
        try:menu.tk_popup(event.x_root,event.y_root)
        finally:menu.grab_release()

    def confirm_engine_patch(self,undo,owner=None,on_finished=None):
        if self.busy or not self.asset_patch:return
        expected='applied' if undo else 'unapplied'
        if self.asset_patch['state']!=expected:return
        root=str(Path(self.path.get()).resolve());target=self.asset_patch['exe']
        text='パッチを外し、元のEXEへ戻します。' if undo else 'パッチを適用します。元のEXEはバックアップします。'
        if not messagebox.askokcancel('本体EXEの変更確認',text+'\n\n対象：'+target,parent=owner or self.window):return
        self.work(lambda:json.loads(invoke('engine_patch.py','--root',root,'--restore' if undo else '--apply')),on_finished or self.engine_patch_finished)

    def engine_patch_finished(self,result):
        self.invalidate_plan();self.show_asset_patch(result)

    def invalidate_plan(self):
        self.plan=None;self.plan_path=None;self.apply_button.configure(state='disabled',style='TButton')
        self.changes.delete(*self.changes.get_children());self.status.set('設定条件を変更しました。「診断する」で変更案を更新してください。')

    def set_busy(self,value):
        if value:
            self.extra_busy_states=[(w,w.instate(['disabled'])) for w in getattr(self,'extra_busy_widgets',[]) if w.winfo_exists()]
            for w,_ in self.extra_busy_states:w.state(['disabled'])
        else:
            for w,disabled in getattr(self,'extra_busy_states',[]):
                if w.winfo_exists():w.state(['disabled'] if disabled else ['!disabled'])
        self.busy=value;state='disabled' if value else 'normal'
        if hasattr(self,'library'):
            for frame in self.library.frames:self.library.refresh_actions(frame)
        for widget in (self.entry,self.browse,self.diagnose,self.backcheck,self.restore_button,self.register_button,self.asset_entry,self.asset_browse,self.asset_check):widget.configure(state=state)
        self.backup_box.configure(state='disabled' if value else 'readonly')
        self.apply_button.configure(state='disabled',style='TButton')
        if not value:
            self.refresh_backups()
        if hasattr(getattr(self,'library',None),'course_actions'):self.library.course_actions()

    def work(self,fn,callback,*,job='exclusive'):
        # Only a read-only library inspection may overlap a staged download.
        if self.busy and not (job=='inspection' and self.jobs=={'transfer'}):return
        focused=self.window.focus_get();owner=focused.winfo_toplevel() if focused else self.window
        self.jobs.add(job)
        if not self.busy:self.set_busy(True)
        self.library.scan_button.configure(state='normal' if self.jobs=={'transfer'} else 'disabled')
        def run():
            try:self.events.put((job,owner,callback,fn(),None))
            except Exception as exc:
                # Failure reporting must never strand the UI in busy state,
                # even when the error itself was a completely full drive.
                if not isinstance(exc,InterruptedError):
                    try:__import__('storage_policy').failed(exc)
                    except Exception:pass
                self.events.put((job,owner,callback,None,str(exc) or type(exc).__name__))
        threading.Thread(target=run,daemon=True).start()

    def poll(self):
        try:
            while True:
                job,self.error_owner,callback,result,error=self.events.get_nowait()
                if job=='transfer' and 'inspection' in self.jobs:
                    # Review may offer Apply immediately. Deliver it after the reader exits.
                    self.deferred_transfer=(job,self.error_owner,callback,result,error)
                    continue
                self.jobs.remove(job)
                if job=='inspection' and getattr(self,'deferred_transfer',None):
                    self.events.put(self.deferred_transfer)
                    self.deferred_transfer=None
                if not self.jobs:self.set_busy(False)
                self.library.scan_button.configure(state='normal' if not self.jobs or self.jobs=={'transfer'} else 'disabled')
                if error:
                    import disk_space
                    self.plan=None
                    if disk_space.PAUSED in error:
                        self.status.set(disk_space.PAUSED)
                        messagebox.showinfo('容量不足で一時停止',self.friendly(error),parent=self.error_owner if self.error_owner.winfo_exists() else self.window)
                    else:
                        self.status.set('処理を完了できませんでした。診断を更新してください。')
                        messagebox.showerror('処理を中止しました',self.friendly(error),parent=self.error_owner if self.error_owner.winfo_exists() else self.window)
                else:
                    try:callback(result)
                    except Exception as exc:
                        try:__import__('storage_policy').failed(exc)
                        except Exception:pass
                        self.status.set('画面の更新に失敗しました。再読込してください。')
                        messagebox.showerror('画面更新のエラー',str(exc),parent=self.window)
        except queue.Empty:pass
        self.window.after(100,self.poll)

    def friendly(self,error):
        import disk_space
        if disk_space.PAUSED in error:
            from setup_i18n import translate
            return translate(error)
        if any(key in error for key in ("UnauthorizedAccess","PSSecurityException","error.txt")):
            from setup_i18n import translate
            return translate("補助処理を実行できませんでした。詳細：")+"\n"+error
        mappings={'Close OutFox':'ゲームを終了してから実行してください。',
                  'Keymaps changed':'変更案の作成後にキー設定が変更されました。もう一度「診断する」を実行してください。',
                  'Device order changed':'機器の接続順が変化しました。もう一度「診断する」を実行してください。',
                  'Device configuration changed':'機器の登録設定が変更されました。もう一度「診断する」を実行してください。',
                  'Configuration changed after setup':'適用後に設定が変更されているため、上書き防止のため復元を中止しました。',
                  'Resolve blocked':'要確認の項目を解決してから適用してください。'}
        return next((value for key,value in mappings.items() if key in error),error.splitlines()[-1] if error else '処理に失敗しました。')

    def run_diagnosis(self):
        from register_devices import CONFIG
        if CONFIG.is_file() and hasattr(self,'launch'):
            try:
                from session_launcher import select_configuration
                import os
                self.launch.config_path=select_configuration(self.launch.config.get())
                os.environ['B2L_DEVICE_CONFIG']=self.launch.config_path
                self.launch.persist()
            except (OSError,ValueError,KeyError) as error:
                messagebox.showerror('機器設定',str(error),parent=self.window);return
        root=Path(self.path.get()).resolve();include_back=self.del_back.get();self.invalidate_plan()
        self.status.set('診断中です。設定は変更していません。')
        folder=HERE/'reports'/datetime.now().strftime('%Y%m%d-%H%M%S-%f');folder.mkdir(parents=True)
        from log_retention import prune
        prune(HERE/'reports','[0-9]*',protected=(folder,))
        def run():
            report_path=folder/'diagnosis.json'
            # Error-level prerequisites are still a valid diagnostic result.
            process=subprocess.run([sys.executable,'-X','utf8',str(HERE/'check_environment.py'),'--root',str(root),'--output',str(report_path)],capture_output=True,text=True,encoding='utf-8',creationflags=subprocess.CREATE_NO_WINDOW)
            if not report_path.exists():raise RuntimeError(process.stderr or process.stdout)
            report=json.loads(report_path.read_text(encoding='utf-8'));plan=None;plan_path=folder/'plan.json'
            if not report['summary']['error']:
                args=['--root',root,'--output',plan_path]
                if include_back:args.append('--include-del-back')
                invoke('plan_initial_setup.py',*args);plan=json.loads(plan_path.read_text(encoding='utf-8'))
            return report,plan,plan_path
        self.work(run,self.show_diagnosis)

    def show_diagnosis(self,result):
        report,self.plan,self.plan_path=result;self.checks.delete(*self.checks.get_children())
        self.vjoy_link.pack_forget()
        if any(item.get('action_url') for item in report['checks']):self.vjoy_link.pack(side='right',before=self.apply_button,padx=8)
        for item in report['checks']:
            detail=item['detail'] if isinstance(item['detail'],str) else json.dumps(item['detail'],ensure_ascii=False)
            self.checks.insert('','end',values=({'ok':'正常','warning':'確認','error':'不足'}[item['status']],item['name'],detail),tags=(item['status'],))
        if self.plan:
            for item in self.plan['changes']:self.changes.insert('','end',values=(item['row'],item['before'] or '未設定',item['binding']))
            for item in self.plan['blocked']:self.changes.insert('','end',values=(item['row'],'要確認',item['reason']))
            needs_state=not (Path(self.plan['root'])/'Save/B2L-joy-roles.json').exists()
            if needs_state:self.changes.insert('','end',values=('起動時の機器情報','未登録','現在の機器構成を登録'))
            if not self.plan['changes'] and not self.plan['blocked'] and not needs_state:self.changes.insert('','end',values=('全項目','設定済み','変更なし'))
            can_apply=not self.plan['blocked'] and bool(self.plan['changes'] or needs_state)
            self.apply_button.configure(state='normal' if can_apply else 'disabled',style='Accent.TButton' if can_apply else 'TButton')
        s=report['summary'];self.status.set(f'診断完了：正常{s["ok"]}／確認{s["warning"]}／不足{s["error"]}。詳細は項目をダブルクリックして確認できます。')
        self.refresh_backups()

    def show_detail(self,event):
        item=self.checks.focus()
        if item:
            _,name,detail=self.checks.item(item,'values');messagebox.showinfo(name,detail,parent=self.window)

    def confirm_apply(self):
        if self.busy or not self.plan:return
        root=self.plan['root'];count=len(self.plan['changes'])
        if not messagebox.askokcancel('変更内容を適用しますか？',f'対象：{root}\n割当追加：{count}項目\n\nキー割当とJoy機器情報をバックアップして適用します。',parent=self.window):return
        plan_path=self.plan_path
        self.status.set('バックアップを作成して適用しています。')
        self.work(lambda:invoke('setup_transaction.py','--root',root,'--apply-plan',plan_path),self.applied)

    def applied(self,result):
        self.invalidate_plan();self.refresh_backups();self.status.set('適用が完了しました。再診断で現在の状態を確認できます。')
        messagebox.showinfo('適用完了',result,parent=self.window)

    def refresh_backups(self):
        root=Path(self.path.get()).resolve();self.backups={}
        for path in sorted((HERE/'backups').glob('*/transaction.json'),reverse=True):
            try:
                record=json.loads(path.read_text(encoding='utf-8'))
                if Path(record['root']).resolve()==root and record['phase']=='applied':self.backups[path.parent.name]=path.parent
            except (OSError,ValueError,KeyError):continue
        names=list(self.backups);self.backup_box.configure(values=names)
        self.backup_name.set(names[0] if names else '復元できるバックアップはありません')
        self.restore_button.configure(state='normal' if names and not self.busy else 'disabled')

    def confirm_restore(self):
        folder=self.backups.get(self.backup_name.get())
        if self.busy or not folder:return
        root=str(Path(self.path.get()).resolve())
        if not messagebox.askokcancel('バックアップを復元しますか？',f'対象：{root}\nバックアップ：{folder.name}\n\nキー割当とJoy機器情報を適用前へ戻します。\n適用後に変更がある場合は復元を中止します。',parent=self.window):return
        self.work(lambda:invoke('setup_transaction.py','--root',root,'--restore',folder),self.restored)

    def restored(self,result):
        self.invalidate_plan();self.refresh_backups();self.status.set('復元が完了しました。バックアップは保持しています。')

    def close(self):
        if hasattr(self,'launch'):self.launch.persist()
        if self.busy:messagebox.showinfo('処理中です','処理が完了してから閉じてください。',parent=self.window)
        else:
            if hasattr(self,'theme_author')and not self.theme_author.confirm_exit():return
            self.window.destroy()
            __import__('storage_policy').finish()

if __name__=='__main__':
    from launch_setup import resolve_root
    parser=argparse.ArgumentParser();parser.add_argument('--root');args=parser.parse_args();args.root=resolve_root(args.root)
    from desktop_presentation import prepare
    prepare()
    window=tk.Tk();app=SetupApp(window,args.root,remember_target=True);window.mainloop()
