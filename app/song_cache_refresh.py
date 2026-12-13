"""Discard one derived song cache row, preserving a diagnostic snapshot."""
import base64
import json
from pathlib import Path
import sqlite3
import uuid
from material_transaction import stopped

def invalidate(root,target):
    stopped()
    from song_consolidation import song_dir, BACKUPS
    directory=song_dir(root,target).rstrip('/')
    expected='Cache/Songs/'+directory+'.ofcache'
    db=Path(root)/'Cache/song.db'
    if not db.exists():
        # 0.4 keeps one flat .ofcache file per virtual song directory.
        cache_root=(Path(root)/'Cache/Songs').resolve()
        cache=cache_root/(directory.replace('/','_')+'.ofcache')
        if cache.parent!=cache_root:raise ValueError('キャッシュパスが不正です。')
        if cache.is_file():
            snapshot=BACKUPS/('cache-'+uuid.uuid4().hex);snapshot.mkdir(parents=True)
            data=cache.read_bytes();(snapshot/cache.name).write_bytes(data)
            if cache.read_bytes()!=data:raise ValueError('キャッシュが変更されました。')
            cache.unlink()
        return '対象曲の情報は次回のゲーム起動時に再読み込みされます。'
    with sqlite3.connect(db) as conn:
        conn.execute('BEGIN IMMEDIATE')
        columns=[x[1] for x in conn.execute('pragma table_info(SONGS)')]
        rows=[row for row in conn.execute('select * from SONGS') if str(row[columns.index('FILENAME')]).replace('\\','/').lower()==expected.lower()]
        if not rows:return '対象曲のキャッシュデータはありません（次回のゲーム起動時に読み込まれます）。'
        snapshot=BACKUPS/('cache-'+uuid.uuid4().hex);snapshot.mkdir(parents=True)
        data=[{k:({'base64':base64.b64encode(v).decode('ascii')} if isinstance(v,bytes) else v) for k,v in zip(columns,row)} for row in rows]
        (snapshot/'cache-rows.json').write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
        for row in rows:conn.execute('delete from SONGS where FILENAME=?',(row[columns.index('FILENAME')],))
    return '対象曲の古いキャッシュを破棄しました。ゲームを起動してジャケット等の表示を確認してください。'
