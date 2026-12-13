@echo off
setlocal
set PYTHONDONTWRITEBYTECODE=1
set "PATH=%~dp0python;%PATH%"
set "TCL_LIBRARY=%~dp0python\tcl\tcl8.6"
set "TK_LIBRARY=%~dp0python\tcl\tk8.6"
cd /d "%~dp0"
if not exist "python\python.exe" (
  echo The bundled Python runtime is missing. Please copy the entire tool folder.
  pause
  exit /b 1
)
"python\python.exe" -B launch_setup.py %*
if errorlevel 1 pause
