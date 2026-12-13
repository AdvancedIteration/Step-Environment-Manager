"""Taskbar-visible prompts without native owner minimize/restore side effects."""
import tkinter as tk
from tkinter import ttk

def _show(title,text,parent=None,confirm=False,ok_text=None,cancel_text=None,raw_text=False):
    import setup_i18n
    if not setup_i18n._installed:setup_i18n.install()
    parent=parent or tk._default_root
    dialog=tk.Toplevel(parent);dialog.title(title);dialog.transient('');dialog.geometry('600x310');dialog.minsize(480,240)
    if confirm and ok_text=='OK' and cancel_text=='Cancel':dialog.geometry('520x170');dialog.minsize(480,160)
    from ui_theme import dark_titlebar
    dark_titlebar(dialog)
    result=[False]
    body=ttk.Frame(dialog,padding=18);body.pack(fill='both',expand=True)
    bar=ttk.Frame(body);bar.pack(side='bottom',fill='x',pady=(12,0))
    message=tk.Text(body,wrap='word',height=7,relief='flat',font=('Yu Gothic UI',11));message.tk.call(message._w,'insert','1.0',text) if raw_text else message.insert('1.0',text);message.configure(state='disabled');message.pack(fill='both',expand=True)
    def finish(value):result[0]=value;dialog.destroy()
    ok=ttk.Button(bar,text=ok_text or ('続ける' if confirm else 'OK'),command=lambda:finish(True));ok.pack(side='right')
    if confirm:ttk.Button(bar,text=cancel_text or 'キャンセル',command=lambda:finish(False)).pack(side='right',padx=8)
    dialog.protocol('WM_DELETE_WINDOW',lambda:finish(False));dialog.bind('<Escape>',lambda _:finish(False));dialog.bind('<Return>',lambda _:finish(True))
    from setup_windows import center_on_workarea
    compact=confirm and ok_text=='OK' and cancel_text=='Cancel'
    center_on_workarea(dialog,520 if compact else 600,(270 if raw_text else 170) if compact else 310)
    dialog.update_idletasks();dialog.lift();ok.focus_set()
    # Short prompts only. Independent taskbar window remains accessible after Alt-Tab.
    dialog.grab_set()
    try:parent.wait_window(dialog)
    finally:
        if dialog.winfo_exists():dialog.grab_release()
    return result[0]

def askokcancel(title,message,**kwargs):return _show(title,message,kwargs.get('parent'),True,kwargs.get('ok_text'),kwargs.get('cancel_text'),kwargs.get('raw_text',False))
def showerror(title,message,**kwargs):return _show(title,message,kwargs.get('parent'))
def showinfo(title,message,**kwargs):return _show(title,message,kwargs.get('parent'))

def tooltip(widget,text):
    state={'window':None,'timer':None}
    def hide(_=None):
        if state['timer']:widget.after_cancel(state['timer']);state['timer']=None
        if state['window']:state['window'].destroy();state['window']=None
    def show():
        state['timer']=None
        if not widget.winfo_exists():return
        popup=tk.Toplevel(widget);popup.withdraw();popup.overrideredirect(True)
        popup.geometry(f'+{widget.winfo_rootx()+12}+{widget.winfo_rooty()+widget.winfo_height()+6}')
        ttk.Label(popup,text=text()if callable(text)else text,wraplength=420,padding=8,background='#fff9d9',foreground='#222222',relief='solid').pack()
        # A tooltip is informational, not a new active window. Avoid stealing
        # native activation (which clears ttk hover/focus state on Windows).
        popup.update_idletasks()
        try:
            import ctypes as c
            from ctypes import wintypes as w
            user=c.WinDLL('user32',use_last_error=True)
            user.GetAncestor.argtypes=[w.HWND,w.UINT];user.GetAncestor.restype=w.HWND
            get_style=user.GetWindowLongPtrW;get_style.argtypes=[w.HWND,c.c_int];get_style.restype=c.c_ssize_t
            set_style=user.SetWindowLongPtrW;set_style.argtypes=[w.HWND,c.c_int,c.c_ssize_t];set_style.restype=c.c_ssize_t
            user.SetWindowPos.argtypes=[w.HWND,w.HWND,c.c_int,c.c_int,c.c_int,c.c_int,w.UINT]
            hwnd=user.GetAncestor(popup.winfo_id(),2)
            set_style(hwnd,-20,get_style(hwnd,-20)|0x08000000|0x00000080)
            popup.deiconify()
            user.SetWindowPos(hwnd,None,0,0,0,0,0x0010|0x0001|0x0002|0x0004)
        except(OSError,AttributeError):popup.deiconify()
        state['window']=popup
    def enter(_=None):
        hide();state['timer']=widget.after(450,show)
    widget.bind('<Enter>',enter,add='+');widget.bind('<Leave>',hide,add='+');widget.bind('<ButtonPress>',hide,add='+');widget.bind('<Destroy>',hide,add='+')
