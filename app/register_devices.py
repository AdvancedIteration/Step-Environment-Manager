"""Guarded physical identity registration; firmware and keymaps are untouched."""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import uuid
from discover_devices import discover
from controller_config import validate_buttons, configured_sides

CONFIG=Path(__file__).with_name('devices.json')
def config_hash(path=None):
    path=Path(path or CONFIG)
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
def validate(selection,candidates):
    if not selection or not set(selection)<= {'P1','P2'}:raise ValueError('使用する側（P1／P2）を1つ以上選択してください。')
    if len({v.upper() for v in selection.values()})!=len(selection):raise ValueError('同じ機器を1P側と2P側の両方に登録することはできません。')
    identities={c['instance_id'].upper() for c in candidates}
    if any(v.upper() not in identities for v in selection.values()):raise ValueError('選択した機器の接続が切れました。「機器一覧を更新」を押してください。')
def save_registration(selection,expected_hash,layouts=None):
    candidates=discover(CONFIG)['candidates'];validate(selection,candidates)
    if config_hash()!=expected_hash:raise ValueError('別の画面で機器設定が変更されました。この画面を閉じて開き直してください。')
    before=CONFIG.read_bytes() if CONFIG.exists() else None
    data=json.loads(before.decode('utf-8-sig')) if before else {'schema_version':1}
    if data.get('schema_version')!=1:raise ValueError('未対応の機器設定ファイル形式です。')
    previous=data.get('controllers',{})
    if layouts is not None:
        if set(layouts)!=set(selection):raise ValueError('使用するすべての側（P1／P2）のボタン配列を登録してください。')
        for side,entry in layouts.items():
            if entry['controller'].upper()!=selection[side].upper():raise ValueError('選択されている機器が変更されました。「配列を設定…」から登録し直してください。')
            validate_buttons(entry['buttons'])
            candidate=next(c for c in candidates if c['instance_id'].upper()==selection[side].upper())
            if len(candidate['interfaces'])!=1 or any(n>candidate['interfaces'][0]['buttons'] for n in entry['buttons'].values()):raise ValueError('機器のボタン数を超える番号は登録できません。')
    if {k:v.upper() for k,v in previous.items()}=={k:v.upper() for k,v in selection.items()} and set(configured_sides(data))==set(selection) and (layouts is None or layouts==data.get('button_layouts')):return None
    command="Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and ($_.Name -in @('OutFox.exe','ITGmania.exe','StepMania.exe') -or (($_.Name -eq 'python.exe' -or $_.Name -eq 'powershell.exe') -and ($_.CommandLine -like '*card-probe.py*' -or $_.CommandLine -like '*-File*Test-KeypadVJoy.ps1*'))) } | Select-Object -ExpandProperty ProcessId"
    result=subprocess.run(['powershell.exe','-NoProfile','-Command',command],capture_output=True,text=True,creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode or result.stdout.strip():raise ValueError('機器登録を変更する前に、ゲーム本体およびカード・テンキーの入力受付を終了してください。')
    if config_hash()!=expected_hash:raise ValueError('保存直前に機器設定が変更されました。画面を開き直してください。')
    folder=CONFIG.parent/'backups'/('devices-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'));folder.mkdir(parents=True)
    if before is not None:(folder/'devices.json.before').write_bytes(before)
    data['controllers']=selection
    data['active_sides']=[side for side in ('P1','P2') if side in selection]
    if layouts is not None:data['button_layouts']=layouts
    after=(json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
    (folder/'registration.json').write_text(json.dumps({'before':expected_hash,'after':hashlib.sha256(after).hexdigest(),'existed':before is not None}),encoding='utf-8')
    temp=CONFIG.with_name('devices.'+uuid.uuid4().hex+'.tmp')
    try:
        temp.write_bytes(after);temp.replace(CONFIG)
        if CONFIG.read_bytes()!=after:raise OSError('保存した機器設定を確認できません。')
    finally:
        if temp.exists():temp.unlink()
    return folder
