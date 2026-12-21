"""Integrated song, genre, duplicate and unplayable-song management."""
import json
import os
import queue
import time
import re
from pathlib import Path
import tkinter as tk
from tkinter import ttk
from tkinter import font as tkfont
from tkinter.scrolledtext import ScrolledText
import setup_messages as messagebox
from setup_windows import attach, fit_note
import library_backend as backend

PRESETS=['J-POP','洋楽','アニメ・ゲーム','ボーカロイド','東方アレンジ','バラエティ','FOR MUSIC GAMERS','Dancemania','ひなビタ♪','バンめし♪','U.M.U×BEMANI','ときめきアイドル',backend.NIJISANJI]
NO_GENRE='ジャンル無し'

class LibraryPage:
    def __init__(self,app,page):
        self.app=app;self.rows=[];self.checked=set();self.byid={};self.frames=[];self.scanned=False;self.prompting=False
        self.status=tk.StringVar(value='曲スキャンを実行すると、ジャンル設定・重複曲の比較・参照不備の確認を行えます。')
        status_label=ttk.Label(page,textvariable=self.status);status_label.pack(side='bottom',fill='x',anchor='w',pady=(6,0));fit_note(status_label)
        self.progress=ttk.Progressbar(page,mode='determinate');self.progress.pack(side='bottom',fill='x',pady=3)
        scanbar=ttk.Frame(page);scanbar.pack(fill='x',pady=(0,4))
        self.scan_button=ttk.Button(scanbar,text='曲スキャン',command=self.scan);self.scan_button.pack(side='right')
        tabs=ttk.Notebook(page);self.subtabs=tabs;tabs.pack(fill='both',expand=True)
        for kind,title in [('genre','ジャンル'),('duplicate','重複曲'),('issues','遊べない曲・参照不備')]:
            pane=ttk.Frame(tabs,padding=8);tabs.add(pane,text=title)
            self.build(pane,kind)
        self.course_container=ttk.Frame(tabs,padding=8);tabs.add(self.course_container,text='コース')
        self.course_switch=tabs;tabs.bind('<<NotebookTabChanged>>',self.show_course_references)
        self.song_cache={};self.course_cache={}
        app.path.trace_add('write',self.clear)

    def show_course_references(self,event=None):
        if self.course_switch.select()!=str(self.course_container):return
        from course_reference_ui import open_courses
        open_courses(self,self.course_container)

    def clear(self,*_):
        self.scanned=False
        self.rows=[];self.byid={};self.checked.clear()
        for frame in self.frames:frame['checked'].clear();frame['tree'].delete(*frame['tree'].get_children())
        self.status.set('操作対象のゲームが切り替わりました。このタブを開き直すと曲スキャンを開始できます。')
        for child in self.course_container.winfo_children():child.destroy()
        if hasattr(self.app,'library_page'):self.app.window.after_idle(self.reuse_shared)

    def reuse_shared(self):
        if self.scanned or self.app.busy:return
        if self.song_cache:
            try:keys=backend.scan_keys(self.app.path.get())
            except (ValueError,OSError):return
            if any(p in self.song_cache and self.song_cache[p][0]==v and self.song_cache[p][1] for p,v in keys.items()):
                self.scan(reuse=True)
                return
        self.app.library_entry()

    def build(self,pane,kind):
        initial_states={'genre':'すべて','duplicate':'完全一致','issues':'警告'}
        f=dict(kind=kind,checked=set(),group=tk.StringVar(value='全グループ'),search=tk.StringVar(),state=tk.StringVar(value=initial_states[kind]),genre=tk.StringVar(value='全ジャンル'),content=tk.StringVar())
        footer=ttk.Frame(pane);footer.pack(side='bottom',fill='x')
        filters=ttk.Frame(pane);filters.pack(fill='x')
        ttk.Label(filters,text='グループ').pack(side='left');f['groupbox']=ttk.Combobox(filters,textvariable=f['group'],values=['全グループ'],state='readonly',width=26);f['groupbox'].pack(side='left',padx=5)
        states={'genre':['すべて','設定済','未設定','候補あり','要確認'],
                'duplicate':['すべて','ランダム化設定済み',*backend.DUPLICATE_CLASSES],
                'issues':['すべて',*backend.ISSUE_LEVELS,backend.DANCESTAGE_VIDEO]}
        ttk.Label(filters,text='状態').pack(side='left',padx=(6,0))
        ttk.Combobox(filters,textvariable=f['state'],values=states[kind],state='readonly',width=16).pack(side='left',padx=5)
        ttk.Label(filters,text='曲名・アーティスト検索').pack(side='left',padx=(6,0))
        ttk.Entry(filters,textvariable=f['search'],width=24).pack(side='left',fill='x',expand=True,padx=5)
        advanced=ttk.Frame(pane)
        if kind=='genre':
            ttk.Button(filters,text='詳細フィルター',command=lambda:advanced.pack_forget() if advanced.winfo_manager() else advanced.pack(fill='x',after=filters)).pack(side='right')
        else:advanced.pack(fill='x')
        content_filters=ttk.Frame(advanced);content_filters.pack(fill='x',pady=4)
        ttk.Label(content_filters,text='現在のジャンル').pack(side='left')
        f['genrebox']=ttk.Combobox(content_filters,textvariable=f['genre'],values=['全ジャンル',NO_GENRE],state='readonly',width=22);f['genrebox'].pack(side='left',padx=5)
        ttk.Label(content_filters,text='候補・比較・問題内容を検索').pack(side='left',padx=(8,0))
        ttk.Entry(content_filters,textvariable=f['content']).pack(side='left',fill='x',expand=True,padx=5)
        if kind=='issues':
            f['summary']=tk.StringVar()
            summary_label=ttk.Label(pane,textvariable=f['summary']);summary_label.pack(fill='x',anchor='w',pady=4);fit_note(summary_label)
        if kind=='genre':
            policy=ttk.Frame(pane);policy.pack(fill='x',pady=4)
            f['version']=tk.StringVar(value='A3');f['subdivide']=tk.BooleanVar(value=False)
            ttk.Label(policy,text='判定基準').pack(side='left')
            for version in ('A3','WORLD'):
                ttk.Radiobutton(policy,text=version,variable=f['version'],value=version,command=lambda:self.change_genre_policy(f)).pack(side='left',padx=5)
            ttk.Checkbutton(policy,text='他機種曲を機種別に細分化',variable=f['subdivide'],command=lambda:self.change_genre_policy(f)).pack(side='left',padx=8)
            ttk.Button(policy,text='ジャンルデータを更新（通信）',command=self.refresh_data).pack(side='right')
            policy_label=ttk.Label(advanced,text='判定基準を切り替えただけでは曲ファイルは書き換わりません（WORLD基準では公式収録曲一覧を基に判定し、出典確認が必要な候補は「要確認」と表示します）。');policy_label.pack(fill='x',anchor='w');fit_note(policy_label)
            candidate_filters=ttk.Frame(advanced);candidate_filters.pack(fill='x',pady=4)
            f['candidate_genre']=tk.StringVar(value='すべての候補');f['origin']=tk.StringVar(value='すべて')
            ttk.Label(candidate_filters,text='候補ジャンル').pack(side='left')
            f['candidatebox']=ttk.Combobox(candidate_filters,textvariable=f['candidate_genre'],values=['すべての候補','（未判定）','（ジャンル指定なし）'],state='readonly',width=24);f['candidatebox'].pack(side='left',padx=5)
            ttk.Label(candidate_filters,text='判定由来').pack(side='left',padx=(8,0))
            ttk.Combobox(candidate_filters,textvariable=f['origin'],values=['すべて','Dancemania由来','その他'],state='readonly',width=22).pack(side='left',padx=5)
        tree=self.app.table(pane,('check','group','title','current','detail'),('✓','グループ','曲名','現在のジャンル' if kind=='genre' else '分類','候補／比較・問題の内容'),(35,160,230,145,330),9);f['tree']=tree
        self.horizontal_scroll(tree)
        for level,color in [('警告','#b42318'),('注意','#965400'),('確認','#24678d')]:tree.tag_configure(level,foreground=color)
        tree.tag_configure('random',foreground='#5bc8d6')
        f['sort']=('title'if kind=='duplicate'else'group',False)
        for column in ('group','title','current','detail'):tree.heading(column,command=lambda c=column:self.sort(f,c))
        tree.heading('check',command=lambda:self.set_checks(f,any(i not in f['checked'] for i in tree.get_children())))
        tree.bind('<Button-1>',lambda e,frame=f:self.toggle(e,frame))
        from table_helpers import range_checks
        range_checks(tree,lambda keys:(f['checked'].update(keys),self.render(f)),lambda:self.app.busy)
        tree.bind('<space>',lambda e,frame=f:self.toggle_focus(frame))
        tree.bind('<Double-1>',lambda e,frame=f:self.details(frame))
        tree.bind('<Button-3>',lambda e,frame=f:self.context_menu(e,frame))
        actions=ttk.Frame(footer);actions.pack(fill='x',pady=6)
        ttk.Button(actions,text='表示中を全チェック',command=lambda:self.set_checks(f,True)).pack(side='left')
        ttk.Button(actions,text='全解除',command=lambda:self.set_checks(f,False)).pack(side='left',padx=4)
        if kind=='genre':
            editor=ttk.Frame(footer);editor.pack(fill='x',pady=4)
            ttk.Label(editor,text='設定するジャンル').pack(side='left')
            f['value']=tk.StringVar();f['values']=ttk.Combobox(editor,textvariable=f['value'],values=PRESETS,width=20);f['values'].pack(side='left',padx=5)
            ttk.Button(editor,text='プリセット保存',command=lambda:self.preset(f)).pack(side='left')
            f['candidate_apply']=ttk.Button(editor,text='判定候補を設定',command=lambda:self.apply_decisions(f));f['candidate_apply'].pack(side='right')
            f['input_apply']=ttk.Button(editor,text='入力ジャンルを設定',command=lambda:self.edit(f,'GENRE',f['value'].get()));f['input_apply'].pack(side='right',padx=5)
            f['value'].trace_add('write',lambda *_:self.refresh_actions(f))
            f['action_hint']=tk.StringVar()
            ttk.Label(footer,textvariable=f['action_hint']).pack(anchor='e',pady=(0,3))
        else:
            if kind=='duplicate':
                ttk.Button(actions,text='チェック曲を一括編集',command=lambda:self.edit_popup(f)).pack(side='left',padx=5)
                from random_audio_manager import configure, restore_dialog
                random_actions=ttk.Frame(footer);random_actions.pack(fill='x')
                ttk.Button(random_actions,text='ランダム音源を設定…',command=lambda:configure(self,f)).pack(side='left')
                ttk.Button(random_actions,text='ランダム音源設定を復元…',command=lambda:restore_dialog(self)).pack(side='left',padx=5)
            if kind=='issues':
                f['levels']=ttk.Button(actions,text='難易度の修正案',command=lambda:self.edit(f,'DIFFICULTY',''))
            ttk.Button(actions,text='チェック曲を退避',command=lambda:self.quarantine(f)).pack(side='left')
        ttk.Button(actions,text='変更・退避を復元…',command=self.restore).pack(side='right')
        for v in ('group','search','state','genre','content')+ (('candidate_genre','origin') if kind=='genre' else ()):f[v].trace_add('write',lambda *_,frame=f:self.render(frame))
        self.frames.append(f)
        if kind=='genre':self.change_genre_policy(f)

    def refresh_data(self):
        if not self.app.busy:
            root=self.app.path.get();self.status.set('オンラインから最新のジャンル判定データを取得しています…')
            self.app.work(lambda:backend.refresh_genre_data(root),lambda text:self.status.set(text+' 再スキャン後に候補へ反映されます。'))

    def scan(self,reuse=False):
        if self.app.busy and self.app.jobs!={'transfer'}:return
        root=self.app.path.get();self.status.set('楽曲データを解析しています（曲数によっては時間がかかります）…')
        messages=queue.SimpleQueue();started=time.monotonic();latest={'phase':'解析エンジンを準備中','done':0,'total':0,'detail':''}
        self.progress.configure(mode='indeterminate');self.progress.start(12)
        if not reuse:self.song_cache.clear();self.course_cache.clear()
        previous=self.rows
        def completed(result):
            if self.app.path.get()==root:self.loaded(result)
        self.app.work(lambda:backend.scan(root,progress=messages.put,cache=self.song_cache),completed,job='inspection')
        def tick():
            nonlocal latest
            if 'inspection' not in self.app.jobs or self.scanned and self.rows is not previous:
                self.progress.stop();self.progress.configure(mode='determinate',value=0);return
            while not messages.empty():latest=messages.get()
            total=latest.get('total',0);done=latest.get('done',0);phase=latest['phase']
            measurable=total>0 and phase in ('曲解析','ジャンル候補を判定中','重複曲を比較中')
            if measurable:
                self.progress.stop();self.progress.configure(mode='determinate',maximum=total,value=done)
            elif str(self.progress.cget('mode'))!='indeterminate':
                self.progress.configure(mode='indeterminate');self.progress.start(12)
            count=f' {done:,} / {total:,}曲' if total else ''
            self.status.set(f'{phase}{count} ｜ 経過 {int(time.monotonic()-started)}秒 ｜ '+latest.get('detail',''))
            self.app.window.after(150,tick)
        self.app.window.after(150,tick)

    def after_edit(self,paths=None):
        """Refresh edited rows cheaply; full diagnostics remain an explicit scan."""
        self.song_cache.clear();self.course_cache.clear()
        affected={Path(p).resolve() for p in paths if p} if paths is not None else None
        kept=[]
        for row in self.rows:
            if not row.get('Dir'):continue
            directory=Path(row['Dir']).resolve()
            if not directory.is_dir():continue
            if affected is None or directory in affected:
                backend.refresh_levels(row)
                sim=Path(row['SimPath']) if row.get('SimPath') else None
                if sim is None or not sim.is_file():
                    charts=list(directory.glob('*.ssc'))or list(directory.glob('*.sm'))
                    sim=charts[0] if len(charts)==1 else sim
                if sim is not None and sim.is_file():
                    text,_=backend.decode(sim.read_bytes());head=re.split(r'(?i)#(?:NOTEDATA|NOTES)\s*:',text,maxsplit=1)[0]
                    row['SimPath']=str(sim)
                    for tag,field in [('TITLE','Title'),('ARTIST','Artist'),('GENRE','Genre')]:
                        match=re.search(r'(?i)#'+tag+r'\s*:([^;]*);',head)
                        if match:row[field]=match[1].strip()
                        elif field=='Genre':row[field]=''
                    match=re.search(r'(?i)#MUSIC\s*:([^;]*);',head)
                    if match:row['MusicPath']=str(directory/match[1].strip())
            kept.append(row)
        self.rows=kept
        from random_audio_settings import annotate
        annotate(Path(self.app.path.get()),self.rows)
        self.byid={str(i):row for i,row in enumerate(self.rows)}
        for frame in self.frames:
            frame['checked'].clear();self.render(frame)
        self.status.set('変更を反映しました。点検結果を更新するには「曲スキャン」を実行してください。')

    def candidate(self,row):
        f=next(f for f in self.frames if f['kind']=='genre')
        return backend.genre_candidate(row,f['version'].get(),f['subdivide'].get())

    def change_genre_policy(self,f):
        presets=PRESETS if f['version'].get()=='A3' else [*backend.WORLD_PRESETS,'洋楽',backend.NIJISANJI]
        f['values'].configure(values=list(dict.fromkeys([NO_GENRE]+presets+list(backend.MACHINE_PATTERNS)+f.get('custom_presets',[]))))
        candidates=[self.candidate(r) for r in self.rows]
        values=['すべての候補','（未判定）',NO_GENRE]+sorted({c['Genre'] for c in candidates if c and c.get('Genre')} - {NO_GENRE})
        f['candidatebox'].configure(values=values)
        if f['candidate_genre'].get() not in values:f['candidate_genre'].set('すべての候補')
        self.render(f)

    def loaded(self,result):
        self.scanned=True
        self.rows=[];self.checked.clear()
        duplicates=result.get('duplicate_rows') or {}
        for item in result.get('songs') or []:
            row=item['song'];row['decision']=item.get('decision');row['evidence']=item.get('evidence');row['dancemania']=item.get('dancemania');row['duplicate']=duplicates.get(row['Dir']);self.rows.append(row)
        known={r['Dir']:r for r in self.rows}
        for issue in result.get('issues') or []:
            if issue['Dir'] not in known:
                row=dict(Dir=issue['Dir'],Group=issue['Group'],FolderName=issue['Folder'],Title=issue['Folder'],Genre='',Issues=[],decision=None,duplicate=None);self.rows.append(row);known[issue['Dir']]=row
            pair=[issue['Kind'],issue['Detail']]
            if pair not in known[issue['Dir']].get('Issues',[]):known[issue['Dir']].setdefault('Issues',[]).append(pair)
        from random_audio_settings import annotate
        annotate(Path(self.app.path.get()),self.rows)
        self.byid={str(i):row for i,row in enumerate(self.rows)}
        groups=['全グループ']+sorted({r['Group'] for r in self.rows});genres=['全ジャンル',NO_GENRE]+sorted({r['Genre'] for r in self.rows if r.get('Genre')} - {NO_GENRE})
        for f in self.frames:
            f['checked'].clear()
            f['groupbox'].configure(values=groups)
            f['genrebox'].configure(values=genres)
            if f['group'].get() not in groups:f['group'].set('全グループ')
            if f['kind']=='genre':
                preset_path=Path(self.app.path.get())/'Save/SongManager/custom-genres.json'
                try:custom=json.loads(preset_path.read_text(encoding='utf-8-sig')) if preset_path.exists() else []
                except (ValueError,OSError):custom=[]
                f['custom_presets']=custom
                self.change_genre_policy(f)
                continue
            if f['kind']=='issues':f['state'].set('警告')
            if f['kind']=='duplicate':f['sort']=('title',False);f['state'].set('完全一致')
            self.render(f)
        self.status.set(f'{len(self.rows)}曲（処理対象は現在表示中でチェックが付いている曲のみです。「退避」を実行すると選曲画面から除外されます）。')
        if self.rows:self.show_course_references()

    def render(self,f):
        from setup_i18n import translate
        tree=f['tree'];focused=tree.focus();tree.delete(*tree.get_children());query=f['search'].get().casefold()
        if f['kind']=='issues':
            counts={level:sum(any(backend.classify_issue(i)[0]==level for i in r.get('Issues',[])) for r in self.rows) for level in backend.ISSUE_LEVELS}
            videos=sum(any(backend.DANCESTAGE_VIDEO in issue[1] for issue in r.get('Issues',[])) for r in self.rows)
            f['summary'].set('全体：'+' ／ '.join(f'{level} {counts[level]}曲' for level in backend.ISSUE_LEVELS)+
                             f' ／ {backend.DANCESTAGE_VIDEO} {videos}曲（初期表示は「警告」のみ。状態フィルターで切り替えられます）')
        for ident,r in self.byid.items():
            if f['group'].get()!='全グループ' and r['Group']!=f['group'].get():continue
            searchable=' '.join(str(r.get(k,'')) for k in ('Title','Subtitle','Artist','FolderName','Group','Genre'))
            if query and query not in (searchable+' '+translate(str(r.get('Genre','')))).casefold():continue
            state=f['state'].get();kind=f['kind'];detail='';comparison='';current=r.get('Genre','')
            current_filter=f['genre'].get()
            if current_filter==NO_GENRE and current.strip():continue
            if current_filter not in ('全ジャンル',NO_GENRE) and current_filter!=current:continue
            if kind=='genre':
                d=self.candidate(r) or {}
                candidate_filter=f['candidate_genre'].get()
                if candidate_filter=='（未判定）' and d:continue
                if candidate_filter==NO_GENRE and d.get('Genre'):continue
                if candidate_filter not in ('すべての候補','（未判定）',NO_GENRE) and candidate_filter!=d.get('Genre'):continue
                origin=backend.dancemania_origin(r)
                if f['origin'].get()=='Dancemania由来' and not origin:continue
                if f['origin'].get()=='その他' and origin:continue
                if state=='設定済' and not current or state=='未設定' and current or state=='候補あり' and not d:continue
                if state=='要確認' and (not d or d.get('Confident',True)):continue
                detail=('要確認 / ' if d and not d.get('Confident',True) else '')+(str(d.get('Genre','')) or 'ジャンルなし')+' / '+str(d.get('Source','')) if d else '判定なし（自由入力可）'
            elif kind=='duplicate':
                d=r.get('duplicate')
                link=r.get('random_link')
                if not d and not link:continue
                if state=='ランダム化設定済み':
                    if not link:continue
                elif state!='すべて' and (not d or state not in d['classes']):continue
                current=(d['classification'] if state in ('すべて','ランダム化設定済み') else state) if d else ''
                detail=d['summaries'].get(current,'') if d else ''
                comparison=d['notes'] if d else ''
                if link:
                    from setup_i18n import translate
                    target=Path(r['Dir']).resolve()==link['target']
                    other=link['source'] if target else link['target']
                    current+=' / '+translate('ランダム化設定済み：統合先' if target else 'ランダム化設定済み：別音源')
                    detail+=' / '+other.parent.name+' / '+other.name
            else:
                issues=[backend.classify_issue(i) for i in (r.get('Issues') or [])]
                if state==backend.DANCESTAGE_VIDEO:issues=[x for x in issues if x[1].startswith(backend.DANCESTAGE_VIDEO)]
                elif state!='すべて':issues=[x for x in issues if x[0]==state]
                if not issues:continue
                level=next(l for l in backend.ISSUE_LEVELS if any(x[0]==l for x in issues))
                current=backend.ISSUE_LABELS[level];detail=' / '.join(x[0]+'：'+str(x[1]) for x in issues)
            if f['content'].get().casefold() not in (detail+' '+translate(detail)+' '+comparison+' '+translate(comparison)).casefold():continue
            tree.insert('','end',iid=ident,values=('☑' if ident in f['checked'] else '☐',r['Group'],r['Title'],current,detail),tags=(level,) if kind=='issues' else (('random',) if r.get('random_link') else ()))
        if focused and tree.exists(focused):tree.focus(focused)
        self.apply_sort(f)
        self.fit_columns(tree)
        self.refresh_actions(f)

    @staticmethod
    def horizontal_scroll(tree):
        scroll=ttk.Scrollbar(tree.master,orient='horizontal',command=tree.xview)
        tree.configure(xscrollcommand=scroll.set)
        scroll.pack(side='bottom',fill='x',before=tree)

    @staticmethod
    def fit_columns(tree):
        from setup_i18n import translate,LocalizedTreeview
        style=ttk.Style(tree)
        font=tkfont.Font(root=tree,font=style.lookup('Treeview','font') or 'TkDefaultFont')
        heading=tkfont.Font(root=tree,font=style.lookup('Treeview.Heading','font') or font)
        limits={'check':3,'group':20,'title':28,'current':22,'detail':80,'file':24,'before':24,'after':24}
        children=tree.get_children()
        # Bound font measurement work on the UI thread for very large libraries.
        sample=children if len(children)<=160 else children[::max(1,len(children)//128)]
        for column in tree['columns']:
            maximum=font.measure('漢')*limits.get(column,24)+20
            displayed=lambda value:str(value) if column in LocalizedTreeview.DATA_COLUMNS else translate(str(value))
            width=max([heading.measure(tree.heading(column,'text'))+20]+[font.measure(displayed(tree.set(i,column)))+20 for i in sample])
            tree.column(column,width=min(maximum,width),minwidth=30,stretch=False)

    def refresh_actions(self,f):
        if f['kind']=='issues':
            button=f['levels']
            if any(i in f['checked'] and any(detail.startswith('難易度表記：') for _,detail in self.byid[i].get('Issues',[])) for i in f['tree'].get_children()):
                button.pack(side='left',padx=5)
                button.configure(state='disabled' if self.app.busy else 'normal')
            else:button.pack_forget()
        if f['kind']!='genre':return
        rows=[self.byid[i] for i in f['tree'].get_children() if i in f['checked']]
        ready=bool(rows) and not self.app.busy
        value=f['value'].get()
        valid=bool(value.strip()) and not any(c in value for c in ';\r\n\x00') and '//' not in value
        for key,enabled in [('input_apply',ready and valid),('candidate_apply',ready and all(self.candidate(r) for r in rows))]:
            f[key].configure(style='Accent.TButton' if enabled else 'TButton',state='normal' if enabled else 'disabled')
        f['action_hint'].set(f"{len(f['tree'].get_children())} / {len(self.rows)} 曲　✓ {len(rows)}")

    def sort(self,f,column):
        old,reverse=f['sort'];f['sort']=(column,not reverse if old==column else False);self.apply_sort(f)
    def apply_sort(self,f):
        column,reverse=f['sort'];tree=f['tree']
        tree.set_children('',*sorted(tree.get_children(),key=lambda i:str(tree.set(i,column)).casefold(),reverse=reverse))

    def toggle(self,e,f):
        if f['tree'].identify_column(e.x)!='#1':return
        ident=f['tree'].identify_row(e.y)
        if ident:self.switch(ident,f)
    def switch(self,ident,f):
        if ident in f['checked']:f['checked'].remove(ident)
        else:f['checked'].add(ident)
        self.render(f)
    def toggle_focus(self,f):
        if f['tree'].focus():self.switch(f['tree'].focus(),f)
        return 'break'
    def set_checks(self,f,value):
        ids=set(f['tree'].get_children())
        if value:f['checked'].update(ids)
        else:f['checked'].difference_update(ids)
        self.render(f)
    def selected(self,f):
        rows=[self.byid[i] for i in f['tree'].get_children() if i in f['checked']]
        if not rows:raise ValueError('表示中の曲にチェックを付けてください。')
        return rows

    def review(self,p):
        count=len(p.get('changes',p.get('moves',[])))
        if not count:messagebox.showinfo('変更なし','変更はありません。',parent=self.app.window);return
        pop=tk.Toplevel(self.app.window);pop.title('曲の変更案');pop.geometry('800x470');attach(self.app,pop)
        pop.protocol('WM_DELETE_WINDOW',lambda:None if self.app.busy else pop.destroy())
        pop.geometry('960x500')
        footer=ttk.Frame(pop,padding=10);footer.pack(side='bottom',fill='x')
        field={'GENRE':'ジャンル','TITLE':'曲名','ARTIST':'アーティスト','DIFFICULTY':'難易度'}.get(p.get('field'),'内容')
        summary='曲を退避' if p['kind']=='quarantine' else field+'を変更'
        ttk.Label(pop,text=f"{summary} ／ 対象：{Path(p['root']).name} ／ {count}件",style='Heading.TLabel').pack(anchor='w',padx=12,pady=(12,4))
        ttk.Label(pop,text='退避した曲は選曲画面から除外されます（スコア記録自体は削除されません）。' if p['kind']=='quarantine' else '変更前後を確認し、右下の「変更を適用」を押してください。').pack(anchor='w',padx=12)
        warnings=p.get('warnings',[])
        if warnings:
            warning_text=ScrolledText(pop,height=3,wrap='word',foreground='#965400');warning_text.pack(fill='x',padx=12,pady=6)
            warning_text.insert('1.0','\n'.join(warnings));warning_text.configure(state='disabled')
        body=self.app.table(pop,('group','title','file','before','after'),('グループ','曲名','譜面ファイル','変更前','変更後'),(150,220,160,180,180),9)
        self.horizontal_scroll(body)
        choices=[]
        if p.get('field')=='DIFFICULTY':
            ttk.Label(footer,text='変更後をダブルクリックで編集。空欄は変更しません。').pack(side='left')
            for item in p['changes']:
                path=Path(item['path'])
                choices.append([body.insert('','end',values=(path.parent.parent.name,path.parent.name,path.name,label+' '+(raw or '空欄'),backend.DDR_LABELS.get(new,new)))
                                for label,a,b,raw,new in item['options']])
            def choose(event):
                iid=body.identify_row(event.y)
                if not iid:return
                menu=tk.Menu(pop,tearoff=False)
                for value in (*backend.SAVE_LEVEL,''):
                    menu.add_command(label=value or '変更しない',command=lambda v=value:body.set(iid,'after',v))
                menu.tk_popup(event.x_root,event.y_root)
            body.bind('<Double-1>',choose)
        for i in ([] if choices else p.get('changes',p.get('moves',[]))):
            path=Path(i.get('path',i.get('source','')));directory=path.parent if 'path' in i else path
            row=next((r for r in self.rows if Path(r['Dir'])==directory),{})
            group=i.get('group',row.get('Group',directory.parent.name));title=i.get('title',row.get('Title',directory.name))
            values=(group,title,path.name,i.get('old_value') or '（未設定）',i.get('value') or '（指定を削除）') if 'field' in i else (group,title,'（フォルダ全体）','選曲画面に表示','退避')
            body.insert('','end',values=values)
        self.fit_columns(body)
        def apply():
            if self.app.busy:return
            def done(path):pop.destroy();self.after_edit(p.get('directories'))
            plan=p
            if choices:
                try:plan=backend.finish_levels(p,[[backend.SAVE_LEVEL.get(body.set(i,'after'),'') for i in group] for group in choices])
                except ValueError as e:messagebox.showerror('難易度',str(e),parent=pop);return
                if not plan['changes']:messagebox.showinfo('難易度','変更後の難易度を選択してください。',parent=pop);return
            self.app.work(lambda:backend.apply(plan),done)
        ttk.Button(footer,text='変更を適用',style='Accent.TButton',command=apply).pack(side='right')
        ttk.Button(footer,text='閉じる',command=lambda:None if self.app.busy else pop.destroy()).pack(side='right',padx=8)

    def edit(self,f,field,value):
        if self.app.busy:return
        if field=='GENRE' and value==NO_GENRE:value=''
        try:rows=self.selected(f)
        except ValueError as ex:messagebox.showerror('対象曲',str(ex),parent=self.app.window);return
        root=self.app.path.get()
        if field=='DIFFICULTY':
            self.app.work(lambda:backend.level_plan(root,rows),self.review)
            return
        self.app.work(lambda:backend.plan_edit(root,rows,field,value),self.review)
    def apply_decisions(self,f):
        if self.app.busy:return
        try:rows=self.selected(f)
        except ValueError as ex:messagebox.showerror('対象曲',str(ex),parent=self.app.window);return
        root=self.app.path.get()
        candidates=[(row,self.candidate(row)) for row in rows]
        def plan():
            changes=[];dirs=[]
            for row,candidate in candidates:
                if not candidate:raise ValueError('選択中の判定基準ではジャンル候補がない曲が含まれています。チェック対象を見直すか、ジャンル名を直接入力して設定してください。')
                p=backend.plan_edit(root,[row],'GENRE',candidate['Genre']);changes+=p['changes'];dirs+=p['directories']
            warnings=['要確認：'+row.get('Title','')+' / '+str(candidate.get('Source','')) for row,candidate in candidates if not candidate.get('Confident',True)]
            return dict(kind='edit',root=str(Path(root).resolve()),field='GENRE',changes=changes,directories=dirs,warnings=warnings)
        self.app.work(plan,self.review)
    def quarantine(self,f):
        if self.app.busy:return
        try:rows=self.selected(f)
        except ValueError as ex:messagebox.showerror('対象曲',str(ex),parent=self.app.window);return
        root=self.app.path.get();self.app.work(lambda:backend.plan_quarantine(root,rows),self.review)
    def edit_popup(self,f):
        pop=tk.Toplevel(self.app.window);pop.title('チェック曲の一括編集');attach(self.app,pop);pop.geometry('570x190')
        field=tk.StringVar(value='GENRE');value=tk.StringVar()
        ttk.Label(pop,text='現在表示中でチェックが付いているすべての曲に同じ値を設定します（フォルダ名は変更されません）。').pack(pady=12)
        ttk.Combobox(pop,textvariable=field,values=['GENRE','TITLE','ARTIST'],state='readonly').pack()
        ttk.Entry(pop,textvariable=value,width=52).pack(pady=10)
        ttk.Button(pop,text='変更案を確認',command=lambda:self.edit(f,field.get(),value.get())).pack()
    def preset(self,f):
        value=f['value'].get().strip()
        if not value:return
        if any(c in value for c in ';\r\n\x00') or '//' in value:
            messagebox.showerror('プリセット','制御文字・セミコロン・//は使用できません。',parent=self.app.window);return
        path=Path(self.app.path.get())/'Save/SongManager/custom-genres.json';path.parent.mkdir(parents=True,exist_ok=True)
        presets=json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else []
        if value not in presets:presets.append(value)
        backend.replace(path,(json.dumps(presets,ensure_ascii=False,indent=2)+'\n').encode());f['custom_presets']=presets;self.change_genre_policy(f);self.status.set('プリセットを保存しました。曲データは変更していません。')
    def details(self,f):
        if self.app.busy:return
        ident=f['tree'].focus()
        if ident:
            from song_details import open_details
            return open_details(self.app,self.byid[ident],library=self)
    def open_folder(self,row,parent=None):
        try:
            folder=backend.validate_song(self.app.path.get(),row['Dir'])
            os.startfile(str(folder))
        except (ValueError,OSError) as ex:
            messagebox.showerror('フォルダを開く',str(ex),parent=parent or self.app.window)

    def context_menu(self,event,f):
        tree=f['tree'];ident=tree.identify_row(event.y)
        if not ident:return
        tree.focus(ident);tree.selection_set(ident)
        row=self.byid[ident]
        previous=f.get('context_menu')
        if previous:previous.destroy()
        menu=tk.Menu(tree,tearoff=False)
        f['context_menu']=menu
        menu.add_command(label='フォルダを開く',command=lambda:self.open_folder(row))
        menu.add_command(label='曲の詳細',command=lambda:self.details(f))
        menu.add_command(label='楽曲アップデートで修復を確認…',command=lambda:self.download_repair(row),state='normal'if self.can_download(row)else'disabled')
        try:menu.tk_popup(event.x_root,event.y_root)
        finally:
            menu.grab_release()
    def can_download(self,row):return bool(re.match(r'^\d+(?:\.\d+)?\s*-\s*DDR\b',row.get('Group',''),re.I))
    def download_repair(self,row):
        if self.app.busy or not self.can_download(row):return
        self.app.song_updates.repair_song(row)
    def restore(self):
        if self.app.busy:return
        choices=backend.backups(self.app.path.get())
        pop=tk.Toplevel(self.app.window);pop.title('曲管理の復元');pop.geometry('720x330');attach(self.app,pop)
        box=tk.Listbox(pop,width=90);box.pack(fill='both',expand=True,padx=12,pady=12)
        for folder,p in choices:box.insert('end',folder.name+' / '+p['kind']+' / '+p.get('field','曲退避'))
        def apply():
            selected=box.curselection()
            if selected:
                folder=choices[selected[0]][0];self.app.work(lambda:backend.restore(folder),lambda _:(pop.destroy(),self.after_edit()))
        ttk.Button(pop,text='選択した処理を復元',command=apply).pack(pady=8)
