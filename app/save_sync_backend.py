from games import game_path, describe
"""Preview established version-save merge in isolation; commit guarded file deltas."""
from pathlib import Path
import json
import shutil
import uuid
from material_check import engine_version
from material_transaction import digest,replace,stopped
from library_backend import bridge
from operation_lock import exclusive

HERE=Path(__file__).parent
STATE=HERE/'save-sync-state'
BACKUPS=HERE/'backups/save-sync'

def files(root):
    root=Path(root);result={}
    for directory in (game_path(root, 'Save/LocalProfiles'),game_path(root, 'Save/MachineProfile')):
        if directory.is_dir():
            for p in directory.rglob('*'):
                if p.is_file() and 'Screenshots' not in p.parts and '.bak' not in p.name:result[str(p.relative_to(root))]=p.read_bytes()
    p=game_path(root, 'Save/DDRMachineFailedScores.lua')
    if p.exists():result[str(p.relative_to(root))]=p.read_bytes()
    return result

def plan(root04,root05):
    stopped();roots=[Path(root04).resolve(),Path(root05).resolve()]
    if (roots[0]/'Save').resolve()==(roots[1]/'Save').resolve():raise ValueError('同じSaveフォルダを参照しています。ゲームごとに別々のSaveフォルダを使用してください。')
    if roots[0]==roots[1] or engine_version(roots[0])!='0.4.19' or not (engine_version(roots[1]) or '').startswith('0.5.'):
        raise ValueError('OutFox 0.4.19 と 0.5.0 の別々のルートフォルダを選択してください。')
    workspace=HERE/'reports'/('save-plan-'+uuid.uuid4().hex);workspace.mkdir(parents=True)
    from log_retention import prune
    prune(HERE/'reports','save-plan-*',protected=(workspace,))
    originals=[files(root) for root in roots];stages=[]
    for i,(root,contents) in enumerate(zip(roots,originals)):
        stage=workspace/str(i);(stage/'Program').mkdir(parents=True);(stage/'Program/OutFox.exe').touch()
        (stage/'Save/LocalProfiles').mkdir(parents=True)
        for relative,data in contents.items():p=stage/relative;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);shutil.copystat(root/relative,p)
        stages.append(stage)
    state=workspace/'state'
    if STATE.exists():shutil.copytree(STATE,state,ignore=shutil.ignore_patterns('backup','logs'))
    result=bridge(dict(action='save-preview',root04=str(stages[0]),root05=str(stages[1]),real04=str(roots[0]),real05=str(roots[1]),state=str(state)))
    if not result['ok']:raise ValueError(f'共有案を作成できませんでした（実際のセーブデータは変更されていません）。詳細：{str(result.get('log'))}')
    changes=[]
    for i,(root,stage) in enumerate(zip(roots,stages)):
        for relative,data in files(stage).items():
            before=originals[i].get(relative)
            if data!=before:changes.append(dict(path=str(root/relative),before=digest(before) if before is not None else None,after=digest(data),data=data.hex()))
    for p in state.glob('*'):
        if not p.is_file():continue
        target=STATE/p.name;before=target.read_bytes() if target.exists() else None;data=p.read_bytes()
        if before!=data:changes.append(dict(path=str(target),before=digest(before) if before is not None else None,after=digest(data),data=data.hex()))
    return dict(roots=list(map(str,roots)),snapshots=[{k:digest(v) for k,v in d.items()} for d in originals],changes=changes,created_profiles=[c['path'] for c in changes if c['before'] is None and c['path'].endswith('Stats.xml')],preview_log=result.get('log'))

@exclusive('SaveSync')
def apply(plan):
    if plan.get('login_policy')!=1:raise ValueError('共有案が古いため、もう一度共有案を作成してください。')
    stopped()
    for root,snapshot in zip(plan['roots'],plan['snapshots']):
        if {k:digest(v) for k,v in files(root).items()}!=snapshot:raise ValueError('内容の確認後にセーブデータが変更されました。もう一度共有案を作成し直してください。')
    allowed=[game_path(root,'Save').resolve() for root in plan['roots']]+[STATE.resolve()]
    for c in plan['changes']:
        p=Path(c['path']).resolve()
        if not any(p.is_relative_to(b) for b in allowed):raise ValueError('書き込み先が保存対象フォルダの範囲外にあります。')
        data=p.read_bytes() if p.exists() else None
        if (digest(data) if data is not None else None)!=c['before'] or digest(bytes.fromhex(c['data']))!=c['after']:raise ValueError('保存先または変更案の内容が変化しました。')
    backup=BACKUPS/uuid.uuid4().hex;backup.mkdir(parents=True)
    for i,c in enumerate(plan['changes']):
        if c['before'] is not None:(backup/str(i)).write_bytes(Path(c['path']).read_bytes())
    (backup/'plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
    written=[]
    try:
        for i,c in enumerate(plan['changes']):
            path=Path(c['path']);now=path.read_bytes() if path.exists() else None
            if (digest(now) if now is not None else None)!=c['before']:raise ValueError('書き込み直前にセーブデータが変更されました。')
            replace(path,bytes.fromhex(c['data']));written.append((i,c))
    except BaseException:
        for i,c in reversed(written):
            if digest(Path(c['path']).read_bytes())!=c['after']:continue
            if c['before'] is None:Path(c['path']).unlink()
            else:replace(Path(c['path']),(backup/str(i)).read_bytes())
        raise
    (backup/'complete').touch();return str(backup)

@exclusive('SaveSync')
def restore(backup):
    stopped();backup=Path(backup);plan=json.loads((backup/'plan.json').read_text(encoding='utf-8'))
    if (backup/'restored').exists():raise ValueError('復元済みです。')
    for i,c in enumerate(plan['changes']):
        p=Path(c['path'])
        if not p.is_file() or digest(p.read_bytes())!=c['after']:raise ValueError('共有後にプレイまたは設定変更された記録があるため復元できません。')
        if c['before'] is not None and digest((backup/str(i)).read_bytes())!=c['before']:raise ValueError('バックアップデータの内容が変更されています。')
    done=[]
    try:
        for i,c in enumerate(plan['changes']):
            if c['before'] is None:Path(c['path']).unlink()
            else:replace(Path(c['path']),(backup/str(i)).read_bytes())
            done.append(c)
    except BaseException:
        for c in reversed(done):
            p=Path(c['path']);current=p.read_bytes() if p.exists() else None
            if (digest(current) if current is not None else None)==c['before']:replace(p,bytes.fromhex(c['data']))
        raise
    (backup/'restored').touch()

# The public two-root entry remains compatible with old shortcuts and UI profiles.
def files(root):
    from save_group import file_map
    return file_map(root)
def plan_group(roots,progress=None,cancel=None):
    from save_group import plan as group_plan
    return group_plan(roots,progress=progress,cancel=cancel)
def plan(root04,root05):
    return plan_group([root04,root05])
