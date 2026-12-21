"""Validated, bounded keypad output configuration; no hardware access."""
import argparse
import json
import os
from pathlib import Path

KEYS={**{str(i):i for i in range(10)},'.':10,'Enter':11,'DEL / Backspace':214,
      '÷':765,'×':255,'−':274,'＋':278,'00':100}
LIMITS={1:64,2:24}
FUNCTION_KEYS=tuple(f'F{i}' for i in range(1,25))+('Shift','Ctrl+Backspace')

def path():
    return Path(os.environ.get('B2L_KEYPAD_OUTPUT_CONFIG') or Path(__file__).with_name('keypad-output.json'))

def defaults(compat=True):
    routes={}
    for side in ('P1','P2'):
        for name,key in KEYS.items():
            if key<=11: device,button=1,1+key+(16 if side=='P2' else 0)
            elif key==214: device,button=1,14 if side=='P2' else 13
            else: device,button=2,(9 if side=='P2' else 1)+[765,255,274,278,100].index(key)
            outputs=[{'device':device,'button':button}]
            if compat and side=='P2' and key in (9,10):outputs.append({'device':2,'button':key+8})
            routes[f'{side}:{key}']=outputs
    return {'version':1,'routes':routes,'shortcuts':{}}

def validate(data):
    if not isinstance(data,dict) or data.get('version')!=1 or set(data.get('routes',{}))!=set(defaults()['routes']):
        raise ValueError('テンキー出力設定の形式が正しくありません。')
    used={}
    shortcuts=data.setdefault('shortcuts',{})
    if not isinstance(shortcuts,dict) or not set(shortcuts)<=set(data['routes']):raise ValueError('Fキー割当の形式が正しくありません。')
    for shortcut in shortcuts.values():
        if not isinstance(shortcut,dict) or set(shortcut)!={'key','shift'} or shortcut['key'] not in FUNCTION_KEYS or type(shortcut['shift']) is not bool:raise ValueError('指定できるFキーまたはShiftの値を確認してください。')
        if shortcut['key'] in ('Shift','Ctrl+Backspace') and shortcut['shift']:raise ValueError('単独のShiftおよびCtrl+Backspaceには「Shiftを同時に送信」を指定できません。')
    for identity,outputs in data['routes'].items():
        if not isinstance(outputs,list) or not 1<=len(outputs)<=2:raise ValueError('各キーには1～2個の出力先を設定してください。')
        for output in outputs:
            if not isinstance(output,dict) or set(output)!={'device','button'}:raise ValueError('出力先の形式が正しくありません。')
            device,button=output['device'],output['button']
            if type(device) is not int or device not in LIMITS or type(button) is not int or not 1<=button<=LIMITS[device]:
                raise ValueError('有効なvJoy機器とボタン番号を指定してください。')
            pair=(device,button)
            if identity in shortcuts:continue
            if pair in used:raise ValueError('出力先が重複しています：'+used[pair]+' / '+identity+' → '+format_outputs([output]))
            used[pair]=identity
    return data

def load():
    return validate(json.loads(path().read_text(encoding='utf-8-sig'))) if path().exists() else defaults()

def save(data):
    validate(data)
    previous=load()
    if data==previous:return False
    target=path();target.parent.mkdir(parents=True,exist_ok=True)
    backup=target.with_suffix('.previous.json')
    _write(backup,previous)
    _write(target,data)
    return True

def _write(target,data):
    temp=target.with_suffix(target.suffix+'.tmp')
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    temp.replace(target)

def restore():
    previous=validate(json.loads(path().with_suffix('.previous.json').read_text(encoding='utf-8-sig')))
    return save(previous)

def format_outputs(outputs):
    return ' + '.join(f'vJoy {v["device"]} / Button {v["button"]}' for v in outputs)

def export(data):
    validate(data)
    return [dict(side=identity.split(':')[0],key=int(identity.split(':')[1]),outputs=[] if identity in data['shortcuts'] else outputs,shortcut=data['shortcuts'].get(identity))
            for identity,outputs in data['routes'].items()]

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--export',action='store_true');parser.parse_args()
    print(json.dumps(export(load()),ensure_ascii=True))
