from games import game_path, describe
"""Read-only discovery for reversible optional-song consolidation."""
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from optional_songs import song_roots

def preview(root,key):
    root=Path(root).resolve();prefix='goldrush' if key=='goldrush' else 'tohokuevolved'
    folders=[]
    for base in song_roots(root):
        if not base.is_dir():continue
        for group in base.iterdir():
            if not group.is_dir():continue
            for folder in group.iterdir():
                if folder.is_dir() and re.sub('[^a-z0-9]','',folder.name.lower()).startswith(prefix):folders.append(folder)
    folders=list(dict.fromkeys(p.resolve() for p in folders))
    lines=['統合前の確認（ファイルは変更しません）','',
           '方式1：元フォルダをSongs外へ退避して統合',
           '方式2：元フォルダを残し、別名の曲として新規作成',
           '記録の扱い：プロフィールごとにDDR A3換算スコアを優先して引き継ぎます（異なる譜面は自動統合しません）。',
           '別名作成では選曲画面に元の曲も残ります（新しい曲へ記録をコピーし、元の記録もそのまま保持します）。','', '曲フォルダ候補：']
    for p in folders:
        charts=[c.name for c in p.iterdir() if c.suffix.lower() in ('.sm','.ssc')]
        lines.extend([str(p),'  譜面：'+', '.join(charts)])
    if not folders:lines.append('対象なし')
    lines.extend(['','プロフィール記録：'])
    for profile in sorted((game_path(root, 'Save/LocalProfiles')).glob('*')):
        stats=profile/'Stats.xml'
        if not stats.exists():continue
        try:tree=ET.parse(stats)
        except (ET.ParseError,OSError):lines.append(profile.name+'：読取不可（統合前に確認が必要）');continue
        matches=[]
        for song in tree.findall('.//SongScores/Song'):
            d=song.get('Dir','');normalized=re.sub('[^a-z0-9]','',Path(d.replace('\\','/').rstrip('/')).name.lower())
            if normalized.startswith(prefix):matches.append((d,len(song.findall('.//HighScore'))))
        for d,count in matches:lines.append(f'{profile.name}：{d}（記録{count}件）')
    lines.extend(['','次の手順：譜面の同一性・独自保存データやランプの扱い・バックアップからの復元条件を確認した上で適用してください。'])
    return '\n'.join(lines)
