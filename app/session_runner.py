"""A shortcut follows the same startup contract as the integrated GUI."""
import argparse
import json
from pathlib import Path
import traceback
import session_launcher

def run_profile(profile,confirm=None):
    result=session_launcher.attempt_start(profile)
    if not isinstance(result,session_launcher.LaunchConfirmation):return result
    window=None
    try:
        if confirm is None:
            import tkinter as tk
            import setup_messages
            window=tk.Tk();window.withdraw()
            confirm=lambda text:setup_messages.askokcancel('コントローラーのJoy番号を同期して起動しますか？',text,parent=window)
        if not confirm(session_launcher.launch_confirmation_text(result.preparation,profile)):return None
        return session_launcher.start(profile,approved=result.preparation)
    finally:
        if window is not None:window.destroy()

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--profile',type=Path,required=True);args=parser.parse_args()
    try:run_profile(json.loads(args.profile.read_text(encoding='utf-8')))
    except Exception as ex:
        log=Path(__file__).parent/'logs/shortcut-error.log';log.parent.mkdir(exist_ok=True);log.write_text(traceback.format_exc(),encoding='utf-8')
        import tkinter as tk
        import setup_messages
        root=tk.Tk();root.withdraw();setup_messages.showerror('起動できませんでした',str(ex)+'\n\nログ：'+str(log),parent=root);root.destroy()
