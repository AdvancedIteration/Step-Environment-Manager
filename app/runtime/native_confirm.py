"""One-shot Enter delivery, restricted to a fresh request and foreground OutFox."""
import ctypes
from ctypes import wintypes as w
from pathlib import Path
import time

u=ctypes.WinDLL('user32',use_last_error=True)
k=ctypes.WinDLL('kernel32',use_last_error=True)
u.GetForegroundWindow.restype=w.HWND
u.GetWindowThreadProcessId.argtypes=[w.HWND,ctypes.POINTER(w.DWORD)]
k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];k.OpenProcess.restype=w.HANDLE
k.QueryFullProcessImageNameW.argtypes=[w.HANDLE,w.DWORD,w.LPWSTR,ctypes.POINTER(w.DWORD)]
k.CloseHandle.argtypes=[w.HANDLE]
class Keyboard(ctypes.Structure):
    _fields_=[('vk',w.WORD),('scan',w.WORD),('flags',w.DWORD),('time',w.DWORD),('extra',ctypes.c_size_t)]
class Payload(ctypes.Union):
    _fields_=[('keyboard',Keyboard),('padding',ctypes.c_byte*32)]
class Input(ctypes.Structure):
    _fields_=[('type',w.DWORD),('payload',Payload)]
u.SendInput.argtypes=[w.UINT,ctypes.POINTER(Input),ctypes.c_int];u.SendInput.restype=w.UINT

def deliver(request,session,expected_exe):
    fields=request.strip().split(',')
    if len(fields)!=4 or fields[0]!=session or fields[2]!='confirm':
        raise ValueError('Invalid confirmation request')
    expiry=int(fields[3])
    if not time.time()<=expiry<=time.time()+4:
        raise ValueError('Expired confirmation request')
    foreground=u.GetForegroundWindow();pid=w.DWORD()
    u.GetWindowThreadProcessId(foreground,ctypes.byref(pid))
    process=k.OpenProcess(0x1000,False,pid.value)
    if not process:
        raise RuntimeError('Cannot identify foreground process')
    try:
        name=ctypes.create_unicode_buffer(32768);length=w.DWORD(len(name))
        if not k.QueryFullProcessImageNameW(process,0,name,ctypes.byref(length)):
            raise RuntimeError('Cannot identify foreground executable')
        if Path(name.value).resolve()!=Path(expected_exe).resolve():
            raise RuntimeError('OutFox is not foreground')
    finally:
        k.CloseHandle(process)
    if foreground!=u.GetForegroundWindow():
        raise RuntimeError('Foreground changed')
    inputs=(Input*2)()
    for i in (0,1):
        inputs[i].type=1
        inputs[i].payload.keyboard=Keyboard(0,0x1C,8 | (2 if i else 0),0,0)
    sent=u.SendInput(1,ctypes.pointer(inputs[0]),ctypes.sizeof(Input))
    if sent!=1:
        raise RuntimeError('SendInput key-down failed')
    try:
        # Keep the key down across several game input polls.
        time.sleep(0.08)
    finally:
        released=u.SendInput(1,ctypes.pointer(inputs[1]),ctypes.sizeof(Input))
    if released!=1:
        raise RuntimeError('SendInput key-up failed')
    return fields[1]
