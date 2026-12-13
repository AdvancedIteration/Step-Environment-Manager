from games import game_path, describe
"""Reviewed initial setup and guarded restoration of exactly two configuration files."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
import uuid
from plan_initial_setup import create_plan
from sync_joy_numbers import resolve_roles
from controller_config import config_path, load_anchors

NAMES=('Keymaps.ini','B2L-joy-roles.json')
def digest(data): return hashlib.sha256(data).hexdigest() if data is not None else None
def read(path): return path.read_bytes() if path.exists() else None
def write_atomic(path,data):
    if data is None:
        if path.exists(): path.unlink()
        return
    temp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    try: temp.write_bytes(data);temp.replace(path)
    finally:
        if temp.exists():temp.unlink()
def paths_for(root):
    root=Path(root).resolve();paths=[game_path(root, 'Save')/name for name in NAMES]
    if any(not p.resolve().is_relative_to(root) for p in paths):raise ValueError('Configuration path leaves selected root')
    return root,paths
def render(raw,changes):
    replacements={x['row']:x for x in changes};seen=set();section=None;output=[]
    for line in raw.decode('utf-8').splitlines(keepends=True):
        body=line.rstrip('\r\n');ending=line[len(body):]
        match=re.fullmatch(r'\s*\[(.+)\]\s*',body.lstrip('\ufeff'))
        if match:section=match[1]
        elif section=='dance' and '=' in body:
            key,value=body.split('=',1)
            if key in replacements:
                if key in seen or value!=replacements[key]['before']:raise ValueError('Plan row changed')
                line=key+'='+replacements[key]['after']+ending;seen.add(key)
        output.append(line)
    if seen!=set(replacements):raise ValueError('Plan rows missing')
    return ''.join(output).encode('utf-8')
def save_metadata(folder,record):
    write_atomic(folder/'transaction.json',(json.dumps(record,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))

def apply_plan(root,plan,roles,backup_root):
    root,paths=paths_for(root);before=[read(p) for p in paths]
    if plan.get('schema_version')!=1 or Path(plan['root']).resolve()!=root:raise ValueError('Plan root/version differs')
    if plan.get('devices_sha256')!=digest(config_path().read_bytes()):raise ValueError('Device configuration changed; regenerate the plan')
    if digest(before[0])!=plan['keymaps_sha256']:raise ValueError('Keymaps changed since the plan was created')
    if roles!=plan['roles']:raise ValueError('Device order changed; regenerate the plan')
    if set(roles)!=({side.lower() for side in load_anchors()}|{'vjoy1','vjoy2'}) or len(set(roles.values()))!=len(roles):raise ValueError('Ambiguous device roles')
    fresh=create_plan(before[0].decode('utf-8-sig'),roles,plan['optional_del_back'])
    if any(fresh[k]!=plan[k] for k in ('changes','blocked','already_configured')):raise ValueError('Plan differs from regenerated proposal')
    if fresh['blocked']:raise ValueError('Resolve blocked rows before applying')
    keymaps=render(before[0],fresh['changes'])
    state=(json.dumps({'roles':roles,'keymaps_sha256':digest(keymaps)},indent=2)+'\n').encode('utf-8')
    after=[keymaps,state]
    folder=Path(backup_root)/('setup-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'));folder.mkdir(parents=True)
    record={'schema_version':1,'root':str(root),'phase':'prepared','files':[]}
    for name,old,new in zip(NAMES,before,after):
        if old is not None:(folder/(name+'.before')).write_bytes(old)
        record['files'].append({'name':name,'before':digest(old),'after':digest(new)})
    save_metadata(folder,record)
    try:
        # Recheck after making backups so a concurrent edit cannot be overwritten.
        if [read(p) for p in paths]!=before:raise ValueError('Concurrent configuration edit')
        for path,data in zip(paths,after):write_atomic(path,data)
        if [read(p) for p in paths]!=after:raise IOError('Apply verification failed')
        record['phase']='applied';save_metadata(folder,record)
    except Exception:
        # Restore only files that still equal our own output. Preserve other edits.
        for path,old,new in zip(paths,before,after):
            if read(path)==new:write_atomic(path,old)
        record['phase']='failed';save_metadata(folder,record);raise
    return folder

def restore(root,folder):
    root,paths=paths_for(root);folder=Path(folder)
    record=json.loads((folder/'transaction.json').read_text(encoding='utf-8'))
    if record.get('schema_version')!=1 or Path(record['root']).resolve()!=root:raise ValueError('Backup root/version differs')
    if record['phase']!='applied' or [f['name'] for f in record['files']]!=list(NAMES):raise ValueError('Backup is not an applied transaction')
    current=[read(p) for p in paths];previous=[]
    for info,data in zip(record['files'],current):
        if digest(data)!=info['after']:raise ValueError('Configuration changed after setup; restoration refused')
        saved=(folder/(info['name']+'.before')).read_bytes() if info['before'] is not None else None
        if digest(saved)!=info['before']:raise ValueError('Backup hash mismatch')
        previous.append(saved)
    try:
        for path,data in zip(paths,previous):write_atomic(path,data)
        if [read(p) for p in paths]!=previous:raise IOError('Restore verification failed')
    except Exception:
        for path,old,new in zip(paths,previous,current):
            if read(path)==old:write_atomic(path,new)
        raise
    record['phase']='restored';save_metadata(folder,record)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--root',required=True,type=Path)
    modes=parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--apply-plan',type=Path);modes.add_argument('--restore',type=Path)
    args=parser.parse_args()
    processes=subprocess.check_output(['tasklist','/FO','CSV'],creationflags=subprocess.CREATE_NO_WINDOW)
    if any(n in processes.lower() for n in (b'outfox.exe',b'itgmania.exe',b'stepmania.exe')):raise RuntimeError('Close the game before applying or restoring settings.')
    if args.apply_plan:
        plan=json.loads(args.apply_plan.read_text(encoding='utf-8'))
        folder=apply_plan(args.root,plan,resolve_roles(),Path(__file__).parent/'backups')
        print('Applied. Backup: '+str(folder))
    else:
        restore(args.root,args.restore);print('Restored; original backup retained.')
