"""Explicit source selection, correspondence, staged diffs, and reviewed update."""
from pathlib import Path
import json
import queue
import threading
import difflib
import copy
import os
import re
import tkinter as tk
from tkinter import ttk,filedialog,simpledialog
import setup_messages as msg
from setup_windows import attach,fit_note
from games import mounts,registry
import song_sources as sources
import song_updates as updates
from ziv_client import Client
from content_transaction import BACKUPS,restore
from table_helpers import library_path,sortable

class SongUpdatePage:
    def __init__(self,app,page):
        self.app=app;self.page=page;self.rows=[];self.plan=None;self.checked=set();self.cancel=threading.Event();self.events=queue.Queue();self.communicating=False
        self.destination_roots=updates.destination_roots(app.path.get());self.destination=tk.StringVar(value=str(self.destination_roots[0])if self.destination_roots else '')
        top=ttk.Frame(page);top.pack(fill='x')
        self.source_button=ttk.Button(top,text='配布元・グループ設定…',command=self.configure_sources,style='Accent.TButton');self.source_button.pack(side='left',padx=(0,7))
        self.return_button=ttk.Button(top,text='元の不備一覧へ戻る',command=lambda:self.app.tabs.select(self.app.library_page))
        self.list_button=ttk.Button(top,text='曲一覧を取得',command=self.scan);self.list_button.pack(side='left',padx=(0,7))
        self.metadata_button=ttk.Button(top,text='更新情報確認',command=self.check_metadata);self.metadata_button.pack(side='left')
        msg.tooltip(self.source_button,'確認する配布元カテゴリや、曲の追加先を設定・変更します')
        msg.tooltip(self.list_button,'選択中の配布元カテゴリから曲一覧を取得します（曲ファイル本体はまだダウンロードしません）')
        msg.tooltip(self.metadata_button,lambda:'ここまでの進捗を保存して更新確認を一時停止します（後から続きを再開できます）'if self.metadata.running else'保存された進捗から更新情報の確認を再開します'if self.metadata.paused else'ページ情報とHTTPヘッダーのみを確認して更新候補を調べます（曲ファイル本体は取得しません）')
        more=ttk.Menubutton(top,text='その他');menu=tk.Menu(more,tearoff=False);more.configure(menu=menu);more.pack(side='right')
        for text,command in [('新規曲の配置先Songs…',self.choose_destination),('ダウンロード保管先を開く',self.open_cache),('直前の楽曲更新を復元',self.undo),('選択曲の配置を整理…',self.relocate),('直前のグループ移動を復元',self.undo_move)]:menu.add_command(label=text,command=command)
        menu.add_command(label='期限切れ曲を復元…',command=self.restore_expired)
        menu.add_command(label='保管データを整理…',command=lambda:__import__('storage_policy').open_dialog(app))
        menu.add_command(label='全曲を再確認',command=lambda:self.metadata.restart())
        self.status=tk.StringVar(value='「配布元を選択…」で確認対象や追加先を設定・変更できます')
        self.status_label=ttk.Label(page,textvariable=self.status);self.status_label.pack(fill='x',anchor='w',pady=5);fit_note(self.status_label)
        footer=ttk.Frame(page);footer.pack(side='bottom',fill='x')
        self.tree=app.table(page,('check','title','group','folder','state','reason','remote','basis'),('✓','曲名','配置先グループ','ローカルの対応先','状態','更新理由','配布元日時','比較基準'),(35,220,180,260,150,260,175,200),12)
        frame=self.tree.master
        vertical=next(c for c in frame.winfo_children()if isinstance(c,ttk.Scrollbar));vertical.pack_forget();self.tree.pack_forget()
        horizontal=ttk.Scrollbar(frame,orient='horizontal',command=self.tree.xview);horizontal.pack(side='bottom',fill='x');vertical.pack(side='right',fill='y');self.tree.pack(side='left',fill='both',expand=True);self.tree.configure(xscrollcommand=horizontal.set)
        for column in self.tree.cget('columns'):self.tree.column(column,stretch=False)
        self.order,self.sort_state=sortable(self.tree,('title','group','folder','state','reason','remote','basis'))
        self.tree.bind('<Button-1>',self.toggle);self.tree.bind('<space>',self.toggle);self.tree.bind('<<TreeviewSelect>>',self.selection_changed)
        self.tree.bind('<Button-3>',self.context_menu)
        self.tree.bind('<Double-1>',self.details);self.tree.bind('<Return>',self.details)
        self.tree.heading('check',command=lambda:self.select_all(len(self.checked)!=len(self.rows)))
        bar=ttk.Frame(footer);bar.pack(fill='x',pady=6)
        hints=['一覧の曲をすべて選択します','一覧の選択をすべて解除します','選択曲に対応する既存の曲フォルダを指定・変更します','選択した曲を新規導入曲として扱います（配置先は取得時に確認・変更できます）']
        for (text,command),hint in zip([('全選択',lambda:self.select_all(True)),('全解除',lambda:self.select_all(False)),('対応先フォルダを指定…',self.map_folder),('未導入曲として追加',self.mark_new)],hints):
            button=ttk.Button(bar,text=text,command=command);button.pack(side='left',padx=(0,5));msg.tooltip(button,hint)
        self.download_button=ttk.Button(bar,text='選択曲をダウンロード…',command=self.prepare,state='disabled',style='Accent.TButton');self.download_button.pack(side='right')
        msg.tooltip(self.download_button,'選択した曲のファイルを一時領域へ取得して差分を確認します（「変更を適用」を押すまで上書きしません）')
        self.transfer=ttk.Frame(footer)
        self.progress=ttk.Progressbar(self.transfer,mode='determinate');self.progress.pack(side='left',fill='x',expand=True,padx=(0,8))
        cancel=ttk.Button(self.transfer,text='通信を取り消す',command=self.cancel.set);cancel.pack(side='right');cancel._keep_enabled=True
        self.app.path.trace_add('write',self.clear);self.page.after(250,self.poll)
        from update_check_ui import MetadataCheck
        self.metadata=MetadataCheck(self,top)
        self.refresh_source_buttons()

    def refresh_source_buttons(self):
        ready=bool(sources.active_categories(self.app.path.get()))
        self.source_button.configure(style='TButton'if ready else'Accent.TButton');self.list_button.configure(style='Accent.TButton'if ready and not self.rows else'TButton')

    def clear(self,*_):
        if hasattr(self,'metadata'):self.metadata.target_changed()
        self.return_button.pack_forget()
        self.cancel.set();self.rows=[];self.checked.clear();self.plan=None;self.tree.delete(*self.tree.get_children());self.download_button.configure(state='disabled');self.refresh_source_buttons();self.destination_roots=updates.destination_roots(self.app.path.get());self.destination.set(str(self.destination_roots[0])if self.destination_roots else '');self.status.set('対象が変更されました。「曲一覧を取得」で一覧を取得してください。')
    def poll(self):
        if not self.page.winfo_exists():return
        if self.communicating and self.app.busy:
            if not self.transfer.winfo_manager():self.transfer.pack(fill='x',pady=(0,4))
        elif not self.app.busy:self.transfer.pack_forget();self.communicating=False
        try:
            while True:
                url,done,total=self.events.get_nowait()
                if self.communicating and self.app.busy:self.progress.configure(maximum=max(total,done,1),value=done);self.status.set(('取得中：'+str(round(done/1024**2,1))+' MiB / '+(str(round(total/1024**2,1))+' MiB' if total else '容量不明')+' / '+url))
        except queue.Empty:pass
        self.page.after(250,self.poll)
    def client(self):
        self.cancel.clear();self.communicating=True;return Client(cancel=self.cancel,progress=lambda *v:self.events.put(v))
    def render(self):
        self.refresh_source_buttons()
        selected=set(self.checked);focus=self.tree.focus()
        song_bases=mounts(self.app.path.get(),'Songs')
        self.tree.delete(*self.tree.get_children())
        visible=[]
        for i,r in enumerate(self.rows):
            if hasattr(self,'metadata')and not self.metadata.visible(r):continue
            visible.append(i);self.tree.insert('','end',iid=str(i),values=('✓' if i in selected else '',r['title'],r['group'],library_path(self.app.path.get(),r['folder'],'Songs',song_bases)if r.get('folder')else'（未導入）',r['status'],r.get('update_reason',''),r.get('update_remote',''),r.get('update_basis','')))
        if self.sort_state['column']:self.order(self.sort_state['column'],self.sort_state['reverse'])
        if selected:self.tree.selection_set([str(i)for i in sorted(selected)if i in visible])
        if self.tree.exists(focus):self.tree.focus(focus)
        self.selection_changed()
    def selection_changed(self,_=None):
        visible={int(key)for key in self.tree.get_children()}
        self.checked=(self.checked-visible)|{int(key)for key in self.tree.selection()}
        for key in self.tree.get_children():self.tree.set(key,'check','✓'if int(key)in self.checked else '')
        self.download_button.configure(state='normal'if self.checked and not self.app.busy else 'disabled')
    def toggle(self,event=None):
        if self.app.busy:return 'break'
        mouse=event and event.type==tk.EventType.ButtonPress
        if mouse and self.tree.identify_column(event.x)!='#1':return
        row=self.tree.identify_row(event.y) if mouse else self.tree.focus()
        if not row:return
        if row:
            self.tree.focus(row)
            if row in self.tree.selection():self.tree.selection_remove(row)
            else:self.tree.selection_add(row)
            self.selection_changed()
        return 'break'
    def select_all(self,yes):
        if not self.app.busy:
            self.tree.selection_set(self.tree.get_children() if yes else ());self.selection_changed()
    def map_folder(self,row=None,parent=None):
        key=self.tree.focus()
        if (row is None and not key) or self.app.busy:return
        self.metadata.stop()
        r=row if row is not None else self.rows[int(key)]
        base=Path(r.get('destination_base')or self.destination.get())
        group=next((b/r['group']for b in mounts(self.app.path.get(),'Songs')if (b/r['group']).is_dir()),base/r['group'])
        if not group.is_dir():
            groups=[g for b in mounts(self.app.path.get(),'Songs')for g in b.iterdir()if g.is_dir()]
            matches=[g for g in groups if sources.group_key(r['group'])is not None and sources.group_key(g.name)==sources.group_key(r['group'])]
            if str(r.get('category'))in ('345','346'):matches=[g for g in groups if updates.norm(g.name)=='ddrsolo']or matches
            if len(matches)==1:group=matches[0]
        parents=list(dict.fromkeys(Path(p).parent for p in r.get('candidates',[])if Path(p).is_dir()))
        if len(parents)==1:group=parents[0]
        initial=Path(r['folder'])if r.get('folder')else group/re.sub(r'[<>:"/\\|?*]',' ',r['title']).strip(' .')
        window=attach(self.app,tk.Toplevel(parent or self.app.window));window.title('対応先フォルダを指定…')
        body=ttk.Frame(window,padding=12);body.pack(fill='both',expand=True)
        ttk.Label(body,text=r['title']).pack(anchor='w')
        path=tk.StringVar(value=str(initial));entry=ttk.Entry(body,textvariable=path,width=85);entry.pack(fill='x',pady=8)
        def browse():
            start=Path(path.get())
            while not start.is_dir()and start!=start.parent:start=start.parent
            p=filedialog.askdirectory(parent=window,title='この配布元の曲に対応する曲フォルダを選択',initialdir=str(start))
            if p:path.set(p)
        result=[False]
        def commit():
            folder=Path(path.get()).resolve()
            if not any(folder.is_relative_to(Path(b).resolve()) and folder!=Path(b).resolve()for b in mounts(self.app.path.get(),'Songs'))or not updates.metadata(folder):
                return msg.showerror('対応付け','対象Songs内の譜面を含む曲フォルダを選択してください。',parent=window)
            proposed=dict(r,folder=str(folder),mapping_explicit=True,new_explicit=False)
            try:updates.save_mapping(self.app.path.get(),proposed)
            except OSError as e:return msg.showerror('対応付け',str(e),parent=window)
            self.remember_mapping(r);r.update(proposed,status='対応先を手動指定',mapping_saved=True)
            self.render();self.status.set('対応付けを保存しました。再起動後も保持されます。');result[0]=True;window.destroy()
        buttons=ttk.Frame(body);buttons.pack(fill='x')
        ttk.Button(buttons,text='フォルダを選択…',command=browse).pack(side='left')
        ttk.Button(buttons,text='Cancel',command=window.destroy).pack(side='right')
        ttk.Button(buttons,text='OK',command=commit,style='Accent.TButton').pack(side='right',padx=8)
        def close():
            if path.get()!=str(initial)and not msg.askokcancel('対応付け','入力した対応先は保存されていません。変更を破棄して閉じますか？',parent=window):return
            window.destroy()
        window.protocol('WM_DELETE_WINDOW',close)
        window.transient(parent or self.app.window);window.grab_set();entry.focus_set();window.wait_window()
        return result[0]
    def remember_mapping(self,row):
        if '_original_mapping'not in row:row['_original_mapping']=copy.deepcopy({k:row.get(k)for k in ('folder','candidates','status','mapping_explicit','new_explicit','destination_base')})
    def mark_new(self):
        key=self.tree.focus()
        if key and not self.app.busy:
            self.metadata.stop()
            r=self.rows[int(key)];proposed=dict(r,folder='',candidates=[],new_explicit=True,destination_base=self.destination.get(),status='未導入曲として追加')
            try:updates.save_mapping(self.app.path.get(),proposed)
            except OSError as e:return msg.showerror('対応付け',str(e),parent=self.app.window)
            self.remember_mapping(r);r.update(proposed);self.render();self.status.set('対応付けを保存しました。再起動後も保持されます。')
    def undo_mapping(self):
        key=self.tree.focus()
        if key and not self.app.busy:
            self.metadata.stop()
            row=self.rows[int(key)]
            try:updates.forget_mapping(self.app.path.get(),row)
            except OSError as e:return msg.showerror('対応付け',str(e),parent=self.app.window)
            row.pop('_original_mapping',None);root=self.app.path.get()
            def ready(mapping):
                row.update(mapping,status='既存曲'if mapping.get('folder')else'未導入・対応先を確認');self.render()
            self.app.work(lambda:updates.resolve_mapping(root,row,updates.local_index(root)),ready)
    def choose_destination(self):
        if self.app.busy:return
        self.metadata.stop()
        roots=updates.destination_roots(self.app.path.get())
        if not roots:return msg.showinfo('配置先Songs','参照可能なSongsがありません。',parent=self.app.window)
        window=tk.Toplevel(self.app.window);window.title('新規曲の配置先Songs');attach(self.app,window)
        body=ttk.Frame(window,padding=14);body.pack(fill='both',expand=True)
        ttk.Label(body,text='このゲームが参照しているSongsフォルダから新規曲の追加先を選択してください。').pack(anchor='w')
        value=tk.StringVar(value=self.destination.get()if Path(self.destination.get())in roots else str(roots[0]))
        ttk.Combobox(body,textvariable=value,values=list(map(str,roots)),state='readonly',width=85).pack(fill='x',pady=10)
        def accept():
            self.destination.set(value.get())
            for i in self.checked:
                if not self.rows[i].get('folder'):self.rows[i]['destination_base']=value.get()
            self.status.set('新規曲の配置先Songs：'+value.get());window.destroy()
        ttk.Button(body,text='OK',command=accept).pack(anchor='e')
    def open_cache(self):
        from storage_policy import cache
        os.startfile(str(cache()))
    def open_folder(self):
        key=self.tree.focus()
        if not key:return
        folder=self.rows[int(key)].get('folder')or self.rows[int(key)].get('destination_base')or self.destination.get()
        if folder and Path(folder).is_dir():os.startfile(folder)
    def open_ziv(self):
        key=self.tree.focus()
        if not key:return
        from song_details import ziv_url
        import webbrowser
        url=ziv_url(self.rows[int(key)])
        if url:webbrowser.open(url)
    def details(self,event=None):
        if self.app.busy:return
        if event is not None and event.type==tk.EventType.ButtonPress and self.tree.identify_column(event.x)=='#1':return
        key=self.tree.focus()
        if not key:return
        remote=self.rows[int(key)];folder=remote.get('folder')
        from song_details import open_details,read_local
        if folder:
            local=next((r for r in self.app.library.rows if r.get('Dir')and Path(r['Dir']).resolve()==Path(folder).resolve()),None)
            if local is None:
                try:local=read_local(self.app.path.get(),folder)
                except (OSError,ValueError,UnicodeError)as e:return msg.showerror('曲の詳細',str(e),parent=self.app.window)
        else:local=dict(Title=remote['title'],Group=remote['group'],Charts=None,Issues=None)
        def remap(parent):
            if self.map_folder(remote,parent):parent.destroy();self.details()
        return open_details(self.app,local,library=self.app.library,remote=remote,on_map=remap)
    def context_menu(self,event):
        if self.app.busy:return
        key=self.tree.identify_row(event.y)
        if not key:return
        self.tree.focus(key)
        if key not in self.tree.selection():self.tree.selection_set(key)
        menu=tk.Menu(self.tree,tearoff=False)
        for text,command in [('曲の詳細',self.details),('ZIvで開く',self.open_ziv),('フォルダを開く',self.open_folder),('対応先フォルダを指定…',self.map_folder),('対応付けを元に戻す',self.undo_mapping),('未導入曲として追加',self.mark_new),('新規曲の配置先Songs…',self.choose_destination)]:menu.add_command(label=text,command=command)
        menu.add_command(label='スキップ',command=self.metadata.dismiss)
        try:menu.tk_popup(event.x_root,event.y_root)
        finally:menu.grab_release()

    def configure_sources(self):
        self.metadata.stop()
        if self.app.busy:return
        root=self.app.path.get();data=sources.load_for(root)
        import source_order
        source_order.initialize(data,sources.FILE.exists())
        window=tk.Toplevel(self.app.window);window.title('配布元・グループ設定');window.geometry('1020x650');attach(self.app,window)
        window.after_idle(lambda:__import__('setup_windows').center_on_workarea(window,1020,650)if window.winfo_exists()else None)
        bar=ttk.Frame(window,padding=10);bar.pack(side='bottom',fill='x')
        tabs=ttk.Notebook(window);tabs.pack(fill='both',expand=True)
        official=ttk.Frame(tabs);users=ttk.Frame(tabs);tabs.add(official,text='公式譜面');tabs.add(users,text='ユーザー譜面')
        from user_simfile_ui import source_fields
        read_user=source_fields(users,data)
        if data.get('mode')=='user':tabs.select(users)
        ttk.Label(official,text='ドラッグまたは▲▼で並べ替えると自動で採番をします。\n「名前を維持」：自動採番の対象から外します。',wraplength=930,padding=10).pack(anchor='w')
        category_bar=ttk.Frame(official,padding=8);category_bar.pack(side='bottom',fill='x')
        controls=ttk.Frame(official,padding=(10,0));controls.pack(fill='x')
        tree=self.app.table(official,('check','keep','id','title','group'),('確認対象','名前を維持','categoryid','カテゴリ','追加先グループ'),(65,85,70,290,380),12)
        tree.tag_configure('enabled',background='#ceeae5',foreground='#12544e')
        def render():
            tree.delete(*tree.get_children())
            for i in reversed(range(len(data['categories']))):
                r=data['categories'][i];tree.insert('','end',iid=str(i),values=('☑' if r.get('enabled') else '☐','☑'if r.get('keep_name')else'☐',r['id'],source_order.label(r),r['group']),tags=('enabled',)if r.get('enabled')else ())
        def toggle(event=None):
            if event and event.type==tk.EventType.ButtonPress:
                if tree.identify_column(event.x)=='#2':
                    key=tree.identify_row(event.y)
                    if key:
                        r=data['categories'][int(key)];r['keep_name']=not r.get('keep_name')
                        if r['keep_name']:r['group']=source_order.existing_name(root,r)or r['group']
                        source_order.renumber(data);render();tree.focus(key)
                    return 'break'
                if tree.identify_column(event.x)!='#1':return
                key=tree.identify_row(event.y)
            else:key=tree.focus()
            if key:data['categories'][int(key)]['enabled']=not data['categories'][int(key)].get('enabled');render();tree.focus(key)
            return 'break'
        tree.bind('<Button-1>',toggle);tree.bind('<space>',toggle)
        from table_helpers import range_checks
        def check_range(keys):
            for key in keys:data['categories'][int(key)]['enabled']=True
            render()
        range_checks(tree,check_range,lambda:self.app.busy)
        auto=tk.BooleanVar(value=data.get('auto_number',True))
        def reorder(index,target):
            if self.app.busy:return
            new=source_order.move(data,index,target);render();tree.focus(str(new));tree.selection_set(str(new));tree.see(str(new));tree._range_checks['anchor']=None
        def arrow(delta):
            key=tree.focus()
            if key:reorder(int(key),int(key)-delta)
        def chronological():
            data['categories'].sort(key=source_order.release_key);source_order.renumber(data);render();tree._range_checks['anchor']=None
        def automatic():data['auto_number']=auto.get();source_order.renumber(data);render()
        def keep_folder():
            key=tree.focus()
            if not key:return
            selected=filedialog.askdirectory(parent=window,title='維持するグループフォルダを選択',initialdir=str(updates.destination_roots(root)[0]))
            if not selected:return
            path=Path(selected).resolve()
            if path.parent not in [Path(b).resolve()for b in mounts(root,'Songs')]:return msg.showerror('フォルダ名','Songs直下のグループフォルダを選択してください。',parent=window)
            r=data['categories'][int(key)];r['group']=path.name;r['keep_name']=True;source_order.renumber(data);render();tree.focus(key)
        ttk.Checkbutton(controls,text='並び順で自動採番',variable=auto,command=automatic).pack(side='left')
        for text,command in [('発売日順（新しい順）に戻す',chronological),('▲',lambda:arrow(-1)),('▼',lambda:arrow(1)),('現在のフォルダを指定…',keep_folder)]:ttk.Button(controls,text=text,command=command).pack(side='left',padx=3)
        drag={'row':None,'y':0}
        def press(event):
            drag.update(row=tree.identify_row(event.y)if tree.identify_column(event.x)not in ('#1','#2')and not event.state&1 else None,y=event.y)
        def drop(event):
            start=drag['row'];drag['row']=None;end=tree.identify_row(event.y)
            if start and end and abs(event.y-drag['y'])>5:reorder(int(start),int(end))
        tree.bind('<ButtonPress-1>',press,add='+');tree.bind('<ButtonRelease-1>',drop,add='+')
        def all_enabled(value):
            for r in data['categories']:r['enabled']=value
            render()
        tree.heading('check',command=lambda:all_enabled(not all(r.get('enabled')for r in data['categories'])))
        def edit():
            key=tree.focus()
            if not key:return
            r=data['categories'][int(key)]
            name=simpledialog.askstring('追加先グループ','フォルダ名（番号・枝番を含めた最終名）',initialvalue=r['group'],parent=window)
            if name:
                try:sources.valid_name(name);r['group']=name;r['keep_name']=True;source_order.renumber(data);render()
                except ValueError as e:msg.showerror('フォルダ名',str(e),parent=window)
        def branch():
            key=tree.focus()
            if key:
                r=data['categories'][int(key)];r['separate']=not r.get('separate')
                if not r.get('keep_name'):r['group']=r['separate_group'] if r['separate'] else r['merged_group']
                render()
        def add():
            value=simpledialog.askstring('配布元を追加','ZIvカテゴリのURLまたはcategoryid',parent=window)
            if not value:return
            try:identifier=sources.category_id(value)
            except ValueError as e:return msg.showerror('配布元',str(e),parent=window)
            if any(r['id']==identifier for r in data['categories']):return msg.showinfo('配布元','登録済みのカテゴリです。',parent=window)
            def ready(result):
                name=simpledialog.askstring('追加先グループ','グループ番号（枝番を含む）とフォルダ名を確認・編集してください（番号なしの名前も指定可能です）。',initialvalue=sources.suggest(result['title']),parent=window)
                if name:
                    try:sources.valid_name(name)
                    except ValueError as e:return msg.showerror('フォルダ名',str(e),parent=window)
                    data['categories'].append(dict(id=identifier,title=result['title'],group=name,separate_group=name,merged_group=name,enabled=True,keep_name=True));render()
            self.app.work(lambda:self.client().category(identifier),ready)
        def save_and_scan():
            if tabs.select()==str(users):
                try:data['user']=read_user();data['mode']='user'
                except ValueError as error:return msg.showerror('ユーザー譜面',str(error),parent=window)
            else:data['mode']='official'
            if data['mode']=='official'and not any(r.get('enabled')for r in data['categories']):return msg.showinfo('配布元の選択','一覧を取得するカテゴリにチェックを入れてください。',parent=window)
            sources.save(data);window.destroy();self.scan()
        for text,command in [('全選択',lambda:all_enabled(True)),('全解除',lambda:all_enabled(False)),('追加先を編集…',edit),('統合／分離を切替',branch),('カテゴリを追加…',add)]:ttk.Button(category_bar,text=text,command=command).pack(side='left',padx=3)
        ttk.Button(bar,text='保存して曲一覧を取得',command=save_and_scan,style='Accent.TButton').pack(side='right')
        render()

    def scan(self):
        if self.app.busy:return
        self.metadata.stop();self.metadata.filter.set('全曲')
        data=sources.load_for(self.app.path.get());categories=sources.active_categories(self.app.path.get())
        if data.get('mode')=='user':
            from user_simfiles import scan,settings,sample_indices
            config=settings(data);client=self.client();root=self.app.path.get()
            def loaded(rows):
                self.rows=rows;self.checked=sample_indices(rows,config['random_count']);self.render()
                self.status.set('ユーザー譜面：'+str(len(rows))+'曲 ／ 抽出 '+str(len(self.checked))+'曲。詳細・差分を確認してから取得・適用してください。')
            self.status.set('ユーザー譜面を取得中…');self.app.work(lambda:scan(root,config,client),loaded);return
        if not categories:return self.configure_sources()
        root=self.app.path.get();client=self.client()
        self.status.set('曲一覧を取得中…')
        self.app.work(lambda:updates.scan(root,categories,client),lambda rows:(setattr(self,'rows',rows),self.checked.clear(),self.render(),self.status.set('更新・追加したい曲を選択し「選択曲をダウンロード…」を押してください（Ctrl／Shiftで複数選択可。ファイルへの反映は次の差分確認画面で行います）。')))
    def check_metadata(self):
        if self.metadata.running:self.metadata.stop()
        elif not self.app.busy:self.metadata.start()
    def repair_song(self,song):
        self.metadata.stop();self.metadata.filter.set('全曲')
        import re
        root=self.app.path.get();target=Path(song['Dir']).resolve();group=song.get('Group','')
        categories=[c for c in sources.load_for(root)['categories']if c['group']==group]
        if not categories:
            number=re.match(r'^\d+(?:\.\d+)?',group)
            categories=[c for c in sources.load_for(root)['categories']if number and re.match(r'^\d+(?:\.\d+)?',c['group'])and re.match(r'^\d+(?:\.\d+)?',c['group'])[0]==number[0]]
        if not categories:return msg.showinfo('配布元の確認','このグループの配布元カテゴリが未登録です。「配布元を選択…」から登録してください。',parent=self.app.window)
        client=self.client()
        def ready(rows):
            title=updates.norm(song.get('Title',''));matches=[r for r in rows if r.get('folder')and Path(r['folder']).resolve()==target or title and updates.norm(r['title'])==title]
            if not matches:return msg.showinfo('配布元の確認','配布元で一致する曲が見つかりませんでした（誤上書き防止のため自動対応付けは行いません）。',parent=self.app.window)
            self.rows=matches;self.checked=set(range(len(matches)));self.render();self.return_button.pack(side='left',padx=5);self.app.tabs.select(self.page)
            self.status.set('不備一覧の対象曲を引き継ぎました。配布元と対応先を確認してダウンロードしてください。')
        self.app.work(lambda:updates.scan(root,categories,client),ready)
    def download_detail(self,remote,window):
        if self.app.busy:return
        index=next((i for i,r in enumerate(self.rows)if r['id']==remote['id']),None)
        if index is None:return msg.showinfo('曲一覧を再取得','曲一覧が変更されています。対象曲を再選択してください。',parent=window)
        self.checked={index};self.render();self.app.tabs.select(self.page)
        window.destroy();self.prepare()
    def prepare(self):
        if self.app.busy:return
        self.metadata.stop()
        selected=[dict(self.rows[i]) for i in sorted(self.checked)]
        for row in selected:
            if not row.get('folder')and not row.get('destination_base'):row['destination_base']=self.destination.get()
        if not selected:return msg.showinfo('曲の選択','ダウンロードする曲を一覧から選択してください。',parent=self.app.window)
        pending=[r for r in selected if len(r.get('candidates')or[])>1 and not r.get('folder')]
        selected=[r for r in selected if r not in pending]
        for r in self.rows:
            if any(p['id']==r['id']for p in pending):r['status']='保留：対応先が複数あります'
        if pending:self.render();msg.showinfo('対応先の確認',str(len(pending))+'曲は対応先候補が複数あるため保留し、確定している曲のみ先に処理します（保留した曲は後でフォルダを指定して再実行できます）。',parent=self.app.window)
        if not selected:return
        root=self.app.path.get();client=self.client()
        if not msg.askokcancel('取得の確認',str(len(selected))+'曲のファイル一式を取得して内容を照合します。初回は音源・動画を含むため通信量が大きくなる場合があります（取得済みデータは再利用されます）。\n※実際の曲フォルダへの反映は次の差分確認後に行います。',parent=self.app.window):return
        self.status.set('ダウンロード中… 完了後に配置先・差分を表示します。')
        self.app.work(lambda:updates.prepare(root,selected,client),self.review)
    def review(self,p):
        self.communicating=False;self.status.set('ダウンロード完了。差分画面で確認してから「変更を適用」を押してください。')
        errors=p.get('download_errors',[])
        if errors:
            for row in self.rows:
                error=next((e for e in errors if e['id']==row['id']),None)
                if error:row['status']='取得失敗：'+error['error']
            self.render()
            msg.showinfo('取得結果',str(len(p['songs']))+'曲の取得が完了しました。失敗した曲を除いて適用できます。\n\n'+'\n'.join(str(e['title'])+'：'+e['error']for e in errors),parent=self.app.window)
        self.plan=p;window=tk.Toplevel(self.app.window);window.title('楽曲更新の差分・容量確認');window.geometry('950x650');attach(self.app,window)
        body=ttk.Frame(window,padding=12);body.pack(fill='both',expand=True)
        bar=ttk.Frame(body);bar.pack(side='bottom',fill='x',pady=(8,0))
        size=sum(c['size'] for c in p['changes']+p['conflicts']);ttk.Label(body,text=f"変更 {len(p['changes'])} / 要確認 {len(p['conflicts'])} / 配置量 {size/1024**2:.1f} MiB。更新元にないファイルは削除しません。").pack(anchor='w',pady=(0,4))
        affected=[g['label'] for g in registry()['games'] if set(mounts(g['root'],'Songs')).intersection(mounts(p['root'],'Songs'))]
        ttk.Label(body,text='共有素材の影響先：'+' / '.join(affected),wraplength=880).pack(anchor='w')
        random_checked=tk.BooleanVar(master=window,value=not bool(p.get('random_updates')))
        if p.get('random_updates'):
            ttk.Label(body,text='ランダム音源の設定を保持して更新します。元音源・別音源の同期を再確認してください。',wraplength=880).pack(anchor='w')
            ttk.Checkbutton(body,text='ランダム音源の同期と変更内容を確認した',variable=random_checked).pack(anchor='w')
        tree=self.app.table(body,('state','file','size'),('扱い','ファイル','容量'),(150,620,100),9)
        def shown(c):return '/'.join(Path(c['path']).parts[-3:]),f"{c['size']/1024:.1f} KiB"if c['size']<1024**2 else f"{c['size']/1024**2:.1f} MiB"
        def redraw():
            tree.delete(*tree.get_children())
            for i,c in enumerate(p['conflicts']):tree.insert('','end',iid='c'+str(i),values=({'keep':'現在を保持','upstream':'配布元を採用'}.get(c.get('action'),'差分確認が必要'),*shown(c)))
            for i,c in enumerate(p['changes']):tree.insert('','end',iid='a'+str(i),values=('更新' if c['before'] else '追加',*shown(c)))
        from tkinter.scrolledtext import ScrolledText
        detail=ScrolledText(body,height=8,wrap='word');detail.pack(fill='both',expand=True,pady=(8,0))
        def show(_=None):
            key=tree.focus()
            if not key:return
            c=(p['conflicts'] if key[0]=='c' else p['changes'])[int(key[1:])];before=Path(c['path']);after=Path(c['source'])
            text='配置先：'+c['path']+'\n'+c.get('reason','')+'\n現在：'+str(c['before'])+'\n配布元の適用案：'+c['after']+'\n'
            if after.suffix.lower() in ('.sm','.ssc','.lua','.converted','.txt') and after.stat().st_size<1024**2 and (not before.exists() or before.stat().st_size<1024**2):
                text+=''.join(difflib.unified_diff(before.read_text(encoding='utf-8-sig',errors='replace').splitlines(True) if before.exists() else [],after.read_text(encoding='utf-8-sig',errors='replace').splitlines(True),fromfile='Current',tofile='Incoming'))
            detail.configure(state='normal');detail.delete('1.0','end');detail.insert('end',text);detail.configure(state='disabled')
        tree.bind('<<TreeviewSelect>>',show)
        def decide(action):
            key=tree.focus()
            if key.startswith('c'):updates.resolve_conflict(p,int(key[1:]),action);redraw()
        def commit():
            if self.app.busy:return
            if not random_checked.get():return msg.showinfo('ランダム音源','元音源・別音源の同期と差分を確認してからチェックを付けてください。',parent=window)
            if any(not c.get('action') for c in p['conflicts']):return msg.showinfo('差分確認','「差分確認が必要」となっているすべてのファイルについて、「現在のファイルを保持」または「配布元を採用」を選択してください。',parent=window)
            if msg.askokcancel('楽曲更新の適用','確認した内容をバックアップして適用しますか？\n'+p['root'],parent=window):self.app.work(lambda:updates.apply(p),lambda b:(window.destroy(),self.metadata.applied(p),self.status.set('楽曲更新を適用しました。バックアップ先：'+str(b))))
        ttk.Button(bar,text='現在のファイルを保持',command=lambda:decide('keep')).pack(side='left');ttk.Button(bar,text='配布元を採用',command=lambda:decide('upstream')).pack(side='left',padx=6);ttk.Button(bar,text='変更を適用',command=commit,style='Accent.TButton').pack(side='right');ttk.Button(bar,text='閉じる',command=lambda:None if self.app.busy else window.destroy()).pack(side='right',padx=8);redraw()
        if tree.get_children():tree.focus(tree.get_children()[0]);tree.selection_set(tree.get_children()[0]);show()
    def undo(self):
        if self.app.busy:return
        from games import mounts
        libraries=[p.resolve() for p in mounts(self.app.path.get(),'Songs')]
        choices=[]
        for p in BACKUPS.glob('*/plan.json'):
            try:
                record=json.loads(p.read_text(encoding='utf-8'))
                if (p.parent/'complete').exists() and not (p.parent/'restored').exists() and record.get('description')=='ZIv楽曲更新' and any(Path(c['path']).resolve().is_relative_to(base) for c in record['changes'] for base in libraries):choices.append(p)
            except (OSError,ValueError,KeyError):continue
        if not choices:return msg.showinfo('復元','復元可能な楽曲更新がありません。',parent=self.app.window)
        path=max(choices,key=lambda p:p.stat().st_mtime)
        if msg.askokcancel('楽曲更新の復元',str(path.parent)+' を更新前の状態へ戻しますか？（更新後に手動編集されたファイルがある場合は中止します）',parent=self.app.window):self.app.work(lambda:restore(path.parent),lambda _:self.status.set('楽曲更新を適用前へ復元しました。'))

    def relocate(self):
        if self.app.busy:return
        import group_layout as groups
        root=self.app.path.get();window=attach(self.app,tk.Toplevel(self.app.window));window.title('配布元設定に合わせて配置を整理');window.geometry('760x310')
        frame=ttk.Frame(window,padding=14);frame.pack(fill='both',expand=True)
        scope=tk.StringVar(value='チェック中の曲'if self.checked else'照合済みの全曲');rename=tk.BooleanVar()
        ttk.Label(frame,text='配布元の追加先グループへ、既存の対応先フォルダを移動します。枝番の分離も曲ごとの対応付けから処理します。',wraplength=720).pack(anchor='w')
        ttk.Combobox(frame,values=['チェック中の曲','照合済みの全曲'],textvariable=scope,state='readonly',width=28).pack(anchor='w',pady=10)
        ttk.Checkbutton(frame,text='曲フォルダ名も配布元の曲名に揃える',variable=rename).pack(anchor='w')
        ttk.Label(frame,text='共有ゲームのスコア・コース・対応付けなどのパス参照を更新します。同名フォルダへは統合しません。変更案を確認してから適用します。',wraplength=720).pack(anchor='w',pady=10)
        def review():
            rows=[r for i,r in enumerate(self.rows)if r.get('folder')and(scope.get()=='照合済みの全曲'or i in self.checked)]
            moves={}
            try:
                for r in rows:
                    folder=Path(r['folder']);name=sources.valid_name(re.sub(r'[<>:"/\\|?*]',' ',r['title']).strip(' .'))if rename.get()else folder.name
                    target=folder.parent.parent/sources.valid_name(r['group'])/name
                    if target==folder:continue
                    key=str(folder.resolve()).casefold()
                    if key in moves and moves[key]['target']!=str(target):raise ValueError('同じ対応先に複数の配置先があります。対象を絞ってください：'+str(folder))
                    moves[key]=dict(source=str(folder),target=str(target))
            except ValueError as error:return msg.showerror('配置の整理',str(error),parent=window)
            if not moves:return msg.showinfo('配置の整理','移動が必要な照合済み曲はありません。先に曲一覧を取得し、対応先を確認してください。',parent=window)
            def ready(p):
                if not window.winfo_exists():return
                from tkinter.scrolledtext import ScrolledText
                preview=attach(self.app,tk.Toplevel(window));preview.title('配置・参照更新の変更案');preview.geometry('880x570')
                bar=ttk.Frame(preview,padding=8);bar.pack(side='bottom',fill='x')
                text=ScrolledText(preview,wrap='word');text.pack(fill='both',expand=True)
                text.insert('end','移動 '+str(len(p['moves']))+'曲 / 参照更新 '+str(len(p['patches']))+'ファイル\n共有ゲーム：\n'+'\n'.join(p['roots'])+'\n\n'+'\n'.join(m['source']+' → '+m['target']for m in p['moves'])+'\n\n参照ファイル：\n'+'\n'.join(q['path']for q in p['patches']));text.configure(state='disabled')
                def commit():
                    preview.destroy();window.destroy()
                    self.app.work(lambda:groups.apply(p),lambda b:(self.clear(),self.status.set('配置を整理しました。バックアップ：'+str(b))))
                ttk.Button(bar,text='変更を適用',command=commit,style='Accent.TButton').pack(side='right')
            self.app.work(lambda:groups.plan(root,[],song_moves=list(moves.values())),ready)
        ttk.Button(frame,text='変更案を確認',command=review,style='Accent.TButton').pack(side='bottom',anchor='e')
    def undo_move(self):
        if self.app.busy:return
        import group_layout as groups
        choices=groups.history(self.app.path.get())
        if not choices:return
        path=max(choices,key=lambda p:Path(p).stat().st_mtime)
        if msg.askokcancel('グループ移動の復元',path,parent=self.app.window):self.app.work(lambda:groups.restore(path),lambda _:(self.clear(),self.status.set('グループ移動を復元しました。')))

    def restore_expired(self):
        from user_simfile_ui import restore_dialog
        restore_dialog(self.app)
