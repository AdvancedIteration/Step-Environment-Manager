"""Explicit, UAC-elevated restart of registered HINATA USB devices only."""
import argparse
import ctypes as c
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from ctypes import wintypes as w

HERE=Path(__file__).resolve().parent
RESULT=HERE/'logs/card-reader-recovery.json'

def parent_id(instance):
    cm=c.WinDLL('cfgmgr32')
    cm.CM_Locate_DevNodeW.argtypes=[c.POINTER(w.DWORD),w.LPCWSTR,w.DWORD]
    cm.CM_Get_Parent.argtypes=[c.POINTER(w.DWORD),w.DWORD,w.DWORD]
    cm.CM_Get_Device_IDW.argtypes=[w.DWORD,w.LPWSTR,w.DWORD,w.DWORD]
    node=w.DWORD();parent=w.DWORD();buf=c.create_unicode_buffer(4096)
    if cm.CM_Locate_DevNodeW(c.byref(node),instance,0) or cm.CM_Get_Parent(c.byref(parent),node,0) or cm.CM_Get_Device_IDW(parent,buf,len(buf),0):
        raise ValueError('登録済みコントローラーの接続を確認できません。USB接続を確認してください。')
    return buf.value.upper()

def targets():
    from controller_config import load_anchors,ancestor_ids
    sys.path.insert(0,str(HERE/'runtime/vendor'))
    import hid
    hubs={parent_id(anchor):side for side,anchor in load_anchors().items()}
    found={}
    for device in hid.enumerate(0xF822,0):
        if device['usage_page']!=1:continue
        chain=ancestor_ids(device['path'].decode())
        for index,identity in enumerate(chain[:-1]):
            if re.fullmatch(r'USB\\VID_F822&PID_[0-9A-F]{4}\\[^\\]+',identity,re.I) and chain[index+1].upper() in hubs:
                side=hubs[chain[index+1].upper()]
                if side in found:raise ValueError('カードリーダーを1台ずつ特定できません。接続状態を確認してください。')
                found[side]=identity
    if set(found)!=set(hubs.values()):raise ValueError('登録されているすべてのカードリーダーを検出できませんでした。')
    return found

def restart():
    from session_launcher import inventory
    if inventory():raise ValueError('ゲーム本体とB2L入力受付を終了してから実行してください。')
    executable=Path(os.environ['SystemRoot'])/'System32/pnputil.exe'
    results=[]
    for side,identity in sorted(targets().items()):
        p=subprocess.run([str(executable),'/restart-device',identity],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
        text=p.stdout.decode('mbcs',errors='replace')+p.stderr.decode('mbcs',errors='replace')
        success=p.returncode==0 and bool(re.search(r'successfully restarted|正常に.*再起動|再起動されました',text,re.I)) and not re.search(r'failed|denied|失敗|拒否',text,re.I)
        reboot=p.returncode==3010 or bool(re.search(r'システム再起動が.*保留|システムを再起動する必要|system reboot.*pending|restart.*computer',text,re.I))
        results.append(dict(side=side,success=success,reboot_required=reboot,returncode=p.returncode,output=text))
        if reboot:break # Further device operations must wait for Windows restart.
    return dict(success=all(r['success'] for r in results),reboot_required=any(r['reboot_required'] for r in results),results=results)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--elevated',action='store_true');parser.add_argument('--check',action='store_true');args=parser.parse_args()
    if args.check:
        print(json.dumps({'sides':sorted(targets())},ensure_ascii=False));return
    if args.elevated:
        try:result=restart()
        except Exception as error:result=dict(success=False,error=str(error))
        RESULT.parent.mkdir(exist_ok=True);RESULT.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');return
    import tkinter as tk
    from tkinter import messagebox
    window=tk.Tk();window.withdraw()
    try:
        # Check identity and process state before showing UAC as well as after it.
        from session_launcher import inventory
        if inventory():raise ValueError('ゲーム本体とB2L入力受付を終了してから実行してください。')
        targets()
        if RESULT.exists():RESULT.unlink()
        quote=lambda value:"'"+str(value).replace("'","''")+"'"
        arguments=subprocess.list2cmdline([str(Path(__file__).resolve()),'--elevated'])
        script='Start-Process -FilePath '+quote(sys.executable)+' -ArgumentList '+quote(arguments)+' -Verb RunAs -WindowStyle Hidden -Wait -ErrorAction Stop'
        p=subprocess.run(['powershell.exe','-NoProfile','-Command',script],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
        if p.returncode or not RESULT.exists():raise ValueError('管理者権限での実行がキャンセルされたか、開始できませんでした。')
        result=json.loads(RESULT.read_text(encoding='utf-8'))
        if result.get('reboot_required'):
            messagebox.showinfo('Windowsの再起動が必要です','デバイスの再起動を完了するため、Windowsの再起動が必要です。\n作業中のデータを保存し、スタートメニューからPCを再起動してください（自動で再起動することはありません）。',parent=window)
        elif result['success']:
            messagebox.showinfo('カードリーダーの再起動','カードリーダー2台（単体構成では1台）の再起動が完了しました。\nカードが正常に読み取れるか確認してください。',parent=window)
        else:
            messagebox.showerror('カードリーダーの再起動',result.get('error','再起動の成功を確認できませんでした。')+'\n詳細ログ：'+str(RESULT),parent=window)
    except Exception as error:messagebox.showerror('カードリーダーの再起動',str(error),parent=window)
    finally:window.destroy()

if __name__=='__main__':main()
