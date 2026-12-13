"""Theme-defined announcer versions, scene presence and reviewed folder mapping."""
import json
import re
import tempfile
from pathlib import Path
from games import describe
from theme_profile import location
from material_transaction import digest, snapshot

EXTENSIONS={'.wav','.ogg','.mp3'}

def definition(root):
    path=location(root).parent/'announcers.json'
    if not path.is_file():return None
    data=json.loads(path.read_text(encoding='utf-8'))
    if data.get('schema_version')!=1:raise ValueError('Unsupported announcer definition')
    for version in data['versions']:
        for name in [version['name'],*version['aliases'],*version['required']]:
            if not isinstance(name,str) or not name or any(c in name for c in ('..','/','\\','\0','\n','\r')):
                raise ValueError('Unsafe announcer definition')
    return data

def normalize(name):
    return re.sub(r'[\s_-]','',name.casefold())

def available(root):
    bases=[Path(root)]
    try:bases.extend(Path(p) for p in describe(root)['additional'])
    except ValueError:pass
    # Keep the virtual folder name used by the engine, even for linked packs.
    folders={}
    for base in bases:
        for folder in (base/'Announcers').glob('*'):
            if folder.is_dir() and not any(ord(c)<32 for c in folder.name):
                folders.setdefault((folder.resolve(),folder.name.casefold()),folder.absolute())
    return list(folders.values())

def candidates(root,data):
    folders=available(root)
    return {v['name']:[p for p in folders if normalize(p.name) in {normalize(n) for n in v['aliases']}] for v in data['versions']}

def mapping_path(root):
    return location(root).parent/'announcer-map.lua'

def choose(root,data,choices=None):
    groups=candidates(root,data);selected={};blocked=[]
    for version in data['versions']:
        name=version['name'];options=groups[name]
        requested=(choices or {}).get(name)
        if choices is None and mapping_path(root).is_file():
            for key,folder in re.findall(r'\[("(?:[^"\\]|\\.)*")\] = ("(?:[^"\\]|\\.)*")',mapping_path(root).read_text(encoding='utf-8')):
                if json.loads(key)==name:
                    matches=[p for p in options if p.name==json.loads(folder)]
                    if len(matches)==1:requested=str(matches[0])
        if requested:
            chosen=next((p for p in options if p==Path(requested)),None)
            if chosen is None:
                chosen=next((p for p in options if p.name.casefold()==Path(requested).name.casefold() and p.resolve()==Path(requested).resolve()),None)
            if chosen is None:raise ValueError('Announcer selection changed; check again')
        else:
            chosen=options[0] if len(options)==1 else None
        if chosen and sum(p.name.casefold()==chosen.name.casefold() for p in options)>1:
            blocked.append(dict(path=name,reason='同名の音声フォルダが複数の参照先にあります。本体の参照先を整理してから確認してください。'))
        elif chosen:selected[name]=chosen
        else:blocked.append(dict(path=name,reason='使用するフォルダを選択してください。' if options else 'このバージョンの音声フォルダがありません。'))
    return selected,blocked

def inspect(root,data):
    selected,blocked=choose(root,data);issues=[];counts=dict(matched=0,missing=0,different=0,unreadable=0)
    for version in data['versions']:
        folder=selected.get(version['name'])
        for scene in version['required']:
            sounds=[p for p in (folder/scene).glob('*') if p.is_file() and p.suffix.lower() in EXTENSIONS] if folder else []
            state='matched' if sounds else 'missing'
            counts[state]+=1
            if state!='matched':issues.append(dict(path=version['name']+'/'+scene,state=state))
    state='unreadable' if counts['unreadable'] else 'missing' if counts['missing'] else 'matched'
    pending=state=='matched' and (not mapping_path(root).is_file() or mapping_path(root).read_bytes()!=lua_map(selected))
    label={'unreadable':'確認できない音声あり','missing':'一部不足' if selected else '未導入','matched':'配置確認済み'}[state]
    if pending:state='different';label='導入済み・使用先設定待ち'
    return dict(state=state,label=label,
                counts=counts,total=sum(counts.values()),issues=issues,reference_id='Announcer versions / scenes',
                validation_note='必要な用途フォルダ内にWAV・OGG・MP3があるか確認します。ファイル名と内容ハッシュは判定に使用しません。再生はゲームで確認してください。',
                presence=True,folders={k:str(v) for k,v in selected.items()},blocked=blocked)

def lua_map(selected):
    # JSON string quoting is compatible with Lua for the supported folder names.
    def quote(value):
        return '"'+value.replace('\\','\\\\').replace('"','\\"')+'"'
    return ('return {\n'+''.join('  ['+quote(k)+'] = '+quote(v.name)+',\n' for k,v in selected.items())+'}\n').encode('utf-8')

def plan(root,choices=None):
    data=definition(root)
    if data is None:raise ValueError('Announcer definition not found')
    selected,blocked=choose(root,data,choices)
    stage=Path(tempfile.mkdtemp(prefix='announcer-map-'))
    (stage/'announcer-selection.json').write_text(json.dumps({k:str(v) for k,v in selected.items()}),encoding='utf-8')
    (stage/'announcer-map.lua').write_bytes(lua_map(selected))
    return replan(root,stage)

def replan(root,stage):
    stage=Path(stage);choices=json.loads((stage/'announcer-selection.json').read_text(encoding='utf-8'))
    selected,blocked=choose(root,definition(root),choices)
    expected=lua_map(selected)
    if (stage/'announcer-map.lua').read_bytes()!=expected:raise ValueError('Announcer mapping changed')
    target=mapping_path(root);relative='Appearance/Themes/'+target.parent.parent.name+'/'+target.parent.name+'/announcer-map.lua'
    before=snapshot(target)
    changes=[] if before==expected else [dict(path=relative,before=digest(before) if before is not None else None,after=digest(expected))]
    from material_transaction import resolve
    staged=resolve(stage,relative);staged.parent.mkdir(parents=True,exist_ok=True);staged.write_bytes(expected)
    return dict(root=str(Path(root).resolve()),source=str(stage.resolve()),key='announcer-local',changes=changes,blocked=blocked)


def select_folders(app,parent):
    import tkinter as tk
    from tkinter import ttk
    from setup_windows import attach
    data=definition(app.path.get())
    if data is None:return {}
    groups=candidates(app.path.get(),data);selected,_=choose(app.path.get(),data)
    window=attach(app,tk.Toplevel(parent));window.title('Announcerの使用先');window.geometry('660x300')
    frame=ttk.Frame(window,padding=14);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='各バージョンで使用するフォルダを選択してください。音声ファイルは変更しません。',wraplength=600).pack(anchor='w',pady=(0,10))
    fields={}
    for version in data['versions']:
        name=version['name'];options=groups[name]
        row=ttk.Frame(frame);row.pack(fill='x',pady=4)
        ttk.Label(row,text=name,width=18).pack(side='left')
        if options:
            var=tk.StringVar(value=str(selected[name]) if name in selected else str(options[0]))
            ttk.Combobox(row,textvariable=var,values=[str(p) for p in options],state='readonly',width=48).pack(side='left',fill='x',expand=True)
            fields[name]=var
        else:ttk.Label(row,text='未導入').pack(side='left')
    result=[None]
    def accept():
        result[0]={name:var.get() for name,var in fields.items()}
        window.destroy()
    bar=ttk.Frame(frame);bar.pack(side='bottom',fill='x')
    ttk.Button(bar,text='続ける',command=accept).pack(side='right')
    ttk.Button(bar,text='キャンセル',command=window.destroy).pack(side='right',padx=8)
    parent.wait_window(window)
    return result[0]
