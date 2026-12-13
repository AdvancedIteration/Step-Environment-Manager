"""Known-build engine patch adapter. All mutations use the existing verified patcher."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

PATCH=Path(__file__).parent/'runtime/engine-patch'
NAME='0.5.0 音声位置null参照防止パッチ'
def inspect(root):
    from games import describe
    if describe(root)['family']!='outfox':return {'state':'unsupported','name':NAME,'exe':describe(root)['exe'],'sha256':'','label':'OutFox 0.5専用（対象外）'}
    exe=Path(root).resolve()/'Program/OutFox.exe'
    manifest=json.loads((PATCH/'patch.json').read_text(encoding='utf-8'))
    value=hashlib.sha256(exe.read_bytes()).hexdigest()
    state='applied' if value==manifest['patched_sha256'] else 'unapplied' if value==manifest['original_sha256'] else 'unsupported'
    return {'state':state,'name':NAME,'exe':str(exe),'sha256':value,
            'label':{'applied':'適用済み','unapplied':'未適用（対応ビルド）','unsupported':'対象外または未知のビルド（変更不可）'}[state]}
def change(root,restore=False,check_only=False):
    state=inspect(root)
    if state['state']=='unsupported':raise ValueError('このパッチの対象外の実行ファイルです。変更は行いません。')
    command=['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(PATCH/'Apply-Patch.ps1'),'-ExePath',state['exe']]
    if restore:command.append('-Restore')
    if check_only:command.append('-CheckOnly')
    result=subprocess.run(command,capture_output=True,text=True,creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:raise RuntimeError((result.stderr or result.stdout).strip())
    after=inspect(root)
    expected=state['state'] if check_only else 'unapplied' if restore else 'applied'
    if after['state']!=expected:raise RuntimeError('パッチ適用後の照合に失敗しました。元のバックアップは保持されています。')
    return after
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--root',required=True)
    group=parser.add_mutually_exclusive_group();group.add_argument('--apply',action='store_true');group.add_argument('--restore',action='store_true')
    parser.add_argument('--check-only',action='store_true');args=parser.parse_args()
    result=change(args.root,args.restore,args.check_only) if args.apply or args.restore or args.check_only else inspect(args.root)
    print(json.dumps(result,ensure_ascii=False))
