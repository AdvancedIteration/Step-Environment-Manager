"""The separate OutFox 0.4 layout and the reviewed shared SCH scripts."""
import json
from pathlib import Path

from games import describe

DATA = Path(__file__).parent / 'runtime/sch-shared-compat.json'


def profile(root, *, for_repair=False):
    game = describe(root)
    if game['family'] == 'outfox':
        version = game['version'] or ''
        if for_repair and not version.startswith(('0.4.', '0.5.')):
            raise ValueError('対応するOutFoxバージョンを確認できません。')
        return '04' if version.startswith('0.4.') else '05'
    common = Path(game['noteskins']) / 'common'
    return '04' if any(path.is_dir() for path in common.glob('sch-shared-*')) else '05'


def changes(layout):
    data = json.loads(DATA.read_text(encoding='utf-8'))
    if layout == '05':
        return data

    result = {}
    for path, change in data.items():
        folder, filename = path.split('/')[-2:]
        common = 'sch-shared-' + folder.lower().removeprefix('sch-')
        result[f'Appearance/NoteSkins/common/{common}/{filename}'] = change
    return result


def entries(group, layout):
    if layout == '04' and 'compat04_files' not in group:
        raise ValueError('この素材基準ファイルには0.4系用の互換設定がありません。')

    compatible = changes(layout)
    files = group['compat04_files'] if layout == '04' else group['files']
    result = []
    for item in files:
        change = compatible.get(item['path'])
        if change and change['baseline'] == item['sha256']:
            item = dict(item, size=change['size'], sha256=change['sha256'])
        result.append(item)
    return result


def repair_rules(rules, layout):
    for path, change in changes(layout).items():
        rule = rules.get(path, {})
        rules[path] = dict(path=path, after=change['sha256'],
                           before=[*rule.get('before', []), change['baseline']])
    return rules
