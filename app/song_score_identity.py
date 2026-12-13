from games import game_path, describe
"""Resolve 0.5 score identities from actual engine cache, never guess hashes."""
import re
import sqlite3
import uuid
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from song_cache_read import decode
from material_transaction import stopped,replace,digest
from optional_songs import song_roots

def identities(root):
    root=Path(root).resolve();db=root/'Cache/song.db'
    out={}
    with sqlite3.connect(db.as_uri()+'?mode=ro',uri=True) as conn:
        for filename,size,compressed,blob in conn.execute('select FILENAME,FULLSIZE,COMPRESSED,DATA from SONGS'):
            if '_Content Notice Test' not in filename:continue
            text=(decode(blob,size) if compressed else bytes(blob)).decode('utf-8')
            parts=re.split(r'#NOTEDATA:;',text)
            def tags(s):return {k:v.strip() for k,v in re.findall(r'#(\w+):(.*?);',s,re.S)}
            head=tags(parts[0]);directory=head.get('SONGDIR','').lstrip('/')
            if not directory:continue
            for block in parts[1:]:
                d=tags(block);key=(d.get('STEPSTYPE'),d.get('DIFFICULTY'))
                if d.get('CHARTHASH'):out[(directory.lower(),key)]=d['CHARTHASH']
    return out

def sync(root):
    stopped();root=Path(root).resolve();ids=identities(root)
    from song_consolidation import BACKUPS
    manifests=[]
    for m in BACKUPS.glob('*/manifest.json'):
        data=json.loads(m.read_text(encoding='utf-8'))
        if data['root']==str(root) and not (m.parent/'restored').exists():manifests.append((m,data))
    targets={Path(d['target']).name for _,d in manifests}
    changes={};report=[]
    for path in (game_path(root, 'Save/LocalProfiles')).glob('*/Stats.xml'):
        tree=ET.fromstring(path.read_bytes());changed=False
        for song in tree.findall('./SongScores/Song'):
            directory=song.get('Dir','').lstrip('/');leaf=directory.rstrip('/').split('/')[-1]
            if '_Content Notice Test/' not in directory or leaf not in targets and not (path.parent/'MERGE-TEST.txt').exists():continue
            candidates={d for d,k in ids if d.endswith('/_content notice test/'+leaf.lower()+'/')}
            if len(candidates)!=1:raise ValueError(f'作成した曲を一度ゲームで読み込んでから終了してください：{leaf}')
            actual=next(iter(candidates))
            # Preserve case from the existing path; mount prefix is canonical.
            mounted=('AdditionalSongs/' if actual.startswith('additionalsongs/') else 'Songs/')+directory.split('/',1)[1]
            song.set('Dir',mounted)
            for step in song.findall('Steps'):
                st=step.get('StepsType','').replace('StepsType_Dance_','dance-').lower();diff=step.get('Difficulty')
                hashvalue=ids.get((actual,(st,diff)))
                if not hashvalue:raise ValueError('譜面IDを確認できません：'+str((leaf,st,diff)))
                step.set('StepsType','StepsType_Dance_'+st.split('-')[1].title());step.set('ChartType',st.replace('-','_'));step.set('MD5Hash',hashvalue)
            changed=True;report.append(path.parent.name+'：'+mounted)
        if changed:changes[path]=ET.tostring(tree,encoding='utf-8',xml_declaration=True)
    if not changes:raise ValueError('同期する統合作成曲の記録がありません。')
    backup=BACKUPS/('identity-'+uuid.uuid4().hex);backup.mkdir(parents=True)
    originals={p:p.read_bytes() for p in changes}
    for i,(p,b) in enumerate(originals.items()):(backup/f'{i}-{p.parent.name}.xml').write_bytes(b)
    written=[]
    try:
        for p,b in changes.items():
            if p.read_bytes()!=originals[p]:raise ValueError('同期処理の直前に記録が変更されました。')
            replace(p,b);written.append(p)
    except BaseException:
        for p in written:replace(p,originals[p])
        raise
    # This is part of the same apply transaction; retain its guarded restore.
    for manifest,data in manifests:
        for p,b in changes.items():
            if str(p) in data['stats']:data['stats'][str(p)]['after']=digest(b)
        replace(manifest,(json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    return '\n'.join(report)+'\n記録IDの同期が完了しました。'
