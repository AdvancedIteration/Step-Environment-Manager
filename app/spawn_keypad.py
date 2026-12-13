"""Launch our WinForms helper with no console, without hiding its GUI window."""
from pathlib import Path
import subprocess
import sys
import os
import uuid

script = Path(__file__).with_name('Test-KeypadVJoy.ps1')
log=None
if os.environ.get('B2L_HEADLESS')=='1':
    session_folder=os.environ.get('B2L_SESSION_LOGDIR')
    folder=Path(session_folder) if session_folder else Path(__file__).parent/'logs';folder.mkdir(parents=True,exist_ok=True)
    log=(folder/('keypad-helper.log' if session_folder else 'keypad-start-'+uuid.uuid4().hex+'.log')).open('wb')
    from log_retention import prune
    prune(folder,'keypad-start-*.log',protected=(Path(log.name),))
try:
    child = subprocess.Popen([
    'powershell.exe', '-NoProfile', '-STA', '-ExecutionPolicy', 'Bypass',
    '-File', str(script), '-Continuous', '-AutoStart', '-OutFoxRoot', sys.argv[1],
], creationflags=subprocess.CREATE_NO_WINDOW,
   stdin=subprocess.DEVNULL, stdout=log or subprocess.DEVNULL, stderr=subprocess.STDOUT if log else subprocess.DEVNULL)
finally:
    if log:log.close()
print(child.pid)
