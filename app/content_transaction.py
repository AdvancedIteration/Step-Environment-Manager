"""Reviewed streaming file transactions shared by archive imports and song updates."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import uuid
from games import HERE
from material_transaction import stopped
from operation_lock import exclusive
import disk_space

BACKUPS=HERE/'backups/content'

def digest_file(path):
    path=Path(path)
    if not path.exists():return None
    if not path.is_file():raise ValueError(f'配置先が通常のファイルではありません：{str(path)}')
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def plan(items,allowed,description=''):
    bases=list(dict.fromkeys(str(Path(p).resolve()) for p in allowed));changes=[];seen=set()
    for source,target in items:
        source,target=Path(source).resolve(),Path(target).resolve()
        if not any(target.is_relative_to(Path(p)) for p in bases):raise ValueError('許可されたフォルダ範囲外の配置先です。')
        key=str(target).casefold()
        if key in seen:raise ValueError('配置先が重複しています：'+str(target))
        seen.add(key);before,after=digest_file(target),digest_file(source)
        if not after:raise ValueError('配置元のファイルが見つかりません。')
        if before!=after:changes.append(dict(source=str(source),path=str(target),before=before,after=after,size=source.stat().st_size))
    return dict(schema_version=1,allowed=bases,description=description,changes=changes)

def validate(p):
    for c in p['changes']:
        target=Path(c['path']).resolve()
        if not any(target.is_relative_to(Path(b).resolve()) for b in p['allowed']):raise ValueError('確認後に配置先が許可範囲外へ変更されました。')
        if digest_file(target)!=c['before'] or digest_file(c['source'])!=c['after']:raise ValueError('確認後にファイルの内容が変更されました。もう一度変更案を作成してください。')

def copy_atomic(source,target,check_space=True):
    target=Path(target);target.parent.mkdir(parents=True,exist_ok=True);temp=target.with_name('.manager-'+uuid.uuid4().hex)
    if check_space:disk_space.require([(target,Path(source).stat().st_size)])
    try:shutil.copyfile(source,temp);os.replace(temp,target)
    finally:
        if temp.exists():temp.unlink()

@exclusive('Content')
def apply(p,progress=None):
    stopped();validate(p)
    if not p['changes']:return None
    # Account for backup + destination growth + the peak atomic-replacement
    # temporary file, merging all requests that share the same volume.
    volumes={};backup_size=0
    for c in p['changes']:
        parent=disk_space.existing(c['path']);key=os.stat(parent).st_dev
        entry=volumes.setdefault(key,dict(path=parent,growth=0,peak=0,rollback=0))
        old=Path(c['path']).stat().st_size if c['before'] is not None else 0
        new=Path(c['source']).stat().st_size;backup_size+=old
        entry['peak']=max(entry['peak'],entry['growth']+new)
        entry['growth']+=new-old;entry['rollback']=max(entry['rollback'],old)
    manifest=json.dumps(p,ensure_ascii=False,indent=2).encode('utf-8')
    disk_space.require([(BACKUPS,backup_size+len(manifest)+1024**2)]+[(v['path'],v['peak']+v['rollback']) for v in volumes.values()])
    folder=BACKUPS/uuid.uuid4().hex;folder.mkdir(parents=True)
    for i,c in enumerate(p['changes']):
        if c['before'] is not None:shutil.copy2(c['path'],folder/str(i))
    disk_space.atomic_write(folder/'plan.json',manifest)
    written=[]
    try:
        for i,c in enumerate(p['changes']):
            if digest_file(c['path'])!=c['before']:raise ValueError('適用直前に対象ファイルが変更されました。')
            copy_atomic(c['source'],c['path']);written.append((i,c))
            if digest_file(c['path'])!=c['after']:raise ValueError('適用後のファイル照合に失敗しました。')
            if progress:progress(i+1,len(p['changes']))
        from managed_updates import record_paths
        record_paths([c['path'] for c in p['changes']])
    except BaseException:
        for i,c in reversed(written):
            if digest_file(c['path'])==c['after']:
                if c['before'] is None:Path(c['path']).unlink()
                else:copy_atomic(folder/str(i),c['path'],check_space=False)
        raise
    (folder/'complete').touch();return str(folder)

@exclusive('Content')
def restore(folder):
    stopped();folder=Path(folder);p=json.loads((folder/'plan.json').read_text(encoding='utf-8'))
    if not folder.resolve().is_relative_to(BACKUPS.resolve()):raise ValueError('管理ツールのバックアップフォルダ内のデータを選択してください。')
    if not (folder/'complete').exists() or (folder/'restored').exists():raise ValueError('このバックアップは復元可能な状態ではありません。')
    receipt=folder/'restoring.json'
    attempted=set(json.loads(receipt.read_text(encoding='utf-8'))) if receipt.exists() else set()
    for i,c in enumerate(p['changes']):
        if not any(Path(c['path']).resolve().is_relative_to(Path(b).resolve()) for b in p['allowed']):raise ValueError('復元先のパスが許可範囲外に変更されています。')
        allowed_hashes=(c['after'],c['before']) if i in attempted else (c['after'],)
        if digest_file(c['path']) not in allowed_hashes:raise ValueError('適用後にファイルが変更されているため、上書き復元を中止しました。')
        if c['before'] is not None and digest_file(folder/str(i))!=c['before']:raise ValueError('バックアップデータの内容が変更または破損しています。')
    for i,c in reversed(list(enumerate(p['changes']))):
        if i in attempted and digest_file(c['path'])==c['before']:continue
        attempted.add(i)
        from material_transaction import replace
        replace(receipt,json.dumps(sorted(attempted)).encode('utf-8'))
        if c['before'] is None:Path(c['path']).unlink()
        else:copy_atomic(folder/str(i),c['path'])
    from managed_updates import record_paths
    record_paths([c['path'] for c in p['changes']]);(folder/'restored').touch()
