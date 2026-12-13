"""Remember only edits actually made through Manager, never infer authorship."""
import json
from pathlib import Path
import re
import hashlib
from games import HERE

FILE=HERE/'managed-song-edits.json'

def load():
    try:return json.loads(FILE.read_text(encoding='utf-8'))
    except FileNotFoundError:return {}

def record(path,before,after):
    path=Path(path)
    if path.suffix.lower() not in ('.sm','.ssc','.lua') or before==after:return
    if path.resolve().is_relative_to(HERE.resolve()):return
    data=load();key=str(path.resolve());entry=data.setdefault(key,{'tags':{}})
    if path.suffix.lower() in ('.sm','.ssc') and before is not None:
        try:a=before.decode('utf-8-sig');b=after.decode('utf-8-sig')
        except UnicodeError:return
        for tag in ('GENRE','TITLE','TITLETRANSLIT','ARTIST','ARTISTTRANSLIT'):
            old=re.search(r'(?i)#'+tag+r':([^;]*);',a);new=re.search(r'(?i)#'+tag+r':([^;]*);',b)
            if new and (not old or new[1]!=old[1]):entry['tags'][tag]=new[1]
            elif old and not new:entry['tags'][tag]=''
    entry['installed']=hashlib.sha256(after).hexdigest()
    temp=FILE.with_suffix('.tmp');temp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');temp.replace(FILE)

def restore_tags(path,data):
    path=Path(path);saved=load();entry=saved.get(str(path.resolve()),{})
    # A RandomAudio conversion replaces its SM with an SSC at the same stem.
    # Carry prior title/genre edits forward without rewriting unrelated history.
    if path.suffix.lower()=='.ssc'and not path.with_suffix('.sm').exists()and(path.parent/'Random/selection.tsv').is_file():
        oldkey=str(path.with_suffix('.sm').resolve()).casefold()
        previous=next((v for k,v in saved.items()if k.casefold()==oldkey),{})
        entry=dict(entry,tags=dict(previous.get('tags',{}),**entry.get('tags',{})))
    if not entry.get('tags'):return data,False
    try:text=data.decode('utf-8-sig')
    except UnicodeError:return data,False
    for key,value in entry['tags'].items():
        pattern=r'(?i)#'+re.escape(key)+r':[^;]*;'
        if value=='':text=re.sub(pattern,'',text)
        else:text=re.sub(pattern,lambda _: '#'+key+':'+value+';',text) if re.search(pattern,text) else '#'+key+':'+value+';\n'+text
    return text.encode('utf-8'),True
