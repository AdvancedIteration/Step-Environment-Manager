"""Nonexclusive DirectInput button-only monitor; no input injection or settings."""
import ctypes as c
from ctypes import wintypes as w
from directinput_inventory import GUID,guid,method

class ObjectFormat(c.Structure):
    _fields_=[('guid',c.POINTER(GUID)),('offset',w.DWORD),('type',w.DWORD),('flags',w.DWORD)]
class DataFormat(c.Structure):
    _fields_=[('size',w.DWORD),('object_size',w.DWORD),('flags',w.DWORD),('data_size',w.DWORD),('count',w.DWORD),('objects',c.POINTER(ObjectFormat))]

class ButtonMonitor:
    def __init__(self,instance_guid,hwnd):
        self.root=c.c_void_p();self.device=c.c_void_p()
        try:
            kernel=c.WinDLL('kernel32');kernel.GetModuleHandleW.restype=w.HMODULE
            dll=c.WinDLL('dinput8');dll.DirectInput8Create.argtypes=[w.HINSTANCE,w.DWORD,c.POINTER(GUID),c.POINTER(c.c_void_p),c.c_void_p]
            self.check(dll.DirectInput8Create(kernel.GetModuleHandleW(None),0x800,c.byref(guid('BF798031-483A-4DA2-AA99-5D64ED369700')),c.byref(self.root),None))
            self.check(method(self.root,3,c.c_long,c.POINTER(GUID),c.POINTER(c.c_void_p),c.c_void_p)(self.root,c.byref(guid(instance_guid)),c.byref(self.device),None))
            self.button_guid=guid('A36D02F0-C9F3-11CF-BFC7-444553540000')
            self.objects=(ObjectFormat*128)(*[ObjectFormat(c.pointer(self.button_guid),i,0x8000000C|(i<<8),0) for i in range(128)])
            self.format=DataFormat(c.sizeof(DataFormat),c.sizeof(ObjectFormat),1,128,128,self.objects)
            self.check(method(self.device,11,c.c_long,c.POINTER(DataFormat))(self.device,c.byref(self.format)))
            user=c.WinDLL('user32');user.GetAncestor.argtypes=[w.HWND,w.UINT];user.GetAncestor.restype=w.HWND
            owner=user.GetAncestor(hwnd,2) or hwnd
            self.check(method(self.device,13,c.c_long,w.HWND,w.DWORD)(self.device,owner,2|8))
            self.check(method(self.device,7,c.c_long)(self.device))
        except Exception:self.close();raise
    @staticmethod
    def check(hr):
        if hr<0:raise RuntimeError('DirectInput '+hex(hr & 0xffffffff))
    def read(self):
        method(self.device,25,c.c_long)(self.device)
        data=(c.c_ubyte*128)()
        hr=method(self.device,9,c.c_long,w.DWORD,c.c_void_p)(self.device,128,data)
        if hr<0:
            self.check(method(self.device,7,c.c_long)(self.device))
            self.check(method(self.device,9,c.c_long,w.DWORD,c.c_void_p)(self.device,128,data))
        return [i+1 for i,value in enumerate(data) if value & 0x80]
    def close(self):
        if self.device:
            method(self.device,8,c.c_long)(self.device);method(self.device,2,w.ULONG)(self.device);self.device=c.c_void_p()
        if self.root:method(self.root,2,w.ULONG)(self.root);self.root=c.c_void_p()
