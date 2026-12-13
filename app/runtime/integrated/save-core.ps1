<#
  本番機の OutFox 0.5.0 / 0.4.19 の共有と、外付け HDD → SSD の差分同期(GUI。2026-10-29)

  起動は Tools_prod_share.cmd をダブルクリック。Windows PowerShell 5.1(Windows 標準)だけで動く。
  フォルダはすべて「選ぶ」ボタンで指定する(キーボード入力は不要)。設定は同じフォルダの
  Tools_prod_share.settings.json、記録は Tools_prod_share_logs\ に残る。

  [共有リンク](最初に 1 回)
    0.5.0 の実体を 0.4.19 から参照させる(テスト環境のテーマと同じ Windows のジャンクション)。
    対象はテーマ / ノートスキン / アナウンサー / ダンスステージ / キャラクター などのフォルダ単位。
    0.4.19 側の元のフォルダは消さずに <0.4.19>\共有化の退避\<日時>\ へ移す。「元に戻す」で戻せる。
    IMPORTANT: 本体付属の _fallback / default / common は版ごとに中身が違うので対象にしない。
  [同期](曲を足したとき・テーマを更新したとき)
    曲 / コース / テーマを HDD から SSD へ差分だけ写す(robocopy /MIR。HDD に無いものは SSD からも消す)。
    曲とコースは SSD の専用フォルダへ写し、Preferences.ini の AdditionalSongFolders /
    AdditionalCourseFolders を HDD から SSD へ書き換える(GetSongDir() が /AdditionalSongs/... のまま
    なので成績の結び付きは変わらない)。

  IMPORTANT: ゲームの起動中は何もしない(書き込み中のファイルや設定を上書きしてしまうため)。
  IMPORTANT: ジャンクションを消すときは Remove-Item を使わない(PowerShell 5.1 は参照先の中身まで
             消すことがある)。cmd の rmdir(/s なし)でリンクだけ外す。
  IMPORTANT: このファイルは UTF-8(BOM 付き)で保存すること。BOM が無いと日本語が化けて起動しない。
#>
param([switch]$SelfTest, [switch]$BuildOnly)

$ErrorActionPreference = "Stop"

# ---------------------------------------------------------------- 調整値
$script:Categories = @(
    @{ Label = "テーマ";         Rel = "Appearance\Themes";     Nested = $false; Skip = @("_fallback", "default", "退避") },
    @{ Label = "ノートスキン";   Rel = "Appearance\NoteSkins";  Nested = $true;  Skip = @("default", "common") },
    @{ Label = "アナウンサー";   Rel = "Announcers";            Nested = $false; Skip = @() },
    @{ Label = "ダンスステージ"; Rel = "DanceStages";           Nested = $false; Skip = @("default", "empty") },
    @{ Label = "キャラクター";   Rel = "Characters";            Nested = $false; Skip = @("default") },
    @{ Label = "トースティ";     Rel = "Appearance\Toasties";   Nested = $false; Skip = @() },
    @{ Label = "背景アニメ";     Rel = "BGAnimations";          Nested = $false; Skip = @() }
)
$script:CompareIgnore = @("thumbs.db", "desktop.ini")
# 同期元の曲 / コース数が同期先のこの割合を下回ったら、消してよいか確認する(HDD の付け間違い・途中までの接続対策)
$script:ShrinkConfirmRatio = 0.9
# テーマが起動時に自分のフォルダへ書くファイル(Scripts/04 Other.lua)。同期で上書きも削除もせず、無いときだけ写す
$script:ThemeRuntimeFiles = @("ScreenSelectMusic music (loop).redir", "MenuTimer numbers.redir")
$script:SyncSkipFiles = @("Thumbs.db", "desktop.ini")
$script:ThemeName = "DDR A3 - Advanced Iteration"
$script:SharedFolderName = "OutFox Shared"   # 曲 / コースの同期先の既定(0.5.0 と同じ階層)

$script:Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$script:InstallRoot = $script:Here; while (-not (Test-Path -LiteralPath (Join-Path $script:InstallRoot "Program\OutFox.exe"))) { $up = Split-Path -Parent $script:InstallRoot; if (-not $up) { $script:InstallRoot = $script:Here; break }; $script:InstallRoot = $up }  # Tools\ の下に置いてもインストール直下を探す
$script:SettingsPath = Join-Path $script:Here "Tools_prod_share.settings.json"
$script:LogDir = Join-Path $script:Here "Tools_prod_share_logs"
$script:LogFile = $null
$script:LogBox = $null
$script:AskAnswers = $null   # 自己テスト用: Ask の答えを順に返す

# ---------------------------------------------------------------- 共通
function Write-Log([string]$msg) {
    $line = (Get-Date -Format "HH:mm:ss") + "  " + $msg
    if (-not $script:LogFile) {
        if (-not (Test-Path -LiteralPath $script:LogDir)) { [void](New-Item -ItemType Directory -Path $script:LogDir) }
        $script:LogFile = Join-Path $script:LogDir ((Get-Date -Format "yyyyMMdd-HHmmss") + ".log")
    }
    [System.IO.File]::AppendAllText($script:LogFile, $line + "`r`n", (New-Object System.Text.UTF8Encoding($true)))
    if ($script:LogBox) {
        $script:LogBox.AppendText($line + "`r`n")
        [System.Windows.Forms.Application]::DoEvents()
    } elseif ($SelfTest) {
        Write-Host $line
    }
}

function Ask([string]$msg) {
    if ($SelfTest) {
        if ($null -eq $script:AskAnswers -or $script:AskAnswers.Count -eq 0) { throw "自己テスト: 想定外の確認 $msg" }
        $a = $script:AskAnswers[0]
        $script:AskAnswers = @($script:AskAnswers | Select-Object -Skip 1)
        Write-Log ("(確認) " + $msg.Replace("`r`n", " / ") + " → " + $a)
        return $a
    }
    $r = [System.Windows.Forms.MessageBox]::Show($msg, "OutFox 共有と同期", "YesNo", "Question")
    if ($r -eq "Yes") { return "Yes" }
    return "No"
}

function Show-Info([string]$msg) {
    Write-Log $msg
    if (-not $SelfTest) { [void][System.Windows.Forms.MessageBox]::Show($msg, "OutFox 共有と同期") }
}

function Norm([string]$p) {
    if (-not $p) { return "" }
    $p = $p.Trim().Replace("/", "\")
    if ($p.StartsWith("\\?\")) { $p = $p.Substring(4) }
    if ($p.StartsWith("\??\")) { $p = $p.Substring(4) }
    try { $p = [System.IO.Path]::GetFullPath($p) } catch {}
    return $p.TrimEnd("\").ToLowerInvariant()
}

function Test-Inside([string]$child, [string]$parent) {
    $c = Norm $child; $p = Norm $parent
    return ($c -eq $p) -or $c.StartsWith($p + "\")
}

function Test-Link([string]$p) {
    if (-not (Test-Path -LiteralPath $p)) { return $false }
    $i = Get-Item -LiteralPath $p -Force
    return [bool]($i.Attributes -band [System.IO.FileAttributes]::ReparsePoint)
}

function Get-LinkTarget([string]$p) {
    $t = (Get-Item -LiteralPath $p -Force).Target
    if ($t -is [array]) { $t = $t[0] }
    return [string]$t
}

function Test-GameRunning {
    $p = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -like "OutFox*" })
    return $p.Count -gt 0
}

function Test-OutFoxRoot([string]$p) {
    return $p -and (Test-Path -LiteralPath (Join-Path $p "Program\OutFox.exe"))
}

function Load-Settings {
    $s = @{ Root05 = ""; Root04 = ""; Links = @(); Sync = @{}; SaveSync = $true }
    if (Test-Path -LiteralPath $script:SettingsPath) {
        try {
            $j = [System.IO.File]::ReadAllText($script:SettingsPath, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
            if ($null -ne $j.SaveSync) { $s.SaveSync = [bool]$j.SaveSync }
            if ($j.Root05) { $s.Root05 = [string]$j.Root05 }
            if ($j.Root04) { $s.Root04 = [string]$j.Root04 }
            if ($j.Links) { $s.Links = @($j.Links | ForEach-Object { @{ Rel = [string]$_.Rel; Backup04 = [string]$_.Backup04; Backup05 = [string]$_.Backup05; Time = [string]$_.Time } }) }
            if ($j.Sync) {
                foreach ($k in @("Songs", "Courses", "Theme")) {
                    $v = $j.Sync.$k
                    if ($v) { $s.Sync[$k] = @{ Src = [string]$v.Src; Dst = [string]$v.Dst; On = [bool]$v.On } }
                }
            }
        } catch { Write-Log ("設定ファイルを読めませんでした(既定値で続けます): " + $_.Exception.Message) }
    }
    foreach ($k in @("Songs", "Courses", "Theme")) {
        if (-not $s.Sync.ContainsKey($k)) { $s.Sync[$k] = @{ Src = ""; Dst = ""; On = $true } }
    }
    return $s
}

function Save-Settings($s) {
    $obj = [ordered]@{
        Root05 = $s.Root05; Root04 = $s.Root04; SaveSync = [bool]$s.SaveSync
        Links =@($s.Links | ForEach-Object { [ordered]@{ Rel = $_.Rel; Backup04 = $_.Backup04; Backup05 = $_.Backup05; Time = $_.Time } })
        Sync = [ordered]@{}
    }
    foreach ($k in @("Songs", "Courses", "Theme")) { $obj.Sync[$k] = [ordered]@{ Src = $s.Sync[$k].Src; Dst = $s.Sync[$k].Dst; On = $s.Sync[$k].On } }
    [System.IO.File]::WriteAllText($script:SettingsPath, ($obj | ConvertTo-Json -Depth 5), (New-Object System.Text.UTF8Encoding($true)))
}

# ---------------------------------------------------------------- 共有リンク: 調べる
function Get-FileMap([string]$root) {
    $map = @{}
    $base = $root.TrimEnd("\").Length + 1
    foreach ($f in (Get-ChildItem -LiteralPath $root -Recurse -File -Force -ErrorAction SilentlyContinue)) {
        if ($script:CompareIgnore -contains $f.Name.ToLowerInvariant()) { continue }
        $map[$f.FullName.Substring($base).ToLowerInvariant()] = $f
    }
    return $map
}

# 戻り値: @{ Same; Count; Newer("0.5.0" / "0.4.19" / "")}
function Compare-Dir([string]$a05, [string]$b04) {
    $ma = Get-FileMap $a05; $mb = Get-FileMap $b04
    $diff = 0; $newest05 = [datetime]::MinValue; $newest04 = [datetime]::MinValue
    foreach ($k in $ma.Keys) {
        $fa = $ma[$k]; $fb = $mb[$k]
        $differs = $false
        if (-not $fb) { $differs = $true }
        elseif ($fa.Length -ne $fb.Length) { $differs = $true }
        elseif ([math]::Abs(($fa.LastWriteTimeUtc - $fb.LastWriteTimeUtc).TotalSeconds) -gt 2) {
            $differs = (Get-FileHash -LiteralPath $fa.FullName -Algorithm MD5).Hash -ne (Get-FileHash -LiteralPath $fb.FullName -Algorithm MD5).Hash
        }
        if ($differs) {
            $diff++
            if ($fa.LastWriteTimeUtc -gt $newest05) { $newest05 = $fa.LastWriteTimeUtc }
            if ($fb -and $fb.LastWriteTimeUtc -gt $newest04) { $newest04 = $fb.LastWriteTimeUtc }
        }
    }
    foreach ($k in $mb.Keys) {
        if (-not $ma.ContainsKey($k)) {
            $diff++
            if ($mb[$k].LastWriteTimeUtc -gt $newest04) { $newest04 = $mb[$k].LastWriteTimeUtc }
        }
    }
    $newer = ""
    if ($diff -gt 0) { if ($newest04 -gt $newest05) { $newer = "0.4.19" } else { $newer = "0.5.0" } }
    return @{ Same = ($diff -eq 0); Count = $diff; Newer = $newer }
}

function Get-ShareItems([string]$root05, [string]$root04) {
    $items = New-Object System.Collections.ArrayList
    foreach ($cat in $script:Categories) {
        $groups = @("")
        if ($cat.Nested) {
            $names = @()
            foreach ($r in @($root05, $root04)) {
                $p = Join-Path $r $cat.Rel
                if (Test-Path -LiteralPath $p) { $names += @(Get-ChildItem -LiteralPath $p -Directory -Force | ForEach-Object { $_.Name }) }
            }
            $groups = @($names | Where-Object { $cat.Skip -notcontains $_ } | Sort-Object -Unique)
        }
        foreach ($g in $groups) {
            $rel = $cat.Rel
            if ($g) { $rel = Join-Path $rel $g }
            $names = @()
            foreach ($r in @($root05, $root04)) {
                $p = Join-Path $r $rel
                if ((Test-Path -LiteralPath $p) -and -not (Test-Link $p)) { $names += @(Get-ChildItem -LiteralPath $p -Directory -Force | ForEach-Object { $_.Name }) }
            }
            foreach ($n in @($names | Sort-Object -Unique)) {
                if ($cat.Skip -contains $n) { continue }
                $itemRel = Join-Path $rel $n
                $p05 = Join-Path $root05 $itemRel; $p04 = Join-Path $root04 $itemRel
                $has05 = Test-Path -LiteralPath $p05; $has04 = Test-Path -LiteralPath $p04
                $label = $cat.Label
                if ($g) { $label = $label + " (" + $g + ")" }
                $it = [pscustomobject]@{ Label = $label; Name = $n; Rel = $itemRel; State = ""; Note = ""; Newer = ""; Check = $false }
                if ($has04 -and (Test-Link $p04)) {
                    if ((Norm (Get-LinkTarget $p04)) -eq (Norm $p05)) { $it.State = "共有済み" }
                    else { $it.State = "別の場所へのリンク"; $it.Note = Get-LinkTarget $p04 }
                } elseif ($has05 -and (Test-Link $p05)) {
                    $it.State = "0.5.0 側がリンク"; $it.Note = Get-LinkTarget $p05
                } elseif ($has05 -and $has04) {
                    $c = Compare-Dir $p05 $p04
                    if ($c.Same) { $it.State = "同じ内容"; $it.Check = $true }
                    else { $it.State = "内容が違う"; $it.Newer = $c.Newer; $it.Note = ("違うファイル " + $c.Count + " 個。新しいのは " + $c.Newer + " 側") }
                } elseif ($has05) {
                    $it.State = "0.5.0 だけ"; $it.Note = "0.5.0 専用の可能性あり"
                } else {
                    $it.State = "0.4.19 だけ"; $it.Note = "0.5.0 に無いので共有できません"
                }
                [void]$items.Add($it)
            }
        }
    }
    return $items
}

# ---------------------------------------------------------------- 共有リンク: 作る / 戻す
function Invoke-Robocopy([string]$src, [string]$dst, [string[]]$extra) {
    $src = $src.TrimEnd("\"); $dst = $dst.TrimEnd("\")   # 末尾の \ は閉じ引用符を壊す
    $argList = @("`"$src`"", "`"$dst`"") + $extra + @("/R:1", "/W:1", "/NP", "/NDL")
    if ($script:LogFile) { $argList += ("/UNILOG+:`"" + $script:LogFile + ".robocopy.txt`"") }   # robocopy は UTF-16 で書くので別のファイルへ
    $p = Start-Process -FilePath "robocopy.exe" -ArgumentList ($argList -join " ") -WindowStyle Hidden -PassThru
    while (-not $p.HasExited) {
        if ($script:LogBox) { [System.Windows.Forms.Application]::DoEvents() }
        Start-Sleep -Milliseconds 100
    }
    $p.WaitForExit()
    return $p.ExitCode
}

# IMPORTANT: New-Item -ItemType Junction / -ItemType Directory は使わない。PowerShell 5.1 は -Path / -Value の [ ] を
# ワイルドカードとして扱い、「[DDRII] Disco」のような名前でリンクを作れない(10/29 本番機)。cmd の mklink /J で作る。
function New-Junction([string]$link, [string]$target) {
    $out = & cmd.exe /c "mklink /J `"$link`" `"$target`"" 2>&1
    if (-not (Test-Link $link)) { throw "リンクを作れませんでした: $link $out" }
}

function Remove-Link([string]$p) {
    if (-not (Test-Link $p)) { throw "リンクではありません: $p" }
    $out = & cmd.exe /c "rmdir `"$p`"" 2>&1
    if (Test-Path -LiteralPath $p) { throw "リンクを外せませんでした: $p $out" }
}

function New-Share($s, $it, [string]$backupRoot) {
    $p05 = Join-Path $s.Root05 $it.Rel; $p04 = Join-Path $s.Root04 $it.Rel
    $rec = @{ Rel = $it.Rel; Backup04 = ""; Backup05 = ""; Time = (Get-Date -Format "yyyy-MM-dd HH:mm:ss") }
    if ($it.State -eq "内容が違う") {
        $msg = $it.Label + " / " + $it.Name + "`r`n" + $it.Note + "`r`n`r`n" +
               "「はい」＝ 0.4.19 側の内容を 0.5.0 へコピーしてから共有する（0.5.0 側の現在の内容はバックアップ）`r`n" +
               "「いいえ」＝ 0.5.0 側の内容のまま共有する（0.4.19 側の現在の内容はバックアップ）"
        if ((Ask $msg) -eq "Yes") {
            $rec.Backup05 = Join-Path $backupRoot ("0.5.0\" + $it.Rel)
            $code = Invoke-Robocopy $p05 $rec.Backup05 @("/E", "/XJ", "/COPY:DAT", "/DCOPY:T")
            if ($code -ge 8) { throw "0.5.0 側の退避に失敗しました(robocopy $code)" }
            $code = Invoke-Robocopy $p04 $p05 @("/MIR", "/XJ", "/COPY:DAT", "/DCOPY:T")
            if ($code -ge 8) { throw "0.4.19 側の内容を写せませんでした(robocopy $code)" }
            Write-Log ("  0.4.19 側の内容を 0.5.0 へ写しました。0.5.0 の元の中身: " + $rec.Backup05)
        }
    }
    if (Test-Path -LiteralPath $p04) {
        $rec.Backup04 = Join-Path $backupRoot ("0.4.19\" + $it.Rel)
        $parent = Split-Path -Parent $rec.Backup04
        [void][System.IO.Directory]::CreateDirectory($parent)
        [System.IO.Directory]::Move($p04, $rec.Backup04)
    } else {
        $parent = Split-Path -Parent $p04
        [void][System.IO.Directory]::CreateDirectory($parent)
    }
    try {
        New-Junction $p04 $p05
        if (-not (Test-Link $p04) -or (Norm (Get-LinkTarget $p04)) -ne (Norm $p05)) { throw "リンクの確認に失敗しました" }
    } catch {
        if ($rec.Backup04 -and (Test-Path -LiteralPath $rec.Backup04) -and -not (Test-Path -LiteralPath $p04)) {
            [System.IO.Directory]::Move($rec.Backup04, $p04)
        }
        throw
    }
    $s.Links = @($s.Links | Where-Object { $_.Rel -ne $it.Rel }) + @($rec)
    Save-Settings $s
    $where = "退避なし"
    if ($rec.Backup04) { $where = "元のフォルダ: " + $rec.Backup04 }
    Write-Log ("共有しました: " + $it.Rel + "(" + $where + ")")
}

function Undo-Share($s, $it) {
    $p05 = Join-Path $s.Root05 $it.Rel; $p04 = Join-Path $s.Root04 $it.Rel
    if (-not (Test-Link $p04) -or (Norm (Get-LinkTarget $p04)) -ne (Norm $p05)) { throw "このツールで作ったリンクではありません: $p04" }
    # 手で作ったリンク(開発機のテーマなど)は戻す先が無く、外すと 0.4.19 から消えるだけなので触らない
    $rec = @($s.Links | Where-Object { $_.Rel -eq $it.Rel }) | Select-Object -Last 1
    if (-not $rec) { throw "このツールで共有した記録がありません(戻す先が無いので外しません): $p04" }
    Remove-Link $p04
    if (-not (Test-Path -LiteralPath $p05)) { throw "0.5.0 側が見つかりません(リンクだけ外しました): $p05" }
    if ($rec -and $rec.Backup04 -and (Test-Path -LiteralPath $rec.Backup04)) {
        [System.IO.Directory]::Move($rec.Backup04, $p04)
        Write-Log ("元に戻しました: " + $it.Rel)
    } else {
        Write-Log ("リンクを外しました(0.4.19 側に元のフォルダはありません): " + $it.Rel)
    }
    if ($rec -and $rec.Backup05) { Write-Log ("  0.5.0 側は 0.4.19 の内容のままです。共有前の中身: " + $rec.Backup05) }
    $s.Links = @($s.Links | Where-Object { $_.Rel -ne $it.Rel })
    Save-Settings $s
}

# ---------------------------------------------------------------- 同期
$script:SyncKinds = @(
    @{ Key = "Songs";   Label = "曲";     Pref = "AdditionalSongFolders" },
    @{ Key = "Courses"; Label = "コース"; Pref = "AdditionalCourseFolders" },
    @{ Key = "Theme";   Label = "テーマ"; Pref = "" }
)

function Get-SongCount([string]$root) {
    $n = 0
    if (-not (Test-Path -LiteralPath $root)) { return 0 }
    foreach ($g in [System.IO.Directory]::GetDirectories($root)) { $n += [System.IO.Directory]::GetDirectories($g).Length }
    return $n
}

function Get-CourseCount([string]$root) {
    if (-not (Test-Path -LiteralPath $root)) { return 0 }
    return @(Get-ChildItem -LiteralPath $root -Recurse -File -Filter "*.crs" -Force -ErrorAction SilentlyContinue).Count
}

function Get-Count([string]$key, [string]$root) {
    if ($key -eq "Songs") { return Get-SongCount $root }
    if ($key -eq "Courses") { return Get-CourseCount $root }
    if (Test-Path -LiteralPath (Join-Path $root "metrics.ini")) { return 1 }
    return 0
}

# 同期してよい組み合わせか。だめなら理由を返す。
function Test-SyncPair($s, $kind, [string]$src, [string]$dst) {
    if (-not $src -or -not $dst) { return "同期元と同期先の両方を選択してください" }
    if (-not (Test-Path -LiteralPath $src)) { return "同期元が見つかりません(HDD がつながっていない可能性): $src" }
    if ((Test-Inside $src $dst) -or (Test-Inside $dst $src)) { return "同期元と同期先が重なっています" }
    if ([System.IO.Path]::GetPathRoot($dst).TrimEnd("\") -eq $dst.TrimEnd("\")) { return "ドライブの直下は同期先にできません" }
    if ((Get-Count $kind.Key $src) -eq 0) { return ("同期元に" + $kind.Label + "が見つかりません: $src") }
    foreach ($r in @($s.Root05, $s.Root04)) {
        if (-not $r) { continue }
        if ((Norm $dst) -eq (Norm $r)) { return "OutFox のフォルダそのものは同期先にできません" }
        if ($kind.Key -ne "Theme" -and (Test-Inside $dst $r)) {
            return ($kind.Label + "の同期先は OutFox のフォルダの外にしてください(中の Songs / Courses は本体の読み込み場所が変わり、成績の結び付きが変わるため)")
        }
    }
    if ($kind.Key -eq "Theme") {
        $themes05 = ""
        if ($s.Root05) { $themes05 = Join-Path $s.Root05 "Appearance\Themes" }
        if ($themes05 -and (Norm $dst) -eq (Norm $themes05)) { return "Themes フォルダそのものではなく、テーマのフォルダ(…\Themes\$($script:ThemeName))を選んでください" }
        if (Test-Link $dst) { return "同期先がリンクです。0.5.0 側の実体のフォルダを選んでください: $dst" }
    }
    if ((Test-Path -LiteralPath $dst) -and @(Get-ChildItem -LiteralPath $dst -Force | Select-Object -First 1).Count -gt 0) {
        if ((Get-Count $kind.Key $dst) -eq 0) { return ("同期先に" + $kind.Label + "ではないものが入っています(全部消えてしまうので止めました): $dst") }
    }
    return ""
}

function Invoke-SyncOne($s, $kind) {
    $cfg = $s.Sync[$kind.Key]
    $src = $cfg.Src; $dst = $cfg.Dst
    $why = Test-SyncPair $s $kind $src $dst
    if ($why) { throw ($kind.Label + ": " + $why) }
    $nSrc = Get-Count $kind.Key $src; $nDst = Get-Count $kind.Key $dst
    if ($kind.Key -ne "Theme") {
        Write-Log ($kind.Label + ": HDD " + $nSrc + " / SSD " + $nDst)
        if ($nDst -gt 0 -and $nSrc -lt $nDst * $script:ShrinkConfirmRatio) {
            $msg = $kind.Label + "の数が大きく減ります(SSD " + $nDst + " → HDD " + $nSrc + ")。`r`nHDD に無いものは SSD からも消えます。続けますか？"
            if ((Ask $msg) -ne "Yes") { Write-Log ($kind.Label + ": 取りやめました"); return $false }
        }
    }
    $extra = @("/MIR", "/FFT", "/XJ", "/COPY:DAT", "/DCOPY:T", "/XF") + @($script:SyncSkipFiles | ForEach-Object { "`"$_`"" })
    if ($kind.Key -eq "Theme") { $extra += @($script:ThemeRuntimeFiles | ForEach-Object { "`"$_`"" }) }
    Write-Log ($kind.Label + ": 同期を始めます " + $src + " → " + $dst)
    $code = Invoke-Robocopy $src $dst $extra
    if ($code -ge 8) { throw ($kind.Label + ": 同期に失敗しました(robocopy " + $code + ")。記録: " + $script:LogFile) }
    if ($kind.Key -eq "Theme") {
        # 起動時に書かれるファイルは同期の対象外。初回などで無いときだけ写す。
        foreach ($name in $script:ThemeRuntimeFiles) {
            foreach ($f in @(Get-ChildItem -LiteralPath $src -Recurse -File -Force -Filter $name -ErrorAction SilentlyContinue)) {
                $rel = $f.FullName.Substring($src.TrimEnd("\").Length + 1)
                $to = Join-Path $dst $rel
                if (-not (Test-Path -LiteralPath $to)) { Copy-Item -LiteralPath $f.FullName -Destination $to; Write-Log ("  写しました(初回): " + $rel) }
            }
        }
    }
    $state = "変更なし"
    if ($code -band 1) { $state = "写しました" }
    if ($code -band 2) { $state = $state + " / SSD だけにあったものを消しました" }
    Write-Log ($kind.Label + ": 完了(" + $state + "、robocopy " + $code + ")")
    return $true
}

function Invoke-SyncAll($s) {
    if (Test-GameRunning) { Show-Info "ゲームが起動中です。終了してから同期してください。"; return $false }
    $kinds = @($script:SyncKinds | Where-Object { $s.Sync[$_.Key].On })
    if ($kinds.Count -eq 0) { Show-Info "同期する項目にチェックがありません。"; return $false }
    foreach ($k in $kinds) {
        $why = Test-SyncPair $s $k $s.Sync[$k.Key].Src $s.Sync[$k.Key].Dst
        if ($why) { Show-Info ($k.Label + ": " + $why); return $false }
    }
    $ok = $true
    foreach ($k in $kinds) { if (-not (Invoke-SyncOne $s $k)) { $ok = $false } }
    return $ok
}

# ---------------------------------------------------------------- Preferences.ini の読み込み先
function Get-PrefPath([string]$root) { return Join-Path $root "Save\Preferences.ini" }

function Read-PrefValue([string]$root, [string]$key) {
    $p = Get-PrefPath $root
    if (-not (Test-Path -LiteralPath $p)) { return $null }
    foreach ($line in [System.IO.File]::ReadAllLines($p, [System.Text.Encoding]::UTF8)) {
        if ($line.StartsWith($key + "=")) { return $line.Substring($key.Length + 1) }
    }
    return $null
}

# HDD(同期元)を指している項目だけを SSD(同期先)へ書き換える。戻り値は変更内容の説明(無ければ空)。
function Update-PrefFolders($s, [switch]$DryRun) {
    $changes = @()
    foreach ($root in @($s.Root05, $s.Root04)) {
        if (-not $root) { continue }
        $p = Get-PrefPath $root
        if (-not (Test-Path -LiteralPath $p)) { continue }
        $text = [System.IO.File]::ReadAllText($p, [System.Text.Encoding]::UTF8)
        $nl = "`n"
        if ($text.Contains("`r`n")) { $nl = "`r`n" }
        $lines = [regex]::Split($text, '\r?\n')
        $changed = $false
        foreach ($kind in @($script:SyncKinds | Where-Object { $_.Pref })) {
            $cfg = $s.Sync[$kind.Key]
            if (-not $cfg.Src -or -not $cfg.Dst) { continue }
            for ($i = 0; $i -lt $lines.Count; $i++) {
                if (-not $lines[$i].StartsWith($kind.Pref + "=")) { continue }
                $old = $lines[$i].Substring($kind.Pref.Length + 1)
                $parts = @($old.Split(",") | ForEach-Object { $_.Trim() } | Where-Object { $_ })
                $newParts = @()
                foreach ($part in $parts) {
                    if ((Norm $part) -eq (Norm $cfg.Src)) { $newParts += ($cfg.Dst.TrimEnd("\").Replace("\", "/") + "/") } else { $newParts += $part }
                }
                $new = ($newParts | Select-Object -Unique) -join ","
                if ($new -ne $old) {
                    $changes += ((Split-Path -Leaf $root) + " の " + $kind.Pref + "`r`n  前: " + $old + "`r`n  後: " + $new)
                    $lines[$i] = $kind.Pref + "=" + $new
                    $changed = $true
                }
                break
            }
        }
        if ($changed -and -not $DryRun) {
            $bak = $p + ".bak-" + (Get-Date -Format "yyyyMMdd-HHmmss")
            Copy-Item -LiteralPath $p -Destination $bak
            [System.IO.File]::WriteAllText($p, ($lines -join $nl), (New-Object System.Text.UTF8Encoding($false)))
            Write-Log ("書き換えました: " + $p + "(元: " + $bak + ")")
        }
    }
    return ($changes -join "`r`n")
}

function Write-PrefSummary($s) {
    foreach ($root in @($s.Root05, $s.Root04)) {
        if (-not $root) { continue }
        foreach ($key in @("AdditionalSongFolders", "AdditionalCourseFolders")) {
            Write-Log ("  " + (Split-Path -Leaf $root) + " " + $key + "=" + (Read-PrefValue $root $key))
        }
    }
}

# ---------------------------------------------------------------- プロフィール移行(0.4.19 → 0.5.0)
# 開発機の試験で分かったこと(検証/ProfileImport/20261029-dev/README.md):
#  - 0.4.19 は同じ譜面の記録を OnlineHash 違いで複数持つことがあり、0.5.0 は最後の 1 件だけ残す(自己ベストが下がる)
#  - 0.5.0 は MD5Hash の無い記録を MD5Hash='' で持ち、遊ぶと別の記録を作る(記録が分かれる)
# なので取り込む前に、同じ譜面の記録を 1 件にまとめ、譜面ファイルから 0.5.0 と同じ MD5Hash を付ける。
# MD5Hash = 譜面ファイルのその譜面の矢印データ(.sm は #NOTES の 6 番目の欄、.ssc は #NOTES)の前後空白を除いた MD5。
# Python 版(検証/ProfileImport/20261029-dev/import_profile_v2.py)と同じ結果になることを開発機で照合した。
$script:MaxScoresPerList = 3   # Preferences の MaxHighScoresPerListForPlayer(両方の版とも 3)
$script:ProfileFiles = @("DDRProfileData.lua", "DDRFlareClears.lua", "Editable.ini", "Type.ini")
$script:ChartCache = @{}
$script:Md5 = [System.Security.Cryptography.MD5]::Create()

# 0.4.19 の OnlineHash = 同じ矢印データの CRC32。2^31 以上は 2147483647 に張り付く(10/29 開発機で照合)
if (-not ("ProdShareCrc32" -as [type])) {
    Add-Type -TypeDefinition @"
public static class ProdShareCrc32 {
    static readonly uint[] T = Make();
    static uint[] Make() { var t = new uint[256]; for (uint i = 0; i < 256; i++) { uint c = i; for (int k = 0; k < 8; k++) c = (c & 1) != 0 ? 0xEDB88320u ^ (c >> 1) : c >> 1; t[i] = c; } return t; }
    public static uint Compute(byte[] b) { uint c = 0xFFFFFFFFu; foreach (byte x in b) c = T[(c ^ x) & 0xFF] ^ (c >> 8); return c ^ 0xFFFFFFFFu; }
}
"@
}
# Stats.xml の読み書きと合わせ込み(同じフォルダの Tools_prod_share_stats.cs)
if (-not ("ProdShareStats" -as [type])) {
    $cs = Join-Path $script:Here "Tools_prod_share_stats.cs"
    if (-not (Test-Path -LiteralPath $cs)) { throw "Tools_prod_share_stats.cs が見つかりません。Tools_prod_share.ps1 と同じフォルダに置いてください。" }
    Add-Type -Path $cs -ReferencedAssemblies System.Xml
}

function Get-OnlineHash([string]$text) {
    $c = [ProdShareCrc32]::Compute([System.Text.Encoding]::UTF8.GetBytes($text))
    if ($c -ge 2147483648) { return "2147483647" }
    return [string]$c
}

function Get-Md5Hex([string]$text) {
    $b = $script:Md5.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($text))
    return ([BitConverter]::ToString($b)).Replace("-", "").ToLowerInvariant()
}

# 曲フォルダ(グループ/曲/)の譜面ごとの StepsType / 難易度 / 説明 / MD5Hash
function Get-ChartHashes([string[]]$roots, [string]$rel) {
    if ($script:ChartCache.ContainsKey($rel)) { return $script:ChartCache[$rel] }
    $out = New-Object System.Collections.ArrayList
    $dir = $null
    foreach ($r in $roots) {
        if (-not $r) { continue }
        $d = Join-Path $r ($rel.TrimEnd("/").Replace("/", "\"))
        if ([System.IO.Directory]::Exists($d)) { $dir = $d; break }
    }
    if ($dir) {
        $files = @([System.IO.Directory]::GetFiles($dir) | Sort-Object)
        $f = @($files | Where-Object { $_.ToLowerInvariant().EndsWith(".ssc") }) | Select-Object -First 1
        if (-not $f) { $f = @($files | Where-Object { $_.ToLowerInvariant().EndsWith(".sm") }) | Select-Object -First 1 }
        if ($f) {
            $txt = [System.Text.Encoding]::UTF8.GetString([System.IO.File]::ReadAllBytes($f))
            if ($f.ToLowerInvariant().EndsWith(".ssc")) {
                $blocks = $txt -split "#NOTEDATA:"
                for ($i = 1; $i -lt $blocks.Count; $i++) {
                    $blk = $blocks[$i]
                    $n = [regex]::Match($blk, "#NOTES2?:(.*?);", "Singleline")
                    if (-not $n.Success) { continue }
                    $g = @{}
                    foreach ($k in @("STEPSTYPE", "DIFFICULTY", "DESCRIPTION")) {
                        $m = [regex]::Match($blk, "#" + $k + ":([^;]*);")
                        if ($m.Success) { $g[$k] = $m.Groups[1].Value.Trim() } else { $g[$k] = "" }
                    }
                    $notes = $n.Groups[1].Value.Trim()
                    [void]$out.Add(@{ Type = $g["STEPSTYPE"]; Diff = $g["DIFFICULTY"]; Desc = $g["DESCRIPTION"]; Hash = (Get-Md5Hex $notes); Online = (Get-OnlineHash $notes) })
                }
            } else {
                $blocks = [regex]::Split($txt, "#NOTES:")
                for ($i = 1; $i -lt $blocks.Count; $i++) {
                    $p = $blocks[$i].Split(";")[0].Split(":")
                    if ($p.Count -lt 6) { continue }
                    $notes = $p[5].Trim()
                    [void]$out.Add(@{ Type = $p[0].Trim(); Diff = $p[2].Trim(); Desc = $p[1].Trim(); Hash = (Get-Md5Hex $notes); Online = (Get-OnlineHash $notes) })
                }
            }
        }
    }
    $script:ChartCache[$rel] = $out
    return $out
}

function Get-GradeRank([string]$g) {
    if ($g.StartsWith("Tier")) { return [int]$g.Substring(4) }
    return 99   # Failed / NoData
}

# 同じ譜面の HighScoreList を 1 つにまとめる。戻り値 @{ Text; Best }
function Merge-ScoreLists($bodies) {
    $played = 0; $last = ""; $grades = @(); $seen = @{}
    $scores = New-Object System.Collections.Generic.List[object]
    foreach ($body in $bodies) {
        $m = [regex]::Match($body, "<NumTimesPlayed>(\d+)</NumTimesPlayed>")
        if ($m.Success -and [int]$m.Groups[1].Value -gt $played) { $played = [int]$m.Groups[1].Value }
        $m = [regex]::Match($body, "<LastPlayed>([^<]*)</LastPlayed>")
        if ($m.Success -and [string]::CompareOrdinal($m.Groups[1].Value, $last) -gt 0) { $last = $m.Groups[1].Value }
        $m = [regex]::Match($body, "<HighGrade>([^<]*)</HighGrade>")
        if ($m.Success) { $grades += $m.Groups[1].Value }
        foreach ($hs in [regex]::Matches($body, "<HighScore>.*?</HighScore>", "Singleline")) {
            $sc = [regex]::Match($hs.Value, "<Score>(\d+)</Score>").Groups[1].Value
            $dt = [regex]::Match($hs.Value, "<DateTime>([^<]*)</DateTime>")
            $date = ""
            if ($dt.Success) { $date = $dt.Groups[1].Value }
            $key = $sc + "|" + $date
            if ($seen.ContainsKey($key)) { continue }
            $seen[$key] = $true
            $scores.Add([pscustomobject]@{ Score = [long]$sc; Date = $date; Text = $hs.Value })
        }
    }
    $scores.Sort([System.Comparison[object]]{
        param($x, $y)
        $c = $y.Score.CompareTo($x.Score)
        if ($c -ne 0) { return $c }
        return [string]::CompareOrdinal($x.Date, $y.Date)
    })
    $lines = New-Object System.Collections.Generic.List[string]
    $lines.Add("<HighScoreList>"); $lines.Add("<NumTimesPlayed>$played</NumTimesPlayed>")
    if ($last) { $lines.Add("<LastPlayed>$last</LastPlayed>") }
    if ($grades.Count -gt 0) {
        $best = $grades[0]
        foreach ($g in $grades) { if ((Get-GradeRank $g) -lt (Get-GradeRank $best)) { $best = $g } }
        $lines.Add("<HighGrade>$best</HighGrade>")
    }
    for ($i = 0; $i -lt [math]::Min($script:MaxScoresPerList, $scores.Count); $i++) { $lines.Add($scores[$i].Text) }
    $lines.Add("</HighScoreList>")
    $bestScore = 0
    if ($scores.Count -gt 0) { $bestScore = $scores[0].Score }
    return @{ Text = ($lines -join "`n"); Best = $bestScore }
}

function New-StepsTag([string]$stepsType, [string]$diff, [string]$md5) {
    # 0.5.0 の書き方: dance-single → ChartType dance_single / StepsType StepsType_Dance_Single
    $chart = $stepsType.Replace("-", "_")
    $st = "StepsType_" + (($stepsType.Split("-") | ForEach-Object { if ($_.Length -gt 0) { $_.Substring(0, 1).ToUpperInvariant() + $_.Substring(1).ToLowerInvariant() } else { $_ } }) -join "_")
    return "<Steps ChartType='$chart' Difficulty='$diff' MD5Hash='$md5' StepsType='$st'>"
}

function Get-SongRel([string]$attrDir) {
    $i = $attrDir.IndexOf("Songs/")
    return [System.Net.WebUtility]::HtmlDecode($attrDir.Substring($i + 6))
}

# 0.4.19 の Stats.xml の文字列を、0.5.0 で読ませる形へ。戻り値 @{ Text; Report }
function Convert-ProfileStats([string]$text, [string[]]$songRoots) {
    $script:Conv = @{ Charts = 0; Merged = 0; WithMd5 = 0; KeptOld = New-Object System.Collections.ArrayList; Best = @{} }
    $script:ConvRoots = $songRoots
    $open = $text.IndexOf("<SongScores>"); $close = $text.IndexOf("</SongScores>")
    if ($open -lt 0 -or $close -lt 0) { return @{ Text = $text; Report = $script:Conv } }
    $section = $text.Substring($open + 12, $close - $open - 12)
    $evaluator = [System.Text.RegularExpressions.MatchEvaluator]{
        param($m)
        $attrDir = $m.Groups[1].Value
        $rel = Get-SongRel $attrDir
        $groups = @{}; $order = New-Object System.Collections.Generic.List[string]
        foreach ($st in [regex]::Matches($m.Groups[2].Value, "<Steps ([^>]*)>(.*?)</Steps>", "Singleline")) {
            $a = @{}
            foreach ($kv in [regex]::Matches($st.Groups[1].Value, "(\w+)='([^']*)'")) { $a[$kv.Groups[1].Value] = $kv.Groups[2].Value }
            $key = [string]$a["StepsType"] + "|" + [string]$a["Difficulty"] + "|" + [string]$a["OnlineDescription"]
            if (-not $groups.ContainsKey($key)) {
                $groups[$key] = @{ Tag = "<Steps " + $st.Groups[1].Value + ">"; Bodies = New-Object System.Collections.ArrayList; Type = [string]$a["StepsType"]; Diff = [string]$a["Difficulty"]; Desc = [string]$a["OnlineDescription"] }
                $order.Add($key)
            }
            [void]$groups[$key].Bodies.Add($st.Groups[2].Value)
        }
        $parts = New-Object System.Collections.Generic.List[string]
        foreach ($key in $order) {
            $g = $groups[$key]
            $merged = Merge-ScoreLists $g.Bodies
            $script:Conv.Charts++
            $script:Conv.Merged += $g.Bodies.Count - 1
            $cands = @(Get-ChartHashes $script:ConvRoots $rel | Where-Object { $_.Type -ceq $g.Type -and $_.Diff.ToLowerInvariant() -eq $g.Diff.ToLowerInvariant() })
            if ($cands.Count -gt 1) { $cands = @($cands | Where-Object { $_.Desc -ceq $g.Desc }); if ($cands.Count -gt 1) { $cands = @() } }
            if ($cands.Count -eq 1) { $tag = New-StepsTag $g.Type $g.Diff $cands[0].Hash; $script:Conv.WithMd5++ }
            else { $tag = $g.Tag; [void]$script:Conv.KeptOld.Add($rel + " " + $key) }
            $script:Conv.Best[$rel + "|" + $key] = $merged.Best
            $parts.Add($tag + "`n" + $merged.Text + "`n</Steps>")
        }
        # 曲の場所の書き方(Songs/ か AdditionalSongs/)は、あとで Repair-StatsText が 0.5.0 の設定に合わせる
        return "<Song Dir='" + $attrDir + "'>`n" + ($parts -join "`n") + "`n</Song>"
    }
    $newSection = [regex]::Replace($section, "<Song Dir='([^']*)'>(.*?)</Song>", $evaluator, "Singleline")
    return @{ Text = $text.Substring(0, $open + 12) + $newSection + $text.Substring($close); Report = $script:Conv }
}

# 0.5.0 の Stats.xml の文字列を、0.4.19 で読める書き方へ(逆向き)。
# 0.4.19 は 0.5.0 の書き方の記録(StepsType='StepsType_…' / MD5Hash)を読めず、保存のときに捨てる(10/29 開発機で確認)。
# OnlineHash と説明(OnlineDescription)は譜面ファイルから作る(Get-OnlineHash)。譜面が見つからなければ 2147483647。
# 戻り値 @{ Text; Charts; Merged }
function Convert-StatsTo04([string]$text, [string[]]$songRoots) {
    $script:Rev = @{ Charts = 0; Merged = 0 }; $script:RevRoots = $songRoots
    $toOld = {
        param([string]$st)
        $t = $st -replace "^StepsType_", ""
        return ($t.ToLowerInvariant() -replace "_", "-")
    }
    $script:RevToOld = $toOld
    $evSong = [System.Text.RegularExpressions.MatchEvaluator]{
        param($m)
        $rel = Get-SongRel $m.Groups[1].Value
        $groups = @{}; $order = New-Object System.Collections.Generic.List[string]
        foreach ($st in [regex]::Matches($m.Groups[2].Value, "<Steps ([^>]*)>(.*?)</Steps>", "Singleline")) {
            $a = @{}
            foreach ($kv in [regex]::Matches($st.Groups[1].Value, "(\w+)='([^']*)'")) { $a[$kv.Groups[1].Value] = $kv.Groups[2].Value }
            if ($a.ContainsKey("MD5Hash") -or ([string]$a["StepsType"]).StartsWith("StepsType_")) {
                $type = & $script:RevToOld ([string]$a["StepsType"])
                $desc = ""; $online = "2147483647"
                $c = @(Get-ChartHashes $script:RevRoots $rel | Where-Object { $_.Hash -eq $a["MD5Hash"] })
                if ($c.Count -eq 0) { $c = @(Get-ChartHashes $script:RevRoots $rel | Where-Object { $_.Type -ceq $type -and $_.Diff.ToLowerInvariant() -eq ([string]$a["Difficulty"]).ToLowerInvariant() }) }
                if ($c.Count -eq 1) { $desc = $c[0].Desc; $online = $c[0].Online }
                $tag = "Difficulty='" + $a["Difficulty"] + "' OnlineDescription='" + [System.Security.SecurityElement]::Escape($desc) + "' OnlineHash='" + $online + "' StepsType='" + $type + "'"
            } else { $tag = $st.Groups[1].Value }
            if (-not $groups.ContainsKey($tag)) { $groups[$tag] = New-Object System.Collections.ArrayList; $order.Add($tag) }
            [void]$groups[$tag].Add($st.Groups[2].Value)
        }
        $parts = foreach ($tag in $order) {
            $script:Rev.Charts++
            $script:Rev.Merged += $groups[$tag].Count - 1
            "<Steps " + $tag + ">`n" + (Merge-ScoreLists $groups[$tag]).Text + "`n</Steps>"
        }
        return "<Song Dir='" + $m.Groups[1].Value + "'>`n" + (@($parts) -join "`n") + "`n</Song>"
    }
    $text = [regex]::Replace($text, "<Song Dir='([^']*)'>(.*?)</Song>", $evSong, "Singleline")
    $evTrail = [System.Text.RegularExpressions.MatchEvaluator]{
        param($m)
        $a = $m.Groups[1].Value
        if ($a -notmatch "StepsType='StepsType_") { return $m.Value }
        $diff = [regex]::Match($a, "CourseDifficulty='([^']*)'").Groups[1].Value
        $st = [regex]::Match($a, "StepsType='([^']*)'").Groups[1].Value
        return "<Trail CourseDifficulty='" + $diff + "' StepsType='" + (& $script:RevToOld $st) + "'>"
    }
    $text = [regex]::Replace($text, "<Trail ([^>]*)>", $evTrail)
    $r = Merge-Blocks $text "Course" "Path" "Trail"
    return @{ Text = $r.Text; Charts = $script:Rev.Charts; Merged = $script:Rev.Merged }
}

# 元の各譜面の自己ベスト(取り込み後に下がっていないかの検査用)
function Get-SourceBests([string]$text) {
    $best = @{}
    $open = $text.IndexOf("<SongScores>"); $close = $text.IndexOf("</SongScores>")
    if ($open -lt 0) { return $best }
    $section = $text.Substring($open, $close - $open)
    foreach ($m in [regex]::Matches($section, "<Song Dir='([^']*)'>(.*?)</Song>", "Singleline")) {
        $rel = Get-SongRel $m.Groups[1].Value
        foreach ($st in [regex]::Matches($m.Groups[2].Value, "<Steps ([^>]*)>(.*?)</Steps>", "Singleline")) {
            $a = @{}
            foreach ($kv in [regex]::Matches($st.Groups[1].Value, "(\w+)='([^']*)'")) { $a[$kv.Groups[1].Value] = $kv.Groups[2].Value }
            $k = $rel + "|" + [string]$a["StepsType"] + "|" + [string]$a["Difficulty"] + "|" + [string]$a["OnlineDescription"]
            $v = 0
            if ($best.ContainsKey($k)) { $v = $best[$k] }
            foreach ($sc in [regex]::Matches($st.Groups[2].Value, "<Score>(\d+)</Score>")) { if ([long]$sc.Groups[1].Value -gt $v) { $v = [long]$sc.Groups[1].Value } }
            $best[$k] = $v
        }
    }
    return $best
}

function Get-ProfileInfo([string]$dir) {
    $name = ""; $guid = ""; $songs = 0
    $ed = Join-Path $dir "Editable.ini"
    if (Test-Path -LiteralPath $ed) {
        foreach ($line in [System.IO.File]::ReadAllLines($ed, [System.Text.Encoding]::UTF8)) { if ($line.StartsWith("DisplayName=")) { $name = $line.Substring(12) } }
    }
    $st = Join-Path $dir "Stats.xml"
    if (Test-Path -LiteralPath $st) {
        $t = [System.IO.File]::ReadAllText($st, [System.Text.Encoding]::UTF8)
        $m = [regex]::Match($t, "<Guid>([^<]*)</Guid>")
        if ($m.Success) { $guid = $m.Groups[1].Value }
        $songs = [regex]::Matches($t, "<Song Dir=").Count
    }
    return @{ Name = $name; Guid = $guid; Songs = $songs }
}

function Get-CardId([string]$dir) {
    $p = Join-Path $dir "DDRProfileData.lua"
    if (-not (Test-Path -LiteralPath $p)) { return "" }
    $m = [regex]::Match([System.IO.File]::ReadAllText($p, [System.Text.Encoding]::UTF8), '\["CardID"\] = "([^"]*)"')
    if ($m.Success) { return $m.Groups[1].Value }
    return ""
}

# 曲フォルダの探し先: 同期先・同期元・0.5.0 の AdditionalSongFolders・両方の Songs
function Get-SongRoots($s) {
    $roots = @()
    if ($s.Sync["Songs"].Dst) { $roots += $s.Sync["Songs"].Dst }
    if ($s.Sync["Songs"].Src) { $roots += $s.Sync["Songs"].Src }
    if ($s.Root05) {
        $v = Read-PrefValue $s.Root05 "AdditionalSongFolders"
        if ($v) { $roots += @($v.Split(",") | ForEach-Object { $_.Trim().Replace("/", "\") } | Where-Object { $_ }) }
    }
    foreach ($r in @($s.Root04, $s.Root05)) { if ($r) { $roots += (Join-Path $r "Songs") } }
    return $roots
}

# 0.4.19 のプロフィール 1 人を 0.5.0 の新しい番号へ複製する。元には触らない。戻り値は新しい番号。
function Import-Profile($s, [string]$id04) {
    $src = Join-Path $s.Root04 ("Save\LocalProfiles\" + $id04)
    $root = Join-Path $s.Root05 "Save\LocalProfiles"
    if (-not (Test-Path -LiteralPath (Join-Path $src "Stats.xml"))) { throw "Stats.xml がありません: $src" }
    [void][System.IO.Directory]::CreateDirectory($root)
    $ids = @(Get-ChildItem -LiteralPath $root -Directory -Force | Where-Object { $_.Name -match '^\d{8}$' } | ForEach-Object { [int]$_.Name })
    $next = 0
    if ($ids.Count -gt 0) { $next = ($ids | Measure-Object -Maximum).Maximum + 1 }
    $newId = $next.ToString("00000000")
    $dst = Join-Path $root $newId

    $script:ChartCache = @{}
    $text = [System.Text.Encoding]::UTF8.GetString([System.IO.File]::ReadAllBytes((Join-Path $src "Stats.xml")))
    $conv = Convert-ProfileStats $text (Get-SongRoots $s)
    $mounts05 = Get-Mounts $s.Root05
    $fixed = Repair-StatsText $conv.Text $mounts05
    $conv.Text = $fixed.Text
    $xmlBody = $conv.Text.Substring($conv.Text.IndexOf("?>") + 2).Trim()
    $null = [xml]$xmlBody   # 正しい XML か(壊れていれば例外で止まる)
    $before = Get-SourceBests $text
    foreach ($k in $before.Keys) {
        $after = 0
        if ($conv.Report.Best.ContainsKey($k)) { $after = $conv.Report.Best[$k] }
        if ($after -lt $before[$k]) { throw "自己ベストスコアが下がるため中止しました: $k" }
    }

    # カードは、0.5.0 の別のプロフィールが同じものを使っているときだけ外す(ログインの取り合いになるため)
    $card = Get-CardId $src
    $clearCard = $false
    if ($card) {
        foreach ($d in @(Get-ChildItem -LiteralPath $root -Directory -Force)) { if ((Get-CardId $d.FullName) -eq $card) { $clearCard = $true } }
    }
    [void][System.IO.Directory]::CreateDirectory($dst)
    $conv.Text = [ProdShareStats]::Serialize([ProdShareStats]::Load($conv.Text))   # エンジンと同じ書き方(CRLF)にそろえる
    [System.IO.File]::WriteAllBytes((Join-Path $dst "Stats.xml"), (New-Object System.Text.UTF8Encoding($false)).GetBytes($conv.Text))
    foreach ($f in $script:ProfileFiles) {
        $p = Join-Path $src $f
        if (-not (Test-Path -LiteralPath $p)) { continue }
        $b = [System.IO.File]::ReadAllBytes($p)
        if ($f -in @("DDRProfileData.lua", "DDRFlareClears.lua")) {
            $t = (Repair-LuaText ([System.Text.Encoding]::UTF8.GetString($b)) $mounts05).Text
            if ($f -eq "DDRProfileData.lua" -and $clearCard) { $t = [regex]::Replace($t, '\["CardID"\] = "[^"]*"', '["CardID"] = ""') }
            $b = (New-Object System.Text.UTF8Encoding($false)).GetBytes($t)
        }
        [System.IO.File]::WriteAllBytes((Join-Path $dst $f), $b)
    }
    $r = $conv.Report
    Write-Log ("プロフィールを複製しました: 0.4.19 の $id04 → 0.5.0 の $newId(譜面 " + $r.Charts + "、重複をまとめた " + $r.Merged + " 件、0.5.0 の識別子を付けた " + $r.WithMd5 + "、そのまま " + $r.KeptOld.Count + ")")
    foreach ($k in ($r.KeptOld | Select-Object -First 10)) { Write-Log ("  識別子を付けられなかった譜面: " + $k) }
    if ($clearCard) { Write-Log ("  カード " + $card + " は 0.5.0 の別のプロフィールが使っているので、複製側では外しました") }
    return $newId
}

# ---------------------------------------------------------------- 成績の曲・コースの場所を今の設定に合わせる
# 成績は曲を「Songs/グループ/曲/」(本体の Songs、または AdditionalFolders の中の Songs)か
# 「AdditionalSongs/グループ/曲/」(AdditionalSongFolders)で覚えている。曲の置き場所の設定を変えると
# 書き方が合わなくなり、成績が白紙に見える(10/29 本番機)。今の設定で曲が実際にある方へ書き換える。
# コース(Courses/ と AdditionalCourses/)とテーマの記録(DDRProfileData.lua / DDRFlareClears.lua の "/Songs/…")も同じ。

function Get-PrefList([string]$root, [string]$key) {
    $v = Read-PrefValue $root $key
    if (-not $v) { return @() }
    return @($v.Split(",") | ForEach-Object { $_.Trim().Replace("/", "\").TrimEnd("\") } | Where-Object { $_ })
}

# その版から見た曲・コースの置き場所
function Get-Mounts([string]$root) {
    $af = Get-PrefList $root "AdditionalFolders"
    return @{
        Songs      = @((Join-Path $root "Songs")) + @($af | ForEach-Object { Join-Path $_ "Songs" })
        AddSongs   = Get-PrefList $root "AdditionalSongFolders"
        Courses    = @((Join-Path $root "Courses")) + @($af | ForEach-Object { Join-Path $_ "Courses" })
        AddCourses = Get-PrefList $root "AdditionalCourseFolders"
    }
}

function Test-InRoots($roots, [string]$rel, [switch]$File) {
    $p = $rel.TrimEnd("/").Replace("/", "\")
    foreach ($r in $roots) {
        if (-not $r) { continue }
        $full = Join-Path $r $p
        if ($File) { if ([System.IO.File]::Exists($full)) { return $true } }
        elseif ([System.IO.Directory]::Exists($full)) { return $true }
    }
    return $false
}

# "Songs/" か "AdditionalSongs/" か。今の書き方の場所にあればそのまま、無ければもう一方にあるか見る。どちらにも無ければ今のまま。
function Resolve-Prefix($mounts, [string]$kind, [string]$prefix, [string]$rel) {
    $isFile = ($kind -eq "Courses")
    $main = $mounts[$kind]; $add = $mounts["Add" + $kind]
    $mainName = $kind + "/"; $addName = "Additional" + $kind + "/"
    if ($prefix -eq $mainName -and (Test-InRoots $main $rel -File:$isFile)) { return $prefix }
    if ($prefix -eq $addName -and (Test-InRoots $add $rel -File:$isFile)) { return $prefix }
    if ($prefix -eq $mainName -and (Test-InRoots $add $rel -File:$isFile)) { return $addName }
    if ($prefix -eq $addName -and (Test-InRoots $main $rel -File:$isFile)) { return $mainName }
    return $prefix
}

# 同じ曲 / コースの記録が 2 つになったら 1 つにまとめる(中の譜面 / Trail は同じ見出しどうしで合わせる)
function Merge-Blocks([string]$section, [string]$elem, [string]$attr, [string]$child) {
    $pattern = "<" + $elem + " " + $attr + "='([^']*)'>(.*?)</" + $elem + ">"
    $all = [regex]::Matches($section, $pattern, "Singleline")
    $count = @{}
    foreach ($m in $all) { $k = $m.Groups[1].Value; if ($count.ContainsKey($k)) { $count[$k]++ } else { $count[$k] = 1 } }
    $dups = @($count.Keys | Where-Object { $count[$_] -gt 1 })
    if ($dups.Count -eq 0) { return @{ Text = $section; Merged = 0 } }
    $children = @{}
    foreach ($m in $all) {
        $k = $m.Groups[1].Value
        if ($count[$k] -lt 2) { continue }
        if (-not $children.ContainsKey($k)) { $children[$k] = @{ Order = New-Object System.Collections.Generic.List[string]; Bodies = @{} } }
        foreach ($c in [regex]::Matches($m.Groups[2].Value, "<" + $child + " ([^>]*)>(.*?)</" + $child + ">", "Singleline")) {
            $tag = $c.Groups[1].Value
            if (-not $children[$k].Bodies.ContainsKey($tag)) { $children[$k].Order.Add($tag); $children[$k].Bodies[$tag] = New-Object System.Collections.ArrayList }
            [void]$children[$k].Bodies[$tag].Add($c.Groups[2].Value)
        }
    }
    $script:MergeDone = @{}
    $script:MergeChildren = $children; $script:MergeElem = $elem; $script:MergeAttr = $attr; $script:MergeChild = $child
    $ev = [System.Text.RegularExpressions.MatchEvaluator]{
        param($m)
        $k = $m.Groups[1].Value
        if (-not $script:MergeChildren.ContainsKey($k)) { return $m.Value }
        if ($script:MergeDone.ContainsKey($k)) { return "" }
        $script:MergeDone[$k] = $true
        $info = $script:MergeChildren[$k]
        $parts = foreach ($tag in $info.Order) {
            $merged = Merge-ScoreLists $info.Bodies[$tag]
            "<" + $script:MergeChild + " " + $tag + ">`n" + $merged.Text + "`n</" + $script:MergeChild + ">"
        }
        return "<" + $script:MergeElem + " " + $script:MergeAttr + "='" + $k + "'>`n" + (@($parts) -join "`n") + "`n</" + $script:MergeElem + ">"
    }
    $text = [regex]::Replace($section, $pattern, $ev, "Singleline")
    $text = [regex]::Replace($text, "\n\s*\n", "`n")
    return @{ Text = $text; Merged = $dups.Count }
}

# Stats.xml の曲・コースの場所を書き換える。戻り値 @{ Text; Changed; Merged }
function Repair-StatsText([string]$text, $mounts) {
    $script:RepairMounts = $mounts; $script:RepairChanged = 0
    $evSong = [System.Text.RegularExpressions.MatchEvaluator]{
        param($m)
        $pre = $m.Groups[2].Value; $rel = [System.Net.WebUtility]::HtmlDecode($m.Groups[3].Value)
        $new = Resolve-Prefix $script:RepairMounts "Songs" $pre $rel
        if ($new -ne $pre) { $script:RepairChanged++ }
        return $m.Groups[1].Value + $new + $m.Groups[3].Value + "'"
    }
    $text = [regex]::Replace($text, "(<Song Dir=')((?:Additional)?Songs/)([^']*)'", $evSong)
    $evCourse = [System.Text.RegularExpressions.MatchEvaluator]{
        param($m)
        $pre = $m.Groups[2].Value; $rel = [System.Net.WebUtility]::HtmlDecode($m.Groups[3].Value)
        $new = Resolve-Prefix $script:RepairMounts "Courses" $pre $rel
        if ($new -ne $pre) { $script:RepairChanged++ }
        return $m.Groups[1].Value + $new + $m.Groups[3].Value + "'"
    }
    $text = [regex]::Replace($text, "(<Course Path=')((?:Additional)?Courses/)([^']*)'", $evCourse)
    $merged = 0
    foreach ($sec in @(@("SongScores", "Song", "Dir", "Steps"), @("CourseScores", "Course", "Path", "Trail"))) {
        $open = $text.IndexOf("<" + $sec[0] + ">"); $close = $text.IndexOf("</" + $sec[0] + ">")
        if ($open -lt 0 -or $close -lt 0) { continue }
        $start = $open + $sec[0].Length + 2
        $r = Merge-Blocks $text.Substring($start, $close - $start) $sec[1] $sec[2] $sec[3]
        $text = $text.Substring(0, $start) + $r.Text + $text.Substring($close)
        $merged += $r.Merged
    }
    return @{ Text = $text; Changed = $script:RepairChanged; Merged = $merged }
}

function Get-FlareRank([string]$v) { if ($v -eq "EX") { return 10 }; $n = 0; [void][int]::TryParse($v, [ref]$n); return $n }

# テーマの記録(Lua)の "/Songs/…" "/AdditionalSongs/…" を書き換え、フレアの記録が同じ曲で 2 つになったら高い方を残す
function Repair-LuaText([string]$text, $mounts) {
    $script:RepairMounts = $mounts; $script:RepairChanged = 0
    $ev = [System.Text.RegularExpressions.MatchEvaluator]{
        param($m)
        $pre = $m.Groups[1].Value; $rel = $m.Groups[2].Value
        $new = Resolve-Prefix $script:RepairMounts "Songs" $pre $rel
        if ($new -ne $pre) { $script:RepairChanged++ }
        return '"/' + $new + $rel + '"'
    }
    $text = [regex]::Replace($text, '"/((?:Additional)?Songs/)([^"]*)"', $ev)
    $pattern = '(?m)^([ \t]*)\["(/[^"]+)"\] = \{([^{}]*)\}[ \t]*,?[ \t]*\r?\n'
    $all = [regex]::Matches($text, $pattern)
    $vals = @{}; $cnt = @{}
    foreach ($m in $all) {
        $k = $m.Groups[2].Value
        if ($cnt.ContainsKey($k)) { $cnt[$k]++ } else { $cnt[$k] = 1; $vals[$k] = [ordered]@{} }
        foreach ($p in [regex]::Matches($m.Groups[3].Value, '\["([^"]+)"\] = "([^"]*)"')) {
            $d = $p.Groups[1].Value; $v = $p.Groups[2].Value
            if (-not $vals[$k].Contains($d) -or (Get-FlareRank $v) -gt (Get-FlareRank $vals[$k][$d])) { $vals[$k][$d] = $v }
        }
    }
    $merged = @($cnt.Keys | Where-Object { $cnt[$_] -gt 1 }).Count
    if ($merged -gt 0) {
        $script:LuaVals = $vals; $script:LuaCnt = $cnt; $script:LuaDone = @{}
        $ev2 = [System.Text.RegularExpressions.MatchEvaluator]{
            param($m)
            $k = $m.Groups[2].Value
            if ($script:LuaCnt[$k] -lt 2) { return $m.Value }
            if ($script:LuaDone.ContainsKey($k)) { return "" }
            $script:LuaDone[$k] = $true
            $ind = $m.Groups[1].Value
            $nl = "`n"
            if ($m.Value.EndsWith("`r`n")) { $nl = "`r`n" }
            $lines = @($ind + '["' + $k + '"] = {')
            foreach ($d in $script:LuaVals[$k].Keys) { $lines += ($ind + '  ["' + $d + '"] = "' + $script:LuaVals[$k][$d] + '",') }
            $lines += ($ind + '},')
            return ($lines -join $nl) + $nl
        }
        $text = [regex]::Replace($text, $pattern, $ev2)
    }
    return @{ Text = $text; Changed = $script:RepairChanged; Merged = $merged }
}

# 曲ごとの自己ベスト(書き換えの前後で下がっていないかの検査用。曲の場所の書き方は無視する)
function Get-BestsByChart([string]$text) {
    $best = @{}
    foreach ($m in [regex]::Matches($text, "<Song Dir='(?:Additional)?Songs/([^']*)'>(.*?)</Song>", "Singleline")) {
        foreach ($st in [regex]::Matches($m.Groups[2].Value, "<Steps ([^>]*)>(.*?)</Steps>", "Singleline")) {
            $k = $m.Groups[1].Value + "|" + $st.Groups[1].Value
            $v = 0
            if ($best.ContainsKey($k)) { $v = $best[$k] }
            foreach ($sc in [regex]::Matches($st.Groups[2].Value, "<Score>(\d+)</Score>")) { if ([long]$sc.Groups[1].Value -gt $v) { $v = [long]$sc.Groups[1].Value } }
            $best[$k] = $v
        }
    }
    return $best
}

# 1 つのプロフィールのフォルダを直す。変えたファイルは $backupDir へ控える。戻り値は説明(変更なしなら空)
function Repair-ProfileDir([string]$dir, $mounts, [string]$backupDir) {
    $notes = @()
    $st = Join-Path $dir "Stats.xml"
    $writes = @{}
    if (Test-Path -LiteralPath $st) {
        $text = [System.Text.Encoding]::UTF8.GetString([System.IO.File]::ReadAllBytes($st))
        $r = Repair-StatsText $text $mounts
        if ($r.Text -ne $text) {
            $null = [xml]($r.Text.Substring($r.Text.IndexOf("?>") + 2).Trim())
            $before = Get-BestsByChart $text; $after = Get-BestsByChart $r.Text
            foreach ($k in $before.Keys) {
                $v = 0
                if ($after.ContainsKey($k)) { $v = $after[$k] }
                if ($v -lt $before[$k]) { throw "自己ベストスコアが下がるため中止しました: $dir $k" }
            }
            $writes["Stats.xml"] = $r.Text
            $notes += ("成績 " + $r.Changed + " 件の場所を書き換え、" + $r.Merged + " 曲をまとめた")
        }
    }
    foreach ($f in @("DDRProfileData.lua", "DDRFlareClears.lua")) {
        $p = Join-Path $dir $f
        if (-not (Test-Path -LiteralPath $p)) { continue }
        $text = [System.Text.Encoding]::UTF8.GetString([System.IO.File]::ReadAllBytes($p))
        $r = Repair-LuaText $text $mounts
        if ($r.Text -ne $text) { $writes[$f] = $r.Text; $notes += ($f + " " + $r.Changed + " 件") }
    }
    if ($writes.Count -eq 0) { return "" }
    [void][System.IO.Directory]::CreateDirectory($backupDir)
    foreach ($f in $writes.Keys) {
        Copy-Item -LiteralPath (Join-Path $dir $f) -Destination (Join-Path $backupDir $f)
        [System.IO.File]::WriteAllBytes((Join-Path $dir $f), (New-Object System.Text.UTF8Encoding($false)).GetBytes($writes[$f]))
    }
    return ($notes -join " / ")
}

# 両方の版の全プロフィールと筐体の記録を直す
function Repair-AllProfiles($s) {
    if (Test-GameRunning) { Show-Info "ゲームが起動中です。終了してから実行してください。"; return }
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $total = 0
    foreach ($root in @($s.Root05, $s.Root04)) {
        if (-not (Test-OutFoxRoot $root)) { continue }
        $mounts = Get-Mounts $root
        Write-Log ((Split-Path -Leaf $root) + " の曲の置き場所: Songs=" + ($mounts.Songs -join ";") + " / AdditionalSongs=" + ($mounts.AddSongs -join ";"))
        $dirs = @()
        $lp = Join-Path $root "Save\LocalProfiles"
        if (Test-Path -LiteralPath $lp) { $dirs += @(Get-ChildItem -LiteralPath $lp -Directory -Force | ForEach-Object { $_.FullName }) }
        $mp = Join-Path $root "Save\MachineProfile"
        if (Test-Path -LiteralPath $mp) { $dirs += $mp }
        foreach ($d in $dirs) {
            $rel = $d.Substring($root.TrimEnd("\").Length + 1)
            $backup = Join-Path $root ("Save\曲の場所の補正前\" + $stamp + "\" + (Split-Path -Leaf $d))
            try {
                $msg = Repair-ProfileDir $d $mounts $backup
                if ($msg) { $total++; Write-Log ("  " + $rel + ": " + $msg + "(元: " + $backup + ")") }
            } catch { Write-Log ("  失敗: " + $rel + " … " + $_.Exception.Message) }
        }
    }
    if ($total -eq 0) { Show-Info "書き換えが必要な記録はありませんでした。" }
    else { Show-Info ($total.ToString() + " 件のプロフィール / 筐体の記録を直しました。元のファイルは各版の Save\曲の場所の補正前 に控えています。") }
}

# ---------------------------------------------------------------- 起動前のセーブの合わせ込み(両方の版)
# 同じ人(Guid が同じ)の 0.4.19 / 0.5.0 のプロフィールを 1 つの記録に合わせ、両方へ書き戻す。筐体の記録(MachineProfile)も同じ。
#  - スコア: 譜面ごとに両方を合わせ、重複を除いて上位 3 件(筐体は 10 件)
#  - プレー回数・総プレー曲数などの累計: 0.4.19 + 0.5.0 - 前回合わせた値(前回の結果は Tools_prod_share_saves\ に保存)
#  - 名前・オプション・最終プレー日など: 新しく遊ばれた側(Stats.xml の更新時刻)
#  - テーマの記録: DDRProfileData.lua(リーグ・段位・オプション)と Editable.ini は新しい側、フレア(DDRFlareClears.lua)は高い方
#  - 書き換える前のファイルは Tools_prod_share_saves\backup\<日時>\ に控える(直近 10 回分)。自己ベストが下がるなら書かない
#  - 相手の版にいない人は、相手の版へ新しく作る
$script:SaveSyncDir = Join-Path $script:Here "Tools_prod_share_saves"
$script:KeepBackups = 10

function Read-Utf8([string]$p) { return [System.Text.Encoding]::UTF8.GetString([System.IO.File]::ReadAllBytes($p)) }
function Write-Utf8([string]$p, [string]$t) { [System.IO.File]::WriteAllBytes($p, (New-Object System.Text.UTF8Encoding($false)).GetBytes($t)) }

function Get-ProfileMap([string]$root) {
    $map = [ordered]@{}
    $lp = Join-Path $root "Save\LocalProfiles"
    if (-not (Test-Path -LiteralPath $lp)) { return $map }
    foreach ($d in @(Get-ChildItem -LiteralPath $lp -Directory -Force | Where-Object { $_.Name -match '^\d{8}$' } | Sort-Object Name)) {
        if (-not (Test-Path -LiteralPath (Join-Path $d.FullName "Stats.xml"))) { continue }
        $g = (Get-ProfileInfo $d.FullName).Guid
        if ($g -and -not $map.Contains($g)) { $map[$g] = $d.FullName }
    }
    return $map
}

# 0.5.0 のプロフィール 1 人を 0.4.19 の新しい番号へ複製する(Import-Profile の逆)。戻り値は新しいフォルダ。
function Export-Profile04($s, [string]$dir05) {
    $root = Join-Path $s.Root04 "Save\LocalProfiles"
    $ids = @(Get-ChildItem -LiteralPath $root -Directory -Force | Where-Object { $_.Name -match '^\d{8}$' } | ForEach-Object { [int]$_.Name })
    $next = 0
    if ($ids.Count -gt 0) { $next = ($ids | Measure-Object -Maximum).Maximum + 1 }
    $dst = Join-Path $root $next.ToString("00000000")
    $mounts04 = Get-Mounts $s.Root04
    $t = (Convert-StatsTo04 (Read-Utf8 (Join-Path $dir05 "Stats.xml")) (Get-SongRoots $s)).Text
    $t = [ProdShareStats]::Serialize([ProdShareStats]::Load((Repair-StatsText $t $mounts04).Text))
    $card = Get-CardId $dir05
    $clearCard = $false
    if ($card) { foreach ($d in @(Get-ChildItem -LiteralPath $root -Directory -Force)) { if ((Get-CardId $d.FullName) -eq $card) { $clearCard = $true } } }
    [void][System.IO.Directory]::CreateDirectory($dst)
    Write-Utf8 (Join-Path $dst "Stats.xml") $t
    foreach ($f in $script:ProfileFiles) {
        $p = Join-Path $dir05 $f
        if (-not (Test-Path -LiteralPath $p)) { continue }
        if ($f -in @("DDRProfileData.lua", "DDRFlareClears.lua")) {
            $lt = (Repair-LuaText (Read-Utf8 $p) $mounts04).Text
            if ($f -eq "DDRProfileData.lua" -and $clearCard) { $lt = [regex]::Replace($lt, '\["CardID"\] = "[^"]*"', '["CardID"] = ""') }
            Write-Utf8 (Join-Path $dst $f) $lt
        } else { Copy-Item -LiteralPath $p -Destination (Join-Path $dst $f) }
    }
    Write-Log ("プロフィールを複製しました: 0.5.0 の " + (Split-Path -Leaf $dir05) + " → 0.4.19 の " + (Split-Path -Leaf $dst))
    return $dst
}

# フレアの記録を両方合わせる(譜面ごとに高い方)。曲の場所の書き方は、書き戻す側で Repair-LuaText がそろえる
function Merge-FlareText([string]$a, [string]$b) {
    $vals = [ordered]@{}
    foreach ($t in @($a, $b)) {
        foreach ($m in [regex]::Matches($t, '(?m)^[ \t]*\["/(?:Additional)?Songs/([^"]*)"\] = \{([^{}]*)\}')) {
            $rel = $m.Groups[1].Value
            if (-not $vals.Contains($rel)) { $vals[$rel] = [ordered]@{} }
            foreach ($p in [regex]::Matches($m.Groups[2].Value, '\["([^"]+)"\] = "([^"]*)"')) {
                $d = $p.Groups[1].Value; $v = $p.Groups[2].Value
                if (-not $vals[$rel].Contains($d) -or (Get-FlareRank $v) -gt (Get-FlareRank $vals[$rel][$d])) { $vals[$rel][$d] = $v }
            }
        }
    }
    $lines = New-Object System.Collections.Generic.List[string]
    $lines.Add("return {")
    foreach ($rel in $vals.Keys) {
        $lines.Add('  ["/Songs/' + $rel + '"] = {')
        foreach ($d in $vals[$rel].Keys) { $lines.Add('    ["' + $d + '"] = "' + $vals[$rel][$d] + '",') }
        $lines.Add("  },")
    }
    $lines.Add("}")
    return ($lines -join "`n") + "`n"
}

function Set-CardId([string]$text, [string]$card) {
    if ($text -match '\["CardID"\] = "') { return [regex]::Replace($text, '\["CardID"\] = "[^"]*"', ('["CardID"] = "' + $card + '"')) }
    return $text
}

# 1 組(または筐体の記録)を合わせる。戻り値は説明。自己ベストが下がるなら例外で止まる(何も書かない)
function Sync-SavePair($s, [string]$dir04, [string]$dir05, [string]$key, [string]$backupRoot, [switch]$Machine) {
    $mounts04 = Get-Mounts $s.Root04; $mounts05 = Get-Mounts $s.Root05
    $roots = Get-SongRoots $s
    $st4 = Join-Path $dir04 "Stats.xml"; $st5 = Join-Path $dir05 "Stats.xml"
    $t4 = Read-Utf8 $st4; $t5 = Read-Utf8 $st5
    $baseFile = Join-Path $script:SaveSyncDir ($key + ".xml")
    $stateFile = Join-Path $script:SaveSyncDir ($key + ".state")
    $luaFiles = @("DDRProfileData.lua", "Editable.ini", "DDRFlareClears.lua")
    $fingerprint = ""
    foreach ($dir in @($dir04, $dir05)) {
        foreach ($f in @("Stats.xml") + $luaFiles) { $p = Join-Path $dir $f; if (Test-Path -LiteralPath $p) { $fingerprint += (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash } else { $fingerprint += "-" } }
    }
    # 前回合わせた後どちらの版でも遊んでいなければ何もしない(起動を待たせないため)
    if ((Test-Path -LiteralPath $baseFile) -and (Test-Path -LiteralPath $stateFile) -and (Read-Utf8 $stateFile) -eq $fingerprint) { return "前回から変更なし" }
    # 空の配列は関数から返すと $null になるので、C# 側は null を空として扱う
    $m4 = @{ S = [string[]]@($mounts04.Songs); A = [string[]]@($mounts04.AddSongs); C = [string[]]@($mounts04.Courses); D = [string[]]@($mounts04.AddCourses) }
    $m5 = @{ S = [string[]]@($mounts05.Songs); A = [string[]]@($mounts05.AddSongs); C = [string[]]@($mounts05.Courses); D = [string[]]@($mounts05.AddCourses) }
    $rootsArr = [string[]]@($roots)
    if ($Machine) { [ProdShareStats]::MaxScores = 10 } else { [ProdShareStats]::MaxScores = 3 }
    try {
        # どちらも 0.5.0 の書き方・0.5.0 の曲の場所の書き方にそろえ(同じ譜面の記録は 1 つに)、合わせてから、0.4.19 用に戻す
        $n4 = [ProdShareStats]::Normalize([ProdShareStats]::Load($t4), "05", $rootsArr, $m5.S, $m5.A, $m5.C, $m5.D)
        $n5 = [ProdShareStats]::Normalize([ProdShareStats]::Load($t5), "05", $rootsArr, $m5.S, $m5.A, $m5.C, $m5.D)
        $base = $null
        if (Test-Path -LiteralPath $baseFile) { $base = [ProdShareStats]::Load((Read-Utf8 $baseFile)) }
        $newer04 = (Get-Item -LiteralPath $st4).LastWriteTimeUtc -gt (Get-Item -LiteralPath $st5).LastWriteTimeUtc
        $merged = [ProdShareStats]::Merge($n5, $n4, $base, $newer04)
        $out5 = [ProdShareStats]::Serialize($merged)
        $out4 = [ProdShareStats]::Serialize([ProdShareStats]::Normalize($merged, "04", $rootsArr, $m4.S, $m4.A, $m4.C, $m4.D))
    } finally { [ProdShareStats]::MaxScores = 3 }
    foreach ($pair in @(@($t4, $out4, "0.4.19"), @($t5, $out5, "0.5.0"))) {
        $pre = [ProdShareStats]::Bests([ProdShareStats]::Load($pair[0])); $post = [ProdShareStats]::Bests([ProdShareStats]::Load($pair[1]))
        foreach ($k in $pre.Keys) {
            $v = 0
            if ($post.ContainsKey($k)) { $v = $post[$k] }
            if ($v -lt $pre[$k]) { throw ($pair[2] + " 側の自己ベストが下がるので合わせませんでした: " + $k + " " + $pre[$k] + " → " + $v) }
        }
    }
    $writes = @{ $dir04 = @{}; $dir05 = @{} }
    if ($out4 -cne $t4) { $writes[$dir04]["Stats.xml"] = $out4 }
    if ($out5 -cne $t5) { $writes[$dir05]["Stats.xml"] = $out5 }
    if (-not $Machine) {
        $newDir = $dir05; $oldDir = $dir04
        if ($newer04) { $newDir = $dir04; $oldDir = $dir05 }
        foreach ($f in @("DDRProfileData.lua", "Editable.ini", "DDRFlareClears.lua")) {
            $pn = Join-Path $newDir $f; $po = Join-Path $oldDir $f
            if (-not (Test-Path -LiteralPath $pn) -and -not (Test-Path -LiteralPath $po)) { continue }
            foreach ($side in @(@($dir04, $mounts04), @($dir05, $mounts05))) {
                $dir = $side[0]; $p = Join-Path $dir $f
                $cur = ""
                if (Test-Path -LiteralPath $p) { $cur = Read-Utf8 $p }
                if ($f -eq "DDRFlareClears.lua") {
                    $a = ""; $b = ""
                    if (Test-Path -LiteralPath $pn) { $a = Read-Utf8 $pn }
                    if (Test-Path -LiteralPath $po) { $b = Read-Utf8 $po }
                    $new = (Repair-LuaText (Merge-FlareText $a $b) $side[1]).Text
                } else {
                    if (-not (Test-Path -LiteralPath $pn)) { continue }
                    $new = Read-Utf8 $pn
                    if ($f -eq "DDRProfileData.lua") {
                        $new = (Repair-LuaText $new $side[1]).Text
                        $own = Get-CardId $dir   # カードはそれぞれの版の割り当てのまま(取り合いを避けるため外したものがある)
                        if (Test-Path -LiteralPath $p) { $new = Set-CardId $new $own }
                    }
                }
                if ($new -cne $cur) { $writes[$dir][$f] = $new }
            }
        }
    }
    $changed = @()
    foreach ($dir in @($dir04, $dir05)) {
        if ($writes[$dir].Count -eq 0) { continue }
        $ver = "0.5.0"
        if ($dir -eq $dir04) { $ver = "0.4.19" }
        $bk = Join-Path $backupRoot ($ver + "\" + (Split-Path -Leaf $dir))
        [void][System.IO.Directory]::CreateDirectory($bk)
        foreach ($f in $writes[$dir].Keys) {
            $p = Join-Path $dir $f
            if (Test-Path -LiteralPath $p) { Copy-Item -LiteralPath $p -Destination (Join-Path $bk $f) }
            Write-Utf8 $p $writes[$dir][$f]
        }
        $changed += ($ver + "(" + (@($writes[$dir].Keys) -join ", ") + ")")
    }
    [void][System.IO.Directory]::CreateDirectory($script:SaveSyncDir)
    Write-Utf8 $baseFile $out5
    $fingerprint = ""
    foreach ($dir in @($dir04, $dir05)) {
        foreach ($f in @("Stats.xml") + $luaFiles) { $p = Join-Path $dir $f; if (Test-Path -LiteralPath $p) { $fingerprint += (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash } else { $fingerprint += "-" } }
    }
    Write-Utf8 $stateFile $fingerprint
    if ($changed.Count -eq 0) { return "変更なし" }
    return ("書き換え: " + ($changed -join " / "))
}

# テーマが持つ「筐体内に載せる落ちた回(E)」(Save\DDRMachineFailedScores.lua。テーマの Scripts\07 MachineFailedScores.lua が書く)。
# 譜面ごとに両方の版の記録を合わせ(名前・点数・日時が同じものは 1 つ)、点数順(同点は新しい順)で上位 3 件を残す。
# エンジンの記録との整理は、その譜面のリザルトでテーマが行う。
$script:FailedScoresKeep = 3
function Merge-FailedScoresText([string]$a, [string]$b) {
    $map = @{}
    foreach ($text in @($a, $b)) {
        if (-not $text) { continue }
        $key = $null
        foreach ($line in ($text -split "`n")) {
            $line = $line.TrimEnd("`r")
            $mk = [regex]::Match($line, '^\t\[("(?:[^"\\]|\\.)*")\] = \{$')
            if ($mk.Success) {
                $key = $mk.Groups[1].Value
                if (-not $map.ContainsKey($key)) { $map[$key] = New-Object System.Collections.ArrayList }
                continue
            }
            if ($line -eq "`t},") { $key = $null; continue }
            $mr = [regex]::Match($line, '^\t\t\{ name = ("(?:[^"\\]|\\.)*"), score = ([0-9.]+), date = ("(?:[^"\\]|\\.)*"),')
            if ($key -and $mr.Success) {
                $id = $mr.Groups[1].Value + "|" + $mr.Groups[2].Value + "|" + $mr.Groups[3].Value
                $dup = $false
                foreach ($r in $map[$key]) { if ($r.Id -ceq $id) { $dup = $true } }
                if (-not $dup) { [void]$map[$key].Add([pscustomobject]@{ Id = $id; Score = [double]$mr.Groups[2].Value; Date = $mr.Groups[3].Value; Line = $line }) }
            }
        }
    }
    $out = New-Object System.Collections.Generic.List[string]
    $out.Add("-- 筐体内の記録に載せる落ちた回(E)。Scripts/07 MachineFailedScores.lua が書く。手で直さない")
    $out.Add("return {")
    $keys = [string[]]@($map.Keys)
    [Array]::Sort($keys, [StringComparer]::Ordinal)
    foreach ($k in $keys) {
        $recs = @($map[$k] | Sort-Object -Property @{ Expression = "Score"; Descending = $true }, @{ Expression = "Date"; Descending = $true } | Select-Object -First $script:FailedScoresKeep)
        if ($recs.Count -eq 0) { continue }
        $out.Add("`t[" + $k + "] = {")
        foreach ($r in $recs) { $out.Add($r.Line) }
        $out.Add("`t},")
    }
    $out.Add("}")
    return (($out -join "`n") + "`n")
}

function Sync-FailedScores($s, [string]$backupRoot) {
    $rel = "Save\DDRMachineFailedScores.lua"
    $sides = @(@{ Ver = "0.4.19"; Path = (Join-Path $s.Root04 $rel) }, @{ Ver = "0.5.0"; Path = (Join-Path $s.Root05 $rel) })
    foreach ($sd in $sides) { $sd.Text = if (Test-Path -LiteralPath $sd.Path) { [System.IO.File]::ReadAllText($sd.Path, [System.Text.Encoding]::UTF8) } else { "" } }
    if (-not $sides[0].Text -and -not $sides[1].Text) { return "無し" }
    $merged = Merge-FailedScoresText $sides[0].Text $sides[1].Text
    $changed = @()
    foreach ($sd in $sides) {
        if ($sd.Text -ceq $merged) { continue }
        if ($sd.Text) {
            $bk = Join-Path $backupRoot ($sd.Ver + "\DDRMachineFailedScores.lua")
            [void][System.IO.Directory]::CreateDirectory((Split-Path -Parent $bk))
            Copy-Item -LiteralPath $sd.Path -Destination $bk -Force
        }
        [System.IO.File]::WriteAllText($sd.Path, $merged, (New-Object System.Text.UTF8Encoding($false)))
        $changed += $sd.Ver
    }
    if ($changed.Count -eq 0) { return "変更なし" }
    return ("書き換え: " + ($changed -join " / "))
}

function Invoke-SaveSync($s) {
    if (-not (Test-OutFoxRoot $s.Root05) -or -not (Test-OutFoxRoot $s.Root04)) { Write-Log "セーブの合わせ込み: 0.5.0 と 0.4.19 のフォルダが選ばれていません"; return $false }
    if (Test-GameRunning) { Show-Info "ゲームが起動中です。終了してから実行してください。"; return $false }
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $backupRoot = Join-Path $script:SaveSyncDir ("backup\" + $stamp)
    $ok = $true
    [ProdShareStats]::ClearCache()
    Write-Log "セーブを両方の版で合わせます"
    $m04 = Get-ProfileMap $s.Root04; $m05 = Get-ProfileMap $s.Root05
    foreach ($g in @($m04.Keys)) {
        if ($m05.Contains($g)) { continue }
        try { $id = Import-Profile $s (Split-Path -Leaf $m04[$g]); $m05[$g] = Join-Path $s.Root05 ("Save\LocalProfiles\" + $id) }
        catch { $ok = $false; Write-Log ("  失敗: 0.5.0 への複製 " + $m04[$g] + " … " + $_.Exception.Message) }
    }
    foreach ($g in @($m05.Keys)) {
        if ($m04.Contains($g)) { continue }
        try { $m04[$g] = Export-Profile04 $s $m05[$g] }
        catch { $ok = $false; Write-Log ("  失敗: 0.4.19 への複製 " + $m05[$g] + " … " + $_.Exception.Message) }
    }
    foreach ($g in @($m04.Keys)) {
        if (-not $m05.Contains($g)) { continue }
        $name = (Get-ProfileInfo $m04[$g]).Name
        try {
            $msg = Sync-SavePair $s $m04[$g] $m05[$g] ("profile-" + $g) $backupRoot
            Write-Log ("  " + $name + "(0.4.19 " + (Split-Path -Leaf $m04[$g]) + " / 0.5.0 " + (Split-Path -Leaf $m05[$g]) + "): " + $msg)
        } catch { $ok = $false; Write-Log ("  失敗: " + $name + " … " + $_.Exception.Message) }
    }
    $mp04 = Join-Path $s.Root04 "Save\MachineProfile"; $mp05 = Join-Path $s.Root05 "Save\MachineProfile"
    if ((Test-Path -LiteralPath (Join-Path $mp04 "Stats.xml")) -and (Test-Path -LiteralPath (Join-Path $mp05 "Stats.xml"))) {
        try { Write-Log ("  筐体の記録: " + (Sync-SavePair $s $mp04 $mp05 "machine" $backupRoot -Machine)) }
        catch { $ok = $false; Write-Log ("  失敗: 筐体の記録 … " + $_.Exception.Message) }
    }
    try { Write-Log ("  筐体内に載せる落ちた回(E): " + (Sync-FailedScores $s $backupRoot)) }
    catch { $ok = $false; Write-Log ("  失敗: 落ちた回(E)の記録 … " + $_.Exception.Message) }
    # 控えは直近 $KeepBackups 回分
    $bkDir = Join-Path $script:SaveSyncDir "backup"
    if (Test-Path -LiteralPath $bkDir) {
        $old = @(Get-ChildItem -LiteralPath $bkDir -Directory | Sort-Object Name -Descending | Select-Object -Skip $script:KeepBackups)
        foreach ($d in $old) { Remove-Item -LiteralPath $d.FullName -Recurse -Force }
    }
    Write-Log ("セーブの合わせ込みが終わりました(控え: " + $backupRoot + ")")
    return $ok
}

# ---------------------------------------------------------------- 自己テスト(開発機で -SelfTest。本番では使わない)
