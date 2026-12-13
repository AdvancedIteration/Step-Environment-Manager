"""Per-process Windows presentation setup, called before creating Tk windows."""
_prepared=False
_icon_handles={}

def prepare():
    global _prepared
    if _prepared:return
    import ctypes
    if hasattr(ctypes,'WinDLL'):
        try:
            ctypes.WinDLL('shell32').SetCurrentProcessExplicitAppUserModelID('AdvancedIteration.StepEnvironmentManager')
        except (OSError,AttributeError):pass
        try:
            user=ctypes.WinDLL('user32')
            user.SetProcessDpiAwarenessContext.argtypes=[ctypes.c_void_p]
            # System-aware keeps Tk 8.6 geometry consistent, without bitmap
            # virtualization of the taskbar/window icon at the system DPI.
            if not user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-2)):
                user.SetProcessDPIAware()
        except (OSError,AttributeError):pass
    from setup_i18n import prepare_fonts
    prepare_fonts()
    _prepared=True

def apply_icon(window):
    """Give Windows native icons at its current DPI instead of scaling 32px."""
    import ctypes
    from pathlib import Path
    path=Path(__file__).with_name('assets')/'app-icon.ico'
    if not path.is_file():return
    window.iconbitmap(str(path))
    if not hasattr(ctypes,'WinDLL'):return
    from ctypes import wintypes
    user=ctypes.WinDLL('user32')
    user.GetAncestor.argtypes=[wintypes.HWND,wintypes.UINT];user.GetAncestor.restype=wintypes.HWND
    user.LoadImageW.argtypes=[wintypes.HINSTANCE,wintypes.LPCWSTR,wintypes.UINT,ctypes.c_int,ctypes.c_int,wintypes.UINT];user.LoadImageW.restype=wintypes.HANDLE
    user.SendMessageW.argtypes=[wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM];user.SendMessageW.restype=wintypes.LPARAM
    hwnd=user.GetAncestor(window.winfo_id(),2)
    if not hwnd:return
    try:
        user.GetDpiForWindow.argtypes=[wintypes.HWND];user.GetDpiForWindow.restype=wintypes.UINT
        dpi=user.GetDpiForWindow(hwnd)or 96
    except AttributeError:dpi=96
    for kind,base in ((0,16),(1,32)):
        size=round(base*dpi/96)
        if size not in _icon_handles:_icon_handles[size]=user.LoadImageW(None,str(path),1,size,size,0x10)
        handle=_icon_handles[size]
        if handle:user.SendMessageW(hwnd,0x80,kind,handle)
