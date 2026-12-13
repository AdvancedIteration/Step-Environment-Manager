"""Raw Input keypad observer for the selected controllers' internal USB hubs."""
import ctypes as c
from ctypes import wintypes as w
import time
import uuid
import queue
import threading
from controller_config import ancestor_ids

class Header(c.Structure):
    _fields_=[('type',w.DWORD),('size',w.DWORD),('device',w.HANDLE),('param',c.c_size_t)]
class RID(c.Structure):
    _fields_=[('page',w.USHORT),('usage',w.USHORT),('flags',w.DWORD),('target',w.HWND)]
PROC=c.WINFUNCTYPE(c.c_ssize_t,w.HWND,w.UINT,c.c_size_t,c.c_ssize_t)
class WindowClass(c.Structure):
    _fields_=[('style',w.UINT),('proc',PROC),('class_extra',c.c_int),('window_extra',c.c_int),('instance',w.HINSTANCE),
              ('icon',w.HICON),('cursor',w.HANDLE),('background',w.HBRUSH),('menu',w.LPCWSTR),('name',w.LPCWSTR)]

def key_name(scan,flags):
    return {82:'0',79:'1',80:'2',81:'3',75:'4',76:'5',77:'6',71:'7',72:'8',73:'9',
            83:'.',14:'DEL / Backspace',53:'÷',55:'×',74:'−',78:'＋',28:'Enter'}.get(scan,'Scan '+str(scan)+(' E0' if flags&2 else ''))

class RawWorker:
    def __init__(self,callback,commands):
        self.commands=commands
        self.callback=callback;self.hubs={};self.paths={};self.sides={};self.phase={};self.pulses={};self.held=set();self.error=None
        self.user=c.WinDLL('user32',use_last_error=True);kernel=c.WinDLL('kernel32')
        kernel.GetModuleHandleW.restype=w.HMODULE;self.instance=kernel.GetModuleHandleW(None)
        self.user.DefWindowProcW.argtypes=[w.HWND,w.UINT,c.c_size_t,c.c_ssize_t];self.user.DefWindowProcW.restype=c.c_ssize_t
        self.user.GetRawInputData.argtypes=[w.HANDLE,w.UINT,c.c_void_p,c.POINTER(w.UINT),w.UINT]
        self.user.GetRawInputDeviceInfoW.argtypes=[w.HANDLE,w.UINT,c.c_void_p,c.POINTER(w.UINT)]
        self.user.RegisterRawInputDevices.argtypes=[c.POINTER(RID),w.UINT,w.UINT]
        self.user.CreateWindowExW.argtypes=[w.DWORD,w.LPCWSTR,w.LPCWSTR,w.DWORD,c.c_int,c.c_int,c.c_int,c.c_int,w.HWND,w.HMENU,w.HINSTANCE,c.c_void_p]
        self.user.CreateWindowExW.restype=w.HWND
        self.user.DestroyWindow.argtypes=[w.HWND];self.user.UnregisterClassW.argtypes=[w.LPCWSTR,w.HINSTANCE]
        self.user.SetTimer.argtypes=[w.HWND,c.c_size_t,w.UINT,c.c_void_p];self.user.KillTimer.argtypes=[w.HWND,c.c_size_t]
        self.user.RegisterClassW.argtypes=[c.POINTER(WindowClass)]
        self.name='B2LKeypadObserver'+uuid.uuid4().hex;self.proc=PROC(self.wndproc)
        self.wc=WindowClass();self.wc.proc=self.proc;self.wc.instance=self.instance;self.wc.name=self.name
        if not self.user.RegisterClassW(c.byref(self.wc)):raise c.WinError(c.get_last_error())
        self.hwnd=self.user.CreateWindowExW(0,self.name,'',0,0,0,0,0,c.c_void_p(-3),None,self.instance,None)
        if not self.hwnd:raise c.WinError(c.get_last_error())
        if not self.user.RegisterRawInputDevices(c.byref(RID(1,6,0x100,self.hwnd)),1,c.sizeof(RID)):
            self.close();raise c.WinError(c.get_last_error())
        self.user.SetTimer(self.hwnd,1,35,None)
    def select(self,selection):
        for side,key in list(self.held):self.callback(side,key,False)
        self.held.clear();self.pulses.clear();self.phase.clear();self.sides.clear();self.hubs={}
        for side,item in selection.items():
            ids=ancestor_ids(item['interfaces'][0]['path']);target=item['instance_id'].upper()
            for i,value in enumerate(ids[:-1]):
                if value.upper()==target:
                    hub=ids[i+1].upper()
                    if hub in self.hubs:raise ValueError('同じUSBハブ上の機器を1P側と2P側の両方に選択することはできません。')
                    self.hubs[hub]=side;break
    def emit(self,side,key,down):
        pair=(side,key)
        if (pair in self.held)==down:return
        if down:self.held.add(pair)
        else:self.held.discard(pair)
        self.callback(side,key,down)
    def handle(self,path,scan,flags):
        if path not in self.sides:
            self.sides[path]=next((self.hubs[x.upper()] for x in ancestor_ids(path) if x.upper() in self.hubs),None)
        side=self.sides[path]
        if not side:return
        if '&mi_01&col08#' in path.lower() and scan==82 and not flags&2:
            phase,last=self.phase.get(path,(0,0));now=time.monotonic()
            if now-last>.2:phase=0
            down=not flags&1
            if down!=(phase%2==0):phase=0
            if down==(phase%2==0):phase+=1
            if phase==4:
                self.emit(side,'00',True);self.pulses[(side,'00')]=now+.2;phase=0
            self.phase[path]=(phase,now);return
        self.emit(side,key_name(scan,flags),not flags&1)
    def tick(self):
        for pair,end in list(self.pulses.items()):
            if time.monotonic()>=end:self.emit(*pair,False);self.pulses.pop(pair,None)
    def wndproc(self,hwnd,message,wp,lp):
        if message==0x10:
            self.close();self.user.PostQuitMessage(0);return 0
        if message==0x113:self.tick();return 0
        if message==0x8001:
            try:
                while True:
                    selection,done=self.commands.get_nowait()
                    try:self.select(selection)
                    except Exception as exc:self.error=str(exc)
                    finally:done.set()
            except queue.Empty:pass
            return 0
        if message==0xff:
            try:
                size=w.UINT();hs=c.sizeof(Header);self.user.GetRawInputData(lp,0x10000003,None,c.byref(size),hs)
                if hs+16<=size.value<65536:
                    buf=c.create_string_buffer(size.value)
                    if self.user.GetRawInputData(lp,0x10000003,buf,c.byref(size),hs)==size.value:
                        header=Header.from_buffer(buf)
                        if header.type==1:
                            handle=header.device
                            if handle not in self.paths:
                                length=w.UINT();self.user.GetRawInputDeviceInfoW(handle,0x20000007,None,c.byref(length))
                                name=c.create_unicode_buffer(length.value+1)
                                self.user.GetRawInputDeviceInfoW(handle,0x20000007,name,c.byref(length));self.paths[handle]=name.value
                            scan=c.c_ushort.from_buffer(buf,hs).value;flags=c.c_ushort.from_buffer(buf,hs+2).value
                            self.handle(self.paths[handle],scan,flags)
            except Exception as exc:self.error=str(exc)
        return self.user.DefWindowProcW(hwnd,message,wp,lp)
    def close(self):
        self.user.RegisterRawInputDevices(c.byref(RID(1,6,1,None)),1,c.sizeof(RID))
        if self.hwnd:self.user.KillTimer(self.hwnd,1);self.user.DestroyWindow(self.hwnd);self.hwnd=None
        self.user.UnregisterClassW(self.name,self.instance)

class KeypadMonitor:
    def __init__(self,callback):
        self.worker=None;self.failure=None;self.commands=queue.Queue();self.ready=threading.Event()
        def run():
            worker=None
            try:
                worker=RawWorker(callback,self.commands);self.worker=worker;self.ready.set()
                user=worker.user;user.GetMessageW.argtypes=[c.POINTER(w.MSG),w.HWND,w.UINT,w.UINT]
                user.TranslateMessage.argtypes=[c.POINTER(w.MSG)];user.DispatchMessageW.argtypes=[c.POINTER(w.MSG)]
                user.DispatchMessageW.restype=c.c_ssize_t
                msg=w.MSG()
                while user.GetMessageW(c.byref(msg),None,0,0)>0:
                    user.TranslateMessage(c.byref(msg));user.DispatchMessageW(c.byref(msg))
            except Exception as exc:self.failure=str(exc);self.ready.set()
            finally:
                if worker and worker.hwnd:worker.close()
        self.thread=threading.Thread(target=run,daemon=True);self.thread.start()
        if not self.ready.wait(5):raise RuntimeError('Raw Input startup timed out')
        if self.failure:raise RuntimeError(self.failure)
    @property
    def error(self):return self.failure or (self.worker.error if self.worker else None)
    @property
    def hubs(self):return self.worker.hubs if self.worker else {}
    def select(self,selection):
        done=threading.Event();self.commands.put((selection,done))
        user=c.WinDLL('user32');user.PostMessageW.argtypes=[w.HWND,w.UINT,c.c_size_t,c.c_ssize_t]
        if not user.PostMessageW(self.worker.hwnd,0x8001,0,0) or not done.wait(5):raise RuntimeError('Raw Input selection timed out')
        if self.error:raise RuntimeError(self.error)
    def tick(self):pass
    def close(self):
        if self.worker and self.worker.hwnd:
            user=c.WinDLL('user32');user.PostMessageW.argtypes=[w.HWND,w.UINT,c.c_size_t,c.c_ssize_t]
            user.PostMessageW(self.worker.hwnd,0x10,0,0)
        self.thread.join(3)
