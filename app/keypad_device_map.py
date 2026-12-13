"""Read-only current keypad-to-controller mapping via Windows parent devnodes."""
import ctypes
import json
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent/'runtime'/'vendor'))
import hid

cm=ctypes.WinDLL('cfgmgr32')
cm.CM_Locate_DevNodeW.argtypes=[ctypes.POINTER(ctypes.c_ulong),ctypes.c_wchar_p,ctypes.c_ulong]
cm.CM_Get_Parent.argtypes=[ctypes.POINTER(ctypes.c_ulong),ctypes.c_ulong,ctypes.c_ulong]

def node(name):
    result=ctypes.c_ulong()
    if cm.CM_Locate_DevNodeW(ctypes.byref(result),name,0):raise RuntimeError('Device missing: '+name)
    return result.value

def parent(value):
    result=ctypes.c_ulong()
    return None if cm.CM_Get_Parent(ctypes.byref(result),value,0) else result.value

from controller_config import load_anchors
anchors=load_anchors()
hubs={parent(node(name)):side for side,name in anchors.items()}
if len(hubs)!=len(anchors) or None in hubs:raise RuntimeError('Ambiguous controller hubs')
result=[]
for device in hid.enumerate(0x30FA,0x2350):
    path=device['path'].decode()
    primary='&mi_00#' in path.lower()
    double_zero='&mi_01&col08#' in path.lower()
    if not primary and not double_zero:continue
    parts=path.split('#');instance='HID\\'+parts[1]+'\\'+parts[2]
    value=node(instance)
    for _ in range(12):
        value=parent(value)
        if value in hubs:
            result.append({'side':hubs[value],'instance':instance,'path':path,
                           'kind':'digits' if primary else 'double-zero'})
            break
        if value is None:break
primary_result=[x for x in result if x['kind']=='digits']
if len(primary_result)!=len(anchors) or {x['side'] for x in primary_result}!=set(anchors):
    raise RuntimeError('Cannot uniquely identify every configured keypad')
if len({x['instance'].lower() for x in result})!=len(result):
    raise RuntimeError('Duplicate keypad interface')
print(json.dumps(result))
