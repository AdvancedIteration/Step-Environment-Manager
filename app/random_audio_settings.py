"""Manage active random-audio links without reverting later song updates."""
import json
import re
import shutil
import uuid
from pathlib import Path
from operation_lock import exclusive


def links(root):
    from random_audio_manager import history
    found=[]
    for receipt in history(root).glob('*/applied'):
        try:
            record=json.loads((receipt.parent/'record.json').read_text(encoding='utf-8'))
            target=Path(record['sim']).resolve().parent
            if not (target/'Random/selection.tsv').is_file():continue
            found.append(dict(backup=receipt.parent,record=record,target=target,source=Path(record['source']).resolve()))
        except (OSError,ValueError,KeyError,TypeError):continue
    return found


def annotate(root,rows):
    active=links(root)
    for row in rows:
        row.pop('random_link',None)
        if not active or not row.get('Dir'):continue
        path=Path(row['Dir']).resolve()
        for link in active:
            if path in (link['target'],link['source']):
                row['random_link']=link
                break


def selected_link(root,rows):
    if any(not r.get('Dir') for r in rows):return None
    paths={Path(r['Dir']).resolve() for r in rows}
    matches=[link for link in links(root) if paths and paths <= {link['target'],link['source']}]
    return matches[0] if len(matches)==1 else None


def rules_bytes(rules):
    allowed={'*',*('Difficulty_'+v for v in ('Beginner','Easy','Medium','Hard','Challenge'))}
    seen=set()
    for tier,mode,x,y in rules:
        if tier not in allowed or tier in seen or mode not in ('weight','alternate','original','other') or type(x)!=int or type(y)!=int or not (0<=x<=1000 and 0<=y<=1000 and x+y):
            raise ValueError('抽選の重み（比率）に有効な数値を入力してください。')
        seen.add(tier)
    if '*' not in seen:raise ValueError('基本ルールを指定してください。')
    return ('\n'.join('\t'.join(map(str,r)) for r in rules)+'\n').encode('ascii')


@exclusive('Content')
def change(root,link,rules=None,reveal=False,expected=None):
    from random_audio_manager import history,refresh_song_cache
    from material_transaction import stopped,replace
    from library_backend import validate_song,decode
    from games import game_path
    stopped()
    current=next((x for x in links(root) if x['backup']==link['backup']),None)
    if not current:raise ValueError('ランダム音源設定が変更されています。開き直してください。')
    link=current;record=link['record'];target=validate_song(root,link['target']);folder=target/'Random'
    if folder.resolve()!=folder or Path(record['sim']).resolve().parent!=target:raise ValueError('復元先を確認できません。')
    rulefile=folder/'selection.tsv'
    if expected is not None and rulefile.read_bytes()!=expected:raise ValueError('ランダム音源設定が変更されています。開き直してください。')
    changes={}
    returning=None
    if rules is not None:
        changes[rulefile]=rules_bytes(rules)
    else:
        sim=Path(record['sim']);text,enc=decode(sim.read_bytes())
        text=re.sub(r'(?im)^[ \t]*#PREVIEW\s*:\s*Random/(?:original\.ogg|preview\.wav)\s*;[ \t]*(?:\r?\n)?','',text)
        header=re.split(r'(?i)#NOTEDATA\s*:',text,maxsplit=1)[0]
        music=re.search(r'(?i)#MUSIC\s*:\s*([^;]+);',header)
        if not music:raise ValueError('ランダム音源更新のMUSIC参照がありません。')
        audio=(target/music[1].strip()).resolve()
        if audio.parent!=target or audio.suffix.lower()!='.ogg':raise ValueError('曲フォルダ直下の .ogg 音源ファイルのみ対応しています。')
        changes[sim]=text.encode(enc);changes[audio]=(folder/'original.ogg').read_bytes()
        if reveal and record['mode']=='retire':
            from optional_songs import song_roots
            destination=link['source']
            if not any(destination.is_relative_to(p) and len(destination.relative_to(p).parts)==2 for p in song_roots(root)):raise ValueError('復元先を確認できません。')
            retired=link['backup']/'retired'
            if destination.exists() or not retired.is_dir():raise ValueError('退避曲の復元先を確認できません。')
            returning=(retired,destination)
        if reveal and record['mode']=='hide':
            prefs=game_path(root,'Save/Preferences.ini');text,enc=decode(prefs.read_bytes())
            match=re.search(r'(?im)^(DisabledSongs=)([^\r\n]*)',text)
            if not match:raise ValueError('非表示設定を復元できません。')
            norm=lambda s:s.replace('\\','/').strip('/').casefold()
            keys=[k for k in match[2].split(';') if norm(k)!=norm(record['virtual'])]
            changes[prefs]=(text[:match.start(2)]+';'.join(keys)+text[match.end(2):]).encode(enc)
    backup=history(root)/('change-'+uuid.uuid4().hex);backup.mkdir(parents=True)
    before={p:p.read_bytes() for p in changes}
    for i,(p,data) in enumerate(before.items()):(backup/str(i)).write_bytes(data)
    (backup/'changes.json').write_text(json.dumps([str(p) for p in changes],ensure_ascii=False),encoding='utf-8')
    written=[];moved=False;returned=False;cancelled=False
    try:
        for p,data in changes.items():
            if p.read_bytes()!=before[p]:raise ValueError('確認後に曲データまたは設定が変更されました。もう一度変更案を作成してください。')
            replace(p,data);written.append(p)
        if rules is None:
            shutil.move(str(folder),str(backup/'Random'));moved=True
            if returning:shutil.move(str(returning[0]),str(returning[1]));returned=True
        refresh_song_cache(root,target)
        if returned:refresh_song_cache(root,returning[1])
        if rules is None:
            (link['backup']/'applied').rename(link['backup']/'cancelled');cancelled=True
        (backup/'complete').touch()
    except BaseException:
        if cancelled:(link['backup']/'cancelled').rename(link['backup']/'applied')
        if returned:shutil.move(str(returning[1]),str(returning[0]))
        if moved:shutil.move(str(backup/'Random'),str(folder))
        for p in reversed(written):replace(p,before[p])
        raise
    return backup


def dialog(page,link):
    import tkinter as tk
    from tkinter import ttk
    from setup_windows import attach,center_on_workarea
    import setup_messages as messages
    app=page.app;root=Path(app.path.get()).resolve()
    win=attach(app,tk.Toplevel(app.window));win.title('ランダム音源');win.geometry('1000x600')
    modes={'確率':'weight','交互':'alternate','元音源':'original','別音源':'other'};reverse={v:k for k,v in modes.items()}
    expected=(link['target']/'Random/selection.tsv').read_bytes()
    saved={r[0]:r[1:] for line in expected.decode('ascii').splitlines() if (r:=line.split('\t')) and len(r)==4}
    for path in (link['target'],link['source']):ttk.Label(win,text=path.parent.name+' / '+path.name).pack(anchor='w',padx=12,pady=5)
    controls={}
    for tier in ('*','Difficulty_Beginner','Difficulty_Easy','Difficulty_Medium','Difficulty_Hard','Difficulty_Challenge'):
        line=ttk.Frame(win);line.pack(fill='x',padx=12,pady=3)
        data=saved.get(tier,('', '1','1'));mode=tk.StringVar(win,value=reverse.get(data[0],''));x=tk.StringVar(win,value=data[1]);y=tk.StringVar(win,value=data[2]);controls[tier]=(mode,x,y)
        ttk.Label(line,text='基本ルール' if tier=='*' else tier.removeprefix('Difficulty_'),width=15).pack(side='left')
        ttk.Combobox(line,textvariable=mode,values=list(modes) if tier=='*' else ['',*modes],state='readonly',width=12).pack(side='left')
        for caption,value in (('元音源の重み',x),('別音源の重み',y)):
            ttk.Label(line,text=caption).pack(side='left',padx=6);ttk.Spinbox(line,from_=0,to=1000,textvariable=value,width=5).pack(side='left')
    reveal=tk.BooleanVar(win,value=True)
    if link['record']['mode']!='keep':ttk.Checkbutton(win,text='元の曲も選曲できる状態に戻す',variable=reveal).pack(anchor='w',padx=12,pady=8)
    def run(cancel=False):
        if app.busy:return
        try:
            rules=None if cancel else [(tier,modes[m.get()],int(x.get()),int(y.get())) for tier,(m,x,y) in controls.items() if m.get()]
            if rules is not None:rules_bytes(rules)
            title='ランダム化を解除' if cancel else '設定を保存'
            if not messages.askokcancel(title,'\n'.join(str(p) for p in (link['target'],link['source'])),parent=win):return
            restore_source=reveal.get() if cancel else False
            app.work(lambda:change(root,link,rules,restore_source,expected),lambda _:(win.destroy(),page.after_edit([link['target'],link['source']])))
        except (ValueError,KeyError) as error:messages.showerror('ランダム音源',str(error),parent=win)
    bar=ttk.Frame(win);bar.pack(side='bottom',fill='x',padx=12,pady=12)
    ttk.Button(bar,text='ランダム化を解除',command=lambda:run(True)).pack(side='left')
    ttk.Button(bar,text='設定を保存',command=run).pack(side='right')
    win.after_idle(lambda:center_on_workarea(win,1000,600) if win.winfo_exists() else None)
    return win
