param(
    [string]$ExePath = '',
    [switch]$CheckOnly,
    [switch]$Restore
)
$ErrorActionPreference = 'Stop'
if ([string]::IsNullOrWhiteSpace($ExePath)) {
    Add-Type -AssemblyName System.Windows.Forms
    $dialog = New-Object System.Windows.Forms.OpenFileDialog
    $dialog.Title = 'Select the target OutFox Program\OutFox.exe'
    $dialog.Filter = 'OutFox.exe|OutFox.exe'
    $dialog.FileName = 'OutFox.exe'
    if ($dialog.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) {
        $dialog.Dispose()
        Write-Output 'Cancelled. No changes made.'
        exit 0
    }
    $ExePath = $dialog.FileName
    $dialog.Dispose()
}
$ExePath = (Resolve-Path -LiteralPath $ExePath).Path
Write-Output ('Target: ' + $ExePath)
$spec = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'patch.json') -Raw | ConvertFrom-Json
function Hash-Bytes([byte[]]$Bytes) {
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($sha.ComputeHash($Bytes)).Replace('-','').ToLowerInvariant() }
    finally { $sha.Dispose() }
}
function Hex-Bytes([string]$Hex) {
    [byte[]]$result = New-Object byte[] ($Hex.Length / 2)
    for ($i=0; $i -lt $result.Length; $i++) { $result[$i] = [Convert]::ToByte($Hex.Substring(2*$i,2),16) }
    return ,$result
}
[byte[]]$bytes = [IO.File]::ReadAllBytes($ExePath)
$current = Hash-Bytes $bytes
$expected = $spec.original_sha256
$target = $spec.patched_sha256
if ($Restore) { $expected = $spec.patched_sha256; $target = $spec.original_sha256 }
if ($current -eq $target) { Write-Output 'Already in requested state (SHA256 verified).'; exit 0 }
if ($current -ne $expected) { throw 'Unsupported EXE build/hash. No changes made.' }
foreach ($change in $spec.changes) {
    $from = $change.before; $to = $change.after
    if ($Restore) { $from = $change.after; $to = $change.before }
    [byte[]]$before = Hex-Bytes $from
    [byte[]]$after = Hex-Bytes $to
    for ($i=0; $i -lt $before.Length; $i++) {
        if ($bytes[[int]$change.offset+$i] -ne $before[$i]) { throw 'Instruction mismatch. No changes made.' }
        $bytes[[int]$change.offset+$i] = $after[$i]
    }
}
if ((Hash-Bytes $bytes) -ne $target) { throw 'Output hash mismatch. No changes made.' }
if ($CheckOnly) { Write-Output 'Compatible. Output SHA256 verified. No changes made.'; exit 0 }
if (Get-Process -Name OutFox -ErrorAction SilentlyContinue) { throw 'Exit OutFox before applying or restoring the patch.' }
if ([IO.Path]::GetFileName($ExePath) -ine 'OutFox.exe') { throw 'The executable must retain the name OutFox.exe.' }
$backup = $ExePath + '.before-position-null-patch.bak'
if (-not $Restore) {
    if (Test-Path -LiteralPath $backup) {
        if ((Hash-Bytes ([IO.File]::ReadAllBytes($backup))) -ne $spec.original_sha256) { throw 'Unexpected backup. No changes made.' }
    } else { Copy-Item -LiteralPath $ExePath -Destination $backup }
}
$stream = [IO.File]::Open($ExePath,[IO.FileMode]::Open,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
try {
    if ($stream.Length -ne $bytes.Length) { throw 'EXE changed during preparation.' }
    [byte[]]$locked = New-Object byte[] $bytes.Length
    $total=0
    while ($total -lt $locked.Length) {
        $read=$stream.Read($locked,$total,$locked.Length-$total)
        if ($read -eq 0) { throw 'Unexpected end of EXE.' }
        $total += $read
    }
    if ((Hash-Bytes $locked) -ne $expected) { throw 'EXE changed during preparation.' }
    foreach ($change in $spec.changes) {
        $value=$change.after
        if ($Restore) { $value=$change.before }
        [byte[]]$replacement=Hex-Bytes $value
        $stream.Position=[int]$change.offset
        $stream.Write($replacement,0,$replacement.Length)
    }
    $stream.Flush($true)
} finally { $stream.Dispose() }
if ((Hash-Bytes ([IO.File]::ReadAllBytes($ExePath))) -ne $target) { throw 'Post-write verification failed. Original backup retained.' }
Write-Output 'Completed and SHA256 verified. Launch Program\OutFox.exe as usual.'
