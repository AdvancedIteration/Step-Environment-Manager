from games import game_path, describe
"""Double-click launcher with visible diagnostics for startup failures."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback

BASE=Path(__file__).resolve().parent

def configure_tk_runtime(executable=None):
    """Prefer the runtime's own Tcl/Tk, including over malformed inherited paths."""
    runtime=Path(executable or sys.executable).resolve().parent
    for variable,folder,marker in [('TCL_LIBRARY','tcl8.6','init.tcl'),('TK_LIBRARY','tk8.6','tk.tcl')]:
        path=runtime/'tcl'/folder
        if (path/marker).is_file():os.environ[variable]=str(path)

def portable_config(saved,base=None):
    """Rebase bundled registrations when the whole manager folder is moved."""
    base=Path(base or BASE)
    path=Path(saved)
    if not path.is_absolute():return str((base/path).resolve())
    # Registration files are generated on this PC. Rebase even before the first
    # file exists; retaining the development PC's path breaks save and diagnose.
    if path.name=='devices.json':return str((base/'devices.json').resolve())
    if path.parent.name=='configs':return str((base/'configs'/path.name).resolve())
    return str(path)

def resolve_root(explicit=None):
    if explicit:return str(explicit)
    from games import registry
    data=registry()
    for g in data['games']:
        if g['id']==data['selected'] and Path(g['exe']).is_file():return g['root']
    for file in ('ui-last-target.json','ui-launch-settings.json'):
        try:
            root=json.loads((BASE/file).read_text(encoding='utf-8'))['root']
            if (Path(describe(Path(root))["exe"])).is_file():return root
        except (OSError,ValueError,KeyError,TypeError):pass
    # Also works when packaged under Tools/<manager>/app, or moved elsewhere.
    for root in BASE.parents:
        try:
            if Path(describe(root)['exe']).is_file():return str(root)
        except ValueError:continue
    return str(BASE.parent.parent)

def remember_root(root):
    try:exists=Path(describe(root)['exe']).is_file()
    except ValueError:return
    if exists:
        from material_transaction import replace
        replace(BASE/'ui-last-target.json',json.dumps({'root':str(Path(root).resolve())},ensure_ascii=False).encode('utf-8'))

def main():
    configure_tk_runtime()
    from desktop_presentation import prepare
    prepare()
    parser=argparse.ArgumentParser()
    parser.add_argument('--child',action='store_true')
    parser.add_argument('--root')
    parser.add_argument('--check-runtime',action='store_true')
    args=parser.parse_args()
    if args.check_runtime:
        import tkinter as tk
        import hid
        window=tk.Tk();window.withdraw()
        print(json.dumps(dict(python=sys.executable,tcl=window.tk.eval('info library'),tk=window.tk.eval('set tk_library'),hid=hid.__file__)))
        window.destroy();return
    args.root=resolve_root(args.root)
    if not args.child:
        pythonw=Path(sys.executable).with_name('pythonw.exe')
        subprocess.Popen([str(pythonw),str(Path(__file__).resolve()),'--child','--root',args.root],cwd=BASE)
        return
    try:
        from log_retention import maintenance
        maintenance()
        import tkinter as tk
        from setup_gui import SetupApp
        window=tk.Tk()
        try:
            valid=Path(describe(args.root)['exe']).is_file()
        except (ValueError,OSError):
            valid=False
        if not valid:
            from tkinter import filedialog
            window.withdraw()
            exe=filedialog.askopenfilename(parent=window,title='Select game executable',
                initialdir='C:/Games',filetypes=[('Game executable','*.exe')])
            if not exe:
                window.destroy()
                return
            args.root=describe(exe)['root']
            window.deiconify()
        app=SetupApp(window,args.root,remember_target=True)
        window.mainloop()
    except Exception:
        log=BASE/'setup-startup-error.log'
        log.write_text(traceback.format_exc(),encoding='utf-8')
        import ctypes
        import setup_i18n
        setup_i18n.set_language(setup_i18n.load_language())
        ctypes.windll.user32.MessageBoxW(None,setup_i18n.translate('起動できませんでした。エラーの詳細を以下のファイルに保存しました。\n')+str(log),setup_i18n.translate('Step Environment Manager'),16)
        raise

if __name__=='__main__':main()
