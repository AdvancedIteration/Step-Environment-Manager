"""User-editable release/source registry. Main DDR numbers are immutable defaults."""
import json
import re
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from games import HERE
from group_layout import valid_name

FILE=HERE/'song-sources.json'
DATA=[(37,'01 - DDR 1st'),(32,'02 - DDR 2ndMIX'),(38,'03 - DDR 3rdMIX'),(39,'04 - DDR 4thMIX'),(30,'05 - DDR 5thMIX'),(40,'06 - DDR MAX'),(31,'07 - DDR MAX2'),(41,'08 - DDR EXTREME'),(1,'09 - DDR SuperNOVA'),(77,'10 - DDR SuperNOVA2'),(295,'11 - DDR X'),(546,'12 - DDR X2'),(802,'13 - DDR X3 VS 2ndMIX'),(845,'14 - DDR 2013'),(864,'15 - DDR 2014'),(1148,'16 - DDR A'),(1292,'17 - DDR A20'),(1293,'18 - DDR A20 PLUS'),(1509,'20 - DDR A3'),(1709,'21 - DDR WORLD')]
BRANCHES=[(352,'02.10 - DDR 2ndMIX LINK VERSION','02 - DDR 2ndMIX'),(353,'02.20 - DDR 2ndMIX CLUB VERSION','02 - DDR 2ndMIX'),(354,'02.30 - DDR 2ndMIX CLUB VERSION 2','02 - DDR 2ndMIX'),(346,'02.40 - DDR Solo BASS MIX','04 - DDR 4thMIX'),(345,'03.10 - DDR Solo 2000','04 - DDR 4thMIX'),(344,'03.20 - DDR 3rdMIX PLUS','03 - DDR 3rdMIX'),(303,'04.10 - DDR 4thMIX PLUS','04 - DDR 4thMIX')]

def category_id(value):
    value=str(value).strip()
    if value.isdecimal() and int(value)>0:return int(value)
    p=urlparse(value)
    if p.hostname not in ('zenius-i-vanisher.com','www.zenius-i-vanisher.com'):raise ValueError('ZIvのカテゴリURLまたはcategoryidを指定してください。')
    try:return category_id(parse_qs(p.query)['categoryid'][0])
    except (KeyError,IndexError):raise ValueError('URLに categoryid が含まれていません。')

def load():
    if FILE.exists():return json.loads(FILE.read_text(encoding='utf-8'))
    return {'schema_version':1,'categories':[dict(id=i,title=n,group=n,separate_group=n,merged_group=n,separate=False) for i,n in DATA]+[dict(id=i,title=n,group=merged,separate_group=n,merged_group=merged,separate=False) for i,n,merged in BRANCHES]}

def load_for(root):
    """Existing installation names win over defaults; inspection never moves files."""
    from games import mounts
    from group_layout import propose
    data=load();groups=list(dict.fromkeys(p.name for b in mounts(root,'Songs') for p in b.iterdir() if p.is_dir()))
    for row in data['categories']:
        if FILE.exists():continue
        candidates=[g for g in groups if g.casefold()==row['group'].casefold()]
        if not candidates:
            candidates=[g for g in groups if group_key(g)==group_key(row['group']) and propose(g)[0]==propose(row['group'])[0]]
        if len(candidates)==1:row['group']=candidates[0]
    return data

def save(data):
    ids=set()
    for row in data['categories']:
        row['id']=category_id(row['id']);valid_name(row['group'])
        if row['id'] in ids:raise ValueError('同じカテゴリIDが重複しています。')
        ids.add(row['id'])
    from material_transaction import replace
    replace(FILE,json.dumps(data,ensure_ascii=False,indent=2).encode('utf-8'))

def group_key(name):
    m=re.match(r'^\s*(\d+)(?:\.(\d+))?\s*-\s*DDR\s+\S',name,re.I)
    return (int(m[1]),int(m[2]or 0)) if m else None

def suggest(title,major=22,minor=0,numbered=True):
    title=re.sub(r'\s*\([^)]*\)\s*',' ',title)
    title=re.sub(r'dance\s*dance\s*revolution','DDR',title,flags=re.I)
    title=re.sub(r'\s+',' ',title).strip()
    if not title.upper().startswith('DDR'):title='DDR '+title
    title=re.sub(r'[<>:"/\\|?*]',' ',title).strip(' .')
    return valid_name((f'{major:02d}'+(f'.{minor:02d}' if minor else '')+' - ' if numbered else '')+title)


def active_categories(root):
    data=load_for(root)
    if data.get('mode')=='user':
        from user_simfiles import settings,scope
        return scope(settings(data))
    return [c for c in data['categories']if c.get('enabled')]
