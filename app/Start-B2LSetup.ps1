param([string]$OutFoxRoot='C:\Games\OutFox 0.5.0 Alpha Win64')
$ErrorActionPreference='Stop'
$python=(Get-Command python -ErrorAction Stop).Source
$pythonWindow=Join-Path (Split-Path $python -Parent) 'pythonw.exe'
$script=Join-Path $PSScriptRoot 'setup_gui.py'
if(!(Test-Path -LiteralPath $pythonWindow)){throw 'Python 3.12 x64 including pythonw.exe is required'}
# pythonw has no console; its Tk window remains visible.
Start-Process $pythonWindow -ArgumentList @(('"'+$script+'"'),'--root',('"'+$OutFoxRoot+'"')) | Out-Null
