from games import game_path, describe
"""Record configuration around B2L launch; never restore or edit game files."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import uuid

HERE=Path(__file__).resolve().parent
ALLOWED={'Save/Keymaps.ini','Save/B2L-joy-roles.json'}

def snapshot(root,backup=None):
    root=Path(root).resolve();save=game_path(root, 'Save')
    paths=[save/name for name in ('Preferences.ini','ThemePrefs.ini','Keymaps.ini','B2L-joy-roles.json')]
    paths+=list((save/'UserPrefs').rglob('*.cfg'))
    for name in ('DDRProfileData.lua','Editable.ini'):paths+=list((save/'LocalProfiles').glob('*/'+name))
    result={}
    for p in paths:
        if not p.is_file():continue
        relative=p.relative_to(root).as_posix();data=p.read_bytes()
        result[relative]=hashlib.sha256(data).hexdigest()
        if backup is not None:
            target=Path(backup)/relative;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
    return result

def begin(root,context):
    folder=HERE/'logs'/('settings-audit-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8])
    folder.mkdir(parents=True)
    from log_retention import prune
    prune(HERE/'logs','settings-audit-*',protected=(folder,))
    baseline=snapshot(root,folder/'before')
    (folder/'before.json').write_text(json.dumps(dict(root=str(Path(root).resolve()),context=context,files=baseline),ensure_ascii=False,indent=2),encoding='utf-8')
    return folder

def capture(folder,stage):
    folder=Path(folder);baseline=json.loads((folder/'before.json').read_text(encoding='utf-8'));current=snapshot(baseline['root'])
    changed=[key for key in sorted(set(baseline['files'])|set(current)) if baseline['files'].get(key)!=current.get(key)]
    unexpected=[key for key in changed if key not in ALLOWED]
    (folder/(stage+'.json')).write_text(json.dumps(dict(root=baseline['root'],stage=stage,files=current,changed=changed,unexpected_before_game=unexpected if stage=='before-game' else []),ensure_ascii=False,indent=2),encoding='utf-8')
    if stage=='before-game' and unexpected:raise ValueError(f'ゲーム起動前に保護対象の設定変更を検出したため、起動を中止しました。監査記録：{str(folder)}')
    return changed

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--folder',required=True);parser.add_argument('--stage',choices=['before-game','after-session'],required=True);args=parser.parse_args()
    capture(args.folder,args.stage)
