"""Windows-owned locks are automatically released if a tool process exits."""
import ctypes as c
from ctypes import wintypes as w
from functools import wraps

def exclusive(name):
    def decorate(fn):
        @wraps(fn)
        def run(*args,**kwargs):
            kernel=c.WinDLL('kernel32',use_last_error=True)
            kernel.CreateMutexW.argtypes=[c.c_void_p,w.BOOL,w.LPCWSTR];kernel.CreateMutexW.restype=w.HANDLE
            kernel.WaitForSingleObject.argtypes=[w.HANDLE,w.DWORD];kernel.WaitForSingleObject.restype=w.DWORD
            kernel.ReleaseMutex.argtypes=[w.HANDLE];kernel.CloseHandle.argtypes=[w.HANDLE]
            handle=kernel.CreateMutexW(None,False,'Local\\DDR_A3_'+name)
            if not handle:raise OSError(c.get_last_error(),'多重起動防止のロックを取得できませんでした。')
            owned=False
            try:
                owned=kernel.WaitForSingleObject(handle,0) in (0,0x80)
                if not owned:raise ValueError('別の起動処理または設定変更が実行中です。完了するまでお待ちください。')
                return fn(*args,**kwargs)
            finally:
                if owned:kernel.ReleaseMutex(handle)
                kernel.CloseHandle(handle)
        return run
    return decorate
