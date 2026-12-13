param([Parameter(Mandatory=$true)][string]$OutFoxRoot)
$ErrorActionPreference='Stop'
$python=(Get-Command python -ErrorAction Stop).Source
& $python -X utf8 (Join-Path $PSScriptRoot 'initialize_system_settings.py') --root $OutFoxRoot --apply
if($LASTEXITCODE -ne 0){throw 'System setting initialization failed.'}
