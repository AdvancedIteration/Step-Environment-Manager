from games import game_path, describe
"""Shared song manager backend, native UI, reviewed reversible writes."""
import codecs
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import uuid
from material_transaction import stopped,replace,digest
from optional_songs import song_roots
from library_scan import DANCESTAGE_VIDEO, DUPLICATE_CLASSES, compare_duplicates, metadata_key, display_titles, stage_assignment, stage_movie_issue, stage_movie_rules

HERE=Path(__file__).parent
BACKUPS=HERE/'backups/library'

ISSUE_LEVELS=('警告','注意','確認')
ISSUE_LABELS={'警告':'警告：プレイ不可の可能性','注意':'注意：読込・表示の相違','確認':'確認：自動選択'}
NIJISANJI = 'にじさんじダンス部'
COVER = re.compile(r'(?<![a-z])cover(?:e?d| version| ver\.?)(?![a-z])', re.IGNORECASE)

# WORLD's music-list categories and newer in-game filters are both selectable.
WORLD_PRESETS=['POP MUSIC','VIRTUAL POP','ANIME & GAME','TOUHOU','FOR MUSIC GAMERS','東方','バラエティ','ひなビタ♪ ＆ バンめし♪','オーディション']
MACHINE_PATTERNS={
    'beatmania IIDX':r'IIDX|bmIIDX|beatmania\s*(?:2dx|ⅡDX)',
    'beatmania':r'beatmania(?!\s*(?:IIDX|2dx|ⅡDX))|(?<!\w)bm\s*\d',
    "pop'n music":r'pop[\W_]*n|ポップン|(?<!\w)pm\s*\d',
    'Dance Maniax':r'dance[ _-]*maniax|(?<!\w)DMX(?!\w)',
    'GITADORA':r'GITADORA|Guitar\s*Freaks|drummania|(?<!\w)(?:GF|dm)\s*\d',
    'jubeat':r'jubeat|(?<!\w)jb\s',
    'SOUND VOLTEX':r'SOUND[ _-]*VOLTEX|SDVX',
    'REFLEC BEAT':r'REFLEC|(?<!\w)Rb\s',
    'KEYBOARDMANIA':r'KEYBOARDMANIA|(?<!\w)KM\s*\d',
    'DANCERUSH STARDOM':r'DANCERUSH|(?<!\w)DRS(?!\w)',
    'DanceEvolution':r'DanceEvolution',
    'DANCE aROUND':r'DANCE[ _-]*aROUND',
    'BeatStream':r'BeatStream',
    'ノスタルジア':r'NOSTALGIA|ノスタルジア',
    'MÚSECA':r'M[UÚ]SECA',
    'ParaParaParadise':r'ParaParaParadise',
}

def machine_matches(text):
    return [name for name,pattern in MACHINE_PATTERNS.items() if re.search(pattern,text or '',re.I)]

def dancemania_origin(row):
    # Preserve the original detector's evidence independently of the saved tag.
    return bool(row.get('dancemania') or (row.get('decision') or {}).get('Genre')=='Dancemania')


def collaboration_candidate(row, base, evidence):
    metadata = ' '.join(metadata_key(row.get(field)) for field in
                        ('Title', 'Subtitle', 'Artist', 'TitleTranslit', 'SubtitleTranslit', 'ArtistTranslit'))
    saved = row.get('Genre') or ''
    if NIJISANJI in metadata or re.search(r'\bnijisanji\s+dance[ -]?bu\b', metadata):
        return dict(Genre=NIJISANJI, Source='曲名・アーティストのコラボ表記', Confident=True)
    if dancemania_origin(row) or saved not in ('', 'バラエティ') or (base and base.get('Genre') not in ('', 'バラエティ')):
        return None
    # KONAMI lists two songs with the same title. Match the arrangement by artist.
    la_bamba = metadata_key(row.get('Title')) == 'la bamba' and metadata_key(row.get('Artist')) == 'lh music creation'
    if la_bamba:
        return dict(Genre='バラエティ', Source='A3公式バラエティ一覧（曲名とアーティストが一致）', Confident=True)
    if not base and not (evidence.get('a3') or evidence.get('a20') or evidence.get('w') or evidence.get('wiki')) and COVER.search(metadata):
        return dict(Genre='バラエティ', Source='カバー表記からの候補（出典は要確認）', Confident=False)
    return None

def genre_candidate(row,version='A3',subdivide=False):
    base=row.get('decision')
    evidence=row.get('evidence') or {}
    if dancemania_origin(row):
        return dict(Genre='洋楽',Source='Dancemania由来（標準分類：洋楽）',Confident=True)
    if version=='WORLD':
        genre=evidence.get('w')
        base=dict(Genre=genre,Source='WORLD公式収録曲一覧',Confident=True) if genre in WORLD_PRESETS else None
        if base and evidence.get('a') and row.get('Artist'):
            normalize=lambda t:re.sub(r'\W','',t).casefold()
            if normalize(evidence['a'])!=normalize(row['Artist']):
                base.update(Confident=False,Source='WORLD公式収録曲一覧（アーティスト表記の照合が必要）')
    custom = collaboration_candidate(row, base, evidence)
    if custom:
        return custom
    if not subdivide or not base or base.get('Genre')!='FOR MUSIC GAMERS':
        return dict(base) if base else None
    # A3's reviewed overrides often preserve explicit wiki origin in Source.
    sources=[str(evidence.get('wiki') or ''),str((row.get('decision') or {}).get('Source') or '')]
    # Prefer an explicit web origin to an older reviewed explanation.
    if machine_matches(sources[0]):sources=sources[:1]
    elif re.match(r'^(DDR|CS DDR|DanceDanceRevolution|Dancing Stage)',sources[0],re.I):
        return dict(base,Confident=False,Source='WEB出典はDDR：他機種への細分化を保留')
    matches=set(name for text in sources for name in machine_matches(text))
    if len(matches)==1:
        return dict(Genre=matches.pop(),Source='WEB出典／精査表：'+' / '.join(s for s in sources if s),Confident=base.get('Confident',True))
    if len(matches)>1:
        return dict(base,Confident=False,Source='複数機種の記載あり：'+' / '.join(sorted(matches)))
    matches=machine_matches(Path(str(row.get('CdTitle') or '').replace('\\','/')).name)
    if len(matches)==1:
        return dict(Genre=matches[0],Source='CDTITLEファイル名からの推定（出典未確認）',Confident=False)
    return dict(base,Confident=False,Source='機種の出典が不足：FOR MUSIC GAMERSを維持')

def classify_issue(issue):
    """Keep parser evidence; distinguish missing essentials from fallbacks."""
    kind, detail = issue
    if detail.startswith('解析に失敗'):
        return ['注意', detail+'（プレイ可否は未判定）']
    if kind=='エラー':
        return ['警告', detail]
    if kind in ISSUE_LEVELS and kind!='警告':
        return [kind, detail]
    if '参照先が無い' in detail or '参照先がない' in detail:
        detail=detail.replace('エンジンは別の音源にフォールバックする','別の音源が自動選択される可能性があります')
        return ['注意',detail]
    if '自動選択' in detail:
        return ['確認',detail]
    return ['注意',detail]

def bridge(request,progress=None):
    folder=HERE/'reports'/('bridge-'+uuid.uuid4().hex);folder.mkdir(parents=True)
    from log_retention import maintenance
    maintenance(HERE)
    inp=folder/'request.json';out=folder/'result.json'
    progress_path=folder/'progress.json'
    request=dict(request,progress=str(progress_path))
    inp.write_text(json.dumps(request,ensure_ascii=False),encoding='utf-8')
    # Only our bundled entry point runs in this process. Do not change the
    # machine/user policy; downloaded ZIPs may mark these local helpers as remote.
    child=subprocess.Popen(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(HERE/'integrated_bridge.ps1'),'-Request',str(inp),'-Output',str(out)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
    while True:
        if progress and progress_path.exists():
            try:payload=json.loads(progress_path.read_text(encoding='utf-8-sig'))
            except (ValueError,OSError):pass
            else:progress(payload)
        try:stdout,stderr=child.communicate(timeout=.2);break
        except subprocess.TimeoutExpired:pass
    if child.returncode:
        raw=stderr or stdout
        try:detail=raw.decode('utf-8')
        except UnicodeDecodeError:detail=raw.decode('cp932',errors='replace')
        (folder/'error.txt').write_text(detail,encoding='utf-8')
        raise RuntimeError(detail+'\n\n'+str(folder/'error.txt'))
    maintenance(HERE)
    return json.loads(out.read_text(encoding='utf-8-sig'))

def stepmania_codec(root):
    from games import locate
    try:
        if locate(root)[2]!='stepmania':return None
    except ValueError:return None
    import ctypes
    return 'cp'+str(ctypes.windll.kernel32.GetACP())

def incompatible_name(name,codec):
    if not codec or name.isascii():return False
    try:return name.encode(codec).decode(codec)!=name
    except UnicodeError:return True

def check_names(row,codec):
    if not codec:return
    folder=Path(row['Dir'])
    names=[folder.parent.name,folder.name]
    try:
        names.extend(p.name for p in folder.iterdir() if p.suffix.lower() in
                     ('.sm','.ssc','.dwi','.ogg','.mp3','.flac','.wav','.opus','.png','.jpg','.jpeg','.bmp','.avi','.mp4','.mpg','.mpeg','.webm','.lua','.lrc'))
    except OSError:return
    for name in sorted(set(names)):
        if incompatible_name(name,codec):
            row['Issues'].append(['エラー','StepManiaで読み込めない可能性のある名前：'+name])

def scan_keys(root):
    from managed_updates import state
    revisions=state().get('resources',{})
    return {p:revisions.get(str(p)) for p in song_roots(root) if p.is_dir()}

def scan(root,progress=None,cache=None):
    root=Path(root).resolve();roots=[str(p) for p in song_roots(root) if p.is_dir()]
    if not roots:return dict(songs=[],duplicates=[],issues=[])
    keys=scan_keys(root) if cache is not None else {}
    reuse={p:cache[p] for p,v in keys.items() if p in cache and cache[p][0]==v}
    request=dict(action='scan',root=str(root),roots=[p for p in roots if Path(p) not in reuse])
    if reuse:
        request['cachedSongs']=[s['song'] for _,songs,_ in reuse.values() for s in songs]
        request['cachedIssues']=[i for _,_,issues in reuse.values() for i in issues]
        if progress:progress(dict(phase='共有曲の解析結果を再利用中',done=0,total=0,detail=''))
    result=bridge(request,progress=progress)
    if cache is not None:
        import copy
        for base in keys.keys()-reuse.keys():
            songs=[s for s in result['songs'] if Path(s['song']['Dir']).parent.parent==base]
            issues=[i for i in result['issues'] if Path(i['Dir']).parent.parent==base]
            for item in songs:refresh_levels(item['song'])
            cache[base]=(keys[base],copy.deepcopy(songs),copy.deepcopy(issues))
        for _,songs,_ in reuse.values():result['songs'].extend(copy.deepcopy(songs))
    result['duplicate_rows'] = compare_duplicates(result['duplicates'] or [], decode, progress)
    rules = stage_movie_rules(root)
    if rules and progress:
        progress(dict(phase='DanceStage動画を確認中', done=0, total=0, detail=''))
    codec=stepmania_codec(root)
    diagnostics=[]
    # These are derived checks. Discard an older result before recomputing it.
    result['issues']=[i for i in result.get('issues',[]) if DANCESTAGE_VIDEO not in str(i.get('Detail',''))]
    for item in result['songs']:
        row = item['song']
        if cache is None:refresh_levels(row)
        check_names(row,codec)
        row['Issues']=[i for i in row.get('Issues',[]) if DANCESTAGE_VIDEO not in str(i[1])]
        if issue := stage_movie_issue(row, rules):
            row['Issues'].append(issue)
        if 'possession' in str(row.get('Title','')).casefold() or issue:
            titles=display_titles(row);assignments=getattr(rules,'assignments',rules)
            diagnostics.append(dict(directory=row.get('Dir'),sim=row.get('SimPath'),music=row.get('MusicPath'),
                titles=titles,matches={t:assignments.get(t) for t in titles},resolved=stage_assignment(row,rules),issue=issue))
    report=HERE/'reports/stage-movie-latest.json';report.parent.mkdir(exist_ok=True)
    manager=game_path(root, 'Appearance/Themes/DDR A3 - Advanced Iteration/Scripts/07 StagesManager.lua')
    report.write_text(json.dumps(dict(root=str(root),checker=str(Path(__file__).with_name('library_scan.py')),
        checker_sha256=digest(Path(__file__).with_name('library_scan.py').read_bytes()),
        manager=str(manager),manager_sha256=digest(manager.read_bytes()) if manager.exists() else None,results=diagnostics),ensure_ascii=False,indent=2),encoding='utf-8')
    # Parser failures may appear only in the issue list.
    known={i['song']['Dir'] for i in result['songs']}
    for problem in list(result.get('issues') or []):
        directory=problem['Dir']
        if directory in known:continue
        known.add(directory)
        row={'Dir':directory}
        refresh_levels(row)
        check_names(row,codec)
        for kind,detail in row['Issues']:
            result['issues'].append(dict(problem,Kind=kind,Detail=detail))
    return result

def validate_song(root,directory):
    path=Path(directory).resolve()
    if not any(path.is_relative_to(p) and len(path.relative_to(p).parts)==2 for p in song_roots(root)):raise ValueError('曲フォルダが対象のSongsフォルダの範囲外にあります。')
    if not path.is_dir():raise ValueError('曲フォルダが見つかりません。再スキャンしてください。')
    return path

def decode(data):
    bom=data.startswith(codecs.BOM_UTF8)
    try:return data.decode('utf-8-sig'),'utf-8-sig' if bom else 'utf-8'
    except UnicodeDecodeError:return data.decode('cp932'),'cp932'

def plan_edit(root,rows,field,value):
    root=Path(root).resolve();field=field.upper()
    if field not in ('GENRE','TITLE','ARTIST'):raise ValueError('未対応の編集項目です。')
    if any(c in value for c in ';\r\n\x00') or '//' in value:raise ValueError('改行・セミコロン（;）・「//」は使用できません。')
    if field!='GENRE' and not value.strip():raise ValueError('曲名・アーティストは空欄にできません。')
    changes=[];seen=set();directories=[]
    for row in rows:
        directory=validate_song(root,row['Dir']);directories.append(str(directory))
        paths=list(directory.glob('*.ssc'))+list(directory.glob('*.sm'))
        if not paths:raise ValueError(f'.sm または .ssc ファイルがない曲は編集できません：{str(directory)}')
        for p in paths:
            if str(p) in seen:continue
            seen.add(str(p));before=p.read_bytes();text,encoding=decode(before)
            pattern=r'(?im)^([ \t]*#'+field+r'\s*:)[^;]*;'
            old_match=re.search(r'(?im)^[ \t]*#'+field+r'\s*:([^;]*);',text)
            old_value=old_match[1] if old_match else ''
            if value:
                text=re.sub(pattern,lambda m:m[1]+value+';',text) if re.search(pattern,text) else f'#{field}:{value};'+('\r\n' if '\r\n' in text else '\n')+text
            else:text=re.sub(pattern,'',text)
            after=text.encode(encoding)
            if before!=after:changes.append(dict(path=str(p),before=digest(before),after=digest(after),data=after.hex(),field=field,value=value,old_value=old_value,title=row.get('Title',directory.name),group=row.get('Group',directory.parent.name)))
    return dict(kind='edit',root=str(root),field=field,value=value,changes=changes,directories=sorted(set(directories)))

def plan_quarantine(root,rows):
    root=Path(root).resolve();moves=[]
    for row in rows:
        p=validate_song(root,row['Dir']);files={str(f.relative_to(p)):digest(f.read_bytes()) for f in p.rglob('*') if f.is_file()}
        if str(p) not in [m['source'] for m in moves]:moves.append(dict(source=str(p),files=files))
    return dict(kind='quarantine',root=str(root),moves=moves)

def snapshot_folder(path):return {str(f.relative_to(path)):digest(f.read_bytes()) for f in Path(path).rglob('*') if f.is_file()}

def apply(plan):
    stopped();root=Path(plan['root'])
    if plan['kind']=='edit':
        for item in plan['changes']:
            p=Path(item['path']);validate_song(root,p.parent)
            if digest(p.read_bytes())!=item['before'] or digest(bytes.fromhex(item['data']))!=item['after']:raise ValueError('変更案の作成後に曲データが変更されました。もう一度確認してください。')
    else:
        for m in plan['moves']:
            p=validate_song(root,m['source'])
            if snapshot_folder(p)!=m['files']:raise ValueError('曲フォルダの内容が変更されています。')
    backup=BACKUPS/(datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]);backup.mkdir(parents=True)
    (backup/'plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
    done=[]
    try:
        if plan['kind']=='edit':
            for i,item in enumerate(plan['changes']):
                p=Path(item['path']);original=p.read_bytes()
                if digest(original)!=item['before']:raise ValueError('書込み直前に曲データが変更されました。')
                (backup/f'before-{i}').write_bytes(original);replace(p,bytes.fromhex(item['data']));done.append((p,backup/f'before-{i}'))
        else:
            for i,m in enumerate(plan['moves']):
                p=validate_song(root,m['source']);saved=backup/f'song-{i}'
                if snapshot_folder(p)!=m['files']:raise ValueError('移動直前に曲フォルダが変更されました。')
                shutil.move(str(p),str(saved));done.append((p,saved))
    except BaseException:
        for p,saved in reversed(done):
            if plan['kind']=='edit':
                item=next(i for i in plan['changes'] if i['path']==str(p))
                if digest(p.read_bytes())==item['after']:replace(p,saved.read_bytes())
            else:shutil.move(str(saved),str(p))
        raise
    (backup/'complete').touch()
    if plan['kind']=='edit':
        from song_cache_refresh import invalidate
        for directory in plan['directories']:invalidate(root,directory)
    return str(backup)

def backups(root):
    result=[]
    for p in BACKUPS.glob('*/plan.json'):
        if not (p.parent/'complete').exists() or (p.parent/'restored').exists():continue
        data=json.loads(p.read_text(encoding='utf-8'))
        if data['root']==str(Path(root).resolve()):result.append((p.parent,data))
    return sorted(result,key=lambda r:r[0].name,reverse=True)

def restore(folder):
    stopped();folder=Path(folder);plan=json.loads((folder/'plan.json').read_text(encoding='utf-8'))
    if (folder/'restored').exists():raise ValueError('復元済みです。')
    done=[]
    if plan['kind']=='edit':
        for i,item in enumerate(plan['changes']):
            validate_song(plan['root'],Path(item['path']).parent)
            if digest(Path(item['path']).read_bytes())!=item['after'] or digest((folder/f'before-{i}').read_bytes())!=item['before']:raise ValueError('適用後にデータが編集されているため復元できません。')
        try:
            for i,item in enumerate(plan['changes']):replace(Path(item['path']),(folder/f'before-{i}').read_bytes());done.append((i,item))
        except BaseException:
            for i,item in reversed(done):
                p=Path(item['path'])
                if digest(p.read_bytes())==item['before']:replace(p,bytes.fromhex(item['data']))
            raise
        from song_cache_refresh import invalidate
        for directory in plan['directories']:invalidate(plan['root'],directory)
    else:
        for i,m in enumerate(plan['moves']):
            target=Path(m['source']).resolve()
            if not any(target.is_relative_to(p) and len(target.relative_to(p).parts)==2 for p in song_roots(plan['root'])):raise ValueError('復元先が許可されたフォルダ範囲外にあります。')
            if target.exists() or snapshot_folder(folder/f'song-{i}')!=m['files']:raise ValueError('元の場所に同名フォルダが存在するか、バックアップ内容が変更されています。')
        try:
            for i,m in enumerate(plan['moves']):shutil.move(str(folder/f'song-{i}'),str(Path(m['source']).resolve()));done.append((i,m))
        except BaseException:
            for i,m in reversed(done):
                p=Path(m['source'])
                if snapshot_folder(p)==m['files']:shutil.move(str(p),str(folder/f'song-{i}'))
            raise
    (folder/'restored').touch()


def refresh_genre_data(root):
    folder=HERE/'reports'/('genre-refresh-'+uuid.uuid4().hex)
    result=bridge(dict(action='genre-refresh',root=str(Path(root).resolve()),cache=str(folder)))
    from log_retention import prune
    prune(HERE/'reports','genre-refresh-*',protected=(folder,))
    incoming=Path(result['path']).read_bytes();data=json.loads(incoming.decode('utf-8-sig'))
    if not data.get('count'):raise ValueError('ジャンル情報を取得できませんでした。以前のデータは変更していません。')
    target=game_path(Path(root), 'Save/SongManager/genre_data.json')
    if target.exists():
        old=target.read_bytes();previous=json.loads(old.decode('utf-8-sig'))
        if data['count']<previous.get('count',0)*.5:raise ValueError('取得件数が大幅に減っているため、以前のジャンル情報を維持します。')
        backup=BACKUPS/('genre-data-'+uuid.uuid4().hex);backup.mkdir(parents=True);(backup/'genre_data.json').write_bytes(old)
    replace(target,incoming)
    return str(data['count'])+'曲のジャンル情報を更新しました。曲のGENREはまだ変更していません。'

DIFFICULTIES=('Beginner','Easy','Medium','Hard','Challenge','Edit')
_ALIASES={'novice':'Beginner','basic':'Easy','light':'Easy','simple':'Easy',
          'another':'Medium','standard':'Medium','trick':'Medium','difficult':'Medium',
          'maniac':'Hard','heavy':'Hard','expert':'Hard','ssr':'Hard',
          'oni':'Challenge','smaniac':'Challenge','s-maniac':'Challenge','challenge':'Challenge'}
# The native parsers disagree on EXPERT. DDR names are UI labels only.
DDR_LABELS=dict(zip(DIFFICULTIES,('BEGINNER','BASIC (Easy)','DIFFICULT (Medium)','EXPERT (Hard)','CHALLENGE','EDIT')))
SAVE_LEVEL={label:native for native,label in DDR_LABELS.items()}

def suggest_level(raw,desc):
    from difflib import get_close_matches
    labels={x.lower():x for x in DIFFICULTIES}
    labels.update(_ALIASES)
    key=raw.casefold()
    if key in labels:return labels[key]
    if desc.casefold() in labels:return labels[desc.casefold()]
    near=get_close_matches(key,labels,n=2,cutoff=.74)
    return labels[near[0]] if len(near)==1 else ''

def level_fields(text):
    # Preserve source offsets, line endings, comments and all note data.
    clean=re.sub(r'//[^\r\n]*',lambda m:' '*len(m[0]),text)
    for m in re.finditer(r'(?i)#NOTES2?\s*:\s*([^:;]+):([^:;]*):([^:;]*):[^:;]*:[^:;]*:',clean):
        yield m[1].strip(),m[2].strip(),m.span(3)
    for part in re.finditer(r'(?is)#NOTEDATA\s*;?(?::[^;]*;)?(.*?)(?=#NOTEDATA\s*:|\Z)',clean):
        def tag(name):return re.search(r'(?i)#'+name+r'\s*:([^;]*);',part[1])
        typ,desc,diff=map(tag,['STEPSTYPE','DESCRIPTION','DIFFICULTY'])
        if typ and diff:
            yield typ[1].strip(),desc[1].strip() if desc else '',tuple(part.start(1)+i for i in diff.span(1))

def level_files(directory):
    for p in sorted(Path(directory).glob('*')):
        if p.suffix.lower() not in ('.sm','.ssc') or not p.is_file() or p.is_symlink():continue
        data=p.read_bytes()
        # Latin-1 is a lossless byte view for ASCII tags even in mixed encodings.
        text=data.decode('latin1')
        entries=[]
        for typ,desc,(a,b) in level_fields(text):
            while a<b and text[a].isspace():a+=1
            while b>a and text[b-1].isspace():b-=1
            raw=text[a:b]
            if '//' in raw or '\n' in raw:continue
            if not raw.isascii():
                try:raw=decode(data[a:b])[0]
                except UnicodeError:raw=data[a:b].decode('utf-8',errors='replace')
            entries.append((typ,a,b,raw,suggest_level(raw,desc)))
        yield p,data,entries

def refresh_levels(row):
    prefix='難易度表記：'
    issues=[i for i in row.get('Issues') or [] if not i[1].startswith(prefix)]
    row['Issues']=issues
    try:
        for p,data,entries in level_files(row['Dir']):
            for typ,a,b,raw,new in entries:
                if raw not in DIFFICULTIES:
                    issues.append(['エラー',f'{prefix}{p.name} {typ} {raw or "空欄"} → {DDR_LABELS.get(new,"要確認")}'])
    except OSError as e:issues.append(['エラー',prefix+str(e)])

def level_plan(root,rows):
    changes=[];warnings=[];dirs=set()
    for row in rows:
        directory=validate_song(Path(root).resolve(),row['Dir'])
        if directory in dirs:continue
        dirs.add(directory)
        for p,data,entries in level_files(directory):
            options=[]
            for typ,a,b,raw,new in entries:
                if raw in DIFFICULTIES:continue
                label=f'{typ} L{data.count(bytes([10]),0,a)+1}'
                if new and new!='Edit' and sum(t.lower()==typ.lower() and v==new for t,_,_,_,v in entries)>1:
                    warnings.append(f'{p.name} {label} {new} は重複するため手動確認')
                    new=''
                options.append((label,a,b,raw,new))
            if options:changes.append(dict(path=str(p),before=digest(data),options=options,entries=entries))
    return dict(kind='edit',root=str(root),field='DIFFICULTY',changes=changes,warnings=warnings,directories=list(map(str,dirs)))

def finish_levels(plan,choices):
    result=[]
    for item,values in zip(plan['changes'],choices,strict=True):
        data=Path(item['path']).read_bytes()
        if digest(data)!=item['before']:raise ValueError('譜面が変更されました。再スキャンしてください。')
        edits={};old=[];new=[]
        for (label,a,b,raw,_),value in zip(item['options'],values,strict=True):
            if not value:continue
            if value not in DIFFICULTIES:raise ValueError(value)
            edits[a]=(b,value)
            old.append(label+' '+(raw or '空欄'));new.append(value)
        if not edits:continue
        used={}
        for typ,a,b,raw,guess in item['entries']:
            v=edits[a][1] if a in edits else guess
            key=(typ.lower(),v)
            if v and v!='Edit' and key in used and (a in edits or used[key]):
                raise ValueError(Path(item['path']).name+' '+typ+' '+v+' が重複します。片方を変更対象から外してください。')
            used[key]=a in edits
        for a,(b,v) in sorted(edits.items(),reverse=True):data=data[:a]+v.encode('ascii')+data[b:]
        result.append(dict(path=item['path'],before=item['before'],after=digest(data),data=data.hex(),field='DIFFICULTY',old_value=' / '.join(old),value=' / '.join(new)))
    return dict(plan,changes=result,directories=sorted({str(Path(i["path"]).parent) for i in result}))
