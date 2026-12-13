from games import game_path, describe
"""Locate optional songs including AdditionalSongFolders; check known content only."""
import configparser
import hashlib
import json
import re
from pathlib import Path

REFERENCE=Path(__file__).parent/'runtime/optional-songs.json'

def song_roots(root):
    from games import mounts
    return mounts(root,'Songs')

def inspect_optional(root):
    root=Path(root).resolve()
    reference=json.loads(REFERENCE.read_text(encoding='utf-8'))
    candidates=[]
    for songs in song_roots(root):
        if songs.is_dir():
            for group in songs.iterdir():
                if group.is_dir():
                    candidates.extend(p for p in group.iterdir() if p.is_dir())
    results={}
    for key,item in reference.items():
        folders=[p for p in candidates if re.sub(r'[^a-z0-9]','',p.name.casefold()).startswith(re.sub(r'[^a-z0-9]','',item['folder'].casefold()))]
        # A valid installation may coexist with original/version-specific songs.
        checks=[]
        for folder in folders:
            issues=[]
            expected=item['files']
            generated=None
            for manifest in (Path(__file__).parent/'backups/song-consolidation').glob('*/manifest.json'):
                if (manifest.parent/'restored').exists():continue
                try:
                    transaction=json.loads(manifest.read_text(encoding='utf-8'))
                    if transaction.get('key')==key and Path(transaction.get('target','')).resolve()==folder.resolve():
                        generated=transaction['output'];break
                except (OSError,ValueError,KeyError):continue
            baseline_ok=all((folder/n).is_file() and hashlib.sha256((folder/n).read_bytes()).hexdigest()==h for n,h in expected.items())
            if generated is not None:expected=generated
            elif key=='goldrush' and not baseline_ok:
                try:
                    from goldrush_config import generate
                    expected={n:hashlib.sha256(data).hexdigest() for n,data in generate(folder).items()}
                except (OSError,ValueError) as ex:
                    issues.append(str(ex));expected={}
            for relative,digest in expected.items():
                path=folder/relative
                try:
                    with path.open('rb') as stream:value=hashlib.file_digest(stream,'sha256').hexdigest()
                    if value!=digest:issues.append('基準と相違：'+relative)
                except OSError:issues.append('不足・読取不可：'+relative)
            for relative,digest in item['theme'].items():
                try:value=hashlib.sha256((root/relative).read_bytes()).hexdigest()
                except OSError:value=None
                if value!=digest:issues.append(f'テーマ側の対応を要確認：{relative}')
            checks.append(dict(folder=str(folder),issues=issues))
        valid=[c for c in checks if not c['issues']]
        state='matched' if valid else 'different' if folders else 'absent'
        issues=[] if valid else [issue for c in checks for issue in c['issues']]
        if not folders:issues=['対象曲が見つかりません。曲フォルダを導入してから再検査してください。']
        lines=[item['feature']]
        for c in checks:
            lines.append(('推奨構成：' if not c['issues'] else '別配置・構成を確認：')+c['folder'])
            lines.extend('  '+issue for issue in c['issues'])
        if valid and len(valid)!=len(checks):lines.append('上記の推奨構成を利用できます（元の曲や別バージョンのフォルダも併せて表示しています）。')
        if not folders:lines+=issues
        selected=valid[0]['folder'] if len(valid)==1 else checks[0]['folder'] if len(checks)==1 else ''
        results[key]=dict(state=state,label='推奨構成あり' if valid else '任意機能・要確認' if folders else '対象曲なし',
                          folder=selected,issues=issues,placements=checks,explanation='\n'.join(lines))
    return results
