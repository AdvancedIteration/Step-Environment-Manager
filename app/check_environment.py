from games import game_path, describe
"""Read-only B2L prerequisites. Only --output writes a diagnostic report."""
import argparse
import ctypes
from datetime import datetime
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from controller_config import load_anchors

def check(root,features=None):
    root=Path(root).resolve(); here=Path(__file__).resolve().parent
    vendor=here/'runtime/vendor'
    checks=[]
    if features is None:
        from controller_profiles import features as selected_features
        features=selected_features(root)
    def add(name,status,detail): checks.append(dict(name=name,status=status,detail=detail))
    def attempt(name,fn):
        try: fn()
        except Exception as exc: add(name,'error',str(exc))
    add('OS','ok' if os.name=='nt' and ctypes.sizeof(ctypes.c_void_p)==8 else 'error',platform.platform())
    add('Python','ok' if sys.version_info[:2]==(3,12) else 'warning',sys.version.split()[0]+' / '+sys.executable)
    for relative in ('Program/OutFox.exe','Save/Preferences.ini','Save/Keymaps.ini'):
        path=Path(describe(root)['exe']) if relative.endswith('.exe') else game_path(root,relative);add(relative,'ok' if path.is_file() else 'error',str(path))
    for name in ('Test-KeypadVJoy.ps1','spawn_keypad.py','directinput_inventory.py','sync_joy_numbers.py','controller_config.py'):
        path=here/name;add('補助ファイル '+name,'ok' if path.is_file() else 'error',str(path))
    card=here/'runtime'
    for name in ('card-probe.py','card_protocol.py','native_confirm.py'):
        add('カード補助 '+name,'ok' if (card/name).is_file() else 'error',str(card/name))
    sys.path.insert(0,str(vendor))
    registration_ok=True
    if features['keypad'] or features['card_reader']:
        from controller_config import config_path,load_button_layouts
        try:
            anchors=load_anchors()
            if features['keypad']:load_button_layouts()
            add('機器の登録','ok',str(config_path())+' / '+', '.join(anchors))
        except FileNotFoundError:
            registration_ok=False
            add('機器の登録','error','機器設定が保存されていません。「機器を登録」から機器・配列を保存し、もう一度診断してください。\n'+str(config_path()))
        except (OSError,ValueError,RuntimeError,KeyError) as error:
            registration_ok=False;add('機器の登録','error',str(error)+'\n'+str(config_path()))
    def hid_check():
        import hid
        devices=hid.enumerate(0xF822,0x0148)
        readers=[x for x in devices if x.get('usage_page')==1]
        add('hidapi','ok',str(hid.__file__))
        add('HINATA読取インターフェース','ok' if len(readers)>=len(load_anchors()) else 'error',f'{str(len(readers))}件（カードの通信・書き込みは実行していません）。')
    if features['card_reader'] and registration_ok:attempt('hidapi / HINATA',hid_check)
    def vjoy_check():
        dll=Path(os.environ.get('ProgramFiles','C:/Program Files'))/'vJoy/x64/vJoyInterface.dll'
        if not dll.is_file():
            from help_ui import VJOY_URL
            add('vJoy SDK','error',f'テンキー変換に必要なvJoyが未導入です（通常のゲーム起動には不要です）。\n{VJOY_URL}')
            checks[-1]['action_url']=VJOY_URL
            return
        try:sdk=ctypes.CDLL(str(dll))
        except OSError as exc:raise RuntimeError('vJoyのDLLは存在しますが読み込めませんでした。vJoyを修復インストールし、改善しない場合は診断結果を共有してください。') from exc
        if not sdk.vJoyEnabled():raise RuntimeError('vJoyドライバーが動作していません。PCを再起動し、vJoyが有効になっているか確認してください。')
        for device,minimum in ((1,64),(2,24)):
            buttons=sdk.GetVJDButtonNumber(device);status=sdk.GetVJDStatus(device)
            state='ok' if buttons>=minimum and status==1 else 'warning' if buttons>=minimum and status in (0,2) else 'error'
            add('vJoy機器'+str(device),state,f'ボタン={buttons}、状態={status}（1=未使用、0/2=使用中）。必要数={minimum}')
    if features['keypad']:attempt('vJoy SDK',vjoy_check)
    def mapping_check():
        result=subprocess.run([sys.executable,str(here/'keypad_device_map.py')],capture_output=True,text=True,encoding='utf-8',timeout=20,creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode:
            detail=result.stderr.strip()
            for side,anchor in load_anchors().items():
                if 'Device missing: '+anchor in detail:
                    raise RuntimeError(f'{side}側のコントローラーが見つかりません。接続状態とUSBケーブルを確認してください。')
            raise RuntimeError(detail.splitlines()[-1] if detail else 'コントローラーの左右（1P／2P）を識別できません。')
        mapping=json.loads(result.stdout)
        for side in load_anchors():
            kinds=[x['kind'] for x in mapping if x['side']==side]
            add(side+'テンキー','ok' if 'digits' in kinds else 'error',', '.join(kinds))
        add('対応機器範囲','warning','登録済みの台数・プレイヤー側の機器のみを対象とします。登録機器が接続されていない場合は安全のため起動を中止します。')
    if features['keypad'] and registration_ok:attempt('USB左右識別',mapping_check)
    def layout_check():
        from controller_config import load_button_layouts
        layouts=load_button_layouts()
        for side,buttons in layouts.items():
            add('P'+str(side)+'ボタン配列','ok','上/右/下/左/決定：'+'/'.join(str(buttons[key]) for key in ('MenuUp','MenuRight','MenuDown','MenuLeft','Start')))
    if features['keypad'] and registration_ok:attempt('ボタン配列の登録',layout_check)
    def di_check():
        from directinput_inventory import inventory
        entries=inventory()
        add('DirectInput一覧','ok',entries)
        state=game_path(root, 'Save/B2L-joy-roles.json')
        if state.is_file():
            data=json.loads(state.read_text(encoding='utf-8'))
            add('Joy同期の保存情報','ok',data['roles'])
        else:
            add('Joy同期の初期設定','warning','初回設定が必要です。変更案を確認して適用すると、このPCの機器情報が登録されます。')
    attempt('DirectInput / Joy同期',di_check)
    def theme_check():
        pref=(game_path(root, 'Save/Preferences.ini')).read_text(encoding='utf-8-sig')
        import re
        value=re.search(r'^Theme=(.*)$',pref,re.M)
        if not value: raise RuntimeError('テーマ設定が見つかりません')
        theme=game_path(root, 'Appearance/Themes')/value[1].strip()
        for name in ('BGAnimations/_B2LKeypadGateTest.lua','BGAnimations/_B2LCardBridgeTest.lua','Scripts/05 Shortcut.lua'):
            add('Theme '+name,'ok' if (theme/name).is_file() else 'error',str(theme/name))
        add('テーマ内容の一致','warning','現在はファイルの存在のみ確認しています（ハッシュ値による内容照合は「素材チェック」で行えます）。')
    attempt('Theme',theme_check)
    return dict(time=datetime.now().astimezone().isoformat(),root=str(root),read_only=True,
                summary={state:sum(x['status']==state for x in checks) for state in ('ok','warning','error')},checks=checks)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--root',required=True);parser.add_argument('--output',type=Path)
    args=parser.parse_args();report=check(args.root)
    content=json.dumps(report,ensure_ascii=False,indent=2)+'\n'
    if args.output: args.output.write_text(content,encoding='utf-8')
    print(json.dumps(report['summary'],ensure_ascii=False))
    for item in report['checks']:
        if item['status']!='ok': print(item['status']+': '+item['name']+' / '+str(item['detail']))
    sys.exit(1 if report['summary']['error'] else 0)
