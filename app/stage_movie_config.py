"""Describe stage monitor lookups and reversibly copy an existing, known movie."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import uuid
from library_scan import display_titles, stage_assignment, stage_movie_rules, VIDEO_EXTENSIONS
from material_transaction import stopped
from optional_songs import song_roots

BACKUPS=Path(__file__).parent/'backups/stage-movies'
TARGET='Dance Dance Revolution(X-Special)'
REUSE={TARGET:('Dance Dance Revolution','(REPLICANT) LIGHT PURPLE'),
       'MAX 300(X-Special)':('MAX 300','(REPLICANT) LIGHT PURPLE'),
       'MAX300(X-Special)':('MAX 300','(REPLICANT) LIGHT PURPLE'),
       'POSSESSION(EDP Live Mix)':('POSSESSION','(X2) MOVIE WHITE'),
       'POSSESSION (EDP Live Mix)':('POSSESSION','(X2) MOVIE WHITE')}


def title_key(value):
    # Whitespace and case vary between libraries; do not remove remix suffixes.
    return ''.join(value.casefold().split())


def source_movies(folder, original_title):
    """Find original-song movies without depending on group or song folder names."""
    folder=folder.resolve();wanted=title_key(original_title);names=set()
    entries=list(folder.iterdir())
    # Conventional names also work for libraries without readable simfiles.
    for path in entries:
        if path.suffix.lower() in VIDEO_EXTENSIONS and title_key(path.stem)==wanted:
            names.add(path)
    # A custom audio basename is valid: read the original song's title and MUSIC.
    for sim in entries:
        if sim.suffix.lower() not in ('.sm','.ssc','.dwi') or not sim.is_file() or not sim.resolve().is_relative_to(folder):continue
        try:data=sim.read_bytes()
        except OSError:continue
        text=None
        encodings=('utf-16',) if data.startswith((b'\xff\xfe',b'\xfe\xff')) else ('utf-8-sig','cp932','cp949')
        for encoding in encodings:
            try:text=data.decode(encoding);break
            except UnicodeError:continue
        if text is None:continue
        text=re.split(r'#(?:NOTEDATA|NOTES):',text,maxsplit=1,flags=re.I)[0]
        tags={key.upper():value.strip() for key,value in re.findall(r'#(TITLE|SUBTITLE|TITLETRANSLIT|SUBTITLETRANSLIT|MUSIC|FILE):([^;]*);',text,re.I)}
        full=' '.join(filter(None,(tags.get('TITLE',''),tags.get('SUBTITLE',''))))
        # A remix with an original-song transliteration must not become a source.
        if title_key(full)!=wanted:continue
        music=tags.get('MUSIC') or tags.get('FILE')
        if not music:continue
        audio=(folder/music.replace('\\','/')).resolve()
        if not audio.is_relative_to(folder) or not audio.is_file():continue
        names.update(audio.parent/(audio.name[:-3]+ext[1:]) for ext in VIDEO_EXTENSIONS)
    return [p.resolve() for p in names if p.is_file() and p.stat().st_size and p.resolve().is_relative_to(folder)]

def digest(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def song_folder(root,path):
    path=Path(path).resolve()
    if not path.is_dir() or not any(path.is_relative_to(base) and len(path.relative_to(base).parts)==2 for base in song_roots(root)):
        raise ValueError('曲フォルダが選択中のSongs参照範囲外にあります。')
    return path

def inspect(root,row):
    root=Path(root).resolve();rules=stage_movie_rules(root)
    stage=stage_assignment(row,rules)
    if not stage or not row.get('MusicPath'):return None
    directory=song_folder(root,row['Dir']);music=Path(row['MusicPath']).resolve()
    if not music.is_relative_to(directory) or not music.is_file():return None
    prefix=music.name[:-3] # LoaderA uses GetMusicPath():sub(1, -4), not BGCHANGES.
    expected=[music.parent/(prefix+ext[1:]) for ext in VIDEO_EXTENSIONS]
    existing=next((p for p in expected if p.is_file() and p.stat().st_size),None)
    result=dict(root=str(root),directory=str(directory),music=str(music),stage=stage,
                expected=[str(p) for p in expected],existing=str(existing) if existing else None,
                status='ready' if existing else 'missing',source=None,target=None)
    if stage not in rules.values():
        result.update(status='not_required',expected=[],existing=None)
        return result
    if existing:return result
    # A unique local movie can be copied to the loader's expected filename.
    local=sorted(p.resolve() for p in music.parent.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS and p.stat().st_size and p.resolve().is_relative_to(directory))
    if local:
        if len(local)>1 and len({digest(p) for p in local})>1:result['status']='ambiguous';return result
        result.update(source=str(local[0]),target=str(music.parent/(prefix+local[0].suffix[1:].lower())),status='copyable')
        if Path(result['target']).exists():result['status']='occupied'
        return result
    reuse=next((REUSE[t] for t in display_titles(row) if t in REUSE),None)
    if not reuse or stage!=reuse[1]:
        if stage in getattr(rules,'fallback_stages',()):result['status']='fallback'
        return result
    result['target']=str(music.parent/(prefix+'avi'))
    sources=[]
    for base in song_roots(root):
        if not base.is_dir():continue
        for group in base.iterdir():
            if not group.is_dir():continue
            for folder in group.iterdir():
                if not folder.is_dir():continue
                for source in source_movies(folder,reuse[0]):
                    if source!=Path(result['target']):sources.append(source)
    sources=sorted(set(sources))
    if sources and (len(sources)==1 or len({digest(p) for p in sources})==1):
        result['source']=str(sources[0]);result['target']=str(music.parent/(prefix+sources[0].suffix[1:].lower()))
    if existing:return result
    if Path(result['target']).exists():result['status']='occupied'
    elif result['source']:result['status']='copyable'
    else:result['status']='ambiguous' if sources else 'source_missing'
    return result

def plan(root,row,source=None):
    info=inspect(root,row)
    if info and source is not None:
        source=Path(source).resolve()
        if not source.is_file() or not source.stat().st_size or source.suffix.lower() not in VIDEO_EXTENSIONS:raise ValueError('対応形式かつ空でない動画ファイルを選択してください。')
        if not source.is_relative_to(Path(info['directory'])):song_folder(root,source.parent)
        target=Path(info['music']).parent/(Path(info['music']).name[:-3]+source.suffix[1:].lower())
        if info['status'] in ('ready','not_required') or target.exists():raise ValueError('配置先に同名ファイルがすでにあるか、曲用動画を使用しないステージです。')
        return dict(root=info['root'],row={k:row[k] for k in ('Dir','MusicPath','Title')},source=str(source),target=str(target),sha256=digest(source),explicit=True)
    if not info or info['status']!='copyable':raise ValueError('コピー元の動画が1つに特定でき、かつ配置先に同名ファイルがない場合のみ実行できます。')
    return dict(root=info['root'],row={k:row[k] for k in ('Dir','MusicPath','Title')},
                source=info['source'],target=info['target'],sha256=digest(info['source']))

def apply(proposal):
    stopped()
    # Re-read rules, source candidates and target existence immediately before writing.
    if plan(proposal['root'],proposal['row'],proposal['source'] if proposal.get('explicit') else None)!=proposal:raise ValueError('曲の構成が変更されました。詳細画面を開き直してください。')
    source=Path(proposal['source']);target=Path(proposal['target'])
    folder=BACKUPS/uuid.uuid4().hex;folder.mkdir(parents=True)
    record=dict(proposal,phase='pending');manifest=folder/'manifest.json'
    manifest.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
    created=False
    try:
        with target.open('xb') as output:
            created=True
            with source.open('rb') as incoming:shutil.copyfileobj(incoming,output)
        if digest(target)!=proposal['sha256']:raise ValueError('コピーした動画の整合性を確認できませんでした。')
        record['phase']='applied'
        manifest.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
    except Exception:
        if created and target.exists():target.unlink()
        raise
    return folder

def previous(root,row):
    directory=song_folder(root,row['Dir'])
    if not BACKUPS.exists():return None
    for folder in sorted(BACKUPS.iterdir(),key=lambda p:p.stat().st_mtime_ns,reverse=True):
        try:record=json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
        except (OSError,ValueError):continue
        if record.get('phase')=='applied' and record.get('root')==str(Path(root).resolve()) and Path(record['target']).parent.resolve()==Path(row['MusicPath']).resolve().parent and Path(record['row']['Dir']).resolve()==directory:
            return folder
    return None

def restore(folder):
    stopped();folder=Path(folder).resolve()
    if folder.parent!=BACKUPS.resolve():raise ValueError('復元用の記録を確認できません。')
    manifest=folder/'manifest.json';record=json.loads(manifest.read_text(encoding='utf-8'))
    if record.get('phase')!='applied':raise ValueError('この動画配置はすでに元に戻されているか、未完了の状態です。')
    root=Path(record['root']).resolve();row=record['row'];directory=song_folder(root,row['Dir'])
    target=Path(record['target']).resolve();music=Path(row['MusicPath']).resolve()
    if not music.is_relative_to(directory) or target.suffix.lower() not in VIDEO_EXTENSIONS or target!=music.parent/(music.name[:-3]+target.suffix[1:]):
        raise ValueError('復元対象が配置記録と一致しません。')
    if not target.is_file() or digest(target)!=record['sha256']:raise ValueError('配置後に動画ファイルが変更されているため、自動復元を中止しました。')
    target.unlink();record['phase']='restored'
    manifest.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
