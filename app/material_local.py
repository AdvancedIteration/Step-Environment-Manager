"""Offline, allowlisted code repair and content-identical announcer placement."""
import hashlib
import json
from pathlib import Path
import tempfile
import shutil
from games import describe
from material_check import REFERENCE,engine_version,group_files
from material_transaction import digest,snapshot,resolve

DATA=Path(__file__).parent/'runtime/material-repair'

def entries(root,key):
    return group_files(root,key,json.loads(REFERENCE.read_text(encoding='utf-8'))['groups'][key])

def rules(root,key):
    if key=='sch':
        import sch_materials
        layout=sch_materials.profile(root,for_repair=True)
        result={i['path']:i for i in json.loads((DATA/'rules.json').read_text(encoding='utf-8'))[key+layout]}
        return sch_materials.repair_rules(result,layout)
    version=engine_version(root)
    if describe(root)['family']!='outfox':version='0.4.19'
    if not version or not version.startswith(('0.4.','0.5.')):raise ValueError('対応するOutFoxバージョンを確認できません。')
    result={i['path']:i for i in json.loads((DATA/'rules.json').read_text(encoding='utf-8'))[key+('04' if version.startswith('0.4.') else '05')]}
    if key=='stage':
        from capture05 import rules as capture_rules
        result=capture_rules(root,result)
    return result

def plan(root,key,choices=None):
    if key=='announcer':
        import announcer_support
        if announcer_support.definition(root) is not None:return announcer_support.plan(root,choices)
    root=Path(root).resolve();expected=entries(root,key);pending=[];blocked=[]
    codes=rules(root,key) if key!='announcer' else {}
    # A standalone legacy installation needs a separate topology migration, not just code replacement.
    if key=='sch':
        parents={resolve(root,e['path']).parent for e in expected if '/common/' in e['path']}
        if any(not p.is_dir() for p in parents):
            return dict(root=str(root),key=key+'-local',source='',changes=[],blocked=[dict(path='Appearance/NoteSkins/common',reason='0.4系用の共通素材フォルダ（common）が見つかりません。この配置構成の自動移行には対応していません。')])
    audio={}
    if key=='announcer' and (root/'Announcers').is_dir():
        sizes={e['size'] for e in expected}
        for p in (root/'Announcers').rglob('*'):
            if p.is_file() and p.suffix.lower() in ('.mp3','.ogg') and p.stat().st_size in sizes:
                with p.open('rb') as f:h=hashlib.file_digest(f,'sha256').hexdigest()
                audio.setdefault(h,p)
    for e in expected:
        if key=='stage':
            import capture05
            if capture05.enabled(root) and e['path'] in {i['path']for i in capture05.config()['files']} and not capture05.source_valid(root):
                blocked.append(dict(path=e['path'],reason='CAPTURE MEの元動画が対応する素材と一致しません。'));continue
        relative=e['path'];path=resolve(root,relative);old=snapshot(path);current=digest(old) if old is not None else None
        if current==e['sha256']:continue
        if key=='announcer':
            if current is not None:blocked.append(dict(path=relative,reason='配置先に別内容の音声ファイルが存在するため、上書きしません。'));continue
            source=audio.get(e['sha256'])
            if not source:blocked.append(dict(path=relative,reason='内容が一致する導入済みの音声ファイルが見つかりません。'));continue
        else:
            rule=codes.get(relative)
            if not rule:blocked.append(dict(path=relative,reason='画像・動画・3Dモデル等の素材は自動生成できません。'));continue
            if old is not None and current not in rule['before']:blocked.append(dict(path=relative,reason='未対応のバージョンまたは独自編集されたファイルです。'));continue
            if old is None and not path.parent.is_dir():blocked.append(dict(path=relative,reason='対象素材のフォルダが見つかりません。'));continue
            source=DATA/rule['after']
        pending.append((relative,source))
    removals=[]
    if key=='announcer':
        from announcer_layout import removal_plan
        removals,extra=removal_plan(root,expected,pending);blocked.extend(extra)
    elif key=='stage':
        import capture05
        if capture05.enabled(root)and capture05.source_valid(root):
            pending_paths={p for p,_ in pending}
            packet_ready=all(e['path']in pending_paths or digest(snapshot(resolve(root,e['path']))or b'')==e['sha256'] for e in capture05.config()['files'])
            if packet_ready:removals=capture05.legacy_removals(root)
            else:
                packet_paths={e['path']for e in capture05.config()['files']}
                pending=[item for item in pending if item[0]not in packet_paths]
    staging=Path(tempfile.mkdtemp(prefix='a3-material-repair-'))
    for relative,source in pending:
        target=resolve(staging,relative);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
    removed={p:digest(resolve(root,p).read_bytes()) for p in removals}
    (staging/'selection.json').write_text(json.dumps(dict(paths=[p for p,_ in pending],blocked=blocked,remove=removed),ensure_ascii=False),encoding='utf-8')
    return replan(root,staging,key+'-local')

def replan(root,source,key):
    if key=='announcer-local' and (Path(source)/'announcer-selection.json').is_file():
        from announcer_support import replan as announcer_replan
        return announcer_replan(root,source)
    root=Path(root).resolve();source=Path(source).resolve();kind=key.removesuffix('-local')
    expected={e['path']:e for e in entries(root,kind)};selection=json.loads((source/'selection.json').read_text(encoding='utf-8'))
    codes=rules(root,kind) if kind!='announcer' else {};changes=[]
    for relative in selection['paths']:
        if relative not in expected:raise ValueError('修正対象のパスが不正です。')
        if kind=='stage':
            import capture05
            if capture05.enabled(root) and relative in {i['path']for i in capture05.config()['files']} and not capture05.source_valid(root):raise ValueError('CAPTURE MEの元動画が変更されました。')
        e=expected[relative];data=resolve(source,relative).read_bytes()
        if digest(data)!=e['sha256']:raise ValueError('修正用データの内容が変更されました。')
        before=snapshot(resolve(root,relative));h=digest(before) if before is not None else None
        if h==e['sha256']:continue
        if before is not None and (kind=='announcer' or h not in codes[relative]['before']):raise ValueError('確認後に対象ファイルが変更されました。もう一度確認してください。')
        changes.append(dict(path=relative,before=h,after=e['sha256']))
    for relative,original in selection.get('remove',{}).items():
        if kind=='stage':
            from capture05 import validate_legacy_removal
            path=validate_legacy_removal(root,relative);before=snapshot(path)
            if before is None or digest(before)!=original:raise ValueError('確認後に対象ファイルが変更されました。もう一度確認してください。')
            # Never remove old videos unless the replacement packet is present.
            for e in __import__('capture05').config()['files']:
                target=resolve(source,e['path'])if e['path']in selection['paths']else resolve(root,e['path'])
                if not target.is_file()or digest(target.read_bytes())!=e['sha256']:raise ValueError('CAPTURE MEの上書き用パッチが揃っていません。')
            changes.append(dict(path=relative,before=original,after=None));continue
        from announcer_layout import validate_removal
        if kind!='announcer':raise ValueError('Invalid removal kind')
        path=validate_removal(root,relative);before=snapshot(path)
        if before is None or digest(before)!=original:raise ValueError('確認後に対象ファイルが変更されました。もう一度確認してください。')
        style=path.parent.name.split()[-1]
        targets=[e for e in expected.values() if '/style voice '+style+'/' in e['path']]
        if not any((resolve(source,e['path']) if e['path'] in selection['paths'] else resolve(root,e['path'])).is_file() and digest((resolve(source,e['path']) if e['path'] in selection['paths'] else resolve(root,e['path'])).read_bytes())==e['sha256'] for e in targets):raise ValueError('確認後に対象ファイルが変更されました。もう一度確認してください。')
        changes.append(dict(path=relative,before=original,after=None))
    return dict(root=str(root),source=str(source),key=key,changes=changes,blocked=selection['blocked'])
