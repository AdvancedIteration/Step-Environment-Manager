from games import game_path, describe
"""Verified source -> reviewed file plan -> backup -> guarded apply/restore."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import uuid
from datetime import datetime
from material_check import REFERENCE,group_files,engine_version

BACKUPS=Path(__file__).parent/'backups/materials'
def digest(data):return hashlib.sha256(data).hexdigest()
def snapshot(path):
    try:return path.read_bytes()
    except FileNotFoundError:return None
def resolve(root,relative):
    p=PurePosixPath(relative)
    if p.is_absolute() or '..' in p.parts or ':' in str(p) or '\\' in str(p):raise ValueError('Unsafe path')
    return game_path(root,p.as_posix())
def stopped():
    processes=subprocess.check_output(['tasklist','/FO','CSV'],creationflags=subprocess.CREATE_NO_WINDOW).lower()
    if any(n in processes for n in (b'outfox.exe',b'itgmania.exe',b'stepmania.exe')):raise RuntimeError('ゲームを終了してから適用・復元してください。')
def plan(root,source,key):
    root=Path(root).resolve();source=Path(source).resolve()
    if key.endswith('-local'):
        from material_local import replan
        return replan(root,source,key)
    manifest=json.loads(REFERENCE.read_text(encoding='utf-8'))
    if key=='goldrush-config':
        names=[p.name for p in source.iterdir() if p.is_file()]
        if set(n for n in names if not n.lower().endswith('.ssc'))!={'randommusic.lua','goldrushbg.lua'} or sum(n.lower().endswith('.ssc') for n in names)!=1:raise ValueError('生成ファイルの構成が不正です。')
        entries=[dict(path=n,sha256=digest((source/n).read_bytes())) for n in sorted(names)]
    elif key in manifest['groups']:
        entries=group_files(root,key,manifest['groups'][key])
        if key=='sch':
            target_version=engine_version(root);source_version=engine_version(source)
            if (Path(describe(root)["exe"])).exists() and (not target_version or not source_version):raise ValueError('ゲームのバージョンを確認できません。')
            if target_version and source_version and target_version.split('.')[:2]!=source_version.split('.')[:2]:raise ValueError('導入元と適用先のOutFoxバージョンを揃えてください。')
    else:
        optional=json.loads(Path(__file__).with_name('runtime').joinpath('optional-songs.json').read_text(encoding='utf-8'))
        values=optional[key[:-6]]['theme'] if key.endswith('-theme') else optional[key]['files']
        entries=[dict(path=p,sha256=h) for p,h in values.items()]
    changes=[]
    for item in entries:
        incoming=resolve(source,item['path']).read_bytes()
        if digest(incoming)!=item['sha256']:raise ValueError(f'導入元のファイルが推奨構成と一致しません：{item['path']}')
        current=snapshot(resolve(root,item['path']))
        if current!=incoming:changes.append(dict(path=item['path'],before=digest(current) if current is not None else None,after=item['sha256']))
    return dict(root=str(root),source=str(source),key=key,changes=changes)
def replace(path,data):
    path=Path(path)
    before=path.read_bytes() if path.suffix.lower() in ('.sm','.ssc','.lua') and path.exists() else None
    manager=Path(__file__).resolve().parent
    if path.resolve().parent==manager and path.suffix in ('.json','.ini') and path.exists():
        old=path.read_bytes()
        if old!=data:
            folder=manager/'backups/manager-settings';folder.mkdir(parents=True,exist_ok=True)
            saved=folder/(path.name+'.'+digest(old))
            if not saved.exists():saved.write_bytes(old)
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_name('.b2l-'+uuid.uuid4().hex[:16])
    try:
        temp.write_bytes(data);os.replace(temp,path)
        from managed_edits import record
        record(path,before,data)
        from managed_updates import record_paths
        record_paths([path])
    finally:
        if temp.exists():temp.unlink()
def apply(reviewed,backups=BACKUPS):
    stopped()
    current=plan(reviewed['root'],reviewed['source'],reviewed['key'])
    if current!=reviewed:raise ValueError('変更案の作成後にファイルが変更されました。もう一度確認してください。')
    if not current['changes']:return None
    root=Path(current['root']);source=Path(current['source'])
    backup=Path(backups)/(datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]);backup.mkdir(parents=True)
    # Snapshot all originals before touching any target.
    for item in current['changes']:
        path=resolve(root,item['path']);original=snapshot(path)
        if (digest(original) if original is not None else None)!=item['before']:raise ValueError('適用対象のファイルが変更されました。もう一度確認してください。')
        if original is not None:
            target=resolve(backup/'before',item['path']);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(original)
    (backup/'transaction.json').write_bytes((json.dumps(current,ensure_ascii=False,indent=2)+'\n').encode())
    written=[]
    try:
        for item in current['changes']:
            path=resolve(root,item['path']);data=resolve(source,item['path']).read_bytes() if item['after'] is not None else None;original=snapshot(path)
            if (digest(data) if data is not None else None)!=item['after'] or (digest(original) if original is not None else None)!=item['before']:raise ValueError('適用直前に対象ファイルが変更されました。')
            if data is None:path.unlink()
            else:replace(path,data)
            written.append(item)
            after=snapshot(path)
            if (digest(after) if after is not None else None)!=item['after']:raise RuntimeError('適用後の照合に失敗しました。')
    except BaseException:
        for item in reversed(written):
            path=resolve(root,item['path'])
            now=snapshot(path)
            if (digest(now) if now is not None else None)==item['after']:
                if item['before'] is None:path.unlink()
                else:replace(path,resolve(backup/'before',item['path']).read_bytes())
        raise
    (backup/'complete').write_text('applied',encoding='ascii')
    return str(backup)
def latest(root,key,backups=BACKUPS):
    for folder in sorted(Path(backups).glob('*'),reverse=True):
        if not (folder/'complete').exists() or (folder/'restored').exists():continue
        info=json.loads((folder/'transaction.json').read_text(encoding='utf-8'))
        if info['root']==str(Path(root).resolve()) and info['key']==key:return folder
def restore(root,key,backups=BACKUPS):
    stopped();folder=latest(root,key,backups)
    if not folder:raise ValueError('この項目の復元可能なバックアップはありません。')
    info=json.loads((folder/'transaction.json').read_text(encoding='utf-8'));root=Path(root).resolve()
    # Validate every current file and backup before restoring anything.
    for item in info['changes']:
        data=snapshot(resolve(root,item['path']))
        if (digest(data) if data is not None else None)!=item['after']:raise ValueError(f'適用後にファイルが変更されているため、上書き復元は行いません：{item['path']}')
        if item['before'] is not None and digest(resolve(folder/'before',item['path']).read_bytes())!=item['before']:raise ValueError('バックアップファイルの照合に失敗しました。')
    done=[]
    try:
        for item in info['changes']:
            path=resolve(root,item['path']);data=snapshot(path)
            if (digest(data) if data is not None else None)!=item['after']:raise ValueError('復元直前に対象が変更されました。')
            if item['before'] is None:path.unlink()
            else:replace(path,resolve(folder/'before',item['path']).read_bytes())
            done.append((item,data))
    except BaseException:
        for item,data in reversed(done):
            path=resolve(root,item['path']);now=snapshot(path)
            if (digest(now) if now is not None else None)==item['before']:
                if data is None:path.unlink()
                else:replace(path,data)
        raise
    (folder/'restored').write_text('restored',encoding='ascii')
    return str(folder)
