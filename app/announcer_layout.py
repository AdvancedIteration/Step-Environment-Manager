"""The A3 theme owns focus voices; the engine's confirm directories must be empty."""
from pathlib import Path
import hashlib

EXTENSIONS={'.mp3','.ogg','.wav','.flac'}

def duplicates(root):
    base=Path(root)/'Announcers/DDR A'
    return [p for style in ('Single','Double','Versus')
            for p in (base/('ScreenSelectStyle comment '+style)).glob('*')
            if p.is_file() and p.suffix.lower() in EXTENSIONS]

def removal_plan(root,expected,pending):
    root=Path(root);changes=[];blocked=[]
    incoming={name:source for name,source in pending}
    for path in duplicates(root):
        style=path.parent.name.split()[-1]
        targets=[e for e in expected if '/style voice '+style+'/' in e['path']]
        safe=False
        for entry in targets:
            target=root/entry['path'];source=incoming.get(entry['path'],target)
            if source.is_file() and hashlib.sha256(source.read_bytes()).hexdigest()==entry['sha256']:
                safe=True;break
        if safe:changes.append(path.relative_to(root).as_posix())
        else:blocked.append(dict(path=path.relative_to(root).as_posix(),reason='カーソル移動時の音声（style voice）が確認できないため、決定時の音声ファイルの退避を見送りました。'))
    return changes,blocked

def validate_removal(root,relative):
    path=Path(relative)
    if len(path.parts)!=4 or path.parts[:2]!=('Announcers','DDR A') or path.parts[2] not in ['ScreenSelectStyle comment '+s for s in ('Single','Double','Versus')] or path.suffix.lower() not in EXTENSIONS:
        raise ValueError('Invalid announcer backup path.')
    full=Path(root)/path
    if full.is_symlink() or full.parent.is_symlink() or full.parent.is_junction():raise ValueError('Announcer folders containing symbolic links or junctions require manual review.')
    return full
