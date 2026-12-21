from games import game_path, describe
"""Read-only content checks against an explicitly approved local reference."""
import hashlib
import json
from pathlib import Path, PurePosixPath

REFERENCE = Path(__file__).parent / 'runtime/material-reference.json'

def engine_version(root):
    try:return describe(root)['version']
    except ValueError:return None

def group_files(root,key,group):
    if key=='stage':
        from capture05 import entries
        from stage_versions import entries as versions
        return versions(root,entries(root,group['files']))
    if key=='sch':
        import sch_materials
        return sch_materials.entries(group, sch_materials.profile(root))
    return group['files']

def inspect_materials(root, reference_path=None, *, only=None):
    root = Path(root).resolve()
    if reference_path is None:
        from theme_profile import load,location
        profile=load(root)
        if profile and profile.get('material_reference'):
            theme=location(root).parent.parent.resolve();reference_path=(theme/profile['material_reference']).resolve()
            if not reference_path.is_relative_to(theme):raise ValueError('テーマ素材の基準ファイルがテーマフォルダの範囲外にあります。')
        else:reference_path=REFERENCE
    reference = json.loads(Path(reference_path).read_text(encoding='utf-8'))
    if reference['schema_version'] != 1:
        raise ValueError('素材検査の基準ファイルの形式に対応していません。')
    results = {}
    for key, group in reference['groups'].items():
        if only is not None and key != only:
            continue
        if key=='announcer':
            from announcer_support import definition, inspect
            data=definition(root)
            if data is not None:
                results[key]=inspect(root,data)
                continue
        issues = []
        counts = dict(matched=0, missing=0, different=0, unreadable=0)
        files=group_files(root,key,group)
        for item in files:
            relative = PurePosixPath(item['path'])
            if relative.is_absolute() or '..' in relative.parts or ':' in str(relative) or '\\' in str(relative):
                raise ValueError('素材検査の基準ファイルに不正なパスが含まれています。')
            path = game_path(root, relative.as_posix())
            try:
                size = path.stat().st_size
                if not path.is_file():
                    raise OSError('Expected a regular file')
                if size != item['size']:
                    state = 'different'
                else:
                    with path.open('rb') as stream:
                        value = hashlib.file_digest(stream, 'sha256').hexdigest()
                    state = 'matched' if value == item['sha256'] else 'different'
            except FileNotFoundError:
                state = 'missing'
            except OSError:
                state = 'unreadable'
            counts[state] += 1
            if state != 'matched':
                issues.append({'path': str(relative), 'state': state})
        if key=='announcer':
            from announcer_layout import duplicates
            extra=duplicates(root)
            counts['different']+=len(extra)
            issues.extend(dict(path=p.relative_to(root).as_posix(),state='different') for p in extra)
        note = group.get('validation_note', '')
        if counts['unreadable']:
            state, label = 'unreadable', '確認できないファイルあり'
        elif counts['missing']:
            state, label = 'missing', '不足あり'
        elif counts['different']:
            state, label = 'different', '基準と相違あり'
        else:
            state, label = 'matched', '基準と一致'
        results[key] = dict(state=state, label=label, counts=counts, total=sum(counts.values()),
                            issues=issues, validation_note=note, reference_id=reference['reference_id'])
        if key == 'stage':
            from stage_installation import assess
            results[key]['installation'] = assess(root, issues, files)
    return results

def explanation(result):
    if not result:
        return '未確認です。「チェックする」を押して、選択中のゲームの素材を確認してください。'
    if result.get('presence'):
        lines=[result['label'],result['validation_note']]
        lines += [name+' → '+folder for name,folder in result['folders'].items()]
        lines += [i['path']+'：'+i['reason'] for i in result['blocked']]
        lines += [i['state']+'：'+i['path'] for i in result['issues']]
        return '\n'.join(lines)
    c = result['counts']
    lines = [f"基準：{result['reference_id']}",
             f"対象{result['total']}件：一致{c['matched']}／不足{c['missing']}／相違{c['different']}／読取不可{c['unreadable']}",
             'ファイルサイズが同じ場合もハッシュ値（SHA-256）で内容を照合します。別に追加した素材があってもエラーにはならず、削除されることもありません。']
    if result['validation_note']:
        lines.append(result['validation_note'])
    if c['different']:
        lines.append('「相違」はファイルの破損とは限りません。別バージョンの素材や独自に変更したファイルの可能性もあります。')
    labels = {'missing': '不足', 'different': '相違', 'unreadable': '読取不可'}
    lines.extend(labels[i['state']] + '：' + i['path'] for i in result['issues'])
    return '\n'.join(lines)
