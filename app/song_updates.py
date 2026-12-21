"""ZIv update staging with explicit conflicts, retained local edits and rollback."""
from pathlib import Path
import hashlib
import json
import re
import shutil
import tempfile
import zipfile
from games import HERE,mounts,game_path,describe
from archive_import import safe_entries
from content_transaction import digest_file,plan as file_plan,apply as apply_files
from material_transaction import replace
from song_sources import valid_name
from ziv_client import Client

HISTORY=HERE/'song-update-history.json'

def history():
    try:return json.loads(HISTORY.read_text(encoding='utf-8'))
    except FileNotFoundError:return {'schema_version':1,'songs':{}}

def norm(text):return re.sub(r'[^\w]','',str(text).casefold())

def group_label(name):
    return norm(re.sub(r'^\s*\d+(?:\.\d+)?\s*-\s*','',name))

def title_keys(x):
    values=[]
    for key,sub in [('TITLE','SUBTITLE'),('TITLETRANSLIT','SUBTITLETRANSLIT')]:
        if x.get(key):values.append(x[key]+(' '+x[sub]if x.get(sub)else''))
    return {norm(v)for v in values if v}

def local_lookup(rows):
    index={}
    for row in rows:
        keys=title_keys(row)
        if not row.get('SUBTITLE')and not row.get('SUBTITLETRANSLIT'):keys.add(norm(Path(row['folder']).name))
        for key in keys:index.setdefault(key,[]).append(row['folder'])
    return index

def mapping_key(root,row):
    return '|'.join((str(Path(root).resolve()).casefold(),str(row.get('category','')),str(row['id'])))

def save_mapping(root,row):
    data=history();data.setdefault('manual_mappings',{})[mapping_key(root,row)]={k:row.get(k)for k in ('folder','new_explicit','destination_base')}
    replace(HISTORY,json.dumps(data,ensure_ascii=False,indent=2).encode('utf-8'))

def forget_mapping(root,row):
    data=history();data.setdefault('manual_mappings',{}).pop(mapping_key(root,row),None)
    replace(HISTORY,json.dumps(data,ensure_ascii=False,indent=2).encode('utf-8'))

def resolve_mapping(root,row,local,known=None):
    """Exact complete chart titles first; group identity only breaks genuine ties."""
    data=known if known is not None else history();bases=mounts(root,'Songs')
    def valid(p):
        return p and Path(p).is_dir() and any(Path(p).resolve().is_relative_to(Path(b).resolve())for b in bases)
    manual=data.get('manual_mappings',{}).get(mapping_key(root,row))
    if manual and (manual.get('new_explicit')or valid(manual.get('folder'))):
        return dict(manual,mapping_explicit=not manual.get('new_explicit'),candidates=[manual['folder']]if manual.get('folder')else[],mapping_saved=True)
    saved=[p for p in data.get('songs',{}).get(str(row['id']),{}).get('locations',[])if valid(p)]
    title=norm(row['title'])
    index=local if isinstance(local,dict)else local_lookup(local)
    candidates=list(dict.fromkeys(str(Path(p).resolve())for p in(saved or index.get(title,[]))))
    from song_sources import DATA,BRANCHES,group_key
    target=group_label(row.get('group',''))
    aliases={group_label(n)for i,n,*_ in [*DATA,*BRANCHES]if str(i)==str(row.get('category'))}
    merged={group_label(n)for i,_,n in BRANCHES if str(i)==str(row.get('category'))}
    def rank(p):
        label=group_label(Path(p).parent.name)
        if label==target:return 4
        if label in aliases:return 3
        if str(row.get('category'))in ('345','346')and label=='ddrsolo':return 3 if target not in merged else 1
        if group_key(row.get('group',''))is not None and group_key(Path(p).parent.name)==group_key(row['group']):return 2.5
        if label in merged:return 2
        return 0
    if len(candidates)>1:
        best=max(map(rank,candidates))
        if best:candidates=[p for p in candidates if rank(p)==best]
    return dict(candidates=candidates,folder=candidates[0]if len(candidates)==1 else'',mapping_explicit=False,new_explicit=False)

def destination_roots(root):
    """Prefer configured song libraries with charts over an empty engine Songs."""
    d=describe(root);available=mounts(root,'Songs')
    explicit=[(Path(root)/p.strip()).resolve()for p in d['options'].get('AdditionalSongFolders','').split(',')if p.strip()]
    explicit += [(Path(p)/'Songs').resolve()for p in d['additional']]
    ordered=list(dict.fromkeys([p for p in explicit if p in available]+available))
    populated=[p for p in ordered if next(p.glob('*/*/*.sm'),None)or next(p.glob('*/*/*.ssc'),None)]
    return populated+[p for p in ordered if p not in populated]

def destination_groups(bases):
    exact, series = {}, {}
    for base in bases:
        for group in base.iterdir():
            if group.is_dir():
                exact.setdefault(group.name.casefold(), []).append(group)
                series.setdefault(group_label(group.name), []).append(group)
    return exact, series


def new_song_group(row, bases, groups):
    """Use a saved library choice or a unique existing group in the mounted libraries."""
    name = valid_name(row['group'])
    selected = row.get('destination_base')
    base = Path(selected).resolve() if selected else bases[0]
    if base not in bases:
        raise ValueError('配置先はこのゲームが参照するSongsフォルダから選択してください。')
    if row.get('source_kind') == 'user':
        return base / name

    exact, series = groups
    matches = exact.get(name.casefold(), ())
    alternate = series.get(group_label(name), ())
    if selected:
        matches = [group for group in matches if group.parent == base]
        alternate = [group for group in alternate if group.parent == base]
    candidates = {group.resolve(): group for group in (matches or alternate)}
    if len(candidates) > 1:
        raise ValueError('追加先グループが複数あります。「新規曲の配置先Songs…」または「配布元・グループ設定…」で確認してください。')
    return next(iter(candidates.values()), base / name)

def metadata(folder):
    p=next(iter(sorted(Path(folder).glob('*.ssc'))),None)or next(iter(sorted(Path(folder).glob('*.sm'))),None)
    if not p:return {}
    text=p.read_text(encoding='utf-8-sig',errors='replace')
    return {k:(m[1].strip() if (m:=re.search(r'(?i)#'+k+r':([^;]*);',text)) else '') for k in ('TITLE','TITLETRANSLIT','SUBTITLE','SUBTITLETRANSLIT','ARTIST','MUSIC')}

def local_index(root):
    rows=[]
    for base in mounts(root,'Songs'):
        for group in base.iterdir():
            if group.is_dir():
                for folder in group.iterdir():
                    if folder.is_dir():
                        data=metadata(folder)
                        if data:rows.append(dict(folder=str(folder.resolve()),**data))
    return rows

def category_destinations(root, categories):
    key = str(Path(root).resolve()).casefold()
    return {str(category['id']): category.get('destination_roots', {}).get(key) for category in categories}


def scan(root,categories,client=None):
    client=client or Client();known=history();local=local_lookup(local_index(root));result=[]
    destinations = category_destinations(root, categories)
    for category in categories:
        data=client.category(category['id'])
        for row in data['songs']:
            client.check();entry=dict(row,category=row.get('category',category['id']),group=row.get('group',category['group']))
            entry.update(resolve_mapping(root,entry,{}if entry.get('source_kind')=='user'else local,known))
            configured = destinations.get(str(category['id']))
            if not entry.get('folder') and not entry.get('destination_base') and configured:
                entry['destination_base'] = configured
            entry.update(status='対応先の確認が必要'if len(entry['candidates'])>1 else'既存曲'if entry['folder']else'未導入',selected=False)
            if entry.get('source_kind')=='user':
                from user_simfiles import decorate
                decorate(entry)
            result.append(entry)
    return list({(r['id'],r['group']):r for r in result}.values())

def _filename(name):
    valid_name(name)
    if Path(name).name!=name:raise ValueError('配布ファイル名が不正です。')
    return name

def _sm_to_ssc(raw):
    from library_backend import decode
    text,_=decode(raw);charts=[]
    pattern=r'(?is)#NOTES\s*:(.*?);'
    for match in re.finditer(pattern,text):
        parts=match[1].split(':',5)
        if len(parts)!=6:raise ValueError('.sm 譜面を .ssc 形式へ変換できませんでした。')
        st,desc,diff,meter,radar,notes=[p.strip() for p in parts]
        from simfile_equivalence import DIFFICULTIES
        if diff.casefold()not in DIFFICULTIES:raise ValueError('変換する難易度を特定できません：'+diff)
        diff=DIFFICULTIES[diff.casefold()].title()
        charts.append('\n#NOTEDATA:;\n'+''.join('#'+k+':'+v+';\n' for k,v in [('STEPSTYPE',st),('DESCRIPTION',desc),('DIFFICULTY',diff),('METER',meter),('RADARVALUES',radar),('NOTES',notes)]))
    if not charts:raise ValueError('.sm ファイル内に有効な譜面がありません。')
    header=re.sub(pattern,'',text);header=re.sub(r'(?i)#VERSION:[^;]*;','',header)
    header=re.sub(r'(?i)#FREEZES\s*:', '#STOPS:',header)
    return ('#VERSION:0.83;\n'+header+''.join(charts)).encode('utf-8')

def prepare(root,rows,client=None,workspace=None,progress=None):
    """Keep each song atomic while allowing other downloads to succeed."""
    import disk_space
    from update_metadata import EXCLUDED, excluded_songs
    client=client or Client();combined=None;errors=[];destinations=set();interrupted=False;space_paused=False;space_reason='';bases=destination_roots(root)
    excluded = excluded_songs(root)
    groups = destination_groups(bases) if any(not row.get('folder') for row in rows) else None
    for row in rows:
        try:
            if str(row['id']) in excluded:
                raise ValueError(EXCLUDED)
            current=_prepare_batch(root,[row],client,workspace(row) if workspace else None,bases,groups)
            paths={str(Path(c['path']).resolve()).casefold() for c in current['changes']+current['conflicts']}
            if destinations.intersection(paths):raise ValueError('複数のカテゴリが同じ曲・ファイルを更新対象にしています。対象を1つに絞ってください。')
            if combined is None:combined=current
            else:
                if current['history_before']!=combined['history_before']:raise ValueError('更新履歴が変更されました。もう一度確認してください。')
                for key in ('changes','conflicts','songs','allowed','random_updates'):combined[key].extend(current[key])
            destinations.update(paths)
            if progress:progress(combined)
        except InterruptedError:
            interrupted=True;break
        except Exception as error:
            if disk_space.exhausted(error):
                if combined is None:raise disk_space.SpacePaused(getattr(error,'filename',None) or root) from error
                space_paused=True;space_reason=str(error) if isinstance(error,disk_space.SpacePaused) else str(disk_space.SpacePaused(getattr(error,'filename',None) or root));break
            errors.append(dict(id=row['id'],title=row['title'],error=str(error)))
    if combined is None:
        if interrupted:raise InterruptedError('ダウンロードを中断しました。')
        raise ValueError('\n'.join(str(r['title'])+'：'+r['error'] for r in errors) or '対象曲がありません。')
    combined.update(download_errors=errors,download_interrupted=interrupted,space_paused=space_paused,space_pause_reason=space_reason)
    return combined


def _prepare_batch(root,rows,client=None,workspace=None,bases=None,groups=None):
    import disk_space
    client=client or Client();hist=history();stage=Path(workspace) if workspace else __import__('storage_policy').workspace('manager-ziv-');stage.mkdir(parents=True,exist_ok=True);files=[];conflicts=[];songs=[];allowed=[];destinations=set();random_updates=[]
    bases=destination_roots(root) if bases is None else bases
    if not bases:raise ValueError('更新先のSongsフォルダが見つかりません。ゲームの参照先を確認してください。')
    for row in rows:
        client.check()
        existing=bool(row.get('folder'))
        if existing:
            folder = Path(row['folder']).resolve()
        else:
            group = new_song_group(row, bases, groups if groups is not None else destination_groups(bases))
            name = valid_name(re.sub(r'[<>:"/\\|?*]', ' ', row['title']).strip(' .') or ('simfile-'+str(row['id'])))
            folder = (group / name).resolve()
        if not existing and row.get('source_kind')=='user':folder=folder.with_name(folder.name+' [ZIv '+str(row['id'])+']')
        if not any(folder.is_relative_to(b) for b in bases):raise ValueError('更新先がSongsフォルダの範囲外にあります。')
        if not existing and folder.exists():raise ValueError('未導入曲の配置先に同名フォルダがすでに存在します。「対応先フォルダを指定…」から既存曲へ対応付けてください。')
        detail=client.detail(row['id']);old=hist['songs'].get(str(row['id']),{})
        snapshot=getattr(client,'metadata_snapshot',lambda _:None)(detail)
        allowed.append(folder);incoming=[];songstage=stage/str(row['id']);songstage.mkdir(exist_ok=True)
        if not existing:
            asset=next((x for x in detail['files'] if x['kind']=='ZIP'),None)
            if not asset:raise ValueError('新規導入する曲のZIPファイルが見つかりません。')
            archive,_=client.fetch(asset['url'])
            with zipfile.ZipFile(archive) as z:
                entries=safe_entries(z);chartParents={p.parent for _,p in entries if p.suffix.lower() in ('.sm','.ssc')}
                if len(chartParents)!=1:raise ValueError('ZIP内の曲フォルダを1つに特定できません。')
                prefix=next(iter(chartParents))
                disk_space.require([(songstage,sum(entry.file_size for entry,path in entries if path.is_relative_to(prefix)))])
                for entry,path in entries:
                    if not path.is_relative_to(prefix):continue
                    relative=path.relative_to(prefix)
                    if relative.suffix.lower() in ('.exe','.dll','.bat','.cmd','.ps1'):continue
                    p=songstage/relative;p.parent.mkdir(parents=True,exist_ok=True)
                    with z.open(entry) as source,p.open('wb') as out:shutil.copyfileobj(source,out)
                    incoming.append((p,folder/relative,digest_file(p)))
        else:
            if not row.get('mapping_explicit') and not any(Path(x).resolve()==folder for x in old.get('locations',[])):
                chart=next((a for a in detail['files'] if a['kind'] in ('SSC','SM')),None)
                if chart:
                    candidate,_=client.fetch(chart['url']);remoteText=candidate.read_text(encoding='utf-8-sig',errors='replace');local=metadata(folder)
                    remote={k:(m[1].strip() if (m:=re.search(r'(?i)#'+k+r':([^;]*);',remoteText))else '') for k in ('TITLE','ARTIST')}
                    if not remote['ARTIST'] or norm(remote['ARTIST'])!=norm(local.get('ARTIST')) or not title_keys(remote).intersection(title_keys(local)):raise ValueError(f'曲名またはアーティスト名が一致しない候補です。対応先フォルダを手動指定してから再確認してください：{row['title']}')
            for asset in detail['files']:
                if asset['kind']=='ZIP':continue
                path,meta=client.fetch(asset['url']);name=_filename(meta['name'])
                p=songstage/name;disk_space.copy_file(path,p);incoming.append((p,folder/name,meta['sha256']))
            # Keep the currently effective chart filename: a renamed upstream SM/SSC
            # must not sit beside a stale chart that the engine still loads first.
            remapped=[]
            for source,target,remoteHash in incoming:
                if target.suffix.lower() in ('.sm','.ssc'):
                    current=list(folder.glob('*'+target.suffix.lower()))
                    if len(current)>1:raise ValueError(f'同じ形式の譜面ファイルが複数あります。優先する譜面を整理してから再確認してください：{str(folder)}')
                    if current:target=current[0]
                remapped.append((source,target,remoteHash))
            incoming=remapped
        # A local SSC takes precedence over an upstream SM. Update the effective file,
        # but require explicit approval unless it is a recognized generated GOLD RUSH.
        sscs=list(folder.glob('*.ssc')) if existing else []
        smIncoming=[x for x in incoming if x[1].suffix.lower()=='.sm']
        converted=False;goldrush=False
        if sscs and smIncoming and (folder/'Random/selection.tsv').is_file()and any(x[1].suffix.lower()=='.ssc'for x in incoming):
            from simfile_equivalence import compare_files
            upstream_sscs=[x for x in incoming if x[1].suffix.lower()=='.ssc']
            if len(upstream_sscs)!=1 or len(smIncoming)!=1:raise ValueError('ランダム音源更新の譜面を特定できません。')
            compare_files(upstream_sscs[0][0],smIncoming[0][0])
            incoming=[x for x in incoming if x is not smIncoming[0]]
        if sscs and smIncoming and not any(x[1].suffix.lower()=='.ssc' for x in incoming):
            if len(sscs)!=1 or len(smIncoming)!=1:raise ValueError('.sm と .ssc の優先関係が曖昧なため、曲ごとに対象ファイルを確認してください。')
            source,target,remoteHash=smIncoming[0];convertedFile=songstage/(sscs[0].name+'.converted');convertedFile.write_bytes(_sm_to_ssc(source.read_bytes()))
            incoming=[x for x in incoming if x is not smIncoming[0]]+[(convertedFile,sscs[0],remoteHash)];converted=True
            localSSC=sscs[0].read_text(encoding='utf-8-sig',errors='replace')
            goldrush='goldrushbg.lua' in localSSC and 'randommusic.lua' in localSSC
            if goldrush:
                disk_space.require([(songstage,sum(p.stat().st_size for p in folder.rglob('*') if p.is_file()))])
                assembled=songstage/'goldrush';shutil.copytree(folder,assembled,dirs_exist_ok=True)
                (assembled/sscs[0].name).write_bytes(convertedFile.read_bytes())
                for p,t,_ in incoming:
                    rel=t.relative_to(folder);(assembled/rel).parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,assembled/rel)
                from goldrush_config import generate
                generated=generate(assembled)
                incoming=[x for x in incoming if x[1].name not in generated]
                for name,raw in generated.items():p=songstage/('generated-'+name);p.write_bytes(raw);incoming.append((p,folder/name,hashlib.sha256(raw).hexdigest()))
        # Keep the separate preview and rule files after a later upstream SM update.
        if existing and len(sscs)==1 and (folder/'Random/selection.tsv').is_file():
            local=sscs[0].read_text(encoding='utf-8-sig',errors='replace')
            preview_match=re.search(r'(?i)#PREVIEW\s*:\s*(Random/(?:original\.ogg|preview\.wav))\s*;',local)
            if preview_match:
                if not all((folder/'Random'/n).is_file()for n in ('original.ogg','alternate.ogg')):raise ValueError('ランダム音源の元データが不足しています。先に復元してください。')
                for chart,chart_target,remote in list(incoming):
                    if chart_target.suffix.lower()!='.ssc':continue
                    from library_backend import decode
                    raw,enc=decode(chart.read_bytes());head,*rest=re.split(r'(?i)(#NOTEDATA\s*:)',raw,maxsplit=1)
                    head=re.sub(r'(?i)#PREVIEW\s*:[^;]*;','',head)
                    raw='#PREVIEW:'+preview_match[1]+';\n'+head+''.join(rest)
                    chart.write_bytes(raw.encode(enc))
                    music=re.search(r'(?i)#MUSIC\s*:\s*([^;]+);',head)
                    if not music:raise ValueError('ランダム音源更新のMUSIC参照がありません。')
                    media=next((item for item in incoming if item[1]==folder/music[1].strip()),None)
                    if media:
                        if media[1].suffix.lower()!='.ogg':raise ValueError('ランダム音源はOGGの更新だけに対応しています。')
                        incoming.append((media[0],folder/'Random/original.ogg',media[2]))
                if any(digest_file(t)!=digest_file(p)for p,t,_ in incoming):random_updates.append(str(folder))
        records={}
        for source,target,remoteHash in incoming:
            key=str(target.resolve()).casefold()
            if key in destinations:raise ValueError('複数のカテゴリが同じ曲・ファイルを更新対象にしています。対象を1つに絞ってください。')
            destinations.add(key)
            relative=target.relative_to(folder).as_posix();before=digest_file(target)
            from managed_edits import restore_tags
            if target.suffix.lower() in ('.sm','.ssc'):
                raw,managed=restore_tags(target,source.read_bytes())
                if managed:source.write_bytes(raw)
            after=digest_file(source);previous=old.get('files',{}).get(relative,{})
            entry=dict(source=str(source),path=str(target),before=before,after=after,size=source.stat().st_size,song=row['id'],relative=relative)
            records[relative]=dict(remote=remoteHash,installed=after)
            if before==after:continue
            if previous.get('remote')==remoteHash and previous.get('installed')==before:
                records[relative]['installed']=before;continue
            conflict=before is not None and previous.get('installed')!=before
            if converted and not goldrush and target.suffix.lower()=='.ssc':conflict=True
            if conflict:
                entry['reason']='初回照合または独自編集されたファイルです。差分を確認してください。' if not converted else '.sm を優先される .ssc へ変換します（既存 .ssc の独自設定がないか確認してください）。'
                conflicts.append(entry)
            else:files.append((source,target))
        songs.append(dict(id=row['id'],source_kind=row.get('source_kind'),retention_days=row.get('retention_days',0),existed=existing,folder=str(folder),title=row['title'],dates=detail['dates'],files=records,update_snapshot=snapshot))
    p=file_plan(files,allowed,'ZIv楽曲更新');p.update(root=str(Path(root).resolve()),conflicts=conflicts,songs=songs,history_before=digest_file(HISTORY),random_updates=random_updates)
    return p

def resolve_conflict(p,index,action):
    entry=p['conflicts'][index]
    if action not in ('upstream','keep'):raise ValueError('競合箇所の採用指定が正しくありません。')
    entry['action']=action

def song_key(song):
    return str(song['id'])+'|'+str(Path(song['folder']).resolve()).casefold()

def entry_song(p,entry):
    if entry.get('song_key'):return entry['song_key']
    path=Path(entry['path']).resolve()
    key=next((song_key(s) for s in p['songs'] if path.is_relative_to(Path(s['folder']))),None)
    if key:entry['song_key']=key
    return key

def ready_songs(p,keys):
    """A song is indivisible: never update its chart without its reviewed media."""
    unresolved={entry_song(p,c) for c in p['conflicts'] if not c.get('action')}
    return (set(keys)&{song_key(s) for s in p['songs']})-unresolved

def select_songs(p,keys):
    selected=set(keys);q=__import__('copy').deepcopy(p)
    q['songs']=[s for s in q['songs'] if song_key(s) in selected]
    if not q['songs']:raise ValueError('適用できる曲が選択されていません。')
    for field in ('changes','conflicts'):q[field]=[c for c in q[field] if entry_song(p,c) in selected]
    q['allowed']=[s['folder'] for s in q['songs']]
    q['random_updates']=[f for f in q.get('random_updates',[]) if any(Path(f).resolve()==Path(s['folder']).resolve() for s in q['songs'])]
    return q

def finalize(p):
    from update_metadata import EXCLUDED, excluded_songs
    excluded = excluded_songs(p['root'])
    titles = [song['title'] for song in p['songs'] if str(song['id']) in excluded]
    if titles:
        raise ValueError(EXCLUDED + '\n' + '\n'.join(titles))
    if any(not c.get('action') for c in p['conflicts']):raise ValueError('独自編集との差分を確認し、すべての競合箇所でどちらを採用するか選択してください。')
    from content_transaction import validate
    validate(p)
    items=[(c['source'],c['path']) for c in p['changes']]
    for c in p['conflicts']:
        if not any(Path(c['path']).resolve().is_relative_to(Path(b).resolve()) for b in p['allowed']) or digest_file(c['source'])!=c['after']:raise ValueError('確認後に配布元のファイルまたは配置先が変更されました。')
        if digest_file(c['path'])!=c['before']:raise ValueError('差分の確認後に曲データが変更されました。もう一度確認してください。')
        if c['action']=='upstream':items.append((c['source'],c['path']))
        else:
            next(s for s in p['songs'] if s['id']==c['song'])['files'][c['relative']]['installed']=c['before']
    if digest_file(HISTORY)!=p['history_before']:raise ValueError('更新履歴が変更されました。もう一度確認してください。')
    # Render from the selected (keep/upstream) data, after conflict decisions.
    selected={str(Path(target).resolve()).casefold():Path(source)for source,target in items}
    for folder_name in p.get('random_updates',[]):
        folder=Path(folder_name);charts=list(folder.glob('*.ssc'))
        if len(charts)!=1:continue
        source=selected.get(str(charts[0].resolve()).casefold(),charts[0])
        from library_backend import decode
        text,_=decode(source.read_bytes())
        if not re.search(r'(?i)#PREVIEW\s*:\s*Random/preview\.wav\s*;',text):continue
        from random_audio_manager import make_preview,preview_settings
        audio=folder/'Random/original.ogg';audio=selected.get(str(audio.resolve()).casefold(),audio)
        staging=__import__('storage_policy').workspace('random-preview-update-')
        make_preview(staging,preview_settings(text,audio));items.append((staging/'preview.wav',folder/'Random/preview.wav'))
    hist=history()
    for song in p['songs']:
        key=str(song['id']);previous=hist['songs'].get(key,{})
        previous.update(title=song['title'],dates=song['dates'],files=song['files']);previous['locations']=list(dict.fromkeys(previous.get('locations',[])+[song['folder']]));hist['songs'][key]=previous
        if song.get('update_snapshot'):previous.setdefault('metadata_locations',{})[str(Path(song['folder']).resolve()).casefold()]=song['update_snapshot']
    stage=__import__('storage_policy').workspace('manager-ziv-history-');h=stage/HISTORY.name;h.write_text(json.dumps(hist,ensure_ascii=False,indent=2),encoding='utf-8');items.append((h,HISTORY))
    if any(s.get('source_kind')=='user'for s in p['songs']):
        from user_simfiles import ledger,installation_record,LEDGER
        import time
        registrations=ledger()
        for song in p['songs']:installation_record(registrations,song,p['root'],time.time())
        receipt=stage/LEDGER.name;receipt.write_text(json.dumps(registrations,ensure_ascii=False,indent=2),encoding='utf-8');items.append((receipt,LEDGER))
    return file_plan(items,p['allowed']+[HISTORY.parent],p['description'])

def apply(p,progress=None):return apply_files(finalize(p),progress)
