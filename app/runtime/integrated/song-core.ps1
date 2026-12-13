# =====================================================================
# Tools_songmanager.ps1 - OutFox Songs フォルダ管理ツール
#   ① 重複楽曲の検出と退避        (段階 2 で実装)
#   ② ジャンルタグの自動追記      (段階 3 で実装)
#   ③ 遊べない曲の抽出            (段階 1 = このバージョン)
#
# Windows PowerShell 5.1 + WinForms。追加インストール不要。
# 起動は Tools_songmanager.bat のダブルクリック。
# =====================================================================

param([string]$OutFoxRoot='', [switch]$GenreTab, [switch]$InitializeOnly)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

# ---------------------------------------------------------------------
# 定数
# ---------------------------------------------------------------------
$ToolDir     = Split-Path -Parent $MyInvocation.MyCommand.Path
$ScriptDir = $ToolDir; while (-not (Test-Path -LiteralPath (Join-Path $ScriptDir "Program\OutFox.exe"))) { $up = Split-Path -Parent $ScriptDir; if (-not $up) { $ScriptDir = $ToolDir; break }; $ScriptDir = $up }  # Tools\ の下に置いてもインストール直下を探す
$PrefsPath   = Join-Path $ScriptDir "Save\Preferences.ini"
if ($OutFoxRoot) { $ScriptDir = [System.IO.Path]::GetFullPath($OutFoxRoot); $PrefsPath = Join-Path $ScriptDir 'Save\Preferences.ini' }
$QuarantineDefault = Join-Path $ScriptDir ("退避\SongManager退避")
$AudioExt    = @(".ogg", ".mp3", ".wav", ".oga", ".opus", ".flac")
$MovieExt    = @(".avi", ".mp4", ".mpg", ".mpeg", ".mkv", ".mov", ".webm", ".wmv", ".flv")

$script:SongDB   = New-Object System.Collections.Generic.List[object]
$script:Issues   = New-Object System.Collections.Generic.List[object]
$script:DupGroups = New-Object System.Collections.Generic.List[object]
$script:GenreForce = $false
$script:Md5      = [System.Security.Cryptography.MD5]::Create()
$script:Utf8Strict = New-Object System.Text.UTF8Encoding($false, $true)   # 不正バイトで例外
$script:Cp932    = [System.Text.Encoding]::GetEncoding(932)

# ---------------------------------------------------------------------
# ユーティリティ
# ---------------------------------------------------------------------

function Read-SimText([string]$path) {
    # simfile は UTF-8 が標準だが、古いファイルは Shift_JIS の可能性がある。
    # 厳格 UTF-8 で読めなければ cp932 に落とす。
    $bytes = [System.IO.File]::ReadAllBytes($path)
    if ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) {
        return [System.Text.Encoding]::UTF8.GetString($bytes, 3, $bytes.Length - 3)
    }
    try { return $script:Utf8Strict.GetString($bytes) }
    catch { return $script:Cp932.GetString($bytes) }
}

function Strip-SimComments([string]$text) {
    # // 行コメントを除去(URL 等の誤爆は simfile では実質問題にならない)
    return [regex]::Replace($text, '//[^\r\n]*', '')
}

function Get-Tag([string]$text, [string]$tag) {
    # #TAG:value; の value。無ければ $null
    $m = [regex]::Match($text, "(?im)^\s*#$tag\s*:([^;]*);")
    if ($m.Success) { return $m.Groups[1].Value.Trim() }
    return $null
}

function Get-NotesHash([string]$noteData) {
    # ノーツデータを空白除去して MD5(重複比較用)
    $norm = [regex]::Replace($noteData, '\s+', '')
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($norm)
    $hash = $script:Md5.ComputeHash($bytes)
    return [BitConverter]::ToString($hash).Replace("-", "")
}

function Test-HasSteps([string]$noteData) {
    # 1=タップ 2=ホールド頭 4=ロール頭 L=リフト があれば「踏める譜面」
    return ($noteData -match '[124L]')
}

function Resolve-SongFile([string]$songDir, [string]$rel) {
    # simfile 内の相対参照を曲フォルダ基準で解決。空なら $null
    if ([string]::IsNullOrWhiteSpace($rel)) { return $null }
    $rel = $rel.Trim().Replace('/', '\')
    try {
        $p = [System.IO.Path]::GetFullPath((Join-Path $songDir $rel))
        return $p
    } catch { return $null }
}

# ---------------------------------------------------------------------
# simfile 解析
# ---------------------------------------------------------------------

function Parse-Charts-SSC([string]$text) {
    $charts = New-Object System.Collections.Generic.List[object]
    # #NOTEDATA:; 区切りでブロックに分ける
    $parts = [regex]::Split($text, '(?im)^\s*#NOTEDATA\s*:\s*;')
    for ($i = 1; $i -lt $parts.Count; $i++) {
        $blk = $parts[$i]
        $notes = ""
        $mN = [regex]::Match($blk, '(?im)^\s*#NOTES\s*:([^;]*);')
        if ($mN.Success) { $notes = $mN.Groups[1].Value }
        $meter = 0
        $mv = Get-Tag $blk "METER"
        if ($mv -match '^\d+') { $meter = [int]$matches[0] }
        $charts.Add([pscustomobject]@{
            Style      = "" + (Get-Tag $blk "STEPSTYPE")
            Difficulty = "" + (Get-Tag $blk "DIFFICULTY")
            Meter      = $meter
            HasSteps   = (Test-HasSteps $notes)
            NotesHash  = (Get-NotesHash $notes)
            ChartMusic = (Get-Tag $blk "MUSIC")   # チャート別 #MUSIC(DDR SELECTION の運び役など)
        })
    }
    return ,$charts
}

function Parse-Charts-SM([string]$text) {
    $charts = New-Object System.Collections.Generic.List[object]
    $mm = [regex]::Matches($text, '(?im)^\s*#NOTES\s*:([^;]*);')
    foreach ($m in $mm) {
        $body = $m.Groups[1].Value
        # chartType : desc : diff : meter : radar : notedata
        $parts = $body.Split(":", 6)
        if ($parts.Count -lt 6) { continue }
        $meter = 0
        if ($parts[3].Trim() -match '^\d+') { $meter = [int]$matches[0] }
        $notes = $parts[5]
        $charts.Add([pscustomobject]@{
            Style      = $parts[0].Trim()
            Difficulty = $parts[2].Trim()
            Meter      = $meter
            HasSteps   = (Test-HasSteps $notes)
            NotesHash  = (Get-NotesHash $notes)
            ChartMusic = $null
        })
    }
    return ,$charts
}

function Parse-Charts-DWI([string]$text) {
    $charts = New-Object System.Collections.Generic.List[object]
    foreach ($mode in @("SINGLE", "DOUBLE", "SOLO", "COUPLE")) {
        $mm = [regex]::Matches($text, "(?im)^\s*#$mode\s*:([^;]*);")
        foreach ($m in $mm) {
            $parts = $m.Groups[1].Value.Split(":", 3)
            if ($parts.Count -lt 3) { continue }
            $meter = 0
            if ($parts[1].Trim() -match '^\d+') { $meter = [int]$matches[0] }
            $style = "dance-single"
            if ($mode -eq "DOUBLE" -or $mode -eq "COUPLE") { $style = "dance-double" }
            if ($mode -eq "SOLO") { $style = "dance-solo" }
            $charts.Add([pscustomobject]@{
                Style      = $style
                Difficulty = $parts[0].Trim()
                Meter      = $meter
                HasSteps   = ($parts[2] -match '[1-9A-Z]')
                NotesHash  = (Get-NotesHash $parts[2])
                ChartMusic = $null
            })
        }
    }
    return ,$charts
}

function Parse-Song([string]$groupName, [System.IO.DirectoryInfo]$dir) {
    # 1 曲フォルダを解析して曲情報 + 問題一覧を返す
    $issues = New-Object System.Collections.Generic.List[object]
    $files = @($dir.GetFiles())

    $sscs = @($files | Where-Object { $_.Extension -eq ".ssc" })
    $sms  = @($files | Where-Object { $_.Extension -eq ".sm" })
    $dwis = @($files | Where-Object { $_.Extension -eq ".dwi" })
    $audios = @($files | Where-Object { $AudioExt -contains $_.Extension.ToLower() })
    $movies = @($files | Where-Object { $MovieExt -contains $_.Extension.ToLower() })

    $sim = $null; $simKind = ""
    if ($sscs.Count -gt 0) { $sim = $sscs[0]; $simKind = "ssc" }
    elseif ($sms.Count -gt 0) { $sim = $sms[0]; $simKind = "sm" }
    elseif ($dwis.Count -gt 0) { $sim = $dwis[0]; $simKind = "dwi" }

    $song = [pscustomobject]@{
        Group      = $groupName
        FolderName = $dir.Name
        Dir        = $dir.FullName
        SimPath    = $null
        SimKind    = $simKind
        SmPath     = $null           # ssc と併存する .sm(ジャンル書き込み用)
        Title      = $dir.Name
        TitleTranslit = ""
        Artist     = ""
        ArtistTranslit = ""
        Genre      = ""
        CdTitle    = ""
        DisplayBpm = ""
        MusicFile  = ""
        MusicPath  = ""
        Subtitle   = ""
        SubtitleTranslit = ""
        MusicSize  = 0
        Charts     = @()
        Issues     = $issues
    }

    if ($null -eq $sim) {
        if ($files.Count -eq 0 -and $dir.GetDirectories().Count -eq 0) {
            $issues.Add(@("エラー", "空フォルダ(ファイルが 1 つも無い)"))
        } else {
            $issues.Add(@("エラー", "譜面ファイル(.ssc/.sm/.dwi)が無い"))
        }
        return $song
    }

    $song.SimPath = $sim.FullName
    if ($simKind -eq "ssc" -and $sms.Count -gt 0) { $song.SmPath = $sms[0].FullName }
    if ($sscs.Count -gt 1) {
        # IMPORTANT: @(...) の要素内で + 連結するとカンマが強く結合して要素が割れる(既知の罠)。
        # メッセージは必ず変数に受けてから配列に入れること。
        $msg = ".ssc が複数ある(どれを読むかエンジン任せになる): " + (($sscs | ForEach-Object { $_.Name }) -join ", ")
        $issues.Add(@("警告", $msg))
    }
    if ($simKind -eq "sm" -and $sms.Count -gt 1) {
        $msg = ".sm が複数ある(どれを読むかエンジン任せになる): " + (($sms | ForEach-Object { $_.Name }) -join ", ")
        $issues.Add(@("警告", $msg))
    }

    $text = Strip-SimComments (Read-SimText $sim.FullName)

    $t = Get-Tag $text "TITLE";  if ($t) { $song.Title = $t }
    $song.Subtitle = "" + (Get-Tag $text "SUBTITLE")
    $song.SubtitleTranslit = "" + (Get-Tag $text "SUBTITLETRANSLIT")
    $t = Get-Tag $text "TITLETRANSLIT";  if ($t) { $song.TitleTranslit = $t }
    $t = Get-Tag $text "ARTIST"; if ($t) { $song.Artist = $t }
    $t = Get-Tag $text "ARTISTTRANSLIT"; if ($t) { $song.ArtistTranslit = $t }
    $t = Get-Tag $text "GENRE";  if ($t) { $song.Genre = $t }
    $t = Get-Tag $text "CDTITLE"; if ($t) { $song.CdTitle = $t }
    $t = Get-Tag $text "DISPLAYBPM"; if ($t) { $song.DisplayBpm = $t }

    # --- 譜面 ---
    $charts = @()
    if ($simKind -eq "ssc") { $charts = Parse-Charts-SSC $text }
    elseif ($simKind -eq "sm") { $charts = Parse-Charts-SM $text }
    else { $charts = Parse-Charts-DWI $text }
    $song.Charts = $charts

    $playable = 0
    foreach ($c in $charts) { if ($c.HasSteps) { $playable++ } }
    if ($charts.Count -eq 0) {
        $issues.Add(@("エラー", "譜面が 1 つも定義されていない"))
    } elseif ($playable -eq 0) {
        $issues.Add(@("エラー", "踏めるノーツを持つ譜面が 1 つも無い(全譜面が空)"))
    }

    # --- 音源 ---
    $musicTag = $null
    if ($simKind -eq "dwi") { $musicTag = Get-Tag $text "FILE" } else { $musicTag = Get-Tag $text "MUSIC" }
    $musicPath = $null
    if (-not [string]::IsNullOrWhiteSpace($musicTag)) {
        $p = Resolve-SongFile $dir.FullName $musicTag
        if ($p -and (Test-Path -LiteralPath $p -PathType Leaf)) {
            $musicPath = $p
        } else {
            if ($audios.Count -gt 0) {
                $msg = "#MUSIC の参照先が無い(" + $musicTag + ")。エンジンは別の音源にフォールバックする"
                $issues.Add(@("警告", $msg))
            }
        }
    }
    if ($null -eq $musicPath -and $audios.Count -gt 0) {
        $musicPath = $audios[0].FullName
        # #MUSIC が無い / 壊れている状態で音源が複数 → どれを読むかエンジンの自動判断になる
        if ($audios.Count -ge 2) {
            $msg = "音源が " + $audios.Count + " 個あり #MUSIC で確定していない(エンジンの自動選択): " + (($audios | ForEach-Object { $_.Name }) -join ", ")
            $issues.Add(@("警告", $msg))
        }
    }

    # 動画が複数あり、#BGCHANGES で指定していない → 背景動画(BGA)の自動選択が曖昧
    if ($movies.Count -ge 2) {
        $bgc = Get-Tag $text "BGCHANGES"
        if ([string]::IsNullOrWhiteSpace($bgc)) {
            $msg = "動画が " + $movies.Count + " 個あり #BGCHANGES で指定していない(背景動画はエンジンの自動選択): " + (($movies | ForEach-Object { $_.Name }) -join ", ")
            $issues.Add(@("警告", $msg))
        }
    }

    if ($null -eq $musicPath) {
        $issues.Add(@("エラー", "音源ファイルが無い(フォルダ内に ogg/mp3/wav 等が 1 つも無い)"))
    } else {
        $fi = Get-Item -LiteralPath $musicPath
        $song.MusicFile = $fi.Name
        $song.MusicPath = $fi.FullName
        $song.MusicSize = $fi.Length
        if ($fi.Length -eq 0) {
            $msg = "音源ファイルが 0 バイト(" + $fi.Name + ")"
            $issues.Add(@("エラー", $msg))
        }
    }

    # --- チャート別 #MUSIC(.ssc)---
    foreach ($c in $charts) {
        if (-not [string]::IsNullOrWhiteSpace($c.ChartMusic)) {
            $p = Resolve-SongFile $dir.FullName $c.ChartMusic
            if (-not ($p -and (Test-Path -LiteralPath $p -PathType Leaf))) {
                $msg = "譜面別 #MUSIC の参照先が無い(" + $c.Style + "/" + $c.Difficulty + ": " + $c.ChartMusic + ")"
                $issues.Add(@("警告", $msg))
            }
        }
    }

    # --- 画像・動画の参照(警告のみ)---
    foreach ($tag in @("BANNER", "BACKGROUND", "JACKET")) {
        $v = Get-Tag $text $tag
        if ([string]::IsNullOrWhiteSpace($v)) { continue }
        if ($v -match '^\.\./') { continue }              # 曲フォルダ外の共有素材は対象外
        $p = Resolve-SongFile $dir.FullName $v
        if (-not ($p -and (Test-Path -LiteralPath $p -PathType Leaf))) {
            $msg = "#" + $tag + " の参照先が無い(" + $v + ")"
            $issues.Add(@("警告", $msg))
        }
    }

    return $song
}

# ---------------------------------------------------------------------
# スキャン本体
# ---------------------------------------------------------------------

function Get-DefaultSongRoots {
    $roots = New-Object System.Collections.Generic.List[string]
    $local = Join-Path $ScriptDir "Songs"
    if (Test-Path -LiteralPath $local) { $roots.Add($local) }
    if (Test-Path -LiteralPath $PrefsPath) {
        foreach ($line in [System.IO.File]::ReadAllLines($PrefsPath)) {
            if ($line -match '^AdditionalSongFolders=(.+)$') {
                foreach ($f in $matches[1].Split(",")) {
                    $f = $f.Trim()
                    if ($f -and (Test-Path -LiteralPath $f)) { $roots.Add($f) }
                }
            }
        }
    }
    return ,$roots
}

function Scan-AllSongs([string[]]$roots, [System.Windows.Forms.ProgressBar]$bar, [System.Windows.Forms.Label]$status) {
    $script:SongDB.Clear()
    $script:Issues.Clear()

    # 曲フォルダ一覧(root/group/song)を先に数える
    $targets = New-Object System.Collections.Generic.List[object]
    foreach ($root in $roots) {
        $rootDir = Get-Item -LiteralPath $root
        foreach ($group in $rootDir.GetDirectories()) {
            foreach ($songDir in $group.GetDirectories()) {
                $targets.Add(@($group.Name, $songDir))
            }
        }
    }

    $bar.Minimum = 0
    $bar.Maximum = [Math]::Max(1, $targets.Count)
    $bar.Value = 0
    $i = 0
    foreach ($t in $targets) {
        $i++
        if (Get-Command Write-LibraryProgress -ErrorAction SilentlyContinue) { Write-LibraryProgress "曲解析" ($i-1) $targets.Count ($t[0]+" / "+$t[1].Name) }
        if (($i % 20) -eq 0 -or $i -eq $targets.Count) {
            $bar.Value = $i
            $status.Text = "スキャン中... $i / $($targets.Count)  ($($t[0]))"
            [System.Windows.Forms.Application]::DoEvents()
        }
        try {
            $song = Parse-Song $t[0] $t[1]
            $script:SongDB.Add($song)
            foreach ($iss in $song.Issues) {
                $script:Issues.Add([pscustomobject]@{
                    Kind = $iss[0]; Group = $song.Group; Folder = $song.FolderName
                    Detail = $iss[1]; Dir = $song.Dir
                })
            }
        } catch {
            $script:Issues.Add([pscustomobject]@{
                Kind = "エラー"; Group = $t[0]; Folder = $t[1].Name
                Detail = "解析に失敗: " + $_.Exception.Message; Dir = $t[1].FullName
            })
        }
    }
    $bar.Value = $bar.Maximum
    $status.Text = "スキャン完了: 曲 $($script:SongDB.Count) / 問題 $($script:Issues.Count) 件"
}

# ---------------------------------------------------------------------
# 退避(フォルダ移動。別ドライブはコピー + 削除にフォールバック)
# ---------------------------------------------------------------------

function Get-QuarLogPath([string]$quarantineRoot) {
    return (Join-Path $quarantineRoot "quarantine_log.json")
}

function Read-QuarLog([string]$quarantineRoot) {
    $p = Get-QuarLogPath $quarantineRoot
    $list = New-Object System.Collections.Generic.List[object]
    if (Test-Path -LiteralPath $p) {
        try {
            $raw = ConvertFrom-Json ([System.IO.File]::ReadAllText($p, [System.Text.Encoding]::UTF8))
            foreach ($e in @($raw)) { if ($e) { $list.Add($e) } }
        } catch { }
    }
    return ,$list      # 「,」が無いと空リストが $null に化ける(PowerShell の展開)
}

function Write-QuarLog([string]$quarantineRoot, $entries) {
    $p = Get-QuarLogPath $quarantineRoot
    # IMPORTANT: この環境の PS 5.1 は List[object] を @(...) で直接包むと
    # "Argument types do not match" で落ちる(実測)。foreach で素の配列に写してから渡す。
    $plain = New-Object System.Collections.ArrayList
    foreach ($e in $entries) { [void]$plain.Add($e) }
    $json = ConvertTo-Json -InputObject $plain.ToArray() -Depth 4
    [System.IO.File]::WriteAllText($p, $json, (New-Object System.Text.UTF8Encoding($false)))
}

function Move-DirAnyVolume([string]$from, [string]$to) {
    # 同一ドライブは Move、別ドライブはコピー + 削除
    try {
        [System.IO.Directory]::Move($from, $to)
    } catch {
        Copy-Item -LiteralPath $from -Destination $to -Recurse -Force
        Remove-Item -LiteralPath $from -Recurse -Force
    }
}

function Move-ToQuarantine([string]$songDir, [string]$quarantineRoot) {
    $stamp = Get-Date -Format "yyyyMMdd"
    $dirInfo = Get-Item -LiteralPath $songDir
    $groupName = $dirInfo.Parent.Name
    $destGroup = Join-Path (Join-Path $quarantineRoot $stamp) $groupName
    if (-not (Test-Path -LiteralPath $destGroup)) {
        New-Item -ItemType Directory -Force -Path $destGroup | Out-Null
    }
    $dest = Join-Path $destGroup $dirInfo.Name
    if (Test-Path -LiteralPath $dest) {
        $n = 2
        while (Test-Path -LiteralPath ($dest + " ($n)")) { $n++ }
        $dest = $dest + " ($n)"
    }
    Move-DirAnyVolume $songDir $dest
    # 復元用のログを退避先に記録
    $log = Read-QuarLog $quarantineRoot
    $log.Add([pscustomobject]@{
        Date = (Get-Date -Format "yyyy-MM-dd HH:mm:ss")
        From = $songDir
        To   = $dest
    })
    Write-QuarLog $quarantineRoot $log
    return $dest
}

function Restore-FromQuarantine([string]$quarantineRoot, $entry) {
    # 退避ログの 1 件を元の場所へ戻す。成功したらログから消す
    if (-not (Test-Path -LiteralPath $entry.To)) { throw "退避先にフォルダがありません: " + $entry.To }
    if (Test-Path -LiteralPath $entry.From) { throw "元の場所に同名フォルダが既にあります: " + $entry.From }
    $parent = Split-Path -Parent $entry.From
    if (-not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Force -Path $parent | Out-Null
    }
    Move-DirAnyVolume $entry.To $entry.From
    $log = Read-QuarLog $quarantineRoot
    $remain = New-Object System.Collections.Generic.List[object]
    foreach ($e in $log) { if ($e.To -ne $entry.To) { $remain.Add($e) } }
    Write-QuarLog $quarantineRoot $remain
}

# ---------------------------------------------------------------------
# ① 重複楽曲の解析
# ---------------------------------------------------------------------

function Normalize-Key([string]$s) {
    # タイトル/アーティストの照合用正規化: NFKC → 小文字 → 記号・空白を除去
    if ([string]::IsNullOrWhiteSpace($s)) { return "" }
    $s = $s.Normalize([System.Text.NormalizationForm]::FormKC).ToLowerInvariant()
    return [regex]::Replace($s, '[^\p{L}\p{N}]', '')
}

$script:DiffOrder = @{ "beginner" = 0; "easy" = 1; "medium" = 2; "hard" = 3; "challenge" = 4; "edit" = 5 }
$script:DiffShort = @{ "beginner" = "BEG"; "easy" = "BSC"; "medium" = "DIF"; "hard" = "EXP"; "challenge" = "CHA"; "edit" = "EDIT" }

function Get-ChartMap($song) {
    # style|difficulty → chart の辞書(踏める譜面だけ)
    $map = @{}
    foreach ($c in $song.Charts) {
        if (-not $c.HasSteps) { continue }
        $k = ($c.Style.ToLowerInvariant() + "|" + $c.Difficulty.ToLowerInvariant())
        $map[$k] = $c
    }
    return $map
}

function Get-ChartSummary($song) {
    # 表示用: "SP 3/5/9/12/15 + DP 5/9/12" の形
    $sp = @{}; $dp = @{}
    foreach ($c in $song.Charts) {
        if (-not $c.HasSteps) { continue }
        $d = $c.Difficulty.ToLowerInvariant()
        if (-not $script:DiffOrder.ContainsKey($d)) { continue }
        if ($c.Style -match 'double') { $dp[$d] = $c.Meter } else { $sp[$d] = $c.Meter }
    }
    $mk = {
        param($h)
        $parts = New-Object System.Collections.Generic.List[string]
        foreach ($d in @("beginner","easy","medium","hard","challenge")) {
            if ($h.ContainsKey($d)) { $parts.Add("" + $h[$d]) } else { $parts.Add("-") }
        }
        return ($parts -join "/")
    }
    $out = ""
    if ($sp.Count -gt 0) { $out = "SP " + (& $mk $sp) }
    if ($dp.Count -gt 0) { if ($out) { $out += "  " }; $out += "DP " + (& $mk $dp) }
    if (-not $out) { $out = "(踏める譜面なし)" }
    return $out
}

function Load-RecordIndex {
    # Stats.xml(マシン + 全ローカルプロファイル)から「group/folder(小文字)→ 記録数」を作る。
    # 記録はフォルダパスに紐づくので、記録のある側を退避すると孤児になる(その判断材料)。
    $idx = @{}
    $xmls = New-Object System.Collections.Generic.List[string]
    $mp = Join-Path $ScriptDir "Save\MachineProfile\Stats.xml"
    if (Test-Path -LiteralPath $mp) { $xmls.Add($mp) }
    $lp = Join-Path $ScriptDir "Save\LocalProfiles"
    if (Test-Path -LiteralPath $lp) {
        foreach ($d in (Get-Item -LiteralPath $lp).GetDirectories()) {
            $s = Join-Path $d.FullName "Stats.xml"
            if (Test-Path -LiteralPath $s) { $xmls.Add($s) }
        }
    }
    foreach ($x in $xmls) {
        $text = [System.IO.File]::ReadAllText($x, [System.Text.Encoding]::UTF8)
        # <Song Dir='Songs/グループ/曲/'> ごとに区切り、中の <Steps の数を数える
        $parts = [regex]::Split($text, "(?=<Song Dir=)")
        foreach ($p in $parts) {
            $m = [regex]::Match($p, "^<Song Dir='([^']+)'")
            if (-not $m.Success) { $m = [regex]::Match($p, '^<Song Dir="([^"]+)"') }
            if (-not $m.Success) { continue }
            $dir = $m.Groups[1].Value.TrimEnd('/')
            $segs = $dir.Split('/')
            if ($segs.Count -lt 2) { continue }
            $key = ($segs[$segs.Count - 2] + "/" + $segs[$segs.Count - 1]).ToLowerInvariant()
            $n = ([regex]::Matches($p, '<Steps\b')).Count
            if ($n -eq 0) { $n = 1 }
            if ($idx.ContainsKey($key)) { $idx[$key] = $idx[$key] + $n } else { $idx[$key] = $n }
        }
    }
    return $idx
}

function Get-RecordCount($recIdx, $song) {
    $key = ($song.Group + "/" + $song.FolderName).ToLowerInvariant()
    if ($recIdx.ContainsKey($key)) { return $recIdx[$key] }
    return 0
}

function Compare-DupGroup($songs, $recIdx) {
    # 同一候補グループ(2 曲以上)を比較して 分類 / 残す推奨 / 差分メモ を返す
    $notes = New-Object System.Collections.Generic.List[string]

    # --- アーティスト照合(translit 込み。どれか 1 組でも一致すれば同一とみなす)---
    $artistMismatch = $false
    $keySets = New-Object System.Collections.Generic.List[object]
    foreach ($s in $songs) {
        $ks = New-Object System.Collections.Generic.List[string]
        $a = Normalize-Key $s.Artist
        $b = Normalize-Key $s.ArtistTranslit
        if ($a) { $ks.Add($a) }
        if ($b) { $ks.Add($b) }
        $keySets.Add($ks)
    }
    for ($i = 1; $i -lt $songs.Count; $i++) {
        $hit = $false
        foreach ($x in $keySets[0]) { foreach ($y in $keySets[$i]) { if ($x -eq $y) { $hit = $true } } }
        if ($keySets[0].Count -eq 0 -or $keySets[$i].Count -eq 0) { $hit = $true }   # 片方が空なら判定不能 = 咎めない
        if (-not $hit) { $artistMismatch = $true }
    }

    # --- 譜面の突き合わせ ---
    $maps = New-Object System.Collections.Generic.List[object]
    foreach ($s in $songs) { $maps.Add((Get-ChartMap $s)) }
    $allKeys = @{}
    foreach ($m in $maps) { foreach ($k in $m.Keys) { $allKeys[$k] = $true } }

    $hasNoteDiff = $false; $hasMeterDiff = $false
    foreach ($k in $allKeys.Keys) {
        $present = New-Object System.Collections.Generic.List[int]
        for ($i = 0; $i -lt $maps.Count; $i++) { if ($maps[$i].ContainsKey($k)) { $present.Add($i) } }
        $disp = $k -replace '\|', '/'
        if ($present.Count -lt $songs.Count) {
            $who = ($present | ForEach-Object { $songs[$_].Group }) -join ", "
            $notes.Add("譜面 " + $disp + " は " + $who + " 側にだけある")
            continue
        }
        # 全員が持っている譜面: ハッシュと Lv を比較
        $h0 = $maps[$present[0]][$k]
        for ($j = 1; $j -lt $present.Count; $j++) {
            $hj = $maps[$present[$j]][$k]
            if ($h0.NotesHash -ne $hj.NotesHash) {
                $hasNoteDiff = $true
                $notes.Add("譜面 " + $disp + " のノーツが違う(" + $songs[$present[0]].Group + " と " + $songs[$present[$j]].Group + ")")
            } elseif ($h0.Meter -ne $hj.Meter) {
                $hasMeterDiff = $true
                $notes.Add("譜面 " + $disp + " は Lv だけ違う(" + $songs[$present[0]].Group + "=" + $h0.Meter + " / " + $songs[$present[$j]].Group + "=" + $hj.Meter + ")")
            }
        }
    }

    # --- 上位互換の判定: 全キーを持ち、共通譜面に差分が無い側 ---
    $supersetIdx = -1
    if (-not $hasNoteDiff -and -not $hasMeterDiff) {
        for ($i = 0; $i -lt $maps.Count; $i++) {
            if ($maps[$i].Count -eq $allKeys.Count) { $supersetIdx = $i; break }
        }
    }

    # --- 音源サイズの違いをメモ ---
    $sizes = @{}
    foreach ($s in $songs) { $sizes[[string]$s.MusicSize] = $true }
    if ($sizes.Count -gt 1) { $notes.Add("音源ファイルのサイズが違う(差し替え・音質違いの可能性)") }

    # --- 分類 ---
    $class = ""
    $equalAll = $true
    foreach ($m in $maps) { if ($m.Count -ne $allKeys.Count) { $equalAll = $false } }
    if ($hasNoteDiff) { $class = "譜面差分あり" }
    elseif ($hasMeterDiff) { $class = "Lv違いあり" }
    elseif ($equalAll) { $class = "完全一致" }
    elseif ($supersetIdx -ge 0) { $class = "片方が上位互換" }
    else { $class = "譜面構成が違う" }   # 互いに相手に無い譜面を持つ
    if ($artistMismatch) { $class = "別曲の可能性(" + $class + ")"; $notes.Insert(0, "アーティスト名が一致しない(同名の別曲かもしれない)") }

    # --- 残す推奨 ---
    $keepIdx = -1
    if (-not $artistMismatch) {
        if ($class -eq "完全一致") {
            # 記録のある側を残す(孤児化を避ける)。同点なら先頭
            $best = 0; $bestRec = Get-RecordCount $recIdx $songs[0]
            for ($i = 1; $i -lt $songs.Count; $i++) {
                $r = Get-RecordCount $recIdx $songs[$i]
                if ($r -gt $bestRec) { $best = $i; $bestRec = $r }
            }
            $keepIdx = $best
        } elseif ($class -eq "片方が上位互換") {
            $keepIdx = $supersetIdx
            $r0 = Get-RecordCount $recIdx $songs[$supersetIdx]
            for ($i = 0; $i -lt $songs.Count; $i++) {
                if ($i -ne $supersetIdx -and (Get-RecordCount $recIdx $songs[$i]) -gt 0) {
                    $notes.Add("注意: 退避候補側(" + $songs[$i].Group + ")に記録がある。退避すると記録が孤児になる")
                }
            }
        }
    }

    return [pscustomobject]@{
        Class   = $class
        KeepIdx = $keepIdx
        Notes   = $notes
    }
}

function Analyze-Duplicates {
    # SongDB 全体から重複候補グループを作る(正規化タイトル ∪ TITLETRANSLIT の union-find)
    $script:DupGroups = New-Object System.Collections.Generic.List[object]
    $n = $script:SongDB.Count
    if ($n -eq 0) { return }

    $parent = New-Object int[] $n
    for ($i = 0; $i -lt $n; $i++) { $parent[$i] = $i }
    $find = { param($i) while ($parent[$i] -ne $i) { $parent[$i] = $parent[$parent[$i]]; $i = $parent[$i] }; return $i }

    $keyOwner = @{}
    for ($i = 0; $i -lt $n; $i++) {
        $s = $script:SongDB[$i]
        $keys = New-Object System.Collections.Generic.List[string]
        $k1 = Normalize-Key $s.Title
        $k2 = Normalize-Key $s.TitleTranslit
        if ($k1) { $keys.Add($k1) }
        if ($k2 -and $k2 -ne $k1) { $keys.Add($k2) }
        foreach ($k in $keys) {
            if ($keyOwner.ContainsKey($k)) {
                $ra = & $find $keyOwner[$k]
                $rb = & $find $i
                if ($ra -ne $rb) { $parent[$rb] = $ra }
            } else {
                $keyOwner[$k] = $i
            }
        }
    }

    $groups = @{}
    for ($i = 0; $i -lt $n; $i++) {
        $r = & $find $i
        if (-not $groups.ContainsKey($r)) { $groups[$r] = New-Object System.Collections.Generic.List[object] }
        $groups[$r].Add($script:SongDB[$i])
    }

    $recIdx = Load-RecordIndex
    foreach ($r in $groups.Keys) {
        $g = $groups[$r]
        if ($g.Count -lt 2) { continue }
        $cmp = Compare-DupGroup $g $recIdx
        $recs = New-Object System.Collections.Generic.List[int]
        foreach ($s in $g) { $recs.Add((Get-RecordCount $recIdx $s)) }
        $script:DupGroups.Add([pscustomobject]@{
            Title   = $g[0].Title
            Songs   = $g
            Records = $recs
            Class   = $cmp.Class
            KeepIdx = $cmp.KeepIdx
            Notes   = $cmp.Notes
        })
    }
}

# ---------------------------------------------------------------------
# ② ジャンル: 公式サイト / wiki の取得と判定
# ---------------------------------------------------------------------

$script:GenreCacheDir = Join-Path $ScriptDir "Save\SongManager"
$script:GenrePresetPath = Join-Path $ToolDir "Tools_songmanager_data.json"
$script:GenreData = $null      # 読み込み済みデータ(songs 配列 → 正規化キーの辞書)
$script:GenreRows = New-Object System.Collections.Generic.List[object]

# A3 / A20 PLUS のジャンル別タブ(filter=6)の filtertype → ジャンル名
$script:A3GenreFilters = @(
    @(1, "J-POP"), @(9, "洋楽"), @(2, "アニメ・ゲーム"), @(8, "東方アレンジ"),
    @(3, "バラエティ"), @(7, "ひなビタ♪"), @(12, "バンめし♪"), @(11, "ときめきアイドル")
)
# WORLD のカテゴリ(filter=N)
$script:WorldFilters = @(
    @(2, "POP MUSIC"), @(3, "VIRTUAL POP"), @(4, "ANIME & GAME"), @(5, "TOUHOU"), @(6, "FOR MUSIC GAMERS")
)

function Html-ToText([string]$s) {
    $s = [regex]::Replace($s, '<[^>]+>', '')
    $s = [System.Net.WebUtility]::HtmlDecode($s)
    return ([regex]::Replace($s, '\s+', ' ')).Trim()
}

function Fetch-Page([string]$url, [string]$cacheName, [bool]$force) {
    # 取得結果は Save\SongManager\cache に 30 日キャッシュ。実際に通信したときだけ 1 秒待つ
    $cacheDir = Join-Path $script:GenreCacheDir "cache"
    if (-not (Test-Path -LiteralPath $cacheDir)) { New-Item -ItemType Directory -Force -Path $cacheDir | Out-Null }
    $cf = Join-Path $cacheDir ($cacheName + ".html")
    if (-not $force -and (Test-Path -LiteralPath $cf)) {
        $age = (Get-Date) - (Get-Item -LiteralPath $cf).LastWriteTime
        if ($age.TotalDays -lt 30) {
            return [System.IO.File]::ReadAllText($cf, [System.Text.Encoding]::UTF8)
        }
    }
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 30 -UserAgent "Mozilla/5.0 (Windows NT 10.0; Win64; x64)" -OutFile $cf | Out-Null
    Start-Sleep -Seconds 1
    return [System.IO.File]::ReadAllText($cf, [System.Text.Encoding]::UTF8)
}

function Parse-EagateRows([string]$html, [string]$kind) {
    # kind: "a3"(td.music_tit / td.artist_nam)or "world"(div.music-title / div.artist)
    $rows = New-Object System.Collections.Generic.List[object]
    if ($kind -eq "world") {
        $mm = [regex]::Matches($html, '<div class="music-title">(.*?)</div>\s*<div class="artist">(.*?)</div>', 'Singleline')
    } else {
        $mm = [regex]::Matches($html, '<td class="music_tit">(.*?)</td>\s*<td class="artist_nam">(.*?)</td>', 'Singleline')
    }
    foreach ($m in $mm) {
        $ttl = Html-ToText $m.Groups[1].Value
        $art = Html-ToText $m.Groups[2].Value
        if ($ttl) { $rows.Add(@($ttl, $art)) }
    }
    return ,$rows
}

function Crawl-GenreList([string]$baseUrl, [string]$site, [string]$kind, $filterPairs, $songs, $status) {
    # サイト 1 つぶん(ジャンル/カテゴリごとに全ページ)を巡回して $songs(辞書)に登録する
    foreach ($fp in $filterPairs) {
        $fnum = $fp[0]; $label = $fp[1]
        $seen = @{}
        for ($page = 0; $page -lt 80; $page++) {
            if ($status) { & $status ("取得中: " + $site + " / " + $label + " ... page " + ($page + 1)) }
            if ($kind -eq "world") {
                $url = $baseUrl + "?offset=" + $page + "&filter=" + $fnum
            } else {
                $url = $baseUrl + "?offset=" + $page + "&filter=6&filtertype=" + $fnum
            }
            $cn = $site + "_f" + $fnum + "_p" + $page
            $html = Fetch-Page $url $cn $script:GenreForce
            $rows = Parse-EagateRows $html $kind
            $newCount = 0
            foreach ($r in $rows) {
                $key = Normalize-Key $r[0]
                if (-not $key) { continue }
                if (-not $seen.ContainsKey($key)) { $seen[$key] = $true; $newCount++ }
                if (-not $songs.ContainsKey($key)) {
                    $songs[$key] = @{ t = $r[0]; a = $r[1]; a3 = ""; a20 = ""; w = ""; wiki = "" }
                }
                $e = $songs[$key]
                if ($site -eq "a3")    { $e.a3 = $label }
                if ($site -eq "a20")   { $e.a20 = $label }
                if ($site -eq "world") { $e.w = $label }
            }
            if ($rows.Count -eq 0 -or $newCount -eq 0) { break }   # 最終ページを越えた
        }
    }
}

function Crawl-Wiki($songs, $status) {
    # bemaniwiki の WORLD 新曲リスト: 曲名 → 出典(タイアップ / CM 情報)を拾う
    if ($status) { & $status "取得中: bemaniwiki WORLD 新曲リスト" }
    $url = "https://bemaniwiki.com/index.php?DanceDanceRevolution+WORLD/%BF%B7%B6%CA%A5%EA%A5%B9%A5%C8"
    $html = Fetch-Page $url "wiki_world_newsongs" $script:GenreForce
    $trs = [regex]::Matches($html, '<tr[^>]*>(.*?)</tr>', 'Singleline')
    foreach ($tr in $trs) {
        $tds = [regex]::Matches($tr.Groups[1].Value, '<td[^>]*>(.*?)</td>', 'Singleline')
        if ($tds.Count -lt 5) { continue }
        $cells = New-Object System.Collections.Generic.List[string]
        foreach ($td in $tds) { $cells.Add((Html-ToText $td.Groups[1].Value)) }
        # 「分類」列(版 / コ 等の 1 文字)を探し、その次が曲名 / アーティスト / 出典
        $ci = -1
        for ($i = 0; $i -lt [Math]::Min(3, $cells.Count); $i++) {
            if ($cells[$i] -match '^(版|コ|BM|新)$') { $ci = $i; break }
        }
        if ($ci -lt 0 -or ($ci + 3) -ge $cells.Count) { continue }
        $ttl = $cells[$ci + 1]; $src = $cells[$ci + 3]
        $key = Normalize-Key $ttl
        if (-not $key) { continue }
        if ($songs.ContainsKey($key)) {
            $songs[$key].wiki = $src
        }
    }
}

function Update-GenreData([bool]$force, $status) {
    # 公式 3 サイト + wiki を巡回して Save\SongManager\genre_data.json を作る
    $script:GenreForce = $force
    $songs = @{}
    Crawl-GenreList "https://p.eagate.573.jp/game/ddr/ddra3/p/music/index.html"  "a3"    "a3"    $script:A3GenreFilters $songs $status
    Crawl-GenreList "https://p.eagate.573.jp/game/ddr/ddra20/p/music/index.html" "a20"   "a3"    $script:A3GenreFilters $songs $status
    Crawl-GenreList "https://p.eagate.573.jp/game/ddr/ddrworld/music/index.html" "world" "world" $script:WorldFilters   $songs $status
    Crawl-Wiki $songs $status
    # 配列にして保存(JSON の辞書キーに日本語を使わない)
    $arr = New-Object System.Collections.ArrayList
    foreach ($k in $songs.Keys) {
        $e = $songs[$k]
        [void]$arr.Add(@{ k = $k; t = $e.t; a = $e.a; a3 = $e.a3; a20 = $e.a20; w = $e.w; wiki = $e.wiki })
    }
    $out = @{ generated = (Get-Date -Format "yyyy-MM-dd HH:mm:ss"); count = $arr.Count; songs = $arr.ToArray() }
    if (-not (Test-Path -LiteralPath $script:GenreCacheDir)) { New-Item -ItemType Directory -Force -Path $script:GenreCacheDir | Out-Null }
    $json = ConvertTo-Json -InputObject $out -Depth 5 -Compress
    [System.IO.File]::WriteAllText((Join-Path $script:GenreCacheDir "genre_data.json"), $json, (New-Object System.Text.UTF8Encoding($false)))
    if ($status) { & $status ("取得完了: " + $arr.Count + " 曲") }
    $script:GenreData = $null   # 読み込み直させる
}

function Load-GenreData {
    # 優先: Save\SongManager\genre_data.json(最新取得)→ 同梱プリセット Tools_songmanager_data.json
    if ($script:GenreData) { return $script:GenreData }
    $path = Join-Path $script:GenreCacheDir "genre_data.json"
    if (-not (Test-Path -LiteralPath $path)) { $path = $script:GenrePresetPath }
    if (-not (Test-Path -LiteralPath $path)) { return $null }
    $raw = ConvertFrom-Json ([System.IO.File]::ReadAllText($path, [System.Text.Encoding]::UTF8))
    $dict = @{}
    foreach ($e in @($raw.songs)) { if ($e -and $e.k) { $dict[$e.k] = $e } }
    # 曲ごとのオーバーライド表(2026-09-30 の精査結果。→ docs/genre-preset.md)は
    # 同梱プリセット Tools_songmanager_data.json にだけ入っている(最新取得の genre_data.json には無い)。
    # キーは "グループ/曲フォルダ"(小文字)。本番の曲も同じグループ名なのでそのまま当たる。
    $ov = @{}; $ovGen = ""
    if (Test-Path -LiteralPath $script:GenrePresetPath) {
        try {
            $pre = ConvertFrom-Json ([System.IO.File]::ReadAllText($script:GenrePresetPath, [System.Text.Encoding]::UTF8))
            foreach ($o in @($pre.overrides)) { if ($o -and $o.g) { $ov[$o.g] = $o } }
            $ovGen = "" + $pre.overrides_generated
        } catch { }
    }
    $script:GenreData = @{ generated = $raw.generated; dict = $dict; path = $path; overrides = $ov; overridesGenerated = $ovGen }
    return $script:GenreData
}

# 他機種名 / 合同イベント名 / DDR 系の判定(bemaniwiki「出典」列の文字列に対して使う)
$script:OtherGameRegex = '(beatmania|bmIIDX|IIDX|pop.n|pm \d|GITADORA|Guitar ?Freaks|GF ?\d|GFV|drummania|DrumMania|dm ?\d|jubeat|jb |REFLEC|Rb |SOUND VOLTEX|SDVX|DANCERUSH|DRS|Dance Maniax|DMX|KEYBOARDMANIA|KM \d|BeatStream|NOSTALGIA|ノスタルジア|MUSECA|MÚSECA|ParaParaParadise|MAMBO|DanceEvolution|DANCE aROUND|ポップン)'
$script:EventRegex     = '(つぎドカ|私立BEMANI学園|Triple Journey|BEMANI SUMMER|BEMANI遺跡|BEMANIスタジアム|流星フェスタ|KAC|いちか|BEMANI 20\d\d|BPL S|ごちゃまぜ|Mix UP|BEMANI連動|BEMANI×|アプリでBEMANI|KONAMI 50th|50th Memorial|BABY-LON)'
$script:DdrSrcRegex    = '^(DDR|CS DDR|海外版|DS |Dancing Stage|DDRMAX|おはスタ|DanceDanceRevolution|ダンスダンス)'

function Decide-Genre($song, $data) {
    # 1 曲のジャンルを決める。戻り: @{ Genre; Source; Confident } / 判定材料が無ければ $null
    # Genre が "" は「ジャンル無し(DDR オリジナル等)」= 既存の #GENRE を消す、という判定。
    #
    # 優先順(2026-09-30 ユーザー確定。→ docs/genre-preset.md):
    #   ① 曲ごとのオーバーライド表(精査済み 1605 曲)
    #   ② U.M.U×BEMANI(アーティスト名の【県名】。2014 の専用フォルダ)
    #   ③ WORLD VIRTUAL POP → ボーカロイド
    #   ④ 公式 A3 / A20 PLUS のジャンルタブ
    #   ⑤ WORLD ANIME & GAME / TOUHOU(FOR MUSIC GAMERS と POP MUSIC は使わない。
    #      FMG には Happy 等の洋楽版権や DDR 原曲が混ざり、出自の判定に使えないため)
    #   ⑥ CDTITLE が Dancemania 系 → Dancemania
    #   ⑦ wiki の出典: 他機種名 → FOR MUSIC GAMERS / 合同イベント・DDR 系 → 無し
    #   ⑧ WORLD POP MUSIC → J-POP(要確認。国内/海外は人が見る)
    if ($data.overrides -and $song.Group -and $song.FolderName) {
        $gk = ($song.Group + "/" + $song.FolderName).ToLowerInvariant()
        if ($data.overrides.ContainsKey($gk)) {
            $o = $data.overrides[$gk]
            $conf = ("" + $o.conf) -ne "低"
            return @{ Genre = ("" + $o.genre); Source = ("精査表: " + $o.why); Confident = $conf }
        }
    }
    if ($song.Artist -match '【[^】]+】' -and $song.Artist -notmatch 'あさき') {
        return @{ Genre = "U.M.U×BEMANI"; Source = "アーティストの【県名】"; Confident = $true }
    }
    $e = $null
    foreach ($k in @((Normalize-Key $song.Title), (Normalize-Key $song.TitleTranslit))) {
        if ($k -and $data.dict.ContainsKey($k)) { $e = $data.dict[$k]; break }
    }
    if ($null -ne $e) {
        if ($e.w -eq "VIRTUAL POP") { return @{ Genre = "ボーカロイド"; Source = "WORLD:VIRTUAL POP"; Confident = $true } }
        if ($e.a3)  { return @{ Genre = $e.a3;  Source = "A3 公式";       Confident = $true } }
        if ($e.a20) { return @{ Genre = $e.a20; Source = "A20 PLUS 公式"; Confident = $true } }
        if ($e.w -eq "ANIME & GAME")    { return @{ Genre = "アニメ・ゲーム"; Source = "WORLD:ANIME & GAME"; Confident = $true } }
        if ($e.w -eq "TOUHOU")          { return @{ Genre = "東方アレンジ";   Source = "WORLD:TOUHOU";       Confident = $true } }
    }
    if (Is-DancemaniaCdTitle $song.CdTitle) {
        return @{ Genre = "Dancemania"; Source = "CDTITLE"; Confident = $true }
    }
    if ($null -ne $e) {
        $wiki = "" + $e.wiki
        if ($wiki -match $script:EventRegex)     { return @{ Genre = ""; Source = "wiki 出典が合同イベント(対象外)"; Confident = $true } }
        if ($wiki -match $script:OtherGameRegex) { return @{ Genre = "FOR MUSIC GAMERS"; Source = ("wiki 出典: " + $wiki); Confident = $true } }
        if ($wiki -match $script:DdrSrcRegex)    { return @{ Genre = ""; Source = "wiki 出典が DDR(オリジナル)"; Confident = $true } }
        if ($e.w -eq "POP MUSIC") { return @{ Genre = "J-POP"; Source = "WORLD:POP MUSIC(国内/海外は要確認)"; Confident = $false } }
        if ($e.w -eq "FOR MUSIC GAMERS") { return @{ Genre = "FOR MUSIC GAMERS"; Source = "WORLD:FOR MUSIC GAMERS(出自は要確認)"; Confident = $false } }
    }
    return $null
}

function Is-DancemaniaCdTitle([string]$cd) {
    # Dancemania シリーズ(コンピレーション)の判定。
    # IMPORTANT: ゲーム「DanceManiaX」(DANCEMANIAX)は別物なので必ず先に除外する。
    # ZIPmania は Dancemania のスピンオフ(名前に Dancemania を含まない唯一のシリーズ)。
    # TOONTASTIC!(CARTOONS)と CAPTAIN'S BEST(CAPTAIN JACK)は Dancemania 供給
    # アーティストのアルバム CDTITLE(2026-09-26 ユーザー判断で Dancemania 扱い)。
    if ([string]::IsNullOrWhiteSpace($cd)) { return $false }
    $name = (($cd -split '[\\/]')[-1]).ToLowerInvariant()
    if ($name -match 'dancemaniax') { return $false }
    if ($name -match 'dancemania|zipmania|toontastic') { return $true }
    if ($name -match "captain jack captain's best") { return $true }
    return $false
}

# ---------------------------------------------------------------------
# ② ジャンル: #GENRE の書き込み(改行・エンコーディングを保持)
# ---------------------------------------------------------------------

function Write-GenreTag([string]$path, [string]$genre, [string]$backupRoot, [string]$group, [string]$folder) {
    if ($genre -match '[\x00-\x1f;]' -or $genre.Contains('//')) { throw 'ジャンルに制御文字・セミコロン・//は使用できません。' }
    $bytes = [System.IO.File]::ReadAllBytes($path)
    $hasBom = ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF)
    $isUtf8 = $true
    $text = $null
    if ($hasBom) {
        $text = [System.Text.Encoding]::UTF8.GetString($bytes, 3, $bytes.Length - 3)
    } else {
        try { $text = $script:Utf8Strict.GetString($bytes) }
        catch { $text = $script:Cp932.GetString($bytes); $isUtf8 = $false }
    }
    if (-not $isUtf8) {
        $strict = [System.Text.Encoding]::GetEncoding(932, [System.Text.EncoderFallback]::ExceptionFallback, [System.Text.DecoderFallback]::ExceptionFallback)
        [void]$strict.GetBytes($genre)
    }
    # 改行コードはファイルの多数派に合わせる
    $crlf = ([regex]::Matches($text, "`r`n")).Count
    $lfOnly = ([regex]::Matches($text, "(?<!`r)`n")).Count
    $nl = "`n"
    if ($crlf -ge $lfOnly) { $nl = "`r`n" }

    $tagLine = "#GENRE:" + $genre + ";"
    $m = [regex]::Match($text, '(?im)^\s*#GENRE\s*:[^;]*;')
    if ([string]::IsNullOrEmpty($genre)) {
        # ジャンル無し: 既存の #GENRE 行を消す(無ければ何もしない)
        if (-not $m.Success) { return $false }
        $line = [regex]::Match($text, '(?im)^[ \t]*#GENRE\s*:[^;]*;[ \t]*(\r?\n)?')
        $text = $text.Substring(0, $line.Index) + $text.Substring($line.Index + $line.Length)
    } elseif ($m.Success) {
        $text = $text.Substring(0, $m.Index) + $tagLine + $text.Substring($m.Index + $m.Length)
    } else {
        # #ARTIST の行の直後、無ければ #TITLE の直後に挿入
        $ins = [regex]::Match($text, '(?im)^\s*#ARTIST\s*:[^;]*;')
        if (-not $ins.Success) { $ins = [regex]::Match($text, '(?im)^\s*#TITLE\s*:[^;]*;') }
        if ($ins.Success) {
            $pos = $ins.Index + $ins.Length
            $text = $text.Substring(0, $pos) + $nl + $tagLine + $text.Substring($pos)
        } else {
            $text = $tagLine + $nl + $text
        }
    }

    # バックアップ(1 実行 1 ファイル 1 回)
    $bdir = Join-Path (Join-Path (Join-Path $backupRoot "GenreBackup") (Get-Date -Format "yyyyMMdd")) (Join-Path $group $folder)
    if (-not (Test-Path -LiteralPath $bdir)) { New-Item -ItemType Directory -Force -Path $bdir | Out-Null }
    $bfile = Join-Path $bdir (Split-Path -Leaf $path)
    if (-not (Test-Path -LiteralPath $bfile)) { Copy-Item -LiteralPath $path -Destination $bfile }

    # 元のエンコーディングで書き戻す
    $enc = $null
    if ($isUtf8) { $enc = New-Object System.Text.UTF8Encoding($hasBom) }
    else { $enc = $script:Cp932 }
    [System.IO.File]::WriteAllText($path, $text, $enc)
    return $true
}

function Remove-SongCacheFiles([string]$group, [string]$folder) {
    # 曲キャッシュ(.ofcache)を消す。FastLoad / FastLoadAdditionalSongs が 1 だと
    # エンジンは simfile の変更を見ない(キャッシュを無条件に信用する)ため、
    # 消しておかないと GENRE の書き込みがゲームに反映されない。
    # 名前は "Songs_<グループ>_<曲>.ofcache" / 追加フォルダは接頭辞が違うので末尾一致で探す。
    $cacheDir = Join-Path $ScriptDir "Cache\Songs"
    if (-not (Test-Path -LiteralPath $cacheDir)) { return 0 }
    $suffix = ("_" + $group + "_" + $folder + ".ofcache").ToLowerInvariant()
    $n = 0
    foreach ($f in (Get-Item -LiteralPath $cacheDir).GetFiles("*.ofcache")) {
        if ($f.Name.ToLowerInvariant().EndsWith($suffix)) {
            try { $f.Delete(); $n++ } catch { }
        }
    }
    return $n
}

function Apply-GenreToSong($song, [string]$genre, [string]$backupRoot) {
    # .ssc と .sm の両方に書く(片方だけだと読み込み優先順で食い違う)
    $targets = New-Object System.Collections.Generic.List[string]
    if ($song.SimPath) { $targets.Add($song.SimPath) }
    if ($song.SmPath)  { $targets.Add($song.SmPath) }
    foreach ($p in $targets) {
        [void](Write-GenreTag $p $genre $backupRoot $song.Group $song.FolderName)
    }
    [void](Remove-SongCacheFiles $song.Group $song.FolderName)
    $song.Genre = $genre
    return $targets.Count
}

# ---------------------------------------------------------------------
# 列ヘッダークリックでのソート(共通部品)
# ---------------------------------------------------------------------

