param([Parameter(Mandatory=$true)][string]$Request,[Parameter(Mandatory=$true)][string]$Output)
$ErrorActionPreference='Stop'
$q=ConvertFrom-Json ([IO.File]::ReadAllText($Request))
function Write-LibraryProgress([string]$phase,[int]$done,[int]$total,[string]$detail='') {
    if (-not $q.progress) { return }
    $now=[DateTime]::UtcNow
    if ($script:lastProgress -and ($now-$script:lastProgress).TotalMilliseconds -lt 200 -and $phase -eq $script:lastPhase -and $done -ne $total) { return }
    $script:lastProgress=$now;$script:lastPhase=$phase
    $payload=@{phase=$phase;done=$done;total=$total;detail=$detail} | ConvertTo-Json -Compress
    [IO.File]::WriteAllText([string]$q.progress,$payload,[Text.UTF8Encoding]::new($false))
}
$runtime=Join-Path $PSScriptRoot 'runtime\integrated'
if($q.action -eq 'scan') {
    . (Join-Path $runtime 'song-core.ps1') -OutFoxRoot $q.root
    $bar=New-Object Windows.Forms.ProgressBar
    $status=New-Object Windows.Forms.Label
    Write-LibraryProgress '曲フォルダを列挙中' 0 0
    Scan-AllSongs ([string[]]@($q.roots)) $bar $status
    Write-LibraryProgress '重複曲を比較中' $script:SongDB.Count $script:SongDB.Count
    $freshCount=$script:SongDB.Count
    # Recompute cross-pack duplicates and target-specific record counts.
    foreach ($s in $q.cachedSongs) { $script:SongDB.Add($s) }
    foreach ($i in $q.cachedIssues) { $script:Issues.Add($i) }
    Analyze-Duplicates
    $data=Load-GenreData
    $decisionCount=0
    $songs=@(foreach($s in $script:SongDB){
        if ($decisionCount -ge $freshCount) { break }
        Write-LibraryProgress 'ジャンル候補を判定中' $decisionCount $script:SongDB.Count $s.Title
        $decision=$null
        if($data){$decision=Decide-Genre $s $data}
        $evidence=$null
        if($data){
            foreach($key in @((Normalize-Key $s.Title),(Normalize-Key $s.TitleTranslit))){
                if($key -and $data.dict.ContainsKey($key)){$evidence=$data.dict[$key];break}
            }
        }
        [pscustomobject]@{song=$s;decision=$decision;evidence=$evidence;dancemania=(Is-DancemaniaCdTitle $s.CdTitle)}
        $decisionCount++
    })
    Write-LibraryProgress '完了' $script:SongDB.Count $script:SongDB.Count
    $result=@{songs=$songs;issues=@($script:Issues.ToArray());duplicates=@($script:DupGroups.ToArray())}
    $bar.Dispose();$status.Dispose()
} elseif($q.action -eq 'genre-refresh') {
    . (Join-Path $runtime 'song-core.ps1') -OutFoxRoot $q.root
    $script:GenreCacheDir=[string]$q.cache
    Update-GenreData $true {param($message)}
    $result=@{path=(Join-Path $script:GenreCacheDir 'genre_data.json')}
} elseif($q.action -eq 'save-preview') {
    . (Join-Path $runtime 'save-core.ps1')
    function Get-FileHash([string]$LiteralPath,[string]$Algorithm='SHA256') {
        $h=[Security.Cryptography.HashAlgorithm]::Create($Algorithm)
        try {$bytes=[IO.File]::ReadAllBytes($LiteralPath);return [pscustomobject]@{Hash=[BitConverter]::ToString($h.ComputeHash($bytes)).Replace('-','');Path=$LiteralPath}}finally{$h.Dispose()}
    }
    # No GUI, no automatic backup deletion, no external mirror/share operations.
    $script:SaveSyncDir=[string]$q.state
    $script:LogDir=Join-Path $script:SaveSyncDir 'logs'
    $script:KeepBackups=[int]::MaxValue
    function Show-Info([string]$msg){throw $msg}
    function Ask([string]$msg){throw ('追加確認が必要です: '+$msg)}
    $script:OriginalMounts=(Get-Item Function:Get-Mounts).ScriptBlock
    $script:RealMount04=Get-Mounts ([string]$q.real04)
    $script:RealMount05=Get-Mounts ([string]$q.real05)
    $realSettings=@{Root04=[string]$q.real04;Root05=[string]$q.real05;Sync=@{Songs=@{Src='';Dst=''}}}
    $script:ActualRoots=[string[]]@(Get-SongRoots $realSettings)
    $script:Stage04=[string]$q.root04;$script:Stage05=[string]$q.root05
    function Get-Mounts([string]$r){if($r -eq $script:Stage04){return $script:RealMount04};if($r -eq $script:Stage05){return $script:RealMount05};return (& $script:OriginalMounts $r)}
    function Get-SongRoots($s){return $script:ActualRoots}
    $s=@{Root04=[string]$q.root04;Root05=[string]$q.root05;Sync=@{Songs=@{Src='';Dst=''}}}
    $ok=Invoke-SaveSync $s
    $result=@{ok=$ok;log=$script:LogFile;backup=(Join-Path $script:SaveSyncDir 'backup')}
} else {throw 'Unknown request'}
[IO.File]::WriteAllText($Output,($result | ConvertTo-Json -Depth 25),[Text.UTF8Encoding]::new($false))
