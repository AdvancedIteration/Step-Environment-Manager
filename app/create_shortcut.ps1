param([Parameter(Mandatory=$true)][string]$Request)
$ErrorActionPreference='Stop'
$q=ConvertFrom-Json ([IO.File]::ReadAllText($Request))
if([IO.Path]::GetExtension($q.destination) -ne '.lnk'){throw 'Choose a .lnk file'}
$shell=New-Object -ComObject WScript.Shell
$link=$shell.CreateShortcut($q.destination)
$link.TargetPath=$q.python
$link.Arguments='"'+$q.runner+'" --profile "'+$q.profile+'"'
$link.WorkingDirectory=$q.cwd
$link.IconLocation=$q.icon
$link.Description=$q.description
$link.Save()
