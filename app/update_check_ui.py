"""Nonblocking metadata check UI; worker threads never touch Tk or game files."""
import queue,threading
import tkinter as tk
from tkinter import ttk
import update_metadata as model
import setup_messages as msg

FILTERS={'通知対象':{'candidate','new'},'更新候補':{'candidate'},'最近更新された未導入曲':{'new'},'未照合':{'unmatched','pending'},'スキップ':{'skipped'},'全曲':None}

def eta_text(seconds):
    from setup_i18n import language
    lang=language()
    if seconds is None:return {'ja':'残り時間を計算中…','en':'Estimating remaining time…','ko':'남은 시간 계산 중…'}[lang]
    minutes=max(1,int((seconds+59)//60))
    if lang=='en':return 'About '+(f'{minutes//60} h {minutes%60} min'if minutes>=60 else f'{minutes} min')+' remaining'
    if lang=='ko':return '남은 예상 시간: 약 '+(f'{minutes//60}시간 {minutes%60}분'if minutes>=60 else f'{minutes}분')
    return '残り目安：約'+(str(minutes//60)+'時間 '+str(minutes%60)+'分'if minutes>=60 else str(minutes)+'分')

def check_stamp(scope,now):
    from datetime import datetime
    stamp=scope.get('finished_at') or scope.get('last')
    if not stamp:return '前回確認：未確認','#aab5c5'
    age=(now-stamp)/86400
    return ('前回確認：'+datetime.fromtimestamp(stamp).strftime('%Y/%m/%d %H:%M'),
            '#ff7070' if age>=30 else '#ffd064' if age>=14 else '#59dca3')

class MetadataCheck:
    def __init__(self,page,top):
        self.page=page;self.app=page.app;self.serial=0;self.cancel=threading.Event();self.events=queue.Queue();self.running=False;self.awaiting=None
        self.excluded=model.excluded_songs(self.app.path.get())
        self.paused=model.has_pending(self.app.path.get());self.worker=None
        row=ttk.Frame(page.page);row.pack(fill='x',after=top,pady=(3,0));page.status_label.pack_forget()
        from setup_windows import fit_note
        status=ttk.Label(row,textvariable=page.status);status.pack(side='left',fill='x',expand=True);fit_note(status)
        options=ttk.Frame(top);options.pack(side='left',after=page.metadata_button,padx=6)
        self.auto=tk.BooleanVar(value=model.automatic());ttk.Checkbutton(options,text='起動時に更新情報を自動確認',variable=self.auto,command=self.save_setting).pack(anchor='w')
        self.stamp=ttk.Label(options)
        self.stamp.pack(anchor='w')
        self.refresh_stamp()
        self.filter=tk.StringVar(value='全曲');box=ttk.Combobox(row,textvariable=self.filter,values=list(FILTERS),state='readonly',width=27);box.pack(side='right');box.bind('<<ComboboxSelected>>',lambda _:page.render())
        skip=ttk.Button(row,text='スキップ',command=self.dismiss);skip.pack(side='right',padx=6)
        msg.tooltip(skip,'選択した曲の現在の更新通知を非表示にします（他の曲の確認は継続します）')
        self.notice=ttk.Frame(self.app.window,padding=(16,2));self.text=tk.StringVar()
        ttk.Label(self.notice,textvariable=self.text,wraplength=700).pack(side='left',fill='x',expand=True)
        self.show_button=ttk.Button(self.notice,text='候補を見る',command=self.show,style='Accent.TButton')
        msg.tooltip(self.show_button,'通知対象の更新候補を一覧に表示します')
        self.resume_button=ttk.Button(self.notice,text='作業途中の更新…',command=lambda:__import__('song_update_review').pending_dialog(page))
        page.metadata_button._keep_enabled=True
        self.app.window.bind('<Destroy>',self.destroyed,add='+');self.app.window.after(200,self.poll)
        self.app.window.after(1200,self.startup)
        if self.paused:page.metadata_button.configure(text='確認を再開')
    def refresh_stamp(self,state=None):
        import song_sources,time
        root=self.app.path.get()
        try:
            key=model.scope_key(root,song_sources.active_categories(root))
            if state is None:state=model.read(model.STATE,{})
            scope=state.get('scopes',{}).get(key,{})
        except (ValueError,OSError,KeyError):scope={}
        text,color=check_stamp(scope,time.time())
        self.stamp.configure(text=text,foreground=color)

    def visible(self,row):
        if str(row['id']) in self.excluded:return False
        allowed=FILTERS[self.filter.get()];return allowed is None or row.get('update_kind')in allowed
    def save_setting(self):
        try:model.set_automatic(self.auto.get())
        except Exception as e:self.auto.set(not self.auto.get());msg.showerror('更新確認の設定',str(e),parent=self.app.window)
    def startup(self):
        if self.running or self.awaiting is not None:return
        if self.app.busy:
            self.app.window.after(1000,self.startup);return
        if self.offer_pending():
            self.deferred_auto=self.auto.get();return
        if self.auto.get():self.start(automatic=True)

    def offer_pending(self):
        import song_update_tasks as tasks
        records=tasks.pending(self.app.path.get())
        if not records:
            if self.resume_button.winfo_manager():
                self.resume_button.pack_forget();self.notice.pack_forget()
            if getattr(self,'deferred_auto',False):
                self.deferred_auto=False
                self.app.window.after(500,self.startup)
            return False
        ready=sum(len(r.get('plan',{}).get('songs',[])) for r in records)
        left=sum(len(r['rows']) for r in records)-ready
        self.show_button.pack_forget()
        self.resume_button.pack(side='right')
        self.banner(f'前回の続き ｜ 取得済み {ready}曲 ／ 未取得 {left}曲'+(' ｜ 自動確認を保留中' if self.auto.get() else ''))
        return True
    def target_changed(self):
        self.refresh_stamp()
        self.deferred_auto=False;self.resume_button.pack_forget()
        self.stop();self.paused=model.has_pending(self.app.path.get());self.filter.set('全曲');self.notice.pack_forget()
        self.excluded=model.excluded_songs(self.app.path.get())
    def destroyed(self,event):
        if event.widget==self.app.window:
            self.cancel.set();self.serial+=1;self.running=False;self.awaiting=None
    def stop(self):
        active=self.running or self.awaiting is not None
        self.paused=self.paused or active
        self.cancel.set();self.serial+=1;self.running=False;self.awaiting=None
        if active:self.text.set('更新確認を中断しました。ツールを閉じたあとでも、確認済みの続きから再開できます。')
        self.page.metadata_button.configure(text='確認を再開'if self.paused else'更新情報確認',style='TButton')
    def banner(self,text):
        self.text.set((getattr(self,'stage','') if self.running else '')+text)
        if not self.notice.winfo_manager():self.notice.pack(fill='x',before=self.app.tabs)
    def start(self,automatic=False,full=False):
        if self.worker and self.worker.is_alive():
            if full and self.running:self.stop()
            serial=self.serial
            self.app.window.after(200,lambda:self.start(automatic,full)if serial==self.serial else None);return
        if self.app.busy:
            if automatic:self.app.window.after(1000,lambda:self.startup())
            return
        import song_sources, song_updates
        try:categories=song_sources.active_categories(self.app.path.get())
        except Exception as e:self.banner('更新確認：'+str(e));return
        if not categories:
            if not automatic:self.banner('配布元を選択してから更新情報を確認してください。')
            return
        self.resume_button.pack_forget()
        self.deferred_auto=False
        self.stage='1/3 ｜ '+('前回の続き' if self.paused and not full else '今回の作業')+' ｜ 更新確認 ｜ '
        self.stop();self.cancel=threading.Event();cancel=self.cancel;serial=self.serial;root=self.app.path.get();self.running=True;self.paused=False
        self.page.metadata_button.configure(text='中断',style='Accent.TButton');self.show_button.pack_forget()
        self.banner('更新情報を確認しています…（ファイルのダウンロードはまだ行いません）')
        def work():
            try:
                data=song_sources.load_for(root)
                if data.get('mode')=='user':
                    from user_simfiles import settings,metadata_client
                    client=metadata_client(settings(data),cancel)
                else:client=model.MetadataClient(cancel=cancel)
                client.force=not automatic
                counts=[0]
                def progress(done,total,row):
                    counts[0]+=row.get('update_kind')in('candidate','new');self.events.put((serial,'progress',(done,total,counts[0],row.get('_eta_seconds'))))
                result=model.refresh(root,categories,client,progress,full=full,phase=lambda text:self.events.put((serial,'phase',text)))
                self.events.put((serial,'done',result))
            except InterruptedError:self.events.put((serial,'cancel',None))
            except Exception as e:self.events.put((serial,'error',str(e)))
        self.worker=threading.Thread(target=work,daemon=True);self.worker.start()
    def poll(self):
        if not self.app.window.winfo_exists():return
        try:
            latest=None
            for _ in range(512):
                try:serial,kind,data=self.events.get_nowait()
                except queue.Empty:break
                if serial!=self.serial:continue
                latest=None
                if kind=='phase':self.banner(data)
                elif kind=='progress':latest=(f'{100*data[0]//max(1,data[1])}% ｜ '+str(data[0])+' / '+str(data[1])+' ／ 候補 '+str(data[2])+'曲 ／ '+eta_text(data[3]))
                elif kind=='done':self.running=False;self.awaiting=data;self.paused=model.has_pending(self.app.path.get())
                elif kind=='error':self.running=False;self.paused=model.has_pending(self.app.path.get());self.banner('更新確認を完了できませんでした：'+data)
                elif kind=='cancel':self.running=False;self.paused=True;self.banner('確認を中断しました。')
        except queue.Empty:pass
        if latest:self.banner(latest)
        if not self.running:self.page.metadata_button.configure(text='確認を再開'if self.paused else'更新情報確認',style='Accent.TButton'if self.paused else'TButton')
        self.page.metadata_button.configure(state='normal'if self.running or not self.app.busy else'disabled')
        if self.awaiting is not None and not self.app.busy:
            rows=self.awaiting;self.awaiting=None;self.page.rows=rows;self.page.checked.clear();self.filter.set('通知対象')
            state=model.read(model.STATE,{})
            self.refresh_stamp(state)
            self.excluded=model.excluded_songs(self.app.path.get(),state)
            skipped=state.get('dismissed',{})
            for row in rows:
                if str(row['id']) in self.excluded:continue
                if row.get('update_kind')=='excluded':row.update(update_kind='unmatched',update_reason='内容未照合')
                if row.get('update_snapshot')and skipped.get(model.entry_key(row))==model.signature(row['update_snapshot'])and row.get('update_kind')!='none':row.update(update_kind='skipped',update_reason='スキップ')
            self.page.render()
            count=self.candidate_count();pending=sum(r.get('update_kind')=='pending' for r in rows if str(r['id']) not in self.excluded)
            self.banner('更新確認完了：候補 '+str(count)+'曲 ／ 判定保留 '+str(pending)+'曲')
            if count:self.show_button.pack(side='right')
        self.app.window.after(200,self.poll)
    def show(self):
        self.filter.set('通知対象');self.page.render();self.app.tabs.select(self.page.page)
    def restart(self):
        if msg.askokcancel('全曲を再確認','確認済みの曲も含めて最初から再確認します。途中の確認履歴をリセットしてもよろしいですか？',parent=self.app.window):self.start(full=True)
    def applied(self,plan):
        bykey={model.entry_key(dict(id=s['id'],folder=s['folder'])):s for s in plan['songs']}
        for row in self.page.rows:
            song=bykey.get(model.entry_key(row))
            if song and song.get('update_snapshot'):row.update(model.classify(row,song['update_snapshot'],song['update_snapshot']))
        self.page.render();count=self.candidate_count();self.banner('更新候補：'+str(count)+'曲')
        if not count:self.show_button.pack_forget()
    def dismiss(self):
        if self.app.busy:return
        rows=[self.page.rows[int(i)]for i in self.page.tree.selection()if self.page.rows[int(i)].get('update_snapshot')]
        if not rows:return
        if not msg.askokcancel('スキップ','選択した曲の現在の更新通知を非表示にします（配布元でさらに更新された場合は再度通知されます）。',parent=self.app.window):return
        try:model.dismiss(rows)
        except Exception as e:return msg.showerror('スキップ',str(e),parent=self.app.window)
        for row in rows:row.update(update_kind='skipped',update_reason='スキップ')
        self.page.render();count=self.candidate_count()
        if not self.running:self.banner('更新候補：'+str(count)+'曲')
        if not count:self.show_button.pack_forget()

    def candidate_count(self):
        return sum(row.get('update_kind') in ('candidate','new') for row in self.page.rows if str(row['id']) not in self.excluded)

    def change_exclusions(self,rows,exclude,owner):
        try:
            model.change_exclusions(self.app.path.get(),rows,exclude)
            self.excluded=model.excluded_songs(self.app.path.get())
        except (OSError,ValueError,RuntimeError) as error:
            msg.showerror('除外した曲を管理…',str(error),parent=owner)
            return False
        if not exclude:
            ids={str(row['id']) for row in rows}
            for row in self.page.rows:
                if str(row['id']) in ids:
                    row.update(update_kind='unmatched',update_reason='内容未照合',update_basis='',update_remote='',update_snapshot=None)
        self.page.render()
        count=self.candidate_count()
        if not self.running:self.banner('更新候補：'+str(count)+'曲')
        if not count:self.show_button.pack_forget()
        return True

    def exclude_selected(self):
        if self.app.busy:return
        rows=[self.page.rows[int(i)] for i in self.page.tree.selection()]
        if rows and msg.askokcancel('今後の更新から除外','選択した曲を、このゲームの楽曲アップデートの一覧・更新確認・ダウンロードから除外します。配布元で更新されても、解除するまで除外が続きます。',parent=self.app.window):
            self.change_exclusions(rows,True,self.app.window)

    def manage_exclusions(self):
        if self.app.busy:return
        from setup_windows import attach
        window=attach(self.app,tk.Toplevel(self.app.window))
        window.title('除外した曲を管理…');window.geometry('660x330')
        frame=ttk.Frame(window,padding=12);frame.pack(fill='both',expand=True)
        buttons=ttk.Frame(frame);buttons.pack(side='bottom',fill='x',pady=(8,0))
        tree=self.app.table(frame,('title','group','id'),('曲名','配置先グループ','ZIv ID'),(290,190,85),8)
        def reload():
            self.excluded=model.excluded_songs(self.app.path.get())
            tree.delete(*tree.get_children())
            for key, row in sorted(self.excluded.items(),key=lambda item:item[1]['title'].casefold()):
                tree.insert('','end',iid=key,values=(row['title'],row['group'],key))
            restore.configure(state='disabled')
        def unexclude():
            if self.app.busy:return
            rows=[self.excluded[key] for key in tree.selection() if key in self.excluded]
            if rows and self.change_exclusions(rows,False,window):reload()
        restore=ttk.Button(buttons,text='選択した曲の除外を解除',command=unexclude)
        restore.pack(side='left')
        ttk.Button(buttons,text='閉じる',command=window.destroy).pack(side='right')
        tree.bind('<<TreeviewSelect>>',lambda _:restore.configure(state='normal' if tree.selection() else 'disabled'))
        reload()
        return window
