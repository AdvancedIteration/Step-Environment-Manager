from games import game_path, describe
"""Synchronize existing B2L Joy references before OutFox starts; fail closed."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from datetime import datetime
import uuid
from directinput_inventory import inventory
from controller_config import load_anchors, controller_side, config_path

def remap(text, old, new):
    if set(old)!=set(new):
        raise RuntimeError('Controller configuration changed; review and apply initial setup before Joy synchronization')
    if len(set(old.values()))!=len(old) or len(set(new.values()))!=len(new):
        raise RuntimeError('Ambiguous Joy role mapping')
    replacements={str(old[role]):str(new[role]) for role in old}
    return re.sub(r'\bJoy(\d+)_',lambda m:'Joy'+replacements.get(m[1],m[1])+'_',text)

def resolve_roles():
    devices=inventory(); roles={};anchors=load_anchors()
    for item in devices:
        path=item['path'].lower();role=None
        side=controller_side(item['path'],anchors)
        if side: role=side.lower()
        elif item['name']=='vJoy Device' and item['report_ids'] in ([1],[2]):
            role='vjoy'+str(item['report_ids'][0])
        if role:
            if role in roles: raise RuntimeError('Duplicate role '+role)
            roles[role]=item['joy']
    required={side.lower() for side in anchors}|{'vjoy1','vjoy2'}
    if set(roles)!=required: raise RuntimeError('Every configured B2L controller and both vJoy devices must be identifiable')
    return roles

def validate_roles(roles):
    if not isinstance(roles,dict) or not {'vjoy1','vjoy2'}<=set(roles) or not set(roles)<={'p1','p2','vjoy1','vjoy2'} or not {'p1','p2'}&set(roles):
        raise ValueError('Invalid B2L role set')
    if any(type(n) is not int or n<1 for n in roles.values()) or len(set(roles.values()))!=len(roles):raise ValueError('Ambiguous Joy role mapping')

def transition(text,old,new,suspended=()):
    """Renumber active roles once; suspend removed physical roles by exact slot."""
    validate_roles(old);validate_roles(new)
    old_by_number={str(number):role for role,number in old.items()}
    removed=set(old)-set(new);pending=list(suspended);output=[];section=None;seen=set();changes=[]
    remaining=[]
    # Suspensions are generated internally, but validate persisted input before use.
    for item in pending:
        if set(item)!={'section','row','slot','role','suffix'} or item['role'] not in ('p1','p2') or type(item['slot']) is not int or not 0<=item['slot']<5 or not all(isinstance(item[k],str) for k in ('section','row','suffix')):
            raise ValueError('Invalid suspended binding')
    for line in text.splitlines(keepends=True):
        body=line.rstrip('\r\n');ending=line[len(body):]
        header=re.fullmatch(r'\s*\[(.+)\]\s*',body.lstrip('\ufeff'))
        if header:section=header[1]
        if section is None or '=' not in body or body.lstrip().startswith((';','#')):
            output.append(line);continue
        row,value=body.split('=',1);identity=(section,row)
        if identity in seen:raise ValueError('Duplicate keymap row: '+str(identity))
        seen.add(identity);slots=value.split(':')
        for index,binding in enumerate(slots):
            match=re.fullmatch(r'Joy(\d+)_(.+)',binding)
            if not match:continue
            role=old_by_number.get(match[1])
            if role is None:continue
            if role in removed:
                if index>=5:raise ValueError('Cannot suspend a binding outside supported keymap slots')
                pending.append(dict(section=section,row=row,slot=index,role=role,suffix=match[2]));slots[index]=''
            else:slots[index]='Joy'+str(new[role])+'_'+match[2]
        for item in pending:
            if (item['section'],item['row'])!=identity:continue
            if item['role'] not in new:continue
            index=item['slot'];binding='Joy'+str(new[item['role']])+'_'+item['suffix']
            while len(slots)<=index:slots.append('')
            if slots[index] not in ('',binding):raise ValueError('Suspended binding slot was edited; review before restoring '+row)
            slots[index]=binding
        after=':'.join(slots)
        if after!=value:changes.append(dict(section=section,row=row,before=value,after=after))
        output.append(row+'='+after+ending)
    for item in pending:
        if item['role'] in new:
            if (item['section'],item['row']) not in seen:raise ValueError('Suspended keymap row is missing')
        elif item not in remaining:remaining.append(item)
    return ''.join(output),remaining,changes

def _digest(data):return hashlib.sha256(data).hexdigest() if data is not None else None

def plan_sync(root,roles=None,review_changed=False):
    root=Path(root).resolve();keymap=game_path(root, 'Save/Keymaps.ini');state_path=game_path(root, 'Save/B2L-joy-roles.json')
    raw=keymap.read_bytes();saved=state_path.read_bytes() if state_path.exists() else None
    roles=roles if roles is not None else resolve_roles();validate_roles(roles)
    if saved is None:
        old={'p1':2,'p2':1,'vjoy1':3,'vjoy2':4};suspended=[]
        if set(roles)!=set(old) or not re.search(r'^1_Start=.*Joy2_Button 9',raw.decode('utf-8-sig'),re.M) or not re.search(r'^2_Start=.*Joy1_Button 14',raw.decode('utf-8-sig'),re.M):
            raise ValueError('Initial verified baseline differs; review initial setup before synchronization')
    else:
        state=json.loads(saved.decode('utf-8'));old=state['roles'];suspended=state.get('suspended_bindings',[])
        selected=load_anchors()
        if any(side in selected and selected[side].upper()!=identity.upper() for side,identity in state.get('physical_controllers',{}).items()):raise ValueError('Logical side now refers to a different physical controller; use identity-aware configuration review')
        if state.get('parked_bindings') and set(old)!=set(roles):raise ValueError('Physically distinct saved bindings are parked; restore the side-change backup before changing controller count')
        if len(set(old)-{'vjoy1','vjoy2'})==len(set(roles)-{'vjoy1','vjoy2'})==1 and set(old)!=set(roles):raise ValueError('Single-controller side changes require an identity-aware side-change plan')
        if old!=roles and state.get('keymaps_sha256')!=_digest(raw) and not review_changed:raise ValueError('Keymaps changed since the saved role snapshot; regenerate after review')
    updated,pending,changes=transition(raw.decode('utf-8'),old,roles,suspended)
    result=dict(schema_version=1,root=str(root),roles=roles,old_roles=old,
                keymaps_sha256=_digest(raw),state_sha256=_digest(saved),devices_sha256=_digest(config_path().read_bytes()),
                updated=updated,suspended_bindings=pending,changes=changes,
                physical_controllers=state.get('physical_controllers',{}) if saved else {},parked_bindings=state.get('parked_bindings',[]) if saved else [])
    if saved and old!=roles and state.get('keymaps_sha256')!=_digest(raw) and review_changed:result['review_changed_keymap']=True
    return result

def ensure_stopped():
    processes=subprocess.check_output(['tasklist','/FO','CSV'],creationflags=subprocess.CREATE_NO_WINDOW)
    if any(n in processes.lower() for n in (b'outfox.exe',b'itgmania.exe',b'stepmania.exe')):raise RuntimeError('Close the game before synchronizing Joy numbers.')

def apply_sync(plan,backup_root=None):
    """Atomic two-file transaction with an exact-byte, guarded undo path."""
    from setup_transaction import paths_for,read,write_atomic,save_metadata
    ensure_stopped()
    root,paths=paths_for(plan['root']);before=[read(p) for p in paths]
    if plan.get('schema_version')!=1:raise ValueError('Invalid synchronization plan')
    if _digest(before[0])!=plan['keymaps_sha256'] or _digest(before[1])!=plan['state_sha256']:raise ValueError('Keymap or role snapshot changed since review')
    if _digest(config_path().read_bytes())!=plan['devices_sha256']:raise ValueError('Selected device configuration changed since review')
    current_roles=resolve_roles()
    if current_roles!=plan['roles'] or plan_sync(root,current_roles,review_changed=bool(plan.get('review_changed_keymap')))!=plan:raise ValueError('Device order or synchronization plan changed since review')
    if set(current_roles)!=({side.lower() for side in load_anchors()}|{'vjoy1','vjoy2'}):raise ValueError('Roles do not match the selected configuration')
    data=plan['updated'].encode('utf-8')
    state=dict(roles=current_roles,keymaps_sha256=_digest(data))
    if plan['suspended_bindings']:state['suspended_bindings']=plan['suspended_bindings']
    if plan.get('physical_controllers'):state['physical_controllers']=plan['physical_controllers']
    if plan.get('parked_bindings'):state['parked_bindings']=plan['parked_bindings']
    after=[data,(json.dumps(state,indent=2)+'\n').encode('utf-8')]
    if before==after:return None
    folder=Path(backup_root or Path(__file__).parent/'backups')/('joy-sync-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'-'+uuid.uuid4().hex[:8]);folder.mkdir(parents=True)
    metadata=dict(schema_version=1,root=str(root),phase='prepared',kind='joy-role-sync',old_roles=plan['old_roles'],new_roles=current_roles,files=[])
    for path,old,new in zip(paths,before,after):
        if old is not None:(folder/(path.name+'.before')).write_bytes(old)
        metadata['files'].append(dict(name=path.name,before=_digest(old),after=_digest(new)))
    save_metadata(folder,metadata)
    try:
        if [read(p) for p in paths]!=before or resolve_roles()!=current_roles or _digest(config_path().read_bytes())!=plan['devices_sha256']:raise ValueError('Device/configuration snapshot changed before commit')
        for path,new in zip(paths,after):write_atomic(path,new)
        if [read(p) for p in paths]!=after:raise IOError('Synchronization verification failed')
        metadata['phase']='applied';save_metadata(folder,metadata)
    except BaseException:
        for path,old,new in zip(paths,before,after):
            if read(path)==new:write_atomic(path,old)
        metadata['phase']='failed';save_metadata(folder,metadata);raise
    return folder

def main():
    parser=argparse.ArgumentParser();parser.add_argument('root');parser.add_argument('--plan-output',type=Path);parser.add_argument('--restore',type=Path);args=parser.parse_args()
    root=Path(args.root); keymap=game_path(root, 'Save/Keymaps.ini')
    processes=subprocess.check_output(['tasklist','/FO','CSV'],creationflags=subprocess.CREATE_NO_WINDOW)
    if any(n in processes.lower() for n in (b'outfox.exe',b'itgmania.exe',b'stepmania.exe')): raise RuntimeError('Close the game before synchronizing Joy numbers.')
    if args.restore:
        from setup_transaction import restore
        restore(root,args.restore);print(json.dumps({'restored':str(args.restore)}));return
    plan=plan_sync(root)
    if args.plan_output:
        args.plan_output.write_text(json.dumps(plan,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(json.dumps({'roles':plan['roles'],'changes':len(plan['changes']),'suspended':len(plan['suspended_bindings']),'read_only':True}));return
    backup=apply_sync(plan)
    print(json.dumps({'roles':plan['roles'],'changed':bool(plan['changes']),'backup':str(backup) if backup else None,'suspended':len(plan['suspended_bindings'])}));return

if __name__=='__main__': main()
