param([string]$OutFoxRoot='C:\Games\OutFox 0.5.0 Alpha Win64',[switch]$LaunchGame,[string]$SessionToken='',[string]$ReadyFile='')
$ErrorActionPreference='Stop'
$guard=[Threading.Mutex]::new($false,'Local\DDR_A3_B2L_Reception')
$acquired=$false
try{$acquired=$guard.WaitOne(0)}catch [Threading.AbandonedMutexException]{$acquired=$true}
if(!$acquired){$guard.Dispose();throw 'B2L reception already running'}
try {
$runtimeRoot=(Resolve-Path -LiteralPath $OutFoxRoot).Path
if($SessionToken){$env:B2L_SESSION_TOKEN=$SessionToken}
$probe=Join-Path $PSScriptRoot 'runtime/card-probe.py'
$python=Join-Path $PSScriptRoot 'python/python.exe'
if(!(Test-Path -LiteralPath $python)){$python=(Get-Command python -ErrorAction Stop).Source}
$target=(& $python -X utf8 (Join-Path $PSScriptRoot 'games.py') --describe $runtimeRoot | ConvertFrom-Json)
if($LASTEXITCODE -ne 0){throw 'Game target not found'}
$gameExe=[string]$target.exe;$saveRoot=[string]$target.save
$env:B2L_GAME_EXE=$gameExe;$env:B2L_SAVE_ROOT=$saveRoot
$existing=Get-CimInstance Win32_Process | Where-Object {
    ($_.Name -eq 'python.exe' -and ($_.CommandLine -like '*20261110-card-reader*card-probe.py*' -or $_.CommandLine -like '*B2L*runtime*card-probe.py*')) -or
    ($_.Name -eq 'powershell.exe' -and $_.CommandLine -like '*-File*Test-KeypadVJoy.ps1*')
}
if ($existing) {throw 'B2L window already open. Close it with Stop / Close first.'}
$useKeypad=$env:MANAGER_USE_KEYPAD -ne '0';$useCard=$env:MANAGER_USE_CARD -ne '0'
if($useKeypad){
& $python (Join-Path $PSScriptRoot 'sync_joy_numbers.py') $runtimeRoot
if($LASTEXITCODE -ne 0){throw 'Joy mapping synchronization failed. No helpers were started.'}
}
$expectedFiles=@();if($useKeypad){$expectedFiles+='Save\B2L-keypad-active.txt'};if($useCard){$expectedFiles+='Save\B2L-card-probe.txt'}
$keypad=Join-Path $PSScriptRoot 'Test-KeypadVJoy.ps1'
$oldTokens=@{}
foreach($relative in $expectedFiles){
    $p=Join-Path $saveRoot ($relative -replace '^Save[\\/]','')
    if(Test-Path -LiteralPath $p){try{$oldTokens[$relative]=([IO.File]::ReadAllText($p) -split '\r?\n')[0]}catch{}}
}
$children=@()
try {
    $helperLogRoot=if($ReadyFile){Split-Path -Parent $ReadyFile}else{Join-Path $PSScriptRoot 'logs'}
    [void][IO.Directory]::CreateDirectory($helperLogRoot)
    $env:B2L_SESSION_LOGDIR=$helperLogRoot
    $cardOut=Join-Path $helperLogRoot 'card-helper.stdout.log'
    $cardErr=Join-Path $helperLogRoot 'card-helper.stderr.log'
    $childKinds=@()
    if($useKeypad){
    $keypadPid=& $python (Join-Path $PSScriptRoot 'spawn_keypad.py') $runtimeRoot
    if($LASTEXITCODE -ne 0){throw 'Keypad launch failed'}
    $children+=Get-Process -Id ([int]$keypadPid);$childKinds+='keypad'
    }
    if($useCard){$childKinds+='card';$children+=Start-Process $python -WindowStyle Hidden -ArgumentList @('-X','utf8',('"'+$probe+'"'),'--active','--continuous','--auto-start','--outfox-root',('"'+$runtimeRoot+'"')) -RedirectStandardOutput $cardOut -RedirectStandardError $cardErr -PassThru}
    if($LaunchGame -or $SessionToken -or $ReadyFile){
    $ready=$false
    for($i=0;$i -lt 150;$i++) {
        if($children | Where-Object {$_.HasExited}){
            for($index=0;$index -lt $children.Count;$index++){
                if($children[$index].HasExited){
                    $kind=$childKinds[$index]
                    $log=if($kind -eq 'keypad'){Join-Path $helperLogRoot 'keypad-helper.log'}else{$cardErr}
                    Write-Output ('Exited helper: '+$kind+'; log: '+$log)
                }
            }
            throw 'A reception helper exited before becoming ready. See helper logs in this session folder.'
        }
        $ready=$true
        foreach($relative in $expectedFiles) {
            $p=Join-Path $saveRoot ($relative -replace '^Save[\\/]','')
            if(!(Test-Path -LiteralPath $p)){$ready=$false;continue}
            try{
                $text=[IO.File]::ReadAllText($p);$age=((Get-Date)-(Get-Item -LiteralPath $p).LastWriteTime).TotalSeconds
                if($text -notmatch '(?m)^state,1,' -or $age -gt 3 -or (($text -split '\r?\n')[0] -eq $oldTokens[$relative])){$ready=$false}
                if($relative -eq 'Save\B2L-card-probe.txt'){
                    $expected=[regex]::Match($text,'(?m)^readers,(\d+)').Groups[1].Value
                    $healthy=[regex]::Matches($text,'(?m)^reader,P[12],ready\r?$').Count
                    if(!$expected -or $healthy -ne [int]$expected){$ready=$false}
                }
            }catch{$ready=$false}
        }
        if($ready){break};Start-Sleep -Milliseconds 200
    }
    if(!$ready){
        $failure=@{state='failed';root=$runtimeRoot;keypad=$false;cards=@()}
        $kp=Join-Path $saveRoot 'B2L-keypad-active.txt'
        if(Test-Path -LiteralPath $kp){$failure.keypad=([IO.File]::ReadAllText($kp) -match '(?m)^state,1,')}
        $cp=Join-Path $saveRoot 'B2L-card-probe.txt'
        if(Test-Path -LiteralPath $cp){$failure.cards=@([IO.File]::ReadAllLines($cp) | Where-Object {$_ -match '^reader,'})}
        if($ReadyFile){[IO.File]::WriteAllText((Join-Path (Split-Path $ReadyFile) 'failure.json'),($failure|ConvertTo-Json),[Text.UTF8Encoding]::new($false))}
        throw 'Card/keypad heartbeat did not become ready'
    }
    }
    $game=$null
    if($env:B2L_SETTINGS_AUDIT){
        & $python (Join-Path $PSScriptRoot 'settings_audit.py') --folder $env:B2L_SETTINGS_AUDIT --stage before-game
        if($LASTEXITCODE -ne 0){throw 'Protected settings changed before OutFox launch. See settings audit.'}
    }
    # The game is interactive. Hidden is reserved for the reception helpers.
    if($LaunchGame){
        $game=Start-Process $gameExe -WindowStyle Normal -WorkingDirectory $runtimeRoot -PassThru
        Write-Output ('Launched game PID '+$game.Id+' (normal window): '+$gameExe)
    }
    if($ReadyFile){[IO.File]::WriteAllText($ReadyFile,(@{state='ready';game=if($game){$game.Id}else{$null};root=$runtimeRoot}|ConvertTo-Json),[Text.UTF8Encoding]::new($false))}
    while(-not ($children | Where-Object {$_.HasExited})) {
        # Reception-only also follows the next manually launched target game.
        if(!$game){
            $game=Get-Process -Name OutFox,ITGmania,StepMania -ErrorAction SilentlyContinue | Where-Object {$_.Path -ieq $gameExe} | Select-Object -First 1
            if($game){Write-Output ('Attached to OutFox PID '+$game.Id)}
        }
        if($game -and $game.HasExited){break}
        $stop=Join-Path $saveRoot 'B2L-session-stop.txt'
        if($SessionToken -and (Test-Path -LiteralPath $stop) -and ([IO.File]::ReadAllText($stop)).Trim() -eq $SessionToken){break}
        Start-Sleep -Milliseconds 250
    }
} finally {
    if($SessionToken){[IO.File]::WriteAllText((Join-Path $saveRoot 'B2L-session-stop.txt'),$SessionToken,[Text.UTF8Encoding]::new($false))}
    $statePath=Join-Path $saveRoot 'B2L-keypad-active.txt'
    if($useKeypad -and (Test-Path -LiteralPath $statePath)){
        $session=$null
        for($attempt=0;$attempt -lt 20;$attempt++){
            try {$session=([IO.File]::ReadAllText($statePath) -split '\r?\n')[0];break}
            catch [IO.IOException] {Start-Sleep -Milliseconds 100}
        }
        if($session -match '^[a-f0-9]{32}$'){
            [IO.File]::WriteAllText((Join-Path $saveRoot 'B2L-keypad-stop.txt'),$session,[Text.UTF8Encoding]::new($false))
        }
    }
    foreach($child in $children) {
        if(-not $child.HasExited){[void]$child.CloseMainWindow();[void]$child.WaitForExit(3000)}
        if(-not $child.HasExited){Stop-Process -Id $child.Id -ErrorAction SilentlyContinue}
    }
    if($env:B2L_SETTINGS_AUDIT){
        & $python (Join-Path $PSScriptRoot 'settings_audit.py') --folder $env:B2L_SETTINGS_AUDIT --stage after-session
    }
    if($ReadyFile -and (Test-Path -LiteralPath $ReadyFile)){
        [IO.File]::WriteAllText($ReadyFile,(@{state='stopped';root=$runtimeRoot}|ConvertTo-Json),[Text.UTF8Encoding]::new($false))
    }
}

} finally {if($acquired){$guard.ReleaseMutex()};$guard.Dispose()}
