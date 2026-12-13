"""Shared physical-controller identities. No configuration writes or HID traffic."""
import ctypes as c
import json
import os
from pathlib import Path

BUTTON_ROLES=('MenuUp','MenuRight','MenuDown','MenuLeft','Start')
def validate_buttons(buttons):
    if set(buttons)!=set(BUTTON_ROLES) or any(type(v) is not int or not 1<=v<=128 for v in buttons.values()):
        raise ValueError('5つの操作すべてに有効なボタン番号を登録してください。')
    if len(set(buttons.values()))!=5:raise ValueError('同じボタンを複数の操作に重複して登録することはできません。')

def config_path():
    return Path(os.environ.get('B2L_DEVICE_CONFIG') or Path(__file__).with_name('devices.json')).resolve()

def read_config(path=None):
    return json.loads(Path(path or config_path()).read_text(encoding='utf-8-sig'))

def configured_sides(data):
    """Explicit configuration, never infer single mode from missing hardware."""
    sides=data.get('active_sides',['P1','P2'])
    if not isinstance(sides,list) or not sides or any(s not in ('P1','P2') for s in sides) or len(set(sides))!=len(sides):
        raise RuntimeError('Specify P1, P2, or both for active_sides.')
    return tuple(side for side in ('P1','P2') if side in sides)

def load_button_layouts():
    data=read_config();anchors=load_anchors();result={}
    for side in anchors:
        entry=data.get('button_layouts',{}).get(side,{})
        if entry.get('controller','').upper()!=anchors[side].upper():raise ValueError(side+'のボタン配列を登録してください。')
        validate_buttons(entry.get('buttons',{}));result[int(side[-1])]=entry['buttons']
    return result

def load_anchors(path=None):
    data=read_config(path)
    if data.get('schema_version')!=1: raise RuntimeError('Unsupported B2L device configuration version.')
    anchors=data.get('controllers',{})
    sides=configured_sides(data)
    if not isinstance(anchors,dict) or not set(sides)<=set(anchors) or not set(anchors)<= {'P1','P2'} or any(not isinstance(v,str) or not v.upper().startswith('USB\\') or len(v.split('\\'))!=3 for v in anchors.values()):
        raise RuntimeError('Configure different USB device IDs for P1 and P2.')
    if len({v.upper() for v in anchors.values()})!=len(anchors): raise RuntimeError('Specify different devices for P1 and P2.')
    return {side:anchors[side] for side in sides}

def ancestor_ids(path):
    """Read the HID device's ancestry without opening the HID interface."""
    cm=c.WinDLL('cfgmgr32')
    cm.CM_Locate_DevNodeW.argtypes=[c.POINTER(c.c_ulong),c.c_wchar_p,c.c_ulong]
    cm.CM_Get_Parent.argtypes=[c.POINTER(c.c_ulong),c.c_ulong,c.c_ulong]
    cm.CM_Get_Device_IDW.argtypes=[c.c_ulong,c.c_wchar_p,c.c_ulong,c.c_ulong]
    parts=path.split('#')
    if len(parts)<3:return []
    node=c.c_ulong()
    if cm.CM_Locate_DevNodeW(c.byref(node),'HID\\'+parts[1]+'\\'+parts[2],0):return []
    result=[]
    for _ in range(16):
        buf=c.create_unicode_buffer(4096)
        if cm.CM_Get_Device_IDW(node.value,buf,len(buf),0):break
        result.append(buf.value)
        parent=c.c_ulong()
        if cm.CM_Get_Parent(c.byref(parent),node.value,0):break
        node=parent
    return result

def controller_side(path,anchors):
    """Match the physical USB identity, including its serial."""
    targets={value.upper():side for side,value in anchors.items()}
    for instance in ancestor_ids(path):
        if instance.upper() in targets:return targets[instance.upper()]
    return None
