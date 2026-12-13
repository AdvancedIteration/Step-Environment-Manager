"""N-engine staging around the existing C# three-way score merger."""
from pathlib import Path
import gzip
import hashlib
import json
import re
import shutil
import subprocess
import uuid
from games import describe,game_path,mounts,HERE,registry
from material_transaction import digest,stopped
GUID_AREAS=('AppearancePlus','AppearancePlusShow','AppearancePlusCoverPos','GameplayMeterType','PaneControl','ScreenFilter','MyGrooveRadar')
STATE=HERE/'save-sync-state'

def file_map(root):
    save=game_path(root,'Save');result={}
    for area in ('LocalProfiles','MachineProfile'):
        if not (save/area).is_dir():continue
        for p in (save/area).rglob('*'):
            if p.is_file() and 'Screenshots' not in p.parts and '.bak' not in p.name:
                result['Save/'+p.relative_to(save).as_posix()]=p.read_bytes()
    for name in ('DDRMachineFailedScores.lua',):
        if (save/name).exists():result['Save/'+name]=(save/name).read_bytes()
    for area in GUID_AREAS:
        for p in (save/area).glob('*'):
            if p.is_file():result['Save/'+p.relative_to(save).as_posix()]=p.read_bytes()
    return result

def engine_key(root):return hashlib.sha256(str(game_path(root,'Save').resolve()).casefold().encode()).hexdigest()[:20]

def profile_guid(folder):
    p=folder/'Stats.xml'
    if not p.exists() and (folder/'Stats.xml.gz').exists():text=gzip.decompress((folder/'Stats.xml.gz').read_bytes()).decode('utf-8-sig')
    elif p.exists():text=p.read_text(encoding='utf-8-sig')
    else:return None
    match=re.search(r'<Guid>\s*([^<]+)\s*</Guid>',text)
    return match[1].strip() if match else None

def own_card(text):
    m=re.search(r'\["CardID"\]\s*=\s*("(?:[^"\\]|\\.)*")',text)
    return m[1] if m else '""'

def login_field(text,name):
    pattern=r'(?m)(?<![A-Za-z0-9_])(?:\[\s*[\"\x27]'+name+r'[\"\x27]\s*\]|'+name+r')\s*=\s*("(?:[^"\\]|\\.)*"|\x27(?:[^\x27\\]|\\.)*\x27|nil)'
    match=re.search(pattern,text)
    return match[1] if match else None

def set_login_field(text,name,value):
    pattern=r'(?m)(?<![A-Za-z0-9_])((?:\[\s*[\"\x27]'+name+r'[\"\x27]\s*\]|'+name+r')\s*=\s*)("(?:[^"\\]|\\.)*"|\x27(?:[^\x27\\]|\\.)*\x27|nil)'
    if re.search(pattern,text):return re.sub(pattern,lambda m:m[1]+value,text)
    # Theme profile data is a serialized return-table, not executable input.
    match=re.search(r'\breturn\s*\{',text)
    if not match:raise ValueError('プロフィールのログイン設定を安全に保持できません。')
    return text[:match.end()]+'\n ["'+name+'"] = '+value+','+text[match.end():]

def preserve_login(text,destination):
    card=login_field(destination,'CardID')or '""'
    method=login_field(destination,'LoginMethod')
    if method in (None,'nil'):
        raw=card[1:-1] if card[:1]in ('"',"'")else ''
        method='"Key"'if re.fullmatch(r'KEY:[A-Za-z]',raw)else '"Card"'if raw.startswith('NFC:')else '"Select"'
    return set_login_field(set_login_field(text,'CardID',card),'LoginMethod',method)

def disable_duplicate_login_keys(stage):
    bindings={};disabled=[]
    for p in sorted((stage/'Save/LocalProfiles').glob('*/DDRProfileData.lua')):
        text=p.read_text(encoding='utf-8-sig');card=login_field(text,'CardID')or '""';method=login_field(text,'LoginMethod')
        key=re.fullmatch(r'KEY:([A-Za-z])',card[1:-1])if card[:1]in ('"',"'")else None
        if key and (method in (None,'nil') or method in ('"Key"',"'Key'")):
            bindings.setdefault(key[1].upper(),[]).append((p,text))
    for matches in bindings.values():
        if len(matches)<2:continue
        for p,text in matches:
            p.write_text(set_login_field(set_login_field(text,'CardID','""'),'LoginMethod','"Select"'),encoding='utf-8')
            disabled.append(p.relative_to(stage).as_posix())
    return disabled

def plan(roots,progress=None,cancel=None):
    def report(message):
        if cancel and cancel.is_set():raise InterruptedError('共有案の作成をキャンセルしました（実際のセーブデータは変更されていません）。')
        if progress:progress(message)
    report('保存先を確認中')
    stopped();roots=list(dict.fromkeys(str(Path(r).resolve()) for r in roots))
    if len(roots)<2:raise ValueError('共有するゲームを2つ以上選択してください。')
    desc=[describe(r) for r in roots]
    if len({d['save'].casefold() for d in desc})!=len(desc):raise ValueError('同じSaveフォルダを参照するゲームが含まれています。共有対象を重複して選択しないでください。')
    group=hashlib.sha256('|'.join(sorted(d['save'].casefold() for d in desc)).encode()).hexdigest()[:24]
    stateRoot=STATE/'groups'/group
    work=HERE/'reports'/('save-group-'+uuid.uuid4().hex);work.mkdir(parents=True)
    stagedState=work/'state';shutil.copytree(stateRoot,stagedState) if stateRoot.exists() else stagedState.mkdir()
    snapshots=[]
    for i,r in enumerate(roots):report(f'セーブを読込中 {i+1}/{len(roots)}');snapshots.append(file_map(r))
    stages=[];profiles={};locations=[];compressed=set()
    for i,(r,original,d) in enumerate(zip(roots,snapshots,desc)):
        report(f'作業用の一時コピーを準備中 {i + 1}/{len(roots)}')
        stage=work/str(i);stages.append(stage);locations.append({})
        for rel,data in original.items():
            p=stage/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
            shutil.copystat(game_path(r,rel),p)
        lp=stage/'Save/LocalProfiles';lp.mkdir(parents=True,exist_ok=True)
        folders=list(lp.iterdir())
        machine=stage/'Save/MachineProfile'
        if machine.is_dir():folders.append(machine)
        for folder in folders:
            if not folder.is_dir():continue
            machineProfile=folder==machine;guid='machine' if machineProfile else profile_guid(folder)
            if not guid:continue
            key=hashlib.sha256(guid.encode()).hexdigest()[:24]
            if key in locations[i]:raise ValueError('同じGUIDを持つプロフィールが複数存在します。先にプロフィールの重複を解消してください。')
            locations[i][key]=folder
            if not (folder/'Stats.xml').exists() and (folder/'Stats.xml.gz').exists():
                (folder/'Stats.xml').write_bytes(gzip.decompress((folder/'Stats.xml.gz').read_bytes()));shutil.copystat(folder/'Stats.xml.gz',folder/'Stats.xml');compressed.add((i,key))
            if not (folder/'Stats.xml').exists():continue
            if list(folder.glob('*.sig')):raise ValueError('署名ファイル（.sig）付きのプロフィールが含まれているため、データ保護のため共有を中止しました（元のセーブデータは変更されていません）。')
            profiles.setdefault(key,dict(key=key,guid=guid,sources=[],targets=[]))['sources'].append(dict(path=str(folder/'Stats.xml'),engine=engine_key(r),modified=(folder/'Stats.xml').stat().st_mtime_ns))
    songRoots=list(dict.fromkeys(str(p) for r in roots for p in mounts(r,'Songs')))
    courseRoots=list(dict.fromkeys(str(p) for r in roots for p in mounts(r,'Courses')))
    for key,profile in profiles.items():
        guid=profile['guid']
        if guid!='machine':
            for area in GUID_AREAS:
                candidates={}
                for stage in stages:
                    for source in (stage/'Save'/area).glob('*'):
                        if source.is_file() and (source.name.casefold().startswith(guid.casefold()+'_') or source.stem.casefold()==guid.casefold()):candidates.setdefault(source.name,[]).append(source)
                for name,paths in candidates.items():
                    chosen=max(paths,key=lambda p:p.stat().st_mtime_ns);data=chosen.read_bytes()
                    if area=='MyGrooveRadar':
                        try:data=str(max(float(p.read_text(encoding='utf-8-sig').strip())for p in paths)).encode('utf-8')
                        except ValueError:pass
                    for stage in stages:
                        target=stage/'Save'/area/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
        legacyRoots=registry().get('legacy_sync_roots',[])
        legacyName='machine' if profile['guid']=='machine' else 'profile-'+profile['guid']
        if Path(legacyName).name!=legacyName or ':' in legacyName:raise ValueError('プロフィールGUIDの形式が不正です。')
        legacy=STATE/(legacyName+'.xml')
        if not (stagedState/(key+'.xml')).exists() and legacy.is_file() and len(legacyRoots)==2 and set(legacyRoots).issubset(roots):
            copied=work/(key+'-legacy.xml');shutil.copy2(legacy,copied);profile['legacy_baseline']=str(copied);profile['legacy_engines']=[engine_key(r)for r in legacyRoots]
        profile['sources'].sort(key=lambda x:x['modified'])
        newest=Path(profile['sources'][-1]['path']).parent
        theme_files={}
        for source in profile['sources']:
            for p in Path(source['path']).parent.glob('DDR*.lua'):
                if p.name not in theme_files or p.stat().st_mtime_ns>theme_files[p.name].stat().st_mtime_ns:theme_files[p.name]=p
        for i,(r,d,stage) in enumerate(zip(roots,desc,stages)):
            folder=locations[i].get(key)
            local_login=(folder/'DDRProfileData.lua').read_text(encoding='utf-8-sig')if folder is not None and (folder/'DDRProfileData.lua').exists()else ''
            if folder is None:
                if profile['guid']=='machine':folder=stage/'Save/MachineProfile'
                else:
                    parent=stage/'Save/LocalProfiles';used={p.name for p in parent.iterdir()};num=0
                    while f'{num:08d}' in used:num+=1
                    folder=parent/f'{num:08d}'
                folder.mkdir(parents=True,exist_ok=True)
                # Only profile settings/Theme data, never screenshots or per-device state.
                for p in newest.iterdir():
                    if p.is_file() and p.name!='Stats.xml.gz' and (p.name in ('Stats.xml','Editable.ini') or p.name.startswith('DDR')):shutil.copy2(p,folder/p.name)
                if (folder/'DDRProfileData.lua').exists():
                    p=folder/'DDRProfileData.lua';text=p.read_text(encoding='utf-8-sig');p.write_text(re.sub(r'(\["CardID"\]\s*=\s*)"(?:[^"\\]|\\.)*"',r'\1""',text),encoding='utf-8')
            # Credentials and their enabled/disabled state belong to each game.
            for p in theme_files.values():
                target=folder/p.name
                if p.name=='DDRFlareClears.lua':continue # merged separately below
                text=p.read_text(encoding='utf-8-sig')
                if p.name=='DDRProfileData.lua':
                    text=preserve_login(text,local_login)
                target.write_text(text,encoding='utf-8')
            mainSongs=[str((Path(r)/'Songs').resolve())]+[str((Path(a)/'Songs').resolve()) for a in d['additional']]
            mainCourses=[str((Path(r)/'Courses').resolve())]+[str((Path(a)/'Courses').resolve()) for a in d['additional']]
            ms=dict(songs=mainSongs,addSongs=[x for x in songRoots if x not in mainSongs and Path(x) in mounts(r,'Songs')],courses=mainCourses,addCourses=[x for x in courseRoots if x not in mainCourses and Path(x) in mounts(r,'Courses')])
            profile['targets'].append(dict(path=str(folder/'Stats.xml'),engine=engine_key(r),format='05' if d['family']=='outfox' and (d['version']or'').startswith('0.5.') else '04',family=d['family'],mounts=ms,maxScores=int(d['options'].get('MaxHighScoresPerListForMachine' if profile['guid']=='machine' else 'MaxHighScoresPerListForPlayer','10' if profile['guid']=='machine' else '3'))))
    request=work/'request.json';request.write_text(json.dumps(dict(state=str(stagedState),songRoots=songRoots,courseRoots=courseRoots,profiles=list(profiles.values()),failedPaths=[str(p/'Save/DDRMachineFailedScores.lua') for p in stages]),ensure_ascii=False),encoding='utf-8')
    report('プロフィール・筐体記録を比較・変換中')
    process=subprocess.Popen(['powershell.exe','-NoProfile','-ExecutionPolicy','RemoteSigned','-File',str(HERE/'save_group_bridge.ps1'),'-Request',str(request)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        while True:
            report('プロフィール・筐体記録を比較・変換中')
            try:output,error=process.communicate(timeout=.2);break
            except subprocess.TimeoutExpired:pass
    except BaseException:
        process.terminate();process.communicate();raise
    if process.returncode:raise ValueError('共有案の変換に失敗しました：'+error.decode('cp932',errors='replace'))
    report('変更内容を整理中')
    changes=[]
    disabled_login_keys=[]
    for i,(r,stage,original) in enumerate(zip(roots,stages,snapshots)):
        disabled_login_keys.extend(dict(root=r,path=p)for p in disable_duplicate_login_keys(stage))
        for key in profiles:
            if (i,key) in compressed:
                p=Path(profiles[key]['targets'][i]['path']);p.with_name('Stats.xml.gz').write_bytes(gzip.compress(p.read_bytes(),mtime=0));p.unlink()
        for p in (stage/'Save').rglob('*'):
            if not p.is_file():continue
            rel='Save/'+p.relative_to(stage/'Save').as_posix();data=p.read_bytes();before=original.get(rel)
            if data!=before:changes.append(dict(path=str(game_path(r,rel)),before=digest(before) if before is not None else None,after=digest(data),data=data.hex()))
    for p in stagedState.iterdir():
        if not p.is_file():continue
        target=stateRoot/p.name;before=target.read_bytes() if target.exists() else None;data=p.read_bytes()
        if data!=before:changes.append(dict(path=str(target),before=digest(before) if before is not None else None,after=digest(data),data=data.hex()))
    summary=[]
    for profile in profiles.values():
        source=Path(profile['sources'][-1]['path']);text=source.read_text(encoding='utf-8-sig')if source.exists()else gzip.decompress(source.with_name('Stats.xml.gz').read_bytes()).decode('utf-8-sig');m=re.search(r'<DisplayName>([^<]*)</DisplayName>',text)
        summary.append(dict(name='筐体記録'if profile['guid']=='machine'else m[1]if m else'プロフィール',participants=len(profile['sources']),destinations=len(profile['targets'])))
    return dict(schema_version=2,login_policy=1,roots=roots,summary=summary,snapshots=[{k:digest(v) for k,v in s.items()} for s in snapshots],changes=changes,created_profiles=[c['path'] for c in changes if c['before'] is None and c['path'].endswith('Stats.xml')],preview_log=str(request),disabled_login_keys=disabled_login_keys)
