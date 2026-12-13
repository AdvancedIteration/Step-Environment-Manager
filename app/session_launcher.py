from games import game_path, describe
from games import locate
"""One profile for GUI and shortcut launch; own only the reception started here."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid
from material_check import engine_version
from material_transaction import replace
import engine_bridge
from operation_lock import exclusive

HERE=Path(__file__).parent

class LaunchConfirmation(Exception):
    def __init__(self,preparation):
        super().__init__('Joy番号の変更を確認してください。')
        self.preparation=preparation

def launch_confirmation_text(preparation,profile):
    if preparation.get('kind')=='generic-input':
        p=preparation['plan']
        return f'{'\n'.join((s + f'：Joy{p['old'][s]} → Joy{p['new'][s]}' for s in p['old']))}\nUSB機器の識別情報を照合し、ボタン番号とキーボードの割り当てを保持したままJoy番号を補正します。'
    plan=preparation['plan'];labels={'p1':'1P','p2':'2P','vjoy1':'仮想入力1','vjoy2':'仮想入力2'}
    lines=['対象：'+Path(profile['root']).name,'前回の同期後にキー設定が変更されています。現在の設定を基にJoy番号を更新します。','']
    lines += [labels.get(role,role)+f'：Joy{old} → Joy{plan["roles"][role]}' for role,old in plan['old_roles'].items() if role in plan['roles'] and old!=plan['roles'][role]]
    lines+=['','変更される割り当て：']+[change['row']+'：'+change['before']+' → '+change['after'] for change in plan['changes']]
    lines+=['',f'続行するとバックアップを作成して同期し、そのまま{('入力受付を開始します。' if profile.get('reception_only') else 'ゲームを起動します。')}']
    return '\n'.join(lines)

def attempt_start(profile,approved=None):
    try:return start(profile,approved=approved)
    except LaunchConfirmation as request:return request

def sync_saves_if_requested(profile):
    if profile.get('sync'):
        import save_sync_backend as saves
        saves.apply(saves.plan_group(profile.get('sync_roots') or [profile['root04'],profile['root05']]))

@contextmanager
def configuration(path):
    old=os.environ.get('B2L_DEVICE_CONFIG')
    os.environ['B2L_DEVICE_CONFIG']=str(Path(path).resolve())
    try:yield
    finally:
        if old is None:os.environ.pop('B2L_DEVICE_CONFIG',None)
        else:os.environ['B2L_DEVICE_CONFIG']=old

def select_configuration(label):
    source=HERE/'devices.json'
    if label=='2台（通常）':return str(source.resolve())
    from single_controller_config import create
    physical,side={'物理1P → 1P':('P1','P1'),'物理1P → 2P':('P1','P2'),'物理2P → 1P':('P2','P1'),'物理2P → 2P':('P2','P2')}[label]
    data=create(json.loads(source.read_text(encoding='utf-8-sig')),physical,side)
    path=HERE/'configs'/f'{physical}-to-{side}.json';path.parent.mkdir(exist_ok=True)
    replace(path,(json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode('utf-8'));return str(path.resolve())

def inventory():
    command="[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false);@(Get-CimInstance Win32_Process | Where-Object {$_.ProcessId -ne $PID -and ($_.Name -in @('OutFox.exe','ITGmania.exe','StepMania.exe') -or ($_.CommandLine -match '(-File.+Start-B2L.ps1|-File.+Test-KeypadVJoy.ps1|card-probe.py.+--active)'))} | Select-Object ProcessId,Name,ExecutablePath,CommandLine) | ConvertTo-Json -Compress"
    p=subprocess.run(['powershell.exe','-NoProfile','-Command',command],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
    if p.returncode:raise ValueError('起動済みプロセスを確認できません。')
    raw=p.stdout.decode('utf-8-sig',errors='replace').strip();data=json.loads(raw) if raw else []
    if isinstance(data,dict):data=[data]
    return [dict(alive=True,kind='outfox' if d['Name'].lower() in ('outfox.exe','itgmania.exe','stepmania.exe') else 'b2l_helpers',root=str(locate(d['ExecutablePath'])[0]) if d['Name'].lower() in ('outfox.exe','itgmania.exe','stepmania.exe') and d.get('ExecutablePath') else None) for d in data]

def owned_running(record):
    pid=int(record['pid']);token=str(record['token'])
    if len(token)!=32 or any(c not in '0123456789abcdef' for c in token):raise ValueError('受付の所有情報が不正です。')
    script=f"$p=Get-CimInstance Win32_Process -Filter 'ProcessId={pid}';if($p -and $p.CommandLine -like '*-SessionToken*{token}*'){{'owned'}}"
    p=subprocess.run(['powershell.exe','-NoProfile','-Command',script],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
    if p.returncode:raise ValueError('受付の終了状態を確認できません。')
    return p.stdout.strip()==b'owned'

def retire_previous(running):
    if not any(p.get('kind')=='b2l_helpers' for p in running):return running
    # Never stop reception belonging to an active game or another application.
    if any(p.get('kind')=='outfox' for p in running):return running
    path=HERE/'owned-session.json'
    if path.exists():
        record=json.loads(path.read_text(encoding='utf-8'))
        if owned_running(record):stop(record)
    return inventory()

def launch_readiness(root,b2l=False,config=None):
    """Cheap read-only UI gate; hardware handshake remains mandatory at launch."""
    root=Path(root)
    try:d=describe(root)
    except (ValueError,OSError):return False,'対応するゲームを追加してください。'
    if not Path(d['exe']).is_file():return False,'対応するゲームを追加してください。'
    if not b2l:return True,'起動できます。'
    try:
        report=engine_bridge.inspect(root)
        from controller_profiles import features
        if not any(features(root).values()):return False,'使用するB2L追加機能が選択されていません。B2L連携をOFFにしてください。'
        if not features(root)['keypad']:
            if not report['foundation_supported']:return False,'カード連携用のテーマファイル・補助ファイルを確認してください。'
            if not config or not Path(config).is_file():return False,'カード用機器の構成を登録してください。'
            return True,'起動時に選択したカードリーダーを確認します。'
        if report['requires_initial_setup']:
            return False,'「コントローラー」タブで「診断する」を押し、変更内容を確認して「変更を適用」を実行してください。'
        if not report['ready_for_hardware_preflight']:
            return False,'B2L連携ファイルまたは対応テーマを確認できません。「コントローラー」タブで診断を実行してください。'
        data=json.loads(Path(config).read_text(encoding='utf-8-sig'))
        roles=json.loads((game_path(root, 'Save/B2L-joy-roles.json')).read_text(encoding='utf-8-sig'))['roles']
        sides={s.lower() for s in data.get('active_sides',data['controllers'])}
        if sides!={s for s in roles if s in ('p1','p2')}:
            return False,'現在の機器接続が保存済みの構成と異なります。「コントローラー」タブで同期案を確認・適用してください。'
        from plan_initial_setup import create_plan
        plan=create_plan((game_path(root, 'Save/Keymaps.ini')).read_text(encoding='utf-8-sig'),roles)
        if plan['changes'] or plan['blocked']:
            return False,'B2Lの操作キーに未設定または重複があります。「コントローラー」タブで診断・適用を行ってください。'
        return True,'設定を確認しました。起動時にコントローラー接続とカードリーダーの初期化を確認します。'
    except (OSError,ValueError,KeyError,TypeError) as error:
        return False,'B2L設定を確認できません。「コントローラー」タブで診断を実行してください。'

def prepare(root,config):
    root=Path(root).resolve();engine_bridge.validate_exclusive_target(root,inventory())
    with configuration(config):
        import controller_config as cc
        import sync_joy_numbers as sync
        from single_controller_config import create
        state=game_path(root, 'Save/B2L-joy-roles.json');newdata=cc.read_config();sides=cc.configured_sides(newdata)
        if state.exists():
            old=json.loads(state.read_text(encoding='utf-8-sig'));old_sides=[s.upper() for s in old['roles'] if s in ('p1','p2')]
            if len(sides)==len(old_sides)==1 and sides[0]!=old_sides[0]:
                identity=newdata['controllers'][sides[0]]
                olddata=json.loads(json.dumps(newdata));layout=olddata['button_layouts'][sides[0]]
                olddata['active_sides']=old_sides;olddata['controllers']={old_sides[0]:identity};olddata['button_layouts']={old_sides[0]:layout}
                file=HERE/'configs'/('transition-old-'+uuid.uuid4().hex+'.json');file.parent.mkdir(exist_ok=True);file.write_text(json.dumps(olddata),encoding='utf-8')
                from single_side_transition import plan
                return dict(kind='side',config=config,plan=plan(root,file,config))
        if not state.exists():raise ValueError('このゲームでの初回設定が完了していません。「コントローラー」タブで診断し、変更内容を確認して適用してください。')
        try:result=sync.plan_sync(root,review_changed=True)
        except ValueError as ex:
            if 'parked' in str(ex).lower():raise ValueError('1台構成で操作側を切り替えた際の退避データが残っています。「コントローラー」タブの「バックアップから復元」で元の1台構成に戻してから、2台構成を選択してください。') from ex
            raise
        return dict(kind='roles',config=config,plan=result)

@exclusive('Launch')
def apply_preparation(p):
    with configuration(p['config']):
        if p['kind']=='side':
            from single_side_transition import apply
        else:
            from sync_joy_numbers import apply_sync as apply
        return str(apply(p['plan']))

def save_profile(data):
    folder=HERE/'launch-profiles';folder.mkdir(exist_ok=True);path=folder/(uuid.uuid4().hex+'.json')
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');return path

def start_audio_worker(root, game_pid):
    from optional_songs import song_roots
    if not game_pid or not any(next(base.glob('*/*/Random/original.ogg'),None) for base in song_roots(root)):
        return
    worker=HERE/'runtime/random-audio/worker.py'
    log=HERE/'logs/random-audio-latest.log';log.parent.mkdir(exist_ok=True)
    with log.open('wb') as output:
        subprocess.Popen([sys.executable,str(worker),str(root),'--attach-pid',str(game_pid)],
                         cwd=HERE,stdout=output,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)

@exclusive('Launch')
def start(profile,approved=None):
    root=Path(profile['root']).resolve();engine_bridge.validate_exclusive_target(root,retire_previous(inventory()))
    if describe(root)['family']=='outfox'and not(engine_version(root)or'').startswith(('0.4.19','0.5.0')):raise ValueError('対応ゲームを選択してください。')
    import controller_profiles
    generic=controller_profiles.plan(root)
    if generic and generic['changed']:
        request=dict(kind='generic-input',plan=generic)
        if generic['review']and approved!=request:raise LaunchConfirmation(request)
        controller_profiles.apply(generic)
    from random_audio_manager import refresh_installed_caches
    refresh_installed_caches(root)
    if not profile.get('b2l'):
        if profile.get('reception_only'):raise ValueError('入力受付のみを開始するには、B2L連携を有効にしてください。')
        sync_saves_if_requested(profile)
        from managed_updates import prepare_launch
        prepare_launch(root)
        pid=subprocess.Popen([str(Path(describe(root)["exe"]))],cwd=root).pid
        start_audio_worker(root,pid)
        return pid
    with configuration(profile['config']):
        report=engine_bridge.inspect(root)
        features=controller_profiles.features(root);prepared={}
        if not features['keypad']:
            if not report['foundation_supported']:raise ValueError('カード連携用のテーマファイル・補助ファイルを確認してください。')
        else:
            if not report['ready_for_hardware_preflight']:raise ValueError('先にコントローラーの診断・初回設定、または構成の同期案を確認・適用してください。')
            import sync_joy_numbers as joy
            from plan_initial_setup import create_plan
            prepared=joy.plan_sync(root,review_changed=True)
            request=dict(kind='roles',config=profile['config'],plan=prepared)
            if approved is not None and approved!=request:
                raise ValueError('確認中に機器またはキー設定が変更されたため、変更を適用せず起動を中止しました。もう一度「起動」を押してください。')
            initial=create_plan(prepared['updated'],prepared['roles'])
            if initial['changes']or initial['blocked']:raise ValueError('操作キーに未設定または重複があります。「コントローラー」タブで診断し、変更案を確認してください。')
            if prepared.get('review_changed_keymap')and approved is None:raise LaunchConfirmation(request)
        from check_environment import check
        hardware=check(root,features=features)
        if hardware['summary']['error']:raise ValueError('機器診断にエラーがあります：'+json.dumps(hardware['checks'],ensure_ascii=False))
    sync_saves_if_requested(profile)
    from managed_updates import prepare_launch
    prepare_launch(root)
    folder=HERE/'logs'/('session-'+uuid.uuid4().hex);folder.mkdir(parents=True)
    from log_retention import maintenance
    maintenance(HERE)
    import settings_audit
    audit=settings_audit.begin(root,dict(config=str(profile['config']),save_sync_requested=bool(profile.get('sync')),reception_only=bool(profile.get('reception_only'))))
    if prepared.get('review_changed_keymap'):
        with configuration(profile['config']):joy.apply_sync(prepared)
    ready=folder/'ready.json';token=uuid.uuid4().hex
    env=os.environ.copy();env['B2L_DEVICE_CONFIG']=str(Path(profile['config']).resolve());env['B2L_GAME_EXE']=describe(root)['exe'];env['B2L_SAVE_ROOT']=describe(root)['save'];env['B2L_HEADLESS']='1';env['B2L_SETTINGS_AUDIT']=str(audit)
    env['PATH']=str(Path(sys.executable).parent)+os.pathsep+env.get('PATH','')
    env['MANAGER_USE_KEYPAD']='1'if features['keypad']else'0';env['MANAGER_USE_CARD']='1'if features['card_reader']else'0'
    cmd=['powershell.exe','-NoProfile','-STA','-ExecutionPolicy','RemoteSigned','-File',str(HERE/'Start-B2L.ps1'),'-OutFoxRoot',str(root),'-SessionToken',token,'-ReadyFile',str(ready)]
    if not profile.get('reception_only'):cmd.append('-LaunchGame')
    with (folder/'session.log').open('wb') as log:
        child=subprocess.Popen(cmd,env=env,cwd=HERE,stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
    record=dict(pid=child.pid,root=str(root),token=token,ready=str(ready),log=str(folder/'session.log'),settings_audit=str(audit))
    (HERE/'owned-session.json').write_text(json.dumps(record),encoding='utf-8')
    for _ in range(220):
        if ready.exists():
            try:ready_data=json.loads(ready.read_text(encoding='utf-8-sig'))
            except (OSError,ValueError):ready_data={}
            state=ready_data.get('state')
            if state=='ready':
                start_audio_worker(root,ready_data.get('game'))
                return record
            if state=='stopped':raise ValueError(f'入力受付プロセスが準備中に終了しました。ログ：{record['log']}')
        if child.poll() is not None:
            log_text=Path(record['log']).read_bytes().decode('utf-8',errors='replace')
            if 'Protected settings changed before OutFox launch' in log_text:
                raise ValueError(f'ゲーム起動前に保護対象の設定やプロフィールの変更を検出したため、起動を中止しました。監査記録：{record['settings_audit']}')
            if 'heartbeat did not become ready' in log_text:
                failure_path=Path(record['ready']).with_name('failure.json')
                try:
                    failed=json.loads(failure_path.read_text(encoding='utf-8-sig'))
                    unavailable=[line.split(',')[1] for line in failed['cards'] if not line.endswith(',ready')]
                    parts=(['カードリーダー（'+'・'.join(unavailable)+'）'] if unavailable else [])+([] if failed['keypad'] else ['テンキー'])
                    detail='、'.join(parts) or 'カードリーダー'
                except (OSError,ValueError,KeyError,TypeError,IndexError):detail='カードまたはテンキー'
                raise ValueError(f'{detail}の初期化がタイムアウトしました。ゲーム本体は起動しておらず、入力受付も停止しました。ログ：{record['log']}')
            raise ValueError(f'入力受付を開始できませんでした。ログ：{record['log']}')
        time.sleep(.2)
    stop(record);raise ValueError(f'入力受付の準備が完了しませんでした。ログ：{record['log']}')

def stop(record=None):
    path=HERE/'owned-session.json'
    if record is None:
        if not path.exists():raise ValueError('このツールから開始した入力受付は動作していません。')
        record=json.loads(path.read_text(encoding='utf-8'))
    target=game_path(record['root'],'Save/B2L-session-stop.txt');target.write_text(record['token'],encoding='utf-8')
    until=time.monotonic()+12
    while owned_running(record):
        if time.monotonic()>=until:raise ValueError('入力受付の終了を確認できませんでした。そのまま再起動せず、ログを確認してください。')
        time.sleep(.2)
    return 'このツールが開始した入力受付を停止しました（起動中のゲームはそのまま継続します）。'

def shortcut_info(profile):
    import re
    from games import registry
    from setup_i18n import language
    d=describe(profile['root'])
    selected=next((g for g in registry()['games']if Path(g['root']).resolve()==Path(profile['root']).resolve()),{})
    name=selected.get('label')or d['label']
    lang=language()
    caption={'ja':name+'を起動（SEM）','en':'Launch '+name+' (SEM)','ko':name+' 실행 (SEM)'}[lang]
    caption=re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',caption).rstrip(' .')
    description={'ja':'Step Environment Manager経由で起動。保存した起動設定を使用します。','en':'Launch through Step Environment Manager using saved launch settings.','ko':'저장한 실행 설정으로 Step Environment Manager를 통해 실행합니다.'}[lang]
    return dict(filename=caption+'.lnk',icon=d['exe']+',0',description=description+'\n'+d['root'])

def shortcut(profile,destination):
    path=save_profile(profile)
    request=HERE/'launch-profiles'/('shortcut-'+uuid.uuid4().hex+'.json')
    info=shortcut_info(profile)
    request.write_text(json.dumps(dict(profile=str(path.resolve()),destination=str(Path(destination).resolve()),python=str(Path(sys.executable).with_name('pythonw.exe')),runner=str((HERE/'session_runner.py').resolve()),cwd=str(HERE.resolve()),icon=info['icon'],description=info['description']),ensure_ascii=False),encoding='utf-8')
    result=subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','RemoteSigned','-File',str(Path(__file__).with_name('create_shortcut.ps1')),'-Request',str(request)],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:raise RuntimeError(result.stderr.decode('cp932',errors='replace') or 'ショートカットを作成できませんでした。')
    return str(destination)
