"""Offline ZIP inspection/import; opening an archive never changes game files."""
from pathlib import Path,PurePosixPath
import json
import shutil
import stat
import tempfile
import zipfile
from games import HERE,game_path,registry
from theme_target import describe
from content_transaction import plan

INSTALL_NAMES={'selection':'DDR SELECTION動画','sch':'SCH-NOTESKIN'}

def video_container(path):
    with Path(path).open('rb') as f:head=f.read(64)
    suffix=Path(path).suffix.lower()
    return ((suffix=='.avi' and head[:4]==b'RIFF' and head[8:12]==b'AVI ') or
            (suffix=='.mp4' and head[4:8]==b'ftyp') or
            (suffix in ('.mpg','.mpeg') and head[:3]==b'\x00\x00\x01') or
            (suffix=='.webm' and head[:4]==b'\x1a\x45\xdf\xa3'))

def safe_entries(z):
    result=[];seen=set();total=0
    for item in z.infolist():
        if item.is_dir():continue
        path=PurePosixPath(item.filename.replace('\\','/'))
        if path.is_absolute() or '..' in path.parts or ':' in str(path) or stat.S_ISLNK(item.external_attr>>16):raise ValueError(f'安全に展開できないファイルパスが含まれています：{item.filename}')
        from group_layout import valid_name
        for part in path.parts:valid_name(part)
        key=str(path).casefold()
        if key in seen:raise ValueError('ZIP内のパスが重複しています。')
        if item.flag_bits&1:raise ValueError('暗号化ZIPには対応していません。')
        total+=item.file_size
        if total>32*1024**3:raise ValueError('ZIPファイルの展開後の合計サイズが上限（32GB）を超えています。')
        seen.add(key);result.append((item,path))
    return result

def inspect(root):
    d=describe(root);theme=game_path(root,'Appearance/Themes/'+d['theme'])
    names=json.loads((HERE/'runtime/selection-videos.json').read_text(encoding='utf-8'))
    missing=[name for name in names if not (theme/'BGAnimations/ScreenGameplay background/DDRSe'/name).is_file()]
    skins=game_path(root,'Appearance/NoteSkins/dance')
    have=list(skins.glob('SCH-*/metrics.ini')) if skins.exists() else []
    stages=[Path(d['root'])/'DanceStages',Path(d['root'])/'DancingStages']+[Path(p)/'DanceStages' for p in d['additional']]
    chars=[Path(d['root'])/'Characters']+[Path(p)/'Characters' for p in d['additional']]
    from character_materials import inspect as inspect_characters
    return {'characters':inspect_characters(chars),'selection':{'missing':missing,'label':'不足 '+str(len(missing))+' / '+str(len(names))},
            'sch':{'missing':[] if have else ['SCH-NOTESKIN'],'label':'導入あり' if have else '不足'},
            'stage':{'missing':(['DanceStages'] if not any(p.is_dir() and any(p.iterdir()) for p in stages) else [])+(['Characters'] if not any(p.is_dir() and any(p.iterdir()) for p in chars) else [])}}

def prepare(root,archive,kind,compat=True):
    if kind not in ('selection','sch'):raise ValueError('ZIP導入の対象が不正です。')
    d=describe(root);base=game_path(root,'Appearance/Themes/'+d['theme'])/'BGAnimations/ScreenGameplay background/DDRSe' if kind=='selection' else game_path(root,'Appearance/NoteSkins')
    stage=__import__('storage_policy').workspace('manager-asset-');items=[]
    with zipfile.ZipFile(archive) as z:
        for item,path in safe_entries(z):
            if any(part.casefold() in ('--legacy','psd','__macosx') for part in path.parts):continue
            if kind=='selection':
                if path.suffix.lower() not in ('.avi','.mp4','.mpeg','.mpg','.webm'):continue
                relative=Path(path.name)
            else:
                parts=list(path.parts);idx=next((i for i,x in enumerate(parts) if x.lower()=='noteskins'),None)
                if idx is None or idx+1>=len(parts):continue
                relative=Path(*parts[idx+1:])
                if relative.suffix.lower() in ('.exe','.dll','.bat','.cmd','.ps1'):raise ValueError('ZIP内にNoteSkinと無関係な実行ファイルが含まれています。')
            source=stage/relative
            if source.exists():raise ValueError('同じ配置先になるファイルが複数含まれています。')
            source.parent.mkdir(parents=True,exist_ok=True)
            with z.open(item) as incoming,source.open('wb') as out:shutil.copyfileobj(incoming,out)
            if kind=='selection' and not video_container(source):raise ValueError('動画形式のヘッダーを確認できません：'+path.name)
            items.append((source,base/relative))
    if not items:raise ValueError('対応する素材がZIP内に見つかりません。SCH-NOTESKINは名前に「--Legacy」が付いていない通常のZIPを指定してください。')
    if kind=='sch' and compat:
        # Apply only the shipped, hash-allowlisted compatibility transforms.
        from material_local import rules,DATA
        from content_transaction import digest_file
        for relative,rule in rules(root,'sch').items():
            marker='Appearance/NoteSkins/'
            if not relative.startswith(marker):continue
            candidate=stage/relative[len(marker):]
            if candidate.is_file() and digest_file(candidate) in rule['before']:shutil.copyfile(DATA/rule['after'],candidate)
    p=plan(items,[base],INSTALL_NAMES[kind]);p['kind']=kind;p['archive']=str(Path(archive).resolve())
    p['affected_games']=[g['label'] for g in registry()['games'] if any(Path(c['path']).is_relative_to(Path(g['themes'] if kind=='selection' else g['noteskins'])) for c in p['changes'])]
    return p

def open_dialog(app,selected_key=None):
    import tkinter as tk
    from tkinter import ttk,filedialog
    from tkinter.scrolledtext import ScrolledText
    import webbrowser
    import stage_installation
    import setup_messages as msg
    from setup_windows import attach,center_on_workarea
    from content_transaction import apply,restore,BACKUPS
    root=app.path.get();window=tk.Toplevel(app.window);window.title('不足素材の導入');attach(app,window)
    window.geometry('760x430');window.minsize(640,360)
    body=ttk.Frame(window,padding=14);body.pack(fill='both',expand=True)
    footer=ttk.Frame(body);footer.pack(side='bottom',fill='x',pady=(12,0))
    controls=ttk.Frame(body);controls.pack(side='bottom',fill='x',pady=(10,0))
    tree=app.table(body,('asset','state'),('素材','状態'),(380,230),6)
    from theme_profile import compatible
    compat=compatible(root)and(not hasattr(app,'asset_mode')or app.asset_mode.get()!='素材の存在確認')
    check_patch = compat and (not hasattr(app, 'asset_mode') or app.asset_mode.get() == 'A3 AI互換性確認')
    from theme_profile import sources
    definitions=sources(root)
    labels={key:source['name']for key,source in definitions.items()if compat or source.get('installer')!='selection'or getattr(app,'asset_mode',None)and app.asset_mode.get()=='テーマ素材の確認'}
    if selected_key is not None:labels={key:name for key,name in labels.items()if key==selected_key}
    if not labels:
        window.destroy();msg.showinfo('素材の導入','このテーマには対象素材の配布元が定義されていません。',parent=app.window);return
    has_guide = any(key in ('stage', 'characters') and stage_installation.upstream(definitions[key]['url']) for key in labels)
    popup_height=(530 if has_guide else 290)+min(5,len(labels)-1)*28
    window.geometry(f'760x{popup_height}');window.minsize(640,360)
    tree.configure(height=min(6,len(labels)));tree.master.pack_configure(expand=False)
    detail=ScrolledText(body,wrap='word',height=5,font=('Yu Gothic UI',11),relief='flat',padx=8,pady=8)
    detail.pack(fill='both',expand=True,pady=(10,0))
    reports={}
    def selected():return tree.focus() or next(iter(labels))
    def show(_=None):
        key=selected();kind=definitions[key].get('installer');zip_button.configure(state='normal'if kind in ('selection','sch')and not app.busy else'disabled')
        undo_button.configure(state='normal'if kind in ('selection','sch')and not app.busy else'disabled')
        enciso = key in ('stage', 'characters') and stage_installation.upstream(definitions[key]['url'])
        source_button.pack_forget();stage_buttons.pack_forget();zip_button.pack_forget()
        if enciso:
            stage_buttons.pack(side='left')
        else:
            source_button.pack(side='left')
            zip_button.pack(side='left',padx=8)
        refresh_button.configure(text='状態を確認' if enciso else '再検査')
        character_report=reports.get('characters',{})
        character_issues=character_report.get('missing',[])+character_report.get('different',[])
        message={'selection':'配布元から動画のZIPファイルをダウンロードし、「ZIPを選択…」から導入してください。配置先や上書きされる内容を確認した上で適用できます。',
                    'sch':'SCH-NOTESKINは名前に「--Legacy」が付いていない通常のZIPを選択してください。ZIP内のフォルダ構成を自動判別し、ゲーム本体に合った場所へ導入します。',
                    'stage':'配布元から導入したあと、「再検査」を押して確認してください。この画面からのZIP直接導入は動画とNoteSkinに対応しています。',
                    'characters':'配布元から導入したあと、「再検査」を押して確認してください。この画面からのZIP直接導入は動画とNoteSkinに対応しています。'}.get(kind or key,'配布元の案内に従って導入したあと、「素材チェック」で再検査してください。')
        detail.configure(state='normal');detail.delete('1.0','end')
        if enciso:
            detail.insert('end', stage_installation.guide(reports.get('installation'), installer=True, compatibility=check_patch))
        else:
            detail.insert('end', message)
        if key=='characters' and character_issues:
            detail.insert('end', '\n\n'+'\n'.join(character_issues[:3]+(['…']if len(character_issues)>3 else [])))
        detail.configure(state='disabled')
    def render(report):
        if not window.winfo_exists():
            return
        reports.clear();reports.update(report);focus=selected();tree.delete(*tree.get_children())
        for key,label in labels.items():
            kind=definitions[key].get('installer')
            known=kind in ('selection','sch')or key in ('stage','characters')
            missing=report[kind]['missing']if kind in ('selection','sch')else[key]if key in ('stage','characters')and ('DanceStages'if key=='stage'else'Characters')in report['stage']['missing']else[]
            state=report['characters']['label']if key=='characters'else'不足 '+str(len(missing))+' / 18'if kind=='selection'and missing else'不足'if missing else'導入あり'if known else'素材チェックで確認'
            tree.insert('','end',iid=key,values=(label,state),tags=('missing',)if missing else ())
        tree.focus(focus);tree.selection_set(focus);show()
    def refresh():
        if app.busy:
            return
        if not (has_guide and check_patch):
            render(inspect(root))
            return
        def check():
            from material_check import inspect_materials
            report = inspect(root)
            stage = inspect_materials(root, only='stage').get('stage', {})
            report['installation'] = stage.get('installation')
            return report
        app.work(check, render)
    def choose(kind):
        if app.busy or kind not in ('selection','sch'):return
        archive=filedialog.askopenfilename(parent=window,filetypes=[('ZIP','*.zip')])
        if not archive:return
        def done(p):
            lines=[p['description'],f"変更 {len(p['changes'])} ファイル",'共有先：'+', '.join(p['affected_games'])]+[c['path']+('（上書き）' if c['before'] else '（追加）') for c in p['changes']]
            if msg.askokcancel('素材の配置内容', '\n'.join(lines),parent=window):app.work(lambda:apply(p),lambda backup:(msg.showinfo('配置完了',f'導入が完了しました。\nバックアップ先：{str(backup)}',parent=window),refresh(),app.preferences.reload()if hasattr(app,'preferences')else None))
        app.work(lambda:prepare(root,archive,kind,compat=compat),done)
    source_button=ttk.Button(controls,text='配布元を開く',command=lambda:webbrowser.open(definitions[selected()]['url']))
    stage_buttons=stage_installation.link_buttons(controls)
    zip_button=ttk.Button(controls,text='ZIPを選択…',command=lambda:choose(definitions[selected()].get('installer')))
    refresh_button=ttk.Button(controls,text='再検査',command=refresh);refresh_button.pack(side='right')
    def undo():
        if app.busy:return
        choices=[p for p in BACKUPS.glob('*/plan.json') if (p.parent/'complete').exists() and not (p.parent/'restored').exists() and json.loads(p.read_text(encoding='utf-8')).get('kind')==definitions[selected()].get('installer')]
        choices=[p for p in choices if any(str(Path(root).resolve()) in c['path'] or Path(c['path']).is_relative_to(game_path(root,'Appearance/Themes')) or Path(c['path']).is_relative_to(game_path(root,'Appearance/NoteSkins')) for c in json.loads(p.read_text(encoding='utf-8'))['changes'])]
        if not choices:return msg.showinfo('復元','元に戻せるバックアップが見つかりません。',parent=window)
        target=max(choices,key=lambda p:p.stat().st_mtime)
        if msg.askokcancel('復元',str(target.parent)+' を復元しますか？',parent=window):app.work(lambda:restore(target.parent),lambda _ :refresh())
    undo_button=ttk.Button(footer,text='選択素材の導入を復元',command=undo);undo_button.pack(side='left')
    ttk.Button(footer,text='閉じる',command=lambda:None if app.busy else window.destroy()).pack(side='right')
    tree.tag_configure('missing',foreground='#996000');tree.bind('<<TreeviewSelect>>',show)
    show()
    refresh()
    window.after_idle(lambda:center_on_workarea(window,760,popup_height))
    return window
