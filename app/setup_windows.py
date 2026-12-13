"""Nonmodal taskbar windows; no hidden Tk grab after switching applications."""

def fit_note(label):
    """Wrap explanatory labels to their actual allocated width in every language."""
    def resize(_=None):
        if not label.winfo_exists():return
        width=label.winfo_width()
        if width>1 and int(float(label.cget('wraplength')or 0))!=width:
            label.configure(wraplength=width,justify='left')
    label.bind('<Configure>',resize,add='+')
    label.after_idle(resize)
    return label

def display_scale(window):
    # Fonts already use point sizes. Convert the UI's 96-DPI pixel dimensions
    # to the same scale, rather than enlarging fonts inside a fixed small box.
    return max(1.0,round(float(window.winfo_fpixels('1i'))/96.0,2))

def install_geometry_scaling():
    import tkinter as tk
    import re
    if hasattr(tk.Wm,'_sem_geometry_pixels'):return
    original=tk.Wm.wm_geometry
    tk.Wm._sem_geometry_pixels=original
    def geometry(window,newGeometry=None):
        if newGeometry:
            match=re.fullmatch(r'(\d+)x(\d+)(.*)',newGeometry)
            if match:
                factor=display_scale(window)
                width=min(round(int(match[1])*factor),window.winfo_screenwidth()-40)
                height=min(round(int(match[2])*factor),window.winfo_screenheight()-100)
                newGeometry=f'{max(1,width)}x{max(1,height)}{match[3]}'
        return original(window,newGeometry)
    tk.Wm.geometry=tk.Wm.wm_geometry=geometry
def centered_geometry(work,width,height,frame_width=16,frame_height=40):
    left,top,right,bottom=work
    width=min(width,max(1,right-left-frame_width-24))
    height=min(height,max(1,bottom-top-frame_height-24))
    return width,height,left+(right-left-width-frame_width)//2,top+(bottom-top-height-frame_height)//2

def center_on_workarea(window,width=1040,height=716):
    """Center once at startup, keeping decorations above the taskbar."""
    import ctypes as c
    from ctypes import wintypes as w
    window.update_idletasks()
    factor=display_scale(window);width=round(width*factor);height=round(height*factor)
    # Startup idle callbacks may run before mapping, when Tk reports 1x1.
    # Use the intended client dimensions rather than the unmapped window size.
    fw,fh=16,40
    work=(0,0,window.winfo_screenwidth(),window.winfo_screenheight())
    try:
        user=c.WinDLL('user32',use_last_error=True)
        user.GetAncestor.argtypes=[w.HWND,w.UINT];user.GetAncestor.restype=w.HWND
        hwnd=user.GetAncestor(window.winfo_id(),2) or window.winfo_id()
        user.MonitorFromWindow.argtypes=[w.HWND,w.DWORD];user.MonitorFromWindow.restype=w.HANDLE
        class Info(c.Structure):
            _fields_=[('size',w.DWORD),('monitor',w.RECT),('work',w.RECT),('flags',w.DWORD)]
        user.GetMonitorInfoW.argtypes=[w.HANDLE,c.POINTER(Info)]
        info=Info();info.size=c.sizeof(info)
        if user.GetMonitorInfoW(user.MonitorFromWindow(hwnd,2),c.byref(info)):
            r=info.work;work=(r.left,r.top,r.right,r.bottom)
        user.GetWindowRect.argtypes=[w.HWND,c.POINTER(w.RECT)]
        user.GetClientRect.argtypes=[w.HWND,c.POINTER(w.RECT)]
        outer,client=w.RECT(),w.RECT()
        if user.GetWindowRect(hwnd,c.byref(outer)) and user.GetClientRect(hwnd,c.byref(client)):
            fw=max(0,outer.right-outer.left-client.right)
            fh=max(0,outer.bottom-outer.top-client.bottom)
    except (AttributeError,OSError):pass
    width,height,x,y=centered_geometry(work,width,height,fw,fh)
    window.minsize(min(round(820*factor),width),min(round(580*factor),height))
    window.tk.call('wm','geometry',window._w,f'{width}x{height}+{x}+{y}')

def attach(app,popup):
    from tkinter import ttk
    background=ttk.Style(app.window).lookup('TFrame','background')
    if background:popup.configure(background=background)
    from ui_theme import dark_titlebar
    dark_titlebar(popup)
    # Keep the Tk master for lifetime management, but not a transient Windows owner.
    popup.transient('')
    trace=None
    def root_changed(*_):
        if popup.winfo_exists():popup.destroy()
    trace=app.path.trace_add('write',root_changed)
    theme=getattr(app,'theme_context',None);theme_trace=theme.trace_add('write',root_changed)if theme is not None else None
    def destroyed(event):
        if event.widget==popup:
            try:app.path.trace_remove('write',trace)
            except Exception:pass
            if theme_trace:
                try:theme.trace_remove('write',theme_trace)
                except Exception:pass
    popup.bind('<Destroy>',destroyed,add='+')
    return popup
