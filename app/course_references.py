from games import game_path, describe
"""Audit course slots and journal reversible edits and retirements."""
import hashlib
import json
from pathlib import Path
import re
import uuid

from group_layout import containers, VERSIONS, propose
from library_backend import decode
from material_transaction import replace, stopped

TAG = re.compile(r'(?im)^[ \t]*#SONG\s*:\s*((?:\\.|[^:;\r\n])*)([^;]*);')
ART = re.compile(r'(?im)^[ \t]*#(?:BANNER|BACKGROUND|CDTITLE)[ \t]*:[ \t]*([^;\r\n]+);')
ALIASES = {'basic': 'easy', 'another': 'medium', 'trick':'medium', 'difficult': 'medium',
           'maniac': 'hard', 'heavy': 'hard', 'expert': 'hard', 'oni': 'challenge', 'smaniac': 'challenge',
           'standard': 'medium', 'light': 'easy','s-maniac':'challenge'}

def search_key(value):
    import unicodedata
    return re.sub(r'[^\w]+','',unicodedata.normalize('NFKC',value).casefold())

def reference_query(reference):
    token=reference.replace('\\','/').rsplit('/',1)[-1]
    return ''if key(token)in('*','random')else token

def search(catalog,query,difficulty,style):
    terms=[search_key(t)for t in query.split()if search_key(t)]
    matches=[s for s in catalog.songs if all(t in catalog.search_fields[s['Dir']]for t in terms)]
    return matches,[s for s in matches if catalog.eligible(s,difficulty,style)]


def course_paths(root):
    return sorted({p.resolve() for kind, base in containers(root) if kind == 'Courses'
                   for p in base.glob('**/*.crs') if p.is_file() and p.resolve().is_relative_to(base)})


# Match legacy names for lookup, but surface them for canonical CRS output.
from library_backend import _ALIASES, DIFFICULTIES, DDR_LABELS, SAVE_LEVEL, stepmania_codec, incompatible_name
ALIASES.update({alias:target.lower() for alias,target in _ALIASES.items()})

def course_level(value):
    token=key(value)
    if not token or token=='*' or re.fullmatch(r'\d+\s*(?:-|\.\.)\s*\d+',token):
        return ''
    if token in {v.lower() for v in DIFFICULTIES}:return ''
    return ALIASES.get(token,'?')

def key(value):
    return value.strip().replace('\\', '/').casefold()


def series(group):
    match=re.fullmatch(r'(\d+)\s*-\s*DDR\s+(.+)',group.strip(),re.I)
    if not match:return None
    # Courses and Songs can number A3 differently. Prefer the known release order.
    version,_=propose(group)
    return VERSIONS.index(version)+1 if version else int(match[1])

def initial_matches(matches,group):
    limit=series(group)
    if limit is None:return matches
    return [s for s in matches if (rank:=series(s['Group'])) is not None and rank<=limit]

class Catalog:
    def __init__(self, songs):
        self.songs = [s for s in songs if s.get('SimPath') and s.get('Charts')]
        self.search_fields={s['Dir']:search_key(' '.join(str(s.get(k,''))for k in('Group','Title','Subtitle','TitleTranslit','FolderName','Artist')))for s in self.songs}
        self.paths = {}
        for song in self.songs:
            full = ' '.join(filter(None, (song.get('Title'), song.get('Subtitle'))))
            translit=' '.join(filter(None,(song.get('TitleTranslit') or song.get('Title'),song.get('SubtitleTranslit') or song.get('Subtitle'))))
            for token in {song['FolderName'],full,translit,self.token(song)} - {''}:
                self.paths.setdefault(key(token), []).append(song)

    @staticmethod
    def token(song):
        return f"{song['Group']}/{song['FolderName']}"

    @staticmethod
    def eligible(song, difficulty, style):
        d = key(difficulty)
        rank = re.fullmatch(r'(\d+)\s*(?:-|\.\.)\s*(\d+)', d)
        for chart in song['Charts']:
            if not chart.get('HasSteps') or (style and chart['Style'].lower() != style):
                continue
            if d in ('', '*') or ALIASES.get(d, d) == ALIASES.get(key(chart['Difficulty']),key(chart['Difficulty'])):
                return True
            if rank and int(rank[1]) <= int(chart['Meter']) <= int(rank[2]):
                return True
        return False

    def matches(self, reference):
        token = key(reference)
        if token in ('*', 'random'):
            return self.songs
        if token.endswith('/*'):
            return [s for s in self.songs if key(s['Group']) == token[:-2]]
        return list({s['Dir']: s for s in self.paths.get(token, [])}.values())

    def slots(self, text, group=''):
        styles = re.search(r'(?im)^\s*#STYLE\s*:\s*(?:dance-)?(single|double)\s*;', text)
        style = 'dance-' + styles[1].lower() if styles else ''
        for match in TAG.finditer(text):
            ref = match[1].strip()
            difficulty = match[2][1:].split(':', 1)[0].strip() if match[2].startswith(':') else ''
            matches = self.matches(ref)
            eligible = [s for s in matches if self.eligible(s, difficulty, style)]
            dynamic = key(ref) in ('*', 'random') or key(ref).endswith('/*')
            preferred=matches
            proposed=None
            if not dynamic and len(matches)>1 and '/' not in key(ref):
                preferred=initial_matches(matches,group)
                if len(preferred)==1 and preferred[0] in eligible and course_level(difficulty)!='?':
                    token=self.token(preferred[0])
                    if not any(c in token for c in ':;\\\r\n') and len(self.matches(token))==1:
                        proposed=token
            if not ref or re.fullmatch(r'item\s*\d+', ref, re.I): state = '曲指定が空・仮指定'
            elif not matches: state = '曲が見つからない'
            elif proposed:state='参照先を固定可能'
            elif not dynamic and len(matches) > 1: state = '候補が複数'
            elif course_level(difficulty)=='?': state = '未登録の難易度表記'
            elif not eligible: state = '指定譜面がない'
            elif course_level(difficulty): state = '旧難易度表記'
            else: state = ''
            yield dict(reference=ref, difficulty=difficulty, style=style, state=state,
                       start=match.start(1), end=match.end(1), preferred=preferred, proposed=proposed, matches=matches, dynamic=dynamic, eligible=eligible)


def scan(root, catalog, cache=None):
    output = []
    codec=stepmania_codec(root)
    for path in course_paths(root):
        stat=path.stat()
        stamp=(stat.st_mtime_ns,stat.st_size)
        saved=cache.get(path) if cache is not None else None
        try:
            if saved and saved[0]==stamp:raw,text,encoding=saved[1:]
            else:
                raw=path.read_bytes()
                text,encoding=decode(raw)
                if cache is not None:cache[path]=(stamp,raw,text,encoding)
        except UnicodeError:
            output.append(dict(path=path, title=path.stem, slots=[], raw=raw, error='ファイルの文字コードを判別できません。文字コードを確認してください。'))
            continue
        title = re.search(r'(?im)^\s*#COURSE\s*:([^;]*);', text)
        slots = list(catalog.slots(text,path.parent.name))
        output.append(dict(path=path, title=title[1].strip() if title else path.stem,
                           slots=slots, raw=raw, text=text, encoding=encoding,
                           error=('StepManiaで読み込めない可能性のある名前' if incompatible_name(path.name,codec) or incompatible_name(path.parent.name,codec) else '' if slots else '曲指定が空・仮指定')))
    return output


def repair(course, slot_number, song, catalog, difficulty=None):
    slot = course['slots'][slot_number]
    token = catalog.token(song)
    if any(c in token for c in ':;\\\r\n') or len(catalog.matches(token)) != 1:
        raise ValueError('同名の候補が複数あるため、この曲を1つに特定できません。')
    chosen=slot['difficulty'] if difficulty is None else difficulty
    if difficulty is not None and chosen not in ('Beginner','Easy','Medium','Hard','Challenge','Edit'):
        raise ValueError('難易度の指定が不正です。')
    if not catalog.eligible(song, chosen, slot['style']):
        raise ValueError('指定譜面がありません。')
    text = course['text']
    old = text[slot['start']:slot['end']]
    tail = old[len(old.rstrip()):]
    end=slot['end'];suffix=text[end:]
    if difficulty is not None:
        # Replace only the difficulty field; leave attacks, rate and other slots intact.
        match=re.match(r':([^:;]*)',suffix)
        if match:
            field=match[1];lead=field[:len(field)-len(field.lstrip())];trail=field[len(field.rstrip()):]
            suffix=':'+lead+chosen+trail+suffix[match.end():]
        else:suffix=':'+chosen+suffix
    return (text[:slot['start']] + token + tail + suffix).encode(course['encoding'])


def history(root):
    return game_path(Path(root), 'Save/SongManager/course-history')


def fingerprint(raw):
    return hashlib.sha256(raw).hexdigest()


def private_art(root, path, raw):
    """Archive an explicitly named, same-stem asset only if no other course uses it."""
    try:text,_=decode(raw)
    except UnicodeError:return []
    candidates=[]
    for name in ART.findall(text):
        candidate=(path.parent/name.strip()).resolve()
        if candidate.parent==path.parent and candidate.stem.casefold()==path.stem.casefold() and candidate.suffix.lower() in ('.png','.jpg','.jpeg','.webp','.bmp') and candidate.is_file():
            candidates.append(candidate)
    for other in course_paths(root):
        if other==path:continue
        try:other_text,_=decode(other.read_bytes())
        except UnicodeError:return []
        shared={(other.parent/name.strip()).resolve() for name in ART.findall(other_text)}
        if other.parent==path.parent:
            shared.update(p for p in candidates if p.stem.casefold()==other.stem.casefold())
        candidates=[p for p in candidates if p not in shared]
    return list(dict.fromkeys(candidates))


def apply(root, course, after=None):
    stopped()
    path = course['path']
    if path not in course_paths(root):
        raise ValueError('対象コースが読み込み範囲にありません。')
    raw = path.read_bytes()
    if raw != course['raw']:
        raise ValueError('コースが変更されました。再チェックしてください。')
    directory = history(root) / uuid.uuid4().hex
    directory.mkdir(parents=True)
    (directory / 'before.crs').write_bytes(raw)
    assets=private_art(root,path,raw) if after is None else []
    art=[(p,p.read_bytes()) for p in assets]
    record = dict(path=str(path), before=fingerprint(raw), after=fingerprint(after) if after is not None else None,
                  art=[dict(name=p.name,sha256=fingerprint(data)) for p,data in art])
    (directory / 'plan.json').write_text(json.dumps(record), encoding='utf-8')
    if after is None:
        for i,(_,data) in enumerate(art):(directory/f'art-{i}').write_bytes(data)
        removed=[]
        try:
            for p,data in art:
                if p.read_bytes()!=data:raise ValueError('コース画像が変更されています。')
                p.unlink();removed.append((p,data))
            path.unlink()
        except OSError:
            for p,data in removed:replace(p,data)
            raise
        except ValueError:
            for p,data in removed:replace(p,data)
            raise
    else:
        replace(path, after)
    from managed_updates import record_paths
    record_paths([path])
    (directory / 'applied').touch()
    return directory


def retire_many(root,targets):
    """Review a batch first and roll back completed retirements if any later one fails."""
    stopped();paths=course_paths(root)
    if len({c['path']for c in targets})!=len(targets):raise ValueError('対象コースが重複しています。')
    for course in targets:
        if course['path']not in paths or course['path'].read_bytes()!=course['raw']:raise ValueError('コースが変更されました。再チェックしてください。')
    done=[]
    try:
        for course in targets:done.append(apply(root,course))
    except Exception as error:
        failures=[]
        for directory in reversed(done):
            try:restore(root,directory)
            except Exception:failures.append(str(directory))
        if failures:raise RuntimeError(f'一部のコースを元に戻せませんでした。以下のフォルダを確認してください：{'\n'.join(failures)}')from error
        raise
    return done

def restore(root, directory):
    stopped()
    if directory.resolve().parent != history(root).resolve() or not (directory / 'applied').exists():
        raise ValueError('復元履歴を確認できません。')
    record = json.loads((directory / 'plan.json').read_text(encoding='utf-8'))
    if 'batch' in record:return _restore_difficulties(root,directory,record['batch'])
    path = Path(record['path']).resolve()
    if not any(kind == 'Courses' and path.is_relative_to(base) for kind, base in containers(root)):
        raise ValueError('元のコースフォルダが読み込み範囲にありません。')
    current = fingerprint(path.read_bytes()) if path.exists() else None
    raw = (directory / 'before.crs').read_bytes()
    if current != record['after'] or fingerprint(raw) != record['before']:
        raise ValueError('適用後にコースファイルが編集されたか、バックアップ内容と一致しないため復元できません。')
    art=[]
    for i,item in enumerate(record.get('art',[])):
        target=(path.parent/item['name']).resolve();data=(directory/f'art-{i}').read_bytes()
        if target.parent!=path.parent or target.exists() or fingerprint(data)!=item['sha256']:
            raise ValueError('コース画像を復元できません。')
        art.append((target,data))
    for target,data in art:replace(target,data)
    replace(path, raw)
    (directory / 'applied').unlink()

def difficulty_changes(targets, mapping):
    """Only change literal difficulty tokens in #SONG. Keep original bytes elsewhere."""
    changes=[]
    for course in targets:
        text=course.get('text','')
        edits=[]
        for index,m in enumerate(TAG.finditer(text),1):
            field=re.match(r':([^\r\n:;]*)',m[2])
            if not field:continue
            value=field[1]
            old=value.strip()
            if not old or course_level(old)=='':continue
            new=mapping.get(key(old))
            if not new:continue
            if new not in DIFFICULTIES:raise ValueError('変更後の難易度が不正です。')
            start=m.start(2)+1+len(value)-len(value.lstrip())
            edits.append((start,start+len(old),new,index,m[1].strip(),old))
        if not edits:continue
        if text.encode(course['encoding'])!=course['raw']:
            raise ValueError(f"{course['path']} の文字コードを保持できません。")
        for a,b,new,*_ in reversed(edits):
            text=text[:a]+new+text[b:]
        changes.append((course,text.encode(course['encoding']),edits))
    return changes


def _batch_write(items,finish):
    from managed_updates import record_paths
    done=[]
    try:
        for path,before,after in items:
            if path.read_bytes()!=before:raise ValueError(f'{path} が変更されています。再チェックしてください。')
            replace(path,after)
            done.append((path,before,after))
        record_paths([p for p,_,_ in done])
        finish()
    except Exception as error:
        failed=[]
        for path,before,after in reversed(done):
            try:
                if path.read_bytes()!=after:raise ValueError()
                replace(path,before)
            except Exception:failed.append(str(path))
        if failed:raise RuntimeError('復旧が必要なファイル\n'+'\n'.join(failed)) from error
        raise


def reference_changes(targets):
    result=[]
    for course in targets:
        edits=[]
        text=course.get('text','')
        for index,slot in enumerate(course['slots'],1):
            if not slot.get('proposed'):continue
            a,b=slot['start'],slot['end']
            end=b-len(text[a:b])+len(text[a:b].rstrip())
            edits.append((a,end,slot['proposed'],index,slot['reference']))
        if not edits:continue
        encoding=course['encoding']
        if text.encode(encoding)!=course['raw']:raise ValueError(str(course['path']))
        for a,b,new,*_ in reversed(edits):text=text[:a]+new+text[b:]
        result.append((course,text.encode(encoding),edits))
    return result

def apply_difficulties(root,changes,kind='difficulty'):
    stopped()
    allowed=set(course_paths(root))
    items=[]
    for course,after,_ in changes:
        path=course['path']
        if path not in allowed or path.read_bytes()!=course['raw']:
            raise ValueError(f'{path} が変更されています。再チェックしてください。')
        allowed.remove(path)
        items.append((path,course['raw'],after))
    if not items:raise ValueError('変更対象がありません。')
    directory=history(root)/uuid.uuid4().hex
    directory.mkdir(parents=True)
    batch=[]
    for i,(path,before,after) in enumerate(items):
        (directory/f'before-{i}.crs').write_bytes(before)
        batch.append(dict(path=str(path),before=fingerprint(before),after=fingerprint(after)))
    (directory/'plan.json').write_text(json.dumps(dict(batch=batch,kind=kind)),encoding='utf-8')
    _batch_write(items,(directory/'applied').touch)
    return directory


def _restore_difficulties(root,directory,batch):
    allowed=set(course_paths(root))
    items=[]
    for i,entry in enumerate(batch):
        path=Path(entry['path']).resolve()
        if path not in allowed:raise ValueError(f'{path} が対象範囲外です。')
        allowed.remove(path)
        current=path.read_bytes()
        original=(directory/f'before-{i}.crs').read_bytes()
        if fingerprint(current)!=entry['after'] or fingerprint(original)!=entry['before']:
            raise ValueError(f'{path} またはバックアップが変更されています。')
        items.append((path,current,original))
    _batch_write(items,(directory/'applied').unlink)
