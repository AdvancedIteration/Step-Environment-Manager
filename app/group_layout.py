from games import game_path, describe
"""Reviewed group renames with unchanged chart identities and guarded save paths."""
from pathlib import Path
import configparser
import gzip
import hashlib
import json
import re
import unicodedata
import uuid
import xml.etree.ElementTree as ET
from material_transaction import digest,replace,snapshot,stopped

HERE=Path(__file__).resolve().parent
BACKUPS=HERE/'backups/group-layout'
VERSIONS=['1st','2ndMIX','3rdMIX','4thMIX','5thMIX','MAX','MAX2','EXTREME','SuperNOVA','SuperNOVA2','X','X2','X3 VS 2ndMIX','2013','2014','A','A20','A20 PLUS','GRAND PRIX','A3','WORLD']
CANONICAL=[f'{i:02d} - DDR {v}' for i,v in enumerate(VERSIONS,1)]
TEXT={'.xml','.lua','.json','.ini','.txt','.crs','.sm','.ssc','.dwi','.cfg'}

def valid_name(name):
    if not name.strip() or name!=name.strip() or name in ('.','..') or name.endswith(('.', ' ')) or any(c in name for c in '<>:"/\\|?*') or any(ord(c)<32 for c in name):raise ValueError('フォルダ名が不正です。')
    if name.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]}:raise ValueError('フォルダ名が不正です。')
    return name

def propose(name):
    normalized=unicodedata.normalize('NFKC',name)
    raw=re.sub(r'^\s*\d+\s*[-_]\s*','',normalized).strip()
    raw=re.sub(r'^(?:dance\s*dance\s*revolution|ddr)\s*','',raw,flags=re.I)
    # Match the most specific release first; aliases must consume whole tokens.
    aliases={v:[re.escape(v)] for v in VERSIONS}
    aliases['1st']+=[r'1st\s*mix'];aliases['X3 VS 2ndMIX']=[r'X3(?:\s*(?:VS|versus)\s*2nd\s*MIX)?']
    aliases['MAX']+=['DDRMAX'];aliases['MAX2']+=['DDRMAX2']
    for version in sorted(VERSIONS,key=lambda v:len(v),reverse=True):
        for alias in sorted(aliases[version],key=len,reverse=True):
            match=re.match('(?:'+alias.replace(r'\ ',r'\s*')+r')(?=$|[\s(_-])',raw,re.I)
            if match:
                extra=raw[match.end():].strip(' ()_-')
                target=CANONICAL[VERSIONS.index(version)]+(' ('+extra+')' if extra else '')
                canonical=CANONICAL[VERSIONS.index(version)]
                if name.casefold().startswith(canonical.casefold()) and (len(name)==len(canonical) or name[len(canonical)] in ' (-'):
                    target=name
                return version,target
    return '',name

def containers(root):
    from games import mounts
    return [(kind,p) for kind in ('Songs','Courses') for p in mounts(root,kind)]

def scan(root):
    rows=[]
    for kind,base in containers(root):
        for path in sorted(base.iterdir(),key=lambda p:p.name.casefold()):
            if not path.is_dir():continue
            version,target=propose(path.name)
            rows.append(dict(kind=kind,base=str(base),old=path.name,new=target,version=version,selected=bool(version and target!=path.name),status='要確認' if path.is_symlink() or path.is_junction() else '候補あり' if version else '対象外'))
    return rows

def related_roots(root):
    from games import related
    return related(root)

def virtual_mount(engine,kind,base):
    return kind if base==(engine/kind).resolve() else 'Additional'+kind

def tree_state(folder):
    result={}
    for path in Path(folder).rglob('*'):
        if path.is_symlink() or path.is_junction():raise ValueError('シンボリックリンクやジャンクションを含むフォルダは手動で確認してください。')
        if path.is_file():
            st=path.stat()
            with path.open('rb') as stream:sha=hashlib.file_digest(stream,'sha256').hexdigest()
            result[path.relative_to(folder).as_posix()]=[st.st_size,sha]
    return result

def decode(data):
    for encoding in ('utf-8-sig','utf-16' if data.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8','cp932'):
        try:
            text=data.decode(encoding)
            return text, ('utf-8-sig' if data.startswith(b'\xef\xbb\xbf') else 'utf-8') if encoding=='utf-8-sig' else encoding
        except UnicodeError:pass
    return None,None

def rewrite(text,mappings):
    replacements={}
    for old,new in mappings:
        for before,after in ((old,new),(old.replace('/','\\'),new.replace('/','\\')),(old.replace('/','\\\\'),new.replace('/','\\\\'))):replacements[before]=after
    if not replacements:return text
    pattern=re.compile('|'.join(re.escape(k) for k in sorted(replacements,key=len,reverse=True)),re.I)
    lookup={k.casefold():v for k,v in replacements.items()}
    text=pattern.sub(lambda m:lookup[m.group().casefold()],text)
    # Some JSON/XML fields store the directory without a final slash.
    terminal={k.rstrip('/\\'):v.rstrip('/\\')for k,v in replacements.items()}
    pattern=re.compile('(?:'+'|'.join(re.escape(k)for k in sorted(terminal,key=len,reverse=True))+r''')(?=$|["'<>\r\n;])''',re.I)
    lookup={k.casefold():v for k,v in terminal.items()}
    return pattern.sub(lambda m:lookup[m.group().casefold()],text)

def plan(root,rows,roots=None,song_moves=None):
    root=Path(root).resolve();roots=[Path(p).resolve() for p in (roots or related_roots(root))]
    if root not in roots:raise ValueError('対象のゲーム本体とテーマを確認してください。')
    allowed={(k,str(p)) for k,p in containers(root)};moves=[];targets=set()
    for row in rows:
        if not row.get('selected') or row['old']==row['new']:continue
        if (row['kind'],row['base']) not in allowed:raise ValueError('Unsafe group container')
        valid_name(row['old']);valid_name(row['new'])
        source=Path(row['base'])/row['old'];target=source.with_name(row['new'])
        if not source.is_dir():raise ValueError('確認後に対象ファイルが変更されました。もう一度確認してください。')
        if source.is_symlink() or source.is_junction():raise ValueError('シンボリックリンクやジャンクションを含むフォルダは手動で確認してください。')
        if target.exists() and target.resolve()!=source.resolve():raise ValueError('変更先フォルダが既に存在します。')
        if str(target).casefold() in targets:raise ValueError('変更先フォルダが重複しています。')
        targets.add(str(target).casefold())
        moves.append(dict(source=str(source),target=str(target),kind=row['kind'],old=row['old'],new=row['new'],state=tree_state(source)))
    if song_moves:
        sources_seen=set()
        for row in song_moves:
            source=Path(row['source']).resolve();target=Path(row['target']).resolve()
            if str(source).casefold()in sources_seen:raise ValueError('同じ曲フォルダに複数の移動先があります。配布元の対応付けを確認してください。')
            sources_seen.add(str(source).casefold())
            if source.is_symlink()or source.is_junction()or source.parent.is_symlink()or source.parent.is_junction():raise ValueError('リンクされた曲フォルダは自動移動できません。')
            bases=[p for k,p in containers(root) if k=='Songs' and source.is_relative_to(p)]
            if len(bases)!=1:raise ValueError('移動元のSongsを特定できません。')
            base=bases[0]
            if source==target:continue
            if len(source.relative_to(base).parts)!=2 or not target.is_relative_to(base) or len(target.relative_to(base).parts)!=2:raise ValueError('同じSongs内の曲フォルダ間だけ移動できます。')
            valid_name(target.parent.name);valid_name(target.name)
            if target.exists() or str(target).casefold() in targets:raise ValueError('移動先の曲フォルダが既に存在します。同名曲は統合しません。')
            targets.add(str(target).casefold())
            moves.append(dict(source=str(source),target=str(target),base=str(base),kind='Songs',old=source.relative_to(base).as_posix(),new=target.relative_to(base).as_posix(),state=tree_state(source)))
    patches=[];seen=set();warnings=[];root_states={}
    for engine in roots:
        maps=[];short=[]
        for move in moves:
            for kind,base in containers(engine):
                if kind==move['kind'] and base==Path(move.get('base',str(Path(move['source']).parent))):
                    mount=virtual_mount(engine,kind,base)
                    maps.append((mount+'/'+move['old']+'/',mount+'/'+move['new']+'/'))
                    if kind=='Songs':short.append((move['old']+'/',move['new']+'/'))
            maps.append((move['source'].replace('\\','/')+'/',move['target'].replace('\\','/')+'/'))
        if not maps:continue
        paths=[]
        for area in ('Save','CSDataSave','CSRealScore','Courses'):
            base=game_path(engine,area)
            if base.is_dir():paths.extend(p for p in base.rglob('*') if p.is_file() and '.bak' not in p.name and p.suffix.lower() not in ('.sig','.db'))
        for _,base in containers(engine):
            if base.is_dir():paths.extend(p for p in base.rglob('*') if p.is_file() and p.suffix.lower() in TEXT)
        # Keep saved correspondences and sync baselines aligned with the moved paths.
        for name in ('song-update-history.json','managed-song-edits.json','song-update-checks.json','user-simfile-installs.json'):
            if (HERE/name).is_file():paths.append(HERE/name)
        from save_group import engine_key
        for folder in (HERE/'save-sync-state/groups').glob('*'):
            if next(folder.glob('*-'+engine_key(engine)+'.xml'),None):paths.extend(folder.glob('*.xml'))
        root_states[str(engine)]={}
        for path in dict.fromkeys(paths):
            if path.is_symlink():raise ValueError('シンボリックリンクやジャンクションを含むフォルダは手動で確認してください。')
            before=path.read_bytes();root_states[str(engine)][str(path)]=digest(before)
            zipped=path.name.lower().endswith('.xml.gz')
            data=gzip.decompress(before) if zipped else before
            text,encoding=decode(data)
            if text is None:
                if any(old.encode('utf-8').lower() in data.lower() for old,_ in maps):raise ValueError('パス参照を含むファイルに未対応の文字コード・形式のものがあります。')
                continue
            updated=rewrite(text,maps)
            if path.name in ('song-update-history.json','managed-song-edits.json','song-update-checks.json','user-simfile-installs.json'):
                def mapped_json(value):
                    def path_value(part):
                        mapped=str(_mapped(part,moves))
                        return mapped.casefold()if part==part.casefold()else mapped
                    if isinstance(value,dict):return {mapped_json(k):mapped_json(v) for k,v in value.items()}
                    if isinstance(value,list):return [mapped_json(v) for v in value]
                    if isinstance(value,str):
                        if '|'in value:return '|'.join(path_value(part)if Path(part).is_absolute()else part for part in value.split('|'))
                        if Path(value).is_absolute():return path_value(value)
                    return value
                updated=json.dumps(mapped_json(json.loads(text)),ensure_ascii=False,indent=2)
            group_pairs=[(m['old'],m['new']) for m in moves if any(base==Path(m['source']).parent for _,base in containers(engine))]
            if path.name=='LevelConvertGroups.cfg':
                for old,new in group_pairs:updated=updated.replace(old.casefold().encode('utf-8').hex(),new.casefold().encode('utf-8').hex())
            for old,new in group_pairs:
                for key in ('LastSongGroup','LastCourseGroup','PreferredSongGroup','PreferredCourseGroup','groupName','songGroup','courseGroup'):
                    updated=re.sub(r'(<'+key+r'>)'+re.escape(old)+r'(</'+key+r'>)',lambda m:m[1]+new+m[2],updated,flags=re.I)
                    updated=re.sub(r'([\[\s]*["\']'+key+r'["\']\s*\]?\s*[:=]\s*["\'])'+re.escape(old)+r'(["\'])',lambda m:m[1]+new+m[2],updated,flags=re.I)
            if path.suffix.lower()=='.crs':
                updated=re.sub(r'(?im)(#SONG\s*:\s*)([^;]+)',lambda m:m[1]+rewrite(m[2],short),updated)
                for move in moves:
                    if move.get('base') and move['kind']=='Songs':
                        updated=re.sub(r'(?im)(#SONG\s*:\s*)'+re.escape(move['old'])+r'(?=\s*[:;])',lambda m:m[1]+move['new'],updated)
            if updated==text:continue
            if path.suffix.lower() not in TEXT and not zipped:raise ValueError('パス参照を含むファイルに未対応の文字コード・形式のものがあります。')
            if path.name.lower() in ('stats.xml','stats.xml.gz'):
                # Native UserTable stores Lua text without XML escaping.
                ET.fromstring(re.sub(r'(?s)<UserTable>.*?</UserTable>','<UserTable/>',text))
                if list(path.parent.glob('*.sig')):raise ValueError('署名ファイル（.sig）付きのセーブデータは自動更新できません。')
            after=updated.encode(encoding)
            if zipped:after=gzip.compress(after,mtime=0)
            actual=path.resolve()
            if str(actual) in seen:continue
            seen.add(str(actual));patches.append(dict(path=str(actual),before=digest(before),after=after.hex()))
    return dict(root=str(root),roots=list(map(str,roots)),rows=rows,moves=moves,patches=patches,root_states=root_states,warnings=warnings,song_moves=song_moves)

def _mapped(path,moves,reverse=False):
    path=Path(path)
    for m in moves:
        source,target=(Path(m['target']),Path(m['source'])) if reverse else (Path(m['source']),Path(m['target']))
        if path.is_relative_to(source):return target/path.relative_to(source)
    return path

def temporary(source,target):
    paths=sorted((str(source).casefold(),str(target).casefold()))
    return Path(source).parent/('.a3-group-'+digest('|'.join(paths).encode())[:20])

def _move(source,target):
    source,target=Path(source),Path(target)
    if source.parent.resolve()!=target.parent.resolve() and source.parent.parent.resolve()!=target.parent.parent.resolve():raise ValueError('Unsafe group move')
    # A temporary sibling also handles Windows case-only renames.
    temp=temporary(source,target)
    if temp.exists():raise ValueError('中断した処理を先に復元してください。')
    target.parent.mkdir(parents=True,exist_ok=True)
    source.rename(temp)
    try:temp.rename(target)
    except BaseException:temp.rename(source);raise

def apply(reviewed,backups=None):
    stopped();backups=Path(backups or BACKUPS)
    fresh=plan(reviewed['root'],reviewed['rows'],reviewed['roots'],reviewed.get('song_moves'))
    if fresh!=reviewed:raise ValueError('変更案の確認後にファイルが変更されました。もう一度確認してください。')
    if not reviewed['moves']:return None
    folder=backups/uuid.uuid4().hex;folder.mkdir(parents=True)
    record=dict(plan=reviewed,moved=[],written=[],status='pending')
    for i,p in enumerate(reviewed['patches']):(folder/f'{i}.before').write_bytes(Path(p['path']).read_bytes())
    def journal():replace(folder/'journal.json',json.dumps(record,ensure_ascii=False,indent=2).encode('utf-8'))
    journal()
    try:
        for i,p in enumerate(reviewed['patches']):
            if digest(Path(p['path']).read_bytes())!=p['before']:raise ValueError('変更案の確認後にファイルが変更されました。もう一度確認してください。')
            record['written'].append(i);journal();replace(Path(p['path']),bytes.fromhex(p['after']))
        for i,m in enumerate(reviewed['moves']):
            record['moved'].append(i);journal();_move(m['source'],m['target'])
        record['after_groups']={m['target']:tree_state(m['target']) for m in reviewed['moves']}
        record['after_saves']={str(engine):{str(p.resolve()):digest(p.read_bytes()) for p in game_path(engine,'Save').rglob('*') if p.is_file() and '.bak' not in p.name and p.suffix.lower() not in ('.sig','.db')} for engine in reviewed['roots']}
        record['status']='complete';journal()
        from managed_updates import record_paths
        record_paths([m['source'] for m in reviewed['moves']]+[m['target'] for m in reviewed['moves']])
        # Cache keys contain the group path. The renamed path is a cache miss;
        # do not edit chart hashes or serialize a whole live cache database.
        return str(folder)
    except BaseException:
        recover(folder);raise

def recover(folder):
    folder=Path(folder);record=json.loads((folder/'journal.json').read_text(encoding='utf-8'));p=record['plan']
    # Validate everything before any rollback, including a partial apply.
    for i in record['written']:
        patch=p['patches'][i];physical=[]
        for j in record['moved']:
            m=dict(p['moves'][j]);temp=temporary(m['source'],m['target'])
            if temp.is_dir():m['target']=str(temp);physical.append(m)
            elif Path(m['target']).is_dir():physical.append(m)
        path=_mapped(patch['path'],physical)
        current=snapshot(path)
        if current is None or digest(current) not in (patch['before'],digest(bytes.fromhex(patch['after']))):raise ValueError('適用後にファイルが変更されているため復元できません。')
        if digest((folder/f'{i}.before').read_bytes())!=patch['before']:raise ValueError('バックアップファイルの照合に失敗しました。')
    for i in reversed(record['moved']):
        m=p['moves'][i];source,target=Path(m['source']),Path(m['target'])
        temp=temporary(source,target)
        if temp.is_dir() and not source.exists() and not target.exists():temp.rename(source)
        elif source==target and source.name!=target.name and target.exists():_move(target,source)
        elif not source.exists() and target.is_dir():_move(target,source)
        elif source.exists() and target.exists() and source.resolve()!=target.resolve():raise ValueError('変更先フォルダが既に存在します。')
    for i in reversed(record['written']):replace(Path(p['patches'][i]['path']),(folder/f'{i}.before').read_bytes())
    record['status']='restored';replace(folder/'journal.json',json.dumps(record,ensure_ascii=False,indent=2).encode('utf-8'))
    from managed_updates import record_paths
    record_paths([m['source'] for m in p['moves']]+[m['target'] for m in p['moves']])
    return str(folder)

def restore(folder):
    stopped();folder=Path(folder);record=json.loads((folder/'journal.json').read_text(encoding='utf-8'))
    if record['status']=='restored':raise ValueError('復元済みです。')
    if record['status']=='complete':
        for group,expected in record.get('after_groups',{}).items():
            if not Path(group).is_dir() or tree_state(group)!=expected:raise ValueError('適用後にファイルが変更されているため復元できません。')
        for engine,expected in record.get('after_saves',{}).items():
            current={str(p.resolve()):digest(p.read_bytes()) for p in game_path(engine,'Save').rglob('*') if p.is_file() and '.bak' not in p.name and p.suffix.lower() not in ('.sig','.db')}
            if current!=expected:raise ValueError('適用後にファイルが変更されているため復元できません。')
        # Block after gameplay/settings edits, including new profile records.
        p=record['plan']
        for engine,files in p['root_states'].items():
            for filename,expected in files.items():
                path=_mapped(filename,p['moves']);patch=next((q for q in p['patches'] if q['path']==str(Path(filename).resolve())),None)
                expected=digest(bytes.fromhex(patch['after'])) if patch else expected
                if snapshot(path) is None or digest(path.read_bytes())!=expected:raise ValueError('適用後にファイルが変更されているため復元できません。')
    return recover(folder)

def history(root):
    out=[]
    for folder in BACKUPS.glob('*'):
        try:record=json.loads((folder/'journal.json').read_text(encoding='utf-8'))
        except (OSError,ValueError):continue
        if record['plan']['root']==str(Path(root).resolve()) and record['status']!='restored':out.append(str(folder))
    return sorted(out,reverse=True)
