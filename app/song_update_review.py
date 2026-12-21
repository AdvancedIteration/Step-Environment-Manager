"""Song-grouped update review with batch decisions and atomic partial apply."""
from pathlib import Path
import difflib
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText
import setup_messages as msg
from setup_windows import attach,fit_note
from games import registry,mounts
import song_updates as updates
import song_update_tasks as tasks

class Review:
    def __init__(self,page,plan):
        self.page=page;self.app=page.app;self.p=plan;self.nodes={}
        self.checked=set(plan.get('selected_songs',[updates.song_key(s) for s in plan['songs']]))&{updates.song_key(s) for s in plan['songs']}
        self.window=attach(self.app,tk.Toplevel(self.app.window));self.window.title('楽曲更新の差分・容量確認');self.window.geometry('1050x740')
        body=ttk.Frame(self.window,padding=12);body.pack(fill='both',expand=True)
        self.summary=tk.StringVar();note=ttk.Label(body,textvariable=self.summary);note.pack(fill='x');fit_note(note)
        affected=[g['label'] for g in registry()['games'] if set(mounts(g['root'],'Songs')).intersection(mounts(plan['root'],'Songs'))]
        note=ttk.Label(body,text='共有素材の影響先：'+' / '.join(affected));note.pack(fill='x');fit_note(note)
        self.random_checked=tk.BooleanVar(master=self.window,value=not bool(plan.get('random_updates')))
        if plan.get('random_updates'):ttk.Checkbutton(body,text='ランダム音源の同期と変更内容を確認した',variable=self.random_checked).pack(anchor='w')
        controls=ttk.Frame(body);controls.pack(fill='x',pady=5)
        for label,command in [('全選択',lambda:self.select_all(True)),('全解除',lambda:self.select_all(False)),('現在のファイルを保持',lambda:self.decide('keep')),('配布元を採用',lambda:self.decide('upstream'))]:ttk.Button(controls,text=label,command=command).pack(side='left',padx=(0,5))
        self.tree=self.app.table(body,('check','state','size'),('✓','扱い','容量'),(40,180,100),11)
        self.tree.configure(show='tree headings',selectmode='extended');self.tree.heading('#0',text='曲名・ファイル');self.tree.column('#0',width=590,stretch=True)
        self.tree.bindtags(tuple(tag for tag in self.tree.bindtags() if not tag.startswith('RangeChecks')));self.anchor=None
        self.tree.heading('check',command=lambda:self.select_all(len(self.checked)!=len(plan['songs'])))
        self.tree.bind('<Button-1>',self.toggle);self.tree.bind('<space>',self.toggle);self.tree.bind('<<TreeviewSelect>>',self.show)
        self.detail=ScrolledText(body,height=7,wrap='word');self.detail.pack(fill='both',expand=True,pady=(8,0))
        bar=ttk.Frame(body);bar.pack(fill='x',pady=(8,0))
        ttk.Button(bar,text='閉じる',command=self.close).pack(side='right')
        self.apply_button=ttk.Button(bar,text='選択した確認済みの曲を適用',command=self.commit,style='Accent.TButton');self.apply_button.pack(side='right',padx=8)
        self.window.protocol('WM_DELETE_WINDOW',self.close);self.redraw()

    def save(self):
        self.p['selected_songs']=sorted(self.checked);tasks.save_plan(self.p)

    def redraw(self):
        selected=self.tree.selection();focused=self.tree.focus();opened={k for k in self.tree.get_children() if self.tree.item(k,'open')}
        self.tree.delete(*self.tree.get_children());self.nodes={}
        entries={updates.song_key(s):[] for s in self.p['songs']}
        for kind in ('conflicts','changes'):
            for i,c in enumerate(self.p[kind]):
                key=updates.entry_song(self.p,c)
                if key in entries:entries[key].append((kind,i,c))
        ready=updates.ready_songs(self.p,self.checked)
        for number,s in enumerate(self.p['songs']):
            key=updates.song_key(s);node='s'+str(s['id'])+'-'+str(number);items=entries[key]
            pending=sum(kind=='conflicts' and not c.get('action') for kind,i,c in items)
            self.tree.insert('','end',iid=node,text=s['title'],open=node in opened,values=('☑' if key in self.checked else '☐','差分確認が必要' if pending else '確認完了',str(len(items))))
            self.nodes[node]=('song',key,None)
            for kind,i,c in items:
                child=('c' if kind=='conflicts' else 'a')+str(i)
                state={'keep':'現在を保持','upstream':'配布元を採用'}.get(c.get('action'),'差分確認が必要') if kind=='conflicts' else ('更新' if c['before'] else '追加')
                self.tree.insert(node,'end',iid=child,text=str(Path(c['path']).relative_to(Path(s['folder']))),values=('',state,f"{c['size']/1024:.1f} KiB"));self.nodes[child]=(kind,key,i)
        keep=[k for k in selected if k in self.nodes]
        if keep:self.tree.selection_set(keep)
        if focused in self.nodes:self.tree.focus(focused)
        self.summary.set(f"{len(self.p['songs'])}曲 / 選択 {len(self.checked)}曲 / 適用可能 {len(ready)}曲。未確認の曲は保留します。")
        self.apply_button.configure(state='normal' if ready else 'disabled');self.save()

    def select_all(self,yes):
        if self.app.busy:return
        self.checked={updates.song_key(s) for s in self.p['songs']} if yes else set();self.redraw()
        self.tree.selection_set(self.tree.get_children() if yes else ())

    def toggle(self,event):
        if self.app.busy:return 'break'
        if event.type==tk.EventType.KeyPress:
            nodes=self.tree.selection() or (self.tree.focus(),)
        else:
            row=self.tree.identify_row(event.y)
            if not row:return
            if event.state&1:
                visible=[]
                for parent in self.tree.get_children():
                    visible.append(parent)
                    if self.tree.item(parent,'open'):visible.extend(self.tree.get_children(parent))
                anchor=self.anchor if self.anchor in visible else row
                a,b=sorted((visible.index(anchor),visible.index(row)));nodes=tuple(visible[a:b+1])
                self.checked.update(self.nodes[n][1] for n in nodes);self.redraw();self.tree.selection_set(nodes);return 'break'
            self.anchor=row
            if self.tree.identify_column(event.x)!='#1':return
            nodes=(row,)
        keys={self.nodes[n][1] for n in nodes if n in self.nodes}
        if keys:
            if keys<=self.checked:self.checked-=keys
            else:self.checked|=keys
            self.redraw()
            if event.type!=tk.EventType.KeyPress:self.tree.selection_set(nodes)
        return 'break'

    def decide(self,action):
        if self.app.busy:return
        indexes=set()
        for n in self.tree.selection():
            kind,key,i=self.nodes[n]
            if kind=='conflicts':indexes.add(i)
            elif kind=='song':indexes.update(j for j,c in enumerate(self.p['conflicts']) if updates.entry_song(self.p,c)==key)
        for i in indexes:updates.resolve_conflict(self.p,i,action)
        self.redraw();self.show()

    def show(self,event=None):
        node=self.nodes.get(self.tree.focus())
        if not node:return
        kind,key,i=node
        if kind=='song':text=next(s['folder'] for s in self.p['songs'] if updates.song_key(s)==key)
        else:
            c=self.p[kind][i];before=Path(c['path']);after=Path(c['source'])
            text='配置先：'+c['path']+'\n'+c.get('reason','')+'\n現在：'+str(c['before'])+'\n配布元の適用案：'+c['after']+'\n'
            if after.suffix.lower() in ('.sm','.ssc','.lua','.converted','.txt') and after.is_file() and after.stat().st_size<1024**2 and (not before.exists() or before.stat().st_size<1024**2):
                text+=''.join(difflib.unified_diff(before.read_text(encoding='utf-8-sig',errors='replace').splitlines(True) if before.exists() else [],after.read_text(encoding='utf-8-sig',errors='replace').splitlines(True),fromfile='Current',tofile='Incoming'))
        self.detail.configure(state='normal');self.detail.delete('1.0','end');self.detail.insert('end',text);self.detail.configure(state='disabled')

    def commit(self,*,interrupted=False):
        if self.app.busy:return
        ready=updates.ready_songs(self.p,self.checked)
        if interrupted:
            # Unconfirmed random audio, unchanged files and unresolved songs stay pending.
            blocked={Path(f).resolve() for f in self.p.get('random_updates',[])}
            changed={updates.entry_song(self.p,c) for c in self.p['changes']+self.p['conflicts']
                     if c.get('action')!='keep' and c['before']!=c['after']}
            ready &= changed
            ready={updates.song_key(s) for s in self.p['songs']
                   if updates.song_key(s) in ready and Path(s['folder']).resolve() not in blocked}
        if not ready:return
        selected=updates.select_songs(self.p,ready)
        if selected.get('random_updates') and not self.random_checked.get():return msg.showinfo('ランダム音源','元音源・別音源の同期と差分を確認してからチェックを付けてください。',parent=self.window)
        text=f"{len(ready)}曲を適用します。残り {len(self.p['songs'])-len(ready)}曲は保存して保留します。"
        if interrupted:
            text=f'ダウンロードを中断しました。ここまでに取得した曲のうち、適用できる {len(ready)}曲を今すぐ適用しますか？\n残りの作業は保存されます。'
        if msg.askokcancel('楽曲更新の適用',text,parent=self.window,**({'ok_text':'適用する','cancel_text':'後で確認'} if interrupted else {})):
            import queue,time
            events=queue.SimpleQueue();start=time.monotonic()
            prefix='3/3 ｜ '+('前回の続き' if getattr(self.page,'resuming',False) else '今回の作業')+' ｜ 適用中 ｜ '
            self.summary.set(prefix+'ファイルを照合中…')
            self.page.status.set(self.summary.get())
            self.app.work(lambda:tasks.apply(self.p,ready,lambda n,t:events.put((n,t))),self.applied)
            def tick():
                if not self.window.winfo_exists():return
                if not self.app.busy:self.redraw();return
                last=None
                while not events.empty():last=events.get()
                if last:
                    from update_check_ui import eta_text
                    n,t=last
                    self.summary.set(prefix+f'{n}/{t} ({n*100//t}%) '+(eta_text((time.monotonic()-start)*(t-n)/n) if n<t else '進捗を保存中…'))
                    self.page.status.set(self.summary.get())
                self.window.after(200,tick)
            tick()

    def applied(self,result):
        backup,selected=result;self.page.metadata.applied(selected)
        self.page.status.set(f"3/3 ｜ 適用完了 {len(selected['songs'])}曲 ｜ バックアップ先："+str(backup))
        self.checked.intersection_update(updates.song_key(s) for s in self.p['songs'])
        if self.p['songs']:self.redraw()
        else:self.window.destroy()
        if not self.p['songs'] and hasattr(self.page.metadata,'offer_pending'):self.page.metadata.offer_pending()

    def close(self):
        if self.app.busy:return
        self.save();self.window.destroy()
        if hasattr(self.page.metadata,'offer_pending'):self.page.metadata.offer_pending()

def pending_dialog(page):
    if page.app.busy:return
    records=tasks.pending(page.app.path.get())
    if not records:return msg.showinfo('作業途中の更新','作業途中の更新はありません。',parent=page.app.window)
    from datetime import datetime
    window=attach(page.app,tk.Toplevel(page.app.window));window.title('作業途中の更新');window.geometry('780x430')
    tree=page.app.table(window,('date','songs','state'),('開始日時','残りの曲数','状態'),(210,150,200),10)
    for r in records:tree.insert('','end',iid=r['id'],values=(datetime.fromtimestamp(r['created']).strftime('%Y-%m-%d %H:%M'),len(r['rows']),{'review':'差分確認','downloading':'ダウンロード途中','interrupted':'中断','paused_space':'容量不足で一時停止'}.get(r['state'],r['state'])))
    if len(records)==1:tree.selection_set(records[0]['id'])
    def review_saved():
        chosen=tree.selection()
        if not chosen or page.app.busy:return
        record=tasks.read(chosen[0])
        if Path(record['root']).resolve()!=Path(page.app.path.get()).resolve():return
        plan=record.get('plan',{})
        if not plan.get('songs'):
            msg.showinfo('作業途中の更新','取得済みの曲がありません。「選択した作業を再開」を押してください。',parent=window);return
        page.metadata.stop();page.metadata.notice.pack_forget()
        window.destroy();page.resuming=True
        page.review(plan,saved=True)
    ttk.Button(window,text='取得済みの曲を先に確認',command=review_saved,style='Accent.TButton').pack(side='right',padx=8)
    def resume():
        chosen=tree.selection()
        if not chosen or page.app.busy:return
        page.metadata.stop();page.metadata.notice.pack_forget();page.resuming=True
        task_id=chosen[0];root=page.app.path.get();client=page.client();page.status.set('2/3 ｜ 前回の続き ｜ ダウンロード・照合中');window.destroy();page.app.work(lambda:tasks.prepare(root,[],client,task_id),page.review,job='transfer')
    ttk.Button(window,text='選択した作業を再開',command=resume,style='Accent.TButton').pack(side='right',padx=12,pady=10)
    def discard():
        chosen=tree.selection()
        if not chosen or page.app.busy:return
        if msg.askokcancel('作業途中の更新を破棄','この作業の取得済みファイルと未適用の変更案を削除します。導入済みの曲は変更されません。',parent=window):
            task_id=chosen[0];page.app.work(lambda:tasks.discard(task_id),lambda _:(window.destroy(),page.metadata.offer_pending()))
    ttk.Button(window,text='選択した作業を破棄',command=discard).pack(side='left',padx=12,pady=10)
