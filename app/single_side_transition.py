from games import game_path, describe
"""Move one physical controller between logical sides, never revive another board."""
import argparse
import copy
from datetime import datetime
import json
from pathlib import Path
import re
import uuid
from controller_config import configured_sides,validate_buttons,config_path
import sync_joy_numbers as sync

def selected(path):
    raw=Path(path).read_bytes();data=json.loads(raw.decode('utf-8-sig'));sides=configured_sides(data)
    if len(sides)!=1 or data.get('schema_version')!=1:raise ValueError('Both configurations must explicitly contain one controller')
    side=sides[0];identity=data.get('controllers',{}).get(side);layout=data.get('button_layouts',{}).get(side,{})
    if not isinstance(identity,str) or layout.get('controller','').upper()!=identity.upper():raise ValueError('Identity and button layout do not agree')
    validate_buttons(layout.get('buttons',{}))
    return side,identity,layout['buttons'],sync._digest(raw)

def move_buttons(text,old_side,new_side,joy,buttons):
    rows={};line_info=[];section=None
    for line in text.splitlines(keepends=True):
        body=line.rstrip('\r\n');ending=line[len(body):];header=re.fullmatch(r'\s*\[(.+)\]\s*',body.lstrip('\ufeff'))
        if header:section=header[1]
        info=None
        if section=='dance' and '=' in body and not body.lstrip().startswith((';','#')):
            name,value=body.split('=',1)
            if name in rows:raise ValueError('Duplicate dance row '+name)
            rows[name]=value.split(':');info=name
        line_info.append((line,info,ending))
    changes=[]
    for action,number in buttons.items():
        source=old_side[-1]+'_'+action;target=new_side[-1]+'_'+action;binding=f'Joy{joy}_Button {number}'
        if source not in rows or target not in rows:raise ValueError('Required dance keymap row is absent: '+action)
        if rows[source].count(binding)!=1:raise ValueError('Expected single-controller input is not uniquely assigned: '+source)
        duplicates=[name for name,slots in rows.items() if name not in (source,target) and binding in slots]
        if duplicates:raise ValueError('Physical button is also used by other actions: '+','.join(duplicates))
        before_source=':'.join(rows[source]);before_target=':'.join(rows[target])
        rows[source][rows[source].index(binding)]=''
        if binding not in rows[target]:
            if len(rows[target])>5:raise ValueError('Target has unsupported keymap slots')
            if '' in rows[target]:index=rows[target].index('')
            elif len(rows[target])<5:index=len(rows[target]);rows[target].append('')
            else:raise ValueError('Target side has no free slot: '+target)
            rows[target][index]=binding
        changes.extend([dict(row=source,before=before_source,after=':'.join(rows[source])),dict(row=target,before=before_target,after=':'.join(rows[target]))])
    output=''.join(name+'='+':'.join(rows[name])+ending if name else line for line,name,ending in line_info)
    return output,changes

def plan(root,old_config,new_config,roles=None):
    root=Path(root).resolve();old_config=Path(old_config).resolve();new_config=Path(new_config).resolve()
    oside,identity,buttons,old_hash=selected(old_config);nside,new_identity,new_buttons,new_hash=selected(new_config)
    if oside==nside or identity.upper()!=new_identity.upper() or buttons!=new_buttons:raise ValueError('Only a side change for the exact same physical unit and layout is supported')
    if config_path()!=new_config:raise ValueError('B2L_DEVICE_CONFIG must select the new side configuration')
    raw=(game_path(root, 'Save/Keymaps.ini')).read_bytes();saved=(game_path(root, 'Save/B2L-joy-roles.json')).read_bytes();state=json.loads(saved.decode('utf-8'))
    old=state['roles'];sync.validate_roles(old)
    if set(old)!={oside.lower(),'vjoy1','vjoy2'}:raise ValueError('Current saved roles do not match the old single-controller side')
    if state.get('keymaps_sha256')!=sync._digest(raw):raise ValueError('Saved role snapshot is stale; review the keymap before changing sides')
    recorded=state.get('physical_controllers',{}).get(oside)
    if recorded and recorded.upper()!=identity.upper():raise ValueError('Old side configuration names a different physical unit')
    roles=roles if roles is not None else sync.resolve_roles();sync.validate_roles(roles)
    if set(roles)!={nside.lower(),'vjoy1','vjoy2'}:raise ValueError('New hardware roles do not match the requested side')
    # Rename the role only for this pure renumber operation; never feed legacy
    # p2 suspensions into role-based restoration during a physical P1 side change.
    alias=dict(roles);alias[oside.lower()]=alias.pop(nside.lower())
    renumbered,_,number_changes=sync.transition(raw.decode('utf-8'),old,alias)
    updated,button_changes=move_buttons(renumbered,oside,nside,roles[nside.lower()],buttons)
    parked=copy.deepcopy(state.get('parked_bindings',[]))
    if state.get('suspended_bindings'):parked.append(dict(reason='legacy-physical-provenance-not-reassigned',bindings=copy.deepcopy(state['suspended_bindings'])))
    output_state=dict(roles=roles,keymaps_sha256=sync._digest(updated.encode('utf-8')),physical_controllers={nside:identity})
    if parked:output_state['parked_bindings']=parked
    return dict(schema_version=1,kind='single-controller-side-change',root=str(root),old_config=str(old_config),new_config=str(new_config),
                old_config_sha256=old_hash,new_config_sha256=new_hash,keymaps_sha256=sync._digest(raw),state_sha256=sync._digest(saved),
                roles=roles,physical_id=identity,old_side=oside,new_side=nside,updated=updated,state=output_state,
                renumber_changes=number_changes,button_changes=button_changes,parked_groups=len(parked))

def apply(reviewed,backup_root=None):
    sync.ensure_stopped()
    from setup_transaction import paths_for,read,write_atomic,save_metadata
    root,paths=paths_for(reviewed['root']);before=[read(p) for p in paths]
    roles=sync.resolve_roles()
    if plan(root,reviewed['old_config'],reviewed['new_config'],roles)!=reviewed:raise ValueError('Side-change plan, physical identity, or source snapshot changed')
    after=[reviewed['updated'].encode('utf-8'),(json.dumps(reviewed['state'],indent=2)+'\n').encode('utf-8')]
    folder=Path(backup_root or Path(__file__).parent/'backups')/('single-side-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'-'+uuid.uuid4().hex[:8]);folder.mkdir(parents=True)
    metadata=dict(schema_version=1,root=str(root),kind='single-controller-side-change',phase='prepared',physical_id=reviewed['physical_id'],old_side=reviewed['old_side'],new_side=reviewed['new_side'],files=[])
    for path,old,new in zip(paths,before,after):
        (folder/(path.name+'.before')).write_bytes(old)
        metadata['files'].append(dict(name=path.name,before=sync._digest(old),after=sync._digest(new)))
    save_metadata(folder,metadata)
    try:
        if [read(p) for p in paths]!=before or sync.resolve_roles()!=roles or selected(reviewed['old_config'])[3]!=reviewed['old_config_sha256'] or selected(reviewed['new_config'])[3]!=reviewed['new_config_sha256']:raise ValueError('Side-change snapshot changed before commit')
        for path,data in zip(paths,after):write_atomic(path,data)
        if [read(p) for p in paths]!=after:raise IOError('Side-change verification failed')
        metadata['phase']='applied';save_metadata(folder,metadata)
    except BaseException:
        for path,old,new in zip(paths,before,after):
            if read(path)==new:write_atomic(path,old)
        metadata['phase']='failed';save_metadata(folder,metadata);raise
    return folder

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--root',type=Path,required=True)
    modes=parser.add_mutually_exclusive_group(required=True);modes.add_argument('--plan-output',type=Path);modes.add_argument('--apply-plan',type=Path);modes.add_argument('--restore',type=Path)
    parser.add_argument('--old-config',type=Path);parser.add_argument('--new-config',type=Path);args=parser.parse_args()
    if args.restore:
        sync.ensure_stopped();from setup_transaction import restore
        restore(args.root,args.restore);print('Restored single-controller side-change backup.')
    elif args.apply_plan:
        reviewed=json.loads(args.apply_plan.read_text(encoding='utf-8'))
        if Path(reviewed['root']).resolve()!=args.root.resolve():raise ValueError('Selected root differs from plan')
        print('Applied. Backup: '+str(apply(reviewed)))
    else:
        if not args.old_config or not args.new_config:parser.error('--old-config and --new-config are required to review a side change')
        reviewed=plan(args.root,args.old_config,args.new_config)
        args.plan_output.write_text(json.dumps(reviewed,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(json.dumps(dict(old=reviewed['old_side'],new=reviewed['new_side'],parked_groups=reviewed['parked_groups'],read_only=True)))
