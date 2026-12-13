"""Shared song details: readable charts, safe local links and reviewed GENRE edits."""
from pathlib import Path
import json,re,os,subprocess,threading,queue
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText
from games import HERE,mounts
import library_backend as backend
import setup_messages as msg
from setup_windows import attach,center_on_workarea
from setup_i18n import ui_font,translate

DIFFICULTIES=(('BEGINNER','beginner','#def9ff'),('BASIC','easy','#fffbd6'),('DIFFICULT','medium','#ffe3f5'),('EXPERT','hard','#e4f8e8'),('CHALLENGE','challenge','#eee2ff'))

def tag(text,name):
    m=re.search(r'(?im)^\s*#'+re.escape(name)+r'\s*:([^;]*);',text)
    return m[1].strip()if m else''

def read_local(root,folder):
    folder=Path(folder).resolve()
    if not any(folder!=base and folder.is_relative_to(base)for base in mounts(root,'Songs')):raise ValueError('このゲームが参照しているSongsフォルダ内の曲フォルダを選択してください。')
    files=sorted(folder.glob('*.ssc'))or sorted(folder.glob('*.sm'))or sorted(folder.glob('*.dwi'))
    row=dict(Dir=str(folder),Group=folder.parent.name,FolderName=folder.name,Title=folder.name,Artist='',Genre='',Charts=None,Issues=None)
    if not files:return row
    sim=files[0];text,_=backend.decode(sim.read_bytes());row.update(SimPath=str(sim),Title=tag(text,'TITLE')or folder.name,Subtitle=tag(text,'SUBTITLE'),TitleTranslit=tag(text,'TITLETRANSLIT'),Artist=tag(text,'ARTIST'),Genre=tag(text,'GENRE'),DisplayBpm=tag(text,'DISPLAYBPM'))
    if not row['DisplayBpm']:
        bpms=[float(v)for v in re.findall(r'(?:^|,)\s*[-\d.]+\s*=\s*([\d.]+)',tag(text,'BPMS'))]
        if bpms:row['DisplayBpm']=format(min(bpms),'g')+(' - '+format(max(bpms),'g')if min(bpms)!=max(bpms)else'')
    charts=[]
    if sim.suffix.lower()=='.sm':
        for m in re.finditer(r'#NOTES:\s*([^:]+):[^:]*:\s*([^:]+):\s*([^:]+):[^:]*:([^;]*);',text,re.I):
            charts.append(dict(Style=m[1].strip(),Difficulty=m[2].strip(),Meter=m[3].strip(),HasSteps=bool(re.search('[124]',re.sub(r'//[^\n]*','',m[4])))))
    elif sim.suffix.lower()=='.ssc':
        for block in re.split(r'(?i)#NOTEDATA\s*:',text)[1:]:charts.append(dict(Style=tag(block,'STEPSTYPE'),Difficulty=tag(block,'DIFFICULTY'),Meter=tag(block,'METER'),HasSteps=bool(re.search('[124]',tag(block,'NOTES')))))
    row['Charts']=charts if sim.suffix.lower()!='.dwi'else None
    return row

def artwork(row,multiple=False):
    if not row.get('Dir'):return []if multiple else None
    folder=Path(row['Dir']).resolve();text=''
    try:
        if row.get('SimPath'):text,_=backend.decode(Path(row['SimPath']).read_bytes())
    except(OSError,UnicodeError):pass
    candidates=[]
    for key in('JACKET','CDIMAGE'): 
        value=tag(text,key)
        if value:candidates.append(folder/value)
    candidates+=sorted(p for p in folder.glob('*')if p.is_file()and'jacket'in p.stem.casefold())
    banner=tag(text,'BANNER')
    if banner:candidates.append(folder/banner)
    candidates+=sorted(p for p in folder.glob('*')if p.is_file()and'banner'in p.stem.casefold())
    found=list(dict.fromkeys(p for p in candidates if p.suffix.lower()in('.png','.jpg','.jpeg','.bmp','.gif','.webp')and p.is_file()and p.resolve().is_relative_to(folder)))
    return found if multiple else next(iter(found),None)

def chart_values(row,style,difficulty):
    if row.get('Charts')is None:return '未取得'
    values=[str(c.get('Meter','?'))+('（空）'if not c.get('HasSteps',True)else'')for c in row['Charts']if c.get('Style','').casefold()==style and c.get('Difficulty','').casefold()==difficulty]
    return ' / '.join(dict.fromkeys('Lv '+v for v in values))if values else'—'

def ziv_url(remote):
    value=remote.get('id')if remote else None
    return 'https://zenius-i-vanisher.com/v5.2/viewsimfile.php?simfileid='+str(int(value))if str(value).isdecimal()and int(value)>0 else None

def thumbnail(source,target,cancel=None,owner=None):
    if cancel and cancel.is_set():return None
    child=subprocess.Popen(['powershell.exe','-NoProfile','-ExecutionPolicy','RemoteSigned','-File',str(HERE/'image-thumbnail.ps1'),'-Source',str(source),'-Output',str(target),'-Size','172'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
    if owner is not None:owner['process']=child
    try:
        if cancel and cancel.is_set():child.terminate()
        child.communicate(timeout=15)
    except subprocess.TimeoutExpired:child.terminate();child.communicate();return None
    return target if child.returncode==0 and target.exists()and not(cancel and cancel.is_set())else None

def open_details(app,row,library=None,remote=None,on_map=None):
    if app.busy:return
    root=app.path.get();folder=Path(row['Dir']).resolve()if row.get('Dir')else None
    pop=attach(app,tk.Toplevel(app.window));pop.title('曲の詳細');pop.geometry('980x650');pop.minsize(800,580)
    style=ttk.Style(pop)
    style.configure('Song.TFrame',background='#f3f6f8');style.configure('SongCard.TFrame',background='white',borderwidth=0,relief='flat')
    style.configure('Song.TLabel',background='white',foreground='#263b49',font=ui_font(10));style.configure('SongTitle.TLabel',background='#f3f6f8',foreground='#243b4a',font=ui_font(17,'bold'))
    style.configure('SongSection.TLabel',background='#075477',foreground='white',padding=(10,5),font=ui_font(10,'bold'));style.configure('SongLink.TLabel',background='white',foreground='#087da4',font=ui_font(10,'underline'))
    outer=ttk.Frame(pop,style='Song.TFrame',padding=12);outer.pack(fill='both',expand=True)
    def raw_label(parent,value,**kw):
        widget=ttk.Label(parent,text='',**kw);widget.tk.call(widget._w,'configure','-text',str(value));return widget
    footer=ttk.Frame(outer,style='Song.TFrame');footer.pack(side='bottom',fill='x',pady=(8,0));status=tk.StringVar()
    ttk.Label(footer,textvariable=status,wraplength=740).pack(side='left');ttk.Button(footer,text='閉じる',command=lambda:None if app.busy else pop.destroy()).pack(side='right')
    if remote and on_map:
        ttk.Button(footer,text='対応先フォルダを指定…',command=lambda:on_map(pop)).pack(side='right',padx=8)
    tabs=ttk.Notebook(outer);tabs.pack(fill='both',expand=True)
    basic=ttk.Frame(tabs,padding=10,style='Song.TFrame');refs=ttk.Frame(tabs,padding=10);technical=ttk.Frame(tabs,padding=10)
    tabs.add(basic,text='基本情報');tabs.add(refs,text='参照・問題')
    card=ttk.Frame(basic,style='SongCard.TFrame');card.pack(fill='x')
    ttk.Label(card,text='楽曲情報',style='SongSection.TLabel').pack(fill='x')
    info=ttk.Frame(card,style='SongCard.TFrame',padding=8);info.pack(fill='x');info.columnconfigure(0,weight=1)
    grid=ttk.Frame(info,style='SongCard.TFrame');grid.grid(row=0,column=0,sticky='nsew');grid.columnconfigure(1,weight=1)
    cover=ttk.Label(info,text='画像未取得'if remote and not folder else'画像なし',anchor='center',style='Song.TLabel',width=24);cover.grid(row=0,column=1,sticky='nsew',padx=(12,0))
    def launch_path(path):
        try:
            if path and path.exists():os.startfile(str(path))
        except OSError as e:msg.showerror('ファイルを開く',str(e),parent=pop)
    def field(n,label,value=None,path=None,suffix=None):
        n*=2
        ttk.Label(grid,text=label,style='Song.TLabel',width=16).grid(row=n,column=0,sticky='w',padx=(0,10),pady=3)
        display=translate(value)if value in('未導入','未取得')else value
        if suffix:display=(display or'—')+' / '+suffix
        cell=ttk.Frame(grid,style='SongCard.TFrame');cell.grid(row=n,column=1,sticky='ew',pady=3)
        item=raw_label(cell,display or'—',style='SongLink.TLabel'if path and path.exists()else'Song.TLabel',wraplength=370,takefocus=bool(path),font=('Consolas',10)if label in('譜面ファイル','表示BPM')else ui_font(10));item.pack(anchor='w')
        ttk.Separator(grid).grid(row=n+1,column=0,columnspan=2,sticky='ew')
        if path and path.exists():
            msg.tooltip(item,('ファイルを開く'if path.is_file()else'エクスプローラーで開く')+'\n'+str(path))
            item.configure(cursor='hand2');item.bind('<Button-1>',lambda _:launch_path(path));item.bind('<Return>',lambda _:launch_path(path));item.bind('<space>',lambda _:launch_path(path))
        return item
    field(0,'グループ',row.get('Group')or(remote or{}).get('group',''),folder.parent if folder else None)
    field(1,'譜面ファイル',Path(row['SimPath']).name if row.get('SimPath')else'未導入',Path(row['SimPath'])if row.get('SimPath')else None)
    field(2,'曲名/アーティスト',row.get('Title'),folder,suffix=row.get('Artist'));field(3,'表示BPM',row.get('DisplayBpm')or'未取得')
    ttk.Label(grid,text='ジャンル',style='Song.TLabel').grid(row=8,column=0,sticky='w',pady=5)
    editor=ttk.Frame(grid,style='SongCard.TFrame');editor.grid(row=8,column=1,sticky='ew',pady=4)
    ttk.Separator(grid).grid(row=9,column=0,columnspan=2,sticky='ew')
    from library_ui import PRESETS,NO_GENRE
    presets=list(PRESETS)
    if library:
        gf=next((f for f in library.frames if f['kind']=='genre'),None)
        if gf:presets+=list(gf['values'].cget('values'))
    value=tk.StringVar(value=(row.get('Genre')or NO_GENRE)if folder else'未取得');box=ttk.Combobox(editor,textvariable=value,values=list(dict.fromkeys([NO_GENRE,*presets])),width=28);box.pack(side='left',fill='x',expand=True)
    editable=bool(folder and(next(folder.glob('*.sm'),None)or next(folder.glob('*.ssc'),None)))
    def draft():return ''if value.get()==NO_GENRE else value.get().strip()
    def genre_ready(*_):
        new=draft();ready=editable and new!=(row.get('Genre')or'')and not any(c in new for c in ';\r\n\x00')and'//'not in new and not app.busy
        save.configure(state='normal'if ready else'disabled',style='Accent.TButton'if ready else'TButton')
    def update_genre(new,backup):
        if not pop.winfo_exists():return
        row['Genre']=new
        if library:
            for r in library.rows:
                if r.get('Dir')and Path(r['Dir']).resolve()==folder:r['Genre']=new
            genres=['全ジャンル',NO_GENRE]+sorted({r['Genre']for r in library.rows if r.get('Genre')})
            for f in library.frames:f['genrebox'].configure(values=genres);library.render(f)
        status.set('ジャンルを保存しました（変更前のファイルをバックアップしました）。'if backup else'現在のファイルと一致しています。');genre_ready()
    def save_genre():
        if not editable or app.busy or save.instate(['disabled']):return
        new=draft()
        def review(p):
            if not pop.winfo_exists():return
            if not p['changes']:update_genre(new,None);return
            detail=row.get('Title','')+' / '+row.get('Group','')+'\n'+(row.get('Genre')or'未設定')+' → '+(new or'ジャンル無し')+'\n'+str(len(p['changes']))+'個のファイルを更新します（変更前のファイルはバックアップされます）。'
            if msg.askokcancel('ジャンル変更',detail,parent=pop):app.work(lambda:backend.apply(p),lambda backup:update_genre(new,backup))
        app.work(lambda:backend.plan_edit(root,[row],'GENRE',new),review)
    save=ttk.Button(editor,text='保存',command=save_genre,state='disabled');save.pack(side='left',padx=(6,0));value.trace_add('write',genre_ready);box.bind('<Return>',lambda _:save_genre());genre_ready()
    box.bind('<KeyRelease>',lambda _:genre_ready(),add='+')
    genre_timer=[None]
    def refresh_genre():
        if pop.winfo_exists():genre_ready();genre_timer[0]=pop.after(150,refresh_genre)
    genre_timer[0]=pop.after(150,refresh_genre)
    if not editable:box.configure(state='disabled')
    if not folder:status.set((remote or{}).get('status','未導入曲の配布元情報を表示しています。'))
    elif not editable:status.set('ジャンルの編集には .sm または .ssc 譜面ファイルが必要です。')
    if remote:
        link=ziv_url(remote);label=field(5,'配布元','Zenius -I- vanisher')
        if link:
            import webbrowser
            label.configure(style='SongLink.TLabel',cursor='hand2',takefocus=True);label.bind('<Button-1>',lambda _:webbrowser.open(link));label.bind('<Return>',lambda _:webbrowser.open(link))
            msg.tooltip(label,link)
        if not folder and link and hasattr(app,'song_updates'):
            ttk.Button(footer,text='この曲をダウンロード…',style='Accent.TButton',command=lambda:app.song_updates.download_detail(remote,pop)).pack(side='right',padx=8)
    matrix=ttk.Frame(basic,style='SongCard.TFrame');matrix.pack(fill='x',pady=(10,0))
    ttk.Label(matrix,text='難易度・レベル',style='SongSection.TLabel').grid(row=0,column=0,columnspan=3,sticky='ew')
    for column,title in((1,'SINGLE'),(2,'DOUBLE')):ttk.Label(matrix,text=title,style='Song.TLabel',anchor='center').grid(row=1,column=column,sticky='ew',pady=5);matrix.columnconfigure(column,weight=1)
    for index,(name,difficulty,color)in enumerate(DIFFICULTIES):
        n=2+index*2
        ttk.Label(matrix,text=name,background=color,foreground='#263b49',font=ui_font(10,'bold'),padding=(10,5),width=15).grid(row=n,column=0,sticky='nsew')
        for column,kind in((1,'dance-single'),(2,'dance-double')):ttk.Label(matrix,text=chart_values(row,kind,difficulty),anchor='center',style='Song.TLabel',font=('Consolas',12,'bold'),padding=3).grid(row=n,column=column,sticky='nsew')
        ttk.Separator(matrix).grid(row=n+1,column=0,columnspan=3,sticky='ew')
    note=ScrolledText(refs,wrap='word',height=10);note.pack(fill='both',expand=True)
    lines=[]
    if remote:
        lines+=['配布元の状態：'+remote.get('status',''),'配置先グループ：'+remote.get('group',''),'ローカル対応先：'+(remote.get('folder')or'未導入')]
        if remote.get('update_reason'):lines+=['更新理由：'+remote['update_reason'],'配布元日時：'+remote.get('update_remote',''),'比較基準：'+remote.get('update_basis','')]
    if row.get('Issues')is None:lines.append('参照不備の検査結果を表示するには、「楽曲・コース管理」タブで曲をスキャンしてください。')
    else:lines+=['\n'.join(str(x[0])+'：'+str(x[1])for x in map(backend.classify_issue,row['Issues']))or'スキャンで参照不備は検出されていません。']
    if library:
        candidate=library.candidate(row)
        if candidate:lines+=['ジャンル候補：'+candidate.get('Genre',''),'判定根拠：'+candidate.get('Source','')]
        duplicate=row.get('duplicate')
        if duplicate:lines+=['重複比較：'+duplicate['classification'],str(duplicate.get('records',0))+'件の記録'+(' / 残す候補'if duplicate.get('keep')else''),duplicate['notes']]
        if library.can_download(row):ttk.Button(refs,text='楽曲アップデートで修復を確認…',command=lambda:library.download_repair(row)).pack(anchor='w',pady=6)
    note.insert('end','\n\n'.join(lines));note.configure(state='disabled')
    if folder and folder.is_dir():
        stage=ttk.Frame(tabs,padding=10);tabs.add(stage,text='DanceStage動画');stage_buttons=ttk.Frame(stage);stage_buttons.pack(side='bottom',fill='x');stage_body=ScrolledText(stage,wrap='word');stage_body.pack(fill='both',expand=True)
        from stage_movie_ui import attach_controls
        attach_controls(app,row,pop,stage_buttons,stage_body,lambda:[library.render(f)for f in library.frames]if library else None)
    tabs.add(technical,text='技術情報');data=ScrolledText(technical,wrap='word',font=('Consolas',10));data.pack(fill='both',expand=True);data.tk.call(data._w,'insert','end',json.dumps(row,ensure_ascii=False,indent=2,default=str));data.configure(state='disabled')
    sources=artwork(row,multiple=True);events=queue.Queue();cancel=threading.Event();timer=[None];owner={}
    if sources:
        from storage_policy import workspace
        target=workspace('cover-')/'cover.png';cover.configure(text='画像を読み込み中…')
        def convert():
            try:
                for source in sources:
                    if cancel.is_set():return
                    result=thumbnail(source,target,cancel,owner)
                    if result:events.put(result);return
                events.put(None)
            except Exception:events.put(None)
        threading.Thread(target=convert,daemon=True).start()
        def poll():
            if cancel.is_set()or not pop.winfo_exists():return
            try:
                result=events.get_nowait()
                if result:
                    image=tk.PhotoImage(file=str(result));pop._cover_image=image;cover.configure(image=image,text='')
                else:cover.configure(text='画像を表示できません')
            except queue.Empty:timer[0]=pop.after(75,poll)
        timer[0]=pop.after(75,poll)
    def destroyed(event):
        if event.widget==pop:
            cancel.set()
            if genre_timer[0]:
                try:pop.after_cancel(genre_timer[0])
                except tk.TclError:pass
            child=owner.get('process')
            if child and child.poll()is None:
                try:child.terminate()
                except OSError:pass
            if timer[0]:
                try:pop.after_cancel(timer[0])
                except tk.TclError:pass
    pop.bind('<Destroy>',destroyed,add='+')
    pop.after_idle(lambda:center_on_workarea(pop,980,650)if pop.winfo_exists()else None)
    return pop
