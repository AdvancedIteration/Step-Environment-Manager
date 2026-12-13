$ErrorActionPreference='Stop'
$base=Split-Path -Parent $PSScriptRoot
$shortcut=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $base 'Step Environment Manager.lnk'))
$shortcut.TargetPath=Join-Path $base 'app/python/pythonw.exe'
$shortcut.Arguments='"'+(Join-Path $base 'app/launch_setup.py')+'" --child'
$shortcut.WorkingDirectory=Join-Path $base 'app'
$shortcut.IconLocation=(Join-Path $base 'app/assets/app-icon.ico')+',0'
$shortcut.Description='Step Environment Manager'
$shortcut.Save()
