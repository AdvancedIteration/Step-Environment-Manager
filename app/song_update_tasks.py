"""Durable, explicitly resumed song-update work; never prompt at startup."""
from pathlib import Path
import copy, hashlib, json, re, shutil, time, uuid, os
from games import HERE
from material_transaction import replace
import song_updates as updates
from ziv_client import Client
from content_transaction import copy_atomic
import disk_space

ROOT=HERE/'cache/song-update-tasks'
IMPORTED=HERE/'cache/imported-song-downloads'

def folder(task_id):
    if not re.fullmatch('[a-f0-9]{32}',task_id):raise ValueError('更新作業の識別子が正しくありません。')
    return ROOT/task_id

def read(task_id):
    return json.loads((folder(task_id)/'task.json').read_text(encoding='utf-8'))

def save(record):
    area=folder(record['id']);area.mkdir(parents=True,exist_ok=True)
    record['updated']=time.time()
    raw=json.dumps(record,ensure_ascii=False,indent=2).encode('utf-8')
    # Real allocated bytes, not a sparse/truncated file. Release only our own
    # reserve if another process exhausts the drive during a checkpoint.
    reserve=area/'checkpoint.reserve'
    wanted=max(4*1024**2,len(raw)*2+1024**2)
    try:
        current=reserve.stat().st_size if reserve.exists() else 0
        if current<wanted:
            disk_space.require([(area,wanted-current+len(raw))])
            with reserve.open('ab') as out:
                while current<wanted:
                    block=bytes(min(1024**2,wanted-current));out.write(block);current+=len(block)
    except OSError:
        # Saving the checkpoint has priority over replenishing the reserve.
        pass
    try:disk_space.atomic_write(area/'task.json',raw)
    except OSError as error:
        if not disk_space.exhausted(error):raise
        reserve.unlink(missing_ok=True)
        disk_space.atomic_write(area/'task.json',raw)

def pending(root):
    result=[]
    for path in ROOT.glob('*/task.json'):
        try:
            record=json.loads(path.read_text(encoding='utf-8'))
            if record['state']!='complete' and Path(record['root']).resolve()==Path(root).resolve():result.append(record)
        except (OSError,ValueError,KeyError,TypeError):continue
    return sorted(result,key=lambda r:r['created'],reverse=True)

def _index(areas,progress=None,check=None):
    result={}
    for area in areas:
        area=Path(area)
        if not area.is_dir() or area.is_symlink() or area.is_junction():continue
        for parent,dirs,files in os.walk(area,followlinks=False):
            if check:check()
            dirs[:]=[n for n in dirs if not (Path(parent)/n).is_symlink() and not (Path(parent)/n).is_junction()]
            names=set(files)
            for name in files:
                if not re.fullmatch('[a-f0-9]{64}\\.json',name):continue
                source=Path(parent)/name[:-5]
                if source.name in names and not source.is_symlink() and not (Path(parent)/name).is_symlink():result.setdefault(source.name,[]).append(source)
                if len(result)%250==0:
                    if check:check()
                    if progress:progress('取得済みデータを検索中：'+str(len(result))+'件')
    return result

def _cached(source,key,verify=True):
    try:
        meta=json.loads(source.with_suffix('.json').read_text(encoding='utf-8'))
        if hashlib.sha256(meta['url'].encode()).hexdigest()!=key:return
        if verify and updates.digest_file(source)!=meta.get('sha256'):return
        return meta
    except (OSError,ValueError,KeyError,TypeError,AttributeError):return

def import_cache(source):
    """Copy only hash-verified URL payloads, never plans, settings or game files."""
    imported=0;IMPORTED.mkdir(parents=True,exist_ok=True)
    for key,paths in _index([source]).items():
        for path in sorted(paths,key=lambda p:p.stat().st_mtime,reverse=True):
            meta=_cached(path,key)
            if meta is None:continue
            target=IMPORTED/key
            if path.resolve()!=target.resolve():
                copy_atomic(path,target)
                if updates.digest_file(target)!=meta['sha256']:raise ValueError('コピー中に退避データが変更されました。')
                replace(target.with_suffix('.json'),json.dumps(meta).encode('utf-8'))
            imported+=1;break
    return imported

def prepare(root,rows,client=None,task_id=None):
    if task_id:
        record=read(task_id)
        if Path(record['root']).resolve()!=Path(root).resolve():raise ValueError('別のゲームの更新作業です。')
        rows=record['rows']
        if not rows:raise ValueError('この更新作業は完了しています。')
    else:
        record=dict(id=uuid.uuid4().hex,root=str(Path(root).resolve()),created=time.time(),state='downloading',rows=copy.deepcopy(rows),completed=0)
    task_id=record['id'];area=folder(task_id);record['state']='downloading';save(record)
    imported=area/'imported'
    if not imported.exists() and IMPORTED.is_dir():
        # Claim the explicitly imported snapshot for this one update task.
        # Later fresh updates must not keep installing this older snapshot.
        if IMPORTED.is_symlink() or IMPORTED.is_junction() or IMPORTED.resolve().parent!=ROOT.resolve().parent or not imported.resolve().is_relative_to(ROOT.resolve()):raise ValueError('取り込み先の管理フォルダを確認してください。')
        IMPORTED.rename(imported)
    previous=record.get('plan',{})
    decisions={(c['path'],c['before'],c['after']):c.get('action') for c in previous.get('conflicts',[])}
    if client is None or isinstance(client,Client):
        source=client
        def status(text):
            if source and source.progress:source.progress(text,0,-1)
        status('取得済みデータを検索中…')
        index=_index([imported],status,source.check if source else None)
        def lookup(key,destination):
            for path in index.get(key,[]):
                meta=_cached(path,key,verify=False)
                if meta is None:continue
                status('取得済みファイルを再利用・照合中：'+str(meta.get('name',path.name)))
                try:os.link(path,destination/key)
                except OSError:disk_space.copy_file(path,destination/key)
                shutil.copy2(path.with_suffix('.json'),destination/(key+'.json'));return
        kwargs={k:getattr(source,k) for k in ('opener','cancel','progress') } if source else {}
        client=Client(cache=area/'downloads',reuse_downloads=True,cache_lookup=lookup,**kwargs)
        snapshots={str(s['id']):s.get('update_snapshot') for s in previous.get('songs',[])}
        detail_method=client.detail;snapshot_method=client.metadata_snapshot
        def detail(identifier):
            status('曲の差分を準備中：'+str(identifier))
            value=detail_method(identifier);value['_task_id']=str(identifier);return value
        def snapshot(value):
            if value['_task_id'] in snapshots:return snapshots[value['_task_id']]
            # Imported downloads are an old snapshot, not proof that today's
            # server revision has already been installed.
            keys=[hashlib.sha256(a['url'].encode()).hexdigest() for a in value['files']]
            if any(any(p.resolve().is_relative_to(imported.resolve()) for p in index.get(k,[])) for k in keys):return None
            return snapshot_method(value)
        client.detail=detail;client.metadata_snapshot=snapshot
    started=time.monotonic()
    def progress(plan):
        if isinstance(client,Client) and client.progress:
            n=len(plan['songs']);total=len(rows)
            client.progress((n,total,(time.monotonic()-started)*(total-n)/max(n,1)),0,-2)
        for c in plan['conflicts']:
            action=decisions.get((c['path'],c['before'],c['after']))
            if action:c['action']=action
        if 'selected_songs' in previous:plan['selected_songs']=previous['selected_songs']
        plan['task_id']=task_id;record['plan']=copy.deepcopy(plan);save(record)
    try:
        def workspace(row):
            key=json.dumps([row['id'],row.get('folder'),row.get('group'),row.get('title')],ensure_ascii=False).encode('utf-8')
            return area/'work'/hashlib.sha256(key).hexdigest()
        disk_space.require([(area,0)])
        plan=updates.prepare(root,rows,client,workspace=workspace,progress=progress)
        progress(plan);record['state']='paused_space' if plan.get('space_paused') else 'review';save(record);return plan
    except BaseException as error:
        record['state']='paused_space' if disk_space.exhausted(error) else 'interrupted'
        try:save(record)
        except OSError:pass # Preserve the original error and last atomic checkpoint.
        if disk_space.exhausted(error) and not isinstance(error,disk_space.SpacePaused):raise disk_space.SpacePaused(area) from error
        raise

def save_plan(plan):
    if not plan.get('task_id'):return
    record=read(plan['task_id']);record['plan']=copy.deepcopy(plan);record['state']='paused_space' if plan.get('space_paused') else 'review';save(record)

def applied(plan,selected):
    """Retain the remaining songs and decisions after a partial transaction."""
    if not plan.get('task_id'):return
    record=read(plan['task_id']);done={updates.song_key(s) for s in selected['songs']}
    applied_ids={str(s['id']) for s in selected['songs']}
    record['rows']=[r for r in record['rows'] if (updates.song_key(r) not in done if r.get('folder') else str(r['id']) not in applied_ids)]
    record['completed']+=len(done)
    plan['songs']=[s for s in plan['songs'] if updates.song_key(s) not in done]
    for field in ('changes','conflicts'):
        plan[field]=[c for c in plan[field] if updates.entry_song(selected,c) not in done]
    plan['allowed']=[s['folder'] for s in plan['songs']]
    plan['random_updates']=[f for f in plan.get('random_updates',[]) if any(Path(f).resolve()==Path(s['folder']).resolve() for s in plan['songs'])]
    plan['history_before']=updates.digest_file(updates.HISTORY)
    record['plan']=copy.deepcopy(plan);record['state']=('paused_space' if plan.get('space_paused') else 'review') if record['rows'] else 'complete';save(record)
    # Complete is recorded before removing only this task's owned downloads.
    if record['state']=='complete':
        (folder(record['id'])/'checkpoint.reserve').unlink(missing_ok=True)
        for name in ('downloads','work','imported'):
            path=folder(record['id'])/name
            if path.exists():__import__('storage_policy').remove_owned(path,folder(record['id']))

def apply(plan,keys,progress=None):
    selected=updates.select_songs(plan,keys)
    try:backup=updates.apply(selected,progress) if progress else updates.apply(selected)
    except OSError as error:
        if not disk_space.exhausted(error):raise
        plan['space_paused']=True;plan['space_pause_reason']=str(error)
        if plan.get('task_id'):
            record=read(plan['task_id']);record['state']='paused_space'
            try:save(record)
            except OSError:pass
        raise disk_space.SpacePaused(getattr(error,'filename',None) or plan['root']) from error
    applied(plan,selected)
    return backup,selected

def discard(task_id):
    read(task_id)
    __import__('storage_policy').remove_owned(folder(task_id),ROOT)
