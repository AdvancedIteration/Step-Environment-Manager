from games import game_path, describe
"""Prepare a reviewable initial setup plan; never modify game configuration."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
from sync_joy_numbers import resolve_roles
from controller_config import load_button_layouts, config_path

BUTTONS={1:{'MenuUp':8,'MenuRight':6,'MenuLeft':7,'MenuDown':10,'Start':9},
         2:{'MenuUp':12,'MenuRight':10,'MenuLeft':16,'MenuDown':18,'Start':14}}

def create_plan(text,roles,include_back=False):
    rows={};section=None;blocked=[];changes=[];ready=[]
    for line in text.splitlines():
        match=re.fullmatch(r'\s*\[(.+)\]\s*',line)
        if match: section=match[1];continue
        if section=='dance' and '=' in line:
            key,value=line.split('=',1)
            if key in rows: raise ValueError('Duplicate row '+key)
            rows[key]=value
    if not rows: raise ValueError('No [dance] entries found in Keymaps.ini. Initialize key mappings in the game first.')
    for side,buttons in load_button_layouts().items():
        desired={key:f'Joy{roles["p"+str(side)]}_Button {number}' for key,number in buttons.items()}
        if include_back: desired['Back']=f'Joy{roles["vjoy1"]}_Button {12+side}'
        for action,binding in desired.items():
            key=f'{side}_{action}';before=rows.get(key)
            if before is None:
                blocked.append({'row':key,'reason':'キー設定の項目が見つかりません。先にゲーム本体のキー設定画面を開いて初期化してください。'});continue
            others=[k for k,v in rows.items() if k.startswith(str(3-side)+'_') and binding in v.split(':')]
            if others:
                blocked.append({'row':key,'reason':'反対側のプレイヤーに同じボタン入力が登録されています。','conflicts':others});continue
            slots=before.split(':')
            if binding in slots: ready.append(key);continue
            occupied=[k for k,v in rows.items() if k!=key and binding in v.split(':')]
            if occupied:
                blocked.append({'row':key,'reason':'追加するボタンがすでに別の操作へ登録されています。二重入力を防ぐため、ゲーム本体側で既存のキー割り当てを整理してください。','conflicts':occupied});continue
            if len(slots)>5 or all(slots) and len(slots)>=5:
                blocked.append({'row':key,'reason':'キー割り当ての空きスロットがありません。ゲーム本体側で不要な割り当てを整理してください。'});continue
            index=slots.index('') if '' in slots else len(slots)
            if index==len(slots):slots.append(binding)
            else:slots[index]=binding
            changes.append({'row':key,'before':before,'after':':'.join(slots),'binding':binding})
    return {'changes':changes,'already_configured':ready,'blocked':blocked,
            'optional_del_back':include_back,'roles':roles}

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--root',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path);parser.add_argument('--include-del-back',action='store_true')
    args=parser.parse_args();root=args.root.resolve();path=game_path(root, 'Save/Keymaps.ini')
    raw=path.read_bytes();roles=resolve_roles()
    result=create_plan(raw.decode('utf-8-sig'),roles,args.include_del_back)
    result.update(schema_version=1,created=datetime.now().astimezone().isoformat(),root=str(root),
                  keymaps_sha256=hashlib.sha256(raw).hexdigest(),read_only=True,
                  devices_sha256=hashlib.sha256(config_path().read_bytes()).hexdigest(),
                  button_layout='登録済みの1P／2Pボタン配列を使用します（異なる配列の機器では再登録が必要です）。')
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'追加候補':len(result['changes']),'設定済み':len(result['already_configured']),'要確認':len(result['blocked'])},ensure_ascii=False))
