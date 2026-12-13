"""Only Manager-owned content changes invalidate the next game cache load."""
import json
import hashlib
from pathlib import Path
import uuid
import shutil
from games import HERE,registry,describe,mounts,game_path

STATE=HERE/'content-revisions.json'

def state():
    try:return json.loads(STATE.read_text(encoding='utf-8'))
    except FileNotFoundError:return {'schema_version':1,'resources':{},'loaded':{}}

def _save(data):
    temp=STATE.with_suffix('.tmp');temp.write_text(json.dumps(data,indent=2),encoding='utf-8');temp.replace(STATE)

def record_paths(paths):
    paths=[Path(p).resolve() for p in paths]
    resources=set()
    for g in registry()['games']:
        for kind in ('Songs','Courses'):
            try:bases=mounts(g['root'],kind)
            except (OSError,ValueError):continue
            for base in bases:
                if any(p.is_relative_to(base) for p in paths):resources.add(str(base))
    if not resources:return
    data=state()
    for base in resources:data['resources'][base]=uuid.uuid4().hex
    _save(data)

def fingerprint(root,data=None):
    data=data or state();keys=sorted(str(p) for kind in ('Songs','Courses') for p in mounts(root,kind))
    return hashlib.sha256(json.dumps([(p,data['resources'].get(p,'')) for p in keys]).encode()).hexdigest()

def retire_course_cache(root,revision):
    """CRS cache entries can omit songs; a song-only rescan does not repair them."""
    root=Path(root).resolve();cache=root/'Cache/Courses'
    if not cache.exists():return None
    # Never traverse a redirected/shared cache while moving derived files.
    resolved=cache.resolve()
    if not resolved.is_relative_to(root) or resolved==root or not cache.is_dir():
        raise ValueError('コースキャッシュの配置先がゲームフォルダ内ではありません。起動を中止しました。')
    for path in cache.rglob('*'):
        if not path.resolve().is_relative_to(resolved):
            raise ValueError('コースキャッシュ内に外部フォルダへの参照があります。起動を中止しました。')
    from material_transaction import stopped
    stopped()
    folder=HERE/'backups/course-cache-launch'/uuid.uuid4().hex
    folder.mkdir(parents=True)
    (folder/'receipt.json').write_text(json.dumps(dict(root=str(root),source=str(cache),revision=revision),indent=2),encoding='utf-8')
    shutil.move(str(cache),str(folder/'Courses'))
    (folder/'complete').touch()
    return str(folder)

def prepare_launch(root):
    """Write only existing supported FastLoad keys; the theme acknowledges a completed load."""
    from material_transaction import replace
    d=describe(root);data=state();fp=fingerprint(root,data);key=str(Path(d['exe']).resolve())
    ack=game_path(root,'Save/ManagerContentLoaded.txt')
    try:
        if ack.read_text(encoding='utf-8').strip()==fp:data['loaded'][key]=fp;_save(data)
    except FileNotFoundError:pass
    dirty=data['loaded'].get(key)!=fp and any(data['resources'].get(str(p)) for k in ('Songs','Courses') for p in mounts(root,k))
    course_backup=retire_course_cache(root,fp) if dirty else None
    p=game_path(root,'Save/Preferences.ini')
    if not p.exists():
        p.parent.mkdir(parents=True,exist_ok=True)
        game_path(root,'Save/ManagerContentLoadRequest.txt').write_text(fp if dirty else '',encoding='utf-8')
        return {'dirty':bool(dirty),'revision':fp,'first_launch':True,'course_cache_backup':course_backup}
    raw=p.read_bytes();text=raw.decode('utf-8-sig')
    import re
    for name in ('FastLoad','FastLoadAdditionalSongs'):
        text=re.sub(r'(?m)^'+name+r'=[^\r\n]*',name+'='+('0' if dirty else '1'),text)
    updated=text.encode('utf-8-sig' if raw.startswith(b'\xef\xbb\xbf') else 'utf-8')
    if updated!=raw:
        folder=HERE/'backups/cache-launch';folder.mkdir(parents=True,exist_ok=True)
        (folder/(uuid.uuid4().hex+'.ini')).write_bytes(raw);replace(p,updated)
    request=game_path(root,'Save/ManagerContentLoadRequest.txt')
    request.write_text(fp if dirty else '',encoding='utf-8')
    return {'dirty':bool(dirty),'revision':fp,'course_cache_backup':course_backup}
