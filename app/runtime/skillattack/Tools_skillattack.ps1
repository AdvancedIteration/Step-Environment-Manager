<#
SKILL ATTACK(http://skillattack.com/sa4/)から「全国 1 位」「エリア 1 位」「RIVAL の記録」を作り、
テーマが読む Lua テーブル  Save/SkillAttack/sa_top.lua  を生成する(→ docs/skill-attack.md)。

使い方(月 1 回程度。普段は Tools_skillattack.bat の設定ウインドウから):

    powershell -ExecutionPolicy Bypass -File Tools_skillattack.ps1             通常(更新があった人だけ取る)
    powershell -ExecutionPolicy Bypass -File Tools_skillattack.ps1 -Offline    サーバーにつながず手元のデータだけで作り直す
    powershell -ExecutionPolicy Bypass -File Tools_skillattack.ps1 -Area JP-13
    powershell -ExecutionPolicy Bypass -File Tools_skillattack.ps1 -Rival 12345678
    powershell -ExecutionPolicy Bypass -File Tools_skillattack.ps1 -AreaOnly   登録者一覧(トップページ)だけ

IMPORTANT(2026-10-13 作り直し。SA サーバーに負荷をかけない取得):
  旧版は曲別ページ music.php を全曲(約 1,280 件・計約 250MB。PHP でデータベースを引く重いページ)取得していた。
  SA の管理者は 2018 年に「php への集中アクセスはサーバの負荷がかさむので、元データの txt を取ってほしい」と
  案内している(x.com/hiro_ddr/status/1061156246529597440)。そこで:
    ・1 人ぶんの静的ファイル  sa4/data/dancer/<code>/score_<code>.txt  だけを取る(PHP を通らない)
    ・トップページ(登録者全員の最終更新日)を 1 回だけ取り、前回から更新があった人の txt だけを取る(差分取得)
    ・全国 1 位 / エリア 1 位は手元の txt(Save/SkillAttack/db/)から計算する。エリアや RIVAL を変えても
      サーバーには行かない(-Offline と同じ計算)
    ・初回は旧版の曲別ページのキャッシュ(Save/SkillAttack/cache/music_*.html)から手元のデータを作る(通信なし)
    ・1 回の実行で取る txt は最大 -MaxFetch 件(既定 300)。残りは次回に回す
    ・リクエストの間隔は 3 秒。圧縮(gzip)で受け取る
    ・つながらない / エラーが続いたら**その場で通信をやめる**(やり直さない)。手元のデータで出力だけは作る
      (タイムアウト・接続できない・5xx は 1 回で、txt の 404 は 5 回続くか最初の 3 回が全部 404 でやめる。
       404 でも手元のデータは消さない)
    ・種に記録の無い登録者(スキル 0 など)は、種の時点より後に更新していなければ取らない
    ・個人ページ(PHP。漢字・かなだけの名前の Twitter 用)は 1 回 20 件まで($MaxProfileFetch)。一度取ったら取り直さない
    ・前回の通信から 24 時間以内は通信しない(手元のデータで作り直すだけ)。-Force で解除
  集計の重い処理は Tools_skillattack_engine.cs(Add-Type で読む C#)。

方針(2026-09-16 / 09-18 ユーザー確定。変わっていない):
  ・同点は「その譜面の更新日時が新しい人」。分からなければその人の最終更新日 → スキルポイント
    (txt には譜面ごとの更新日時がある。初回の種(曲別ページ由来)だけは日時が無い)
    txt は 1 譜面 1 行ではなく**更新履歴**(更新のたびに行が増える)。集計は譜面ごとに最大点・最大 FC にまとめる
    (Tools_skillattack_engine.cs の Collapse)。
  ・エリアは SYSTEM SETTING で 1 つ指定(Save/UserPrefs/<テーマのフォルダ名>/SkillAttackArea.cfg)
  ・RIVAL は Save/LocalProfiles/*/DDRProfileData.lua の Option.Rival1〜3("SA:12345678")を自動で読む
  ・登録者全員の { name, area } を Save/SkillAttack/sa_dancers.lua に書き出す(RIVAL 登録時の名前確認用)

IMPORTANT: master_music.txt / score_<code>.txt は Shift_JIS(cp932)。トップページは meta charset を見る。
IMPORTANT: この ps1 は Windows PowerShell 5.1(.NET Framework)を前提にする。保存は UTF-8 BOM 付き。
#>

param(
    [string]$TargetRoot = "",
    [switch]$Offline,
    [switch]$Force,
    [switch]$Refresh,           # 全員の txt を取り直す(1 回 -MaxFetch 件ずつ。通常は不要)
    [int]$MaxFetch = 300,
    [string[]]$Area = @(),
    [string[]]$Rival = @(),
    [int]$Limit = 0,
    [switch]$AreaOnly,
    [switch]$ExactTies,         # 互換のため受け付けるだけ(txt に日時があるので不要になった)
    [string]$Out = "",
    [string[]]$SongsExtra = @(),
    [string]$BaseUrl = "",       # 試験用(偽のサーバー)。通常は指定しない
    [string]$DataDir = ""        # 試験用(Save\SkillAttack の代わり)。通常は指定しない
)

$ErrorActionPreference = "Stop"
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}

# ---------------------------------------------------------------- パス
$ScriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$RootDir = $ScriptRoot; while (-not (Test-Path -LiteralPath (Join-Path $RootDir "Program\OutFox.exe"))) { $up = Split-Path -Parent $RootDir; if (-not $up) { $RootDir = $ScriptRoot; break }; $RootDir = $up }  # Tools\ の下に置いてもインストール直下を探す
if ($TargetRoot) { $RootDir = (Resolve-Path -LiteralPath $TargetRoot).Path }
$SaveDir = if ($DataDir) { $DataDir } else { Join-Path $RootDir "Save\SkillAttack" }
$CacheDir = Join-Path $SaveDir "cache"
$DbDir = Join-Path $SaveDir "db"
$DbStateJson = Join-Path $SaveDir "db_state.json"
$NetStateJson = Join-Path $SaveDir "net_state.json"
$StatusTxt = Join-Path $SaveDir "last_status.txt"
$EngineCs = Join-Path $ScriptRoot "Tools_skillattack_engine.cs"
$DancersJson = Join-Path $SaveDir "dancers.json"
$DancersLua = Join-Path $SaveDir "sa_dancers.lua"
if (-not $Out) { $Out = Join-Path $SaveDir "sa_top.lua" }
$UnmatchedTxt = Join-Path $SaveDir "unmatched.txt"
$SongsDir = Join-Path $RootDir "Songs"
$PrefsIni = Join-Path $RootDir "Save\Preferences.ini"
# テーマの UserPrefs はテーマのフォルダ名の下(Save/Preferences.ini の [Options] Theme=)。
# 2026-10-14 まで "DDR A3" 固定で、今のテーマ(DDR A3 - Advanced Iteration)の設定を読んでいなかった。
function Get-ThemePrefDir {
    $name = ""
    try {
        $sec = ""
        foreach ($line in [System.IO.File]::ReadAllLines($PrefsIni)) {
            if ($line -match '^\[(.+)\]\s*$') { $sec = $Matches[1]; continue }
            if ($sec -eq "Options" -and $line -match '^Theme=(.*)$') { $name = $Matches[1].Trim(); break }
        }
    } catch {}
    if (-not $name) { $name = "DDR A3 - Advanced Iteration" }
    return (Join-Path $RootDir ("Save\UserPrefs\" + $name))
}
$AreaPref = Join-Path (Get-ThemePrefDir) "SkillAttackArea.cfg"
$LocalProfilesDir = Join-Path $RootDir "Save\LocalProfiles"
$Base = if ($BaseUrl) { $BaseUrl } else { "http://skillattack.com/sa4/" }
$UA = "Mozilla/5.0 (DDR A3 theme offline tool; monthly, static txt only)"

$RequestInterval = 3.0      # 秒。リクエストの間隔(2026-10-13 に 1 秒から延長)
$RequestTimeoutSec = 20
$MinHoursBetweenRuns = 24   # 前回の通信からこの時間内は通信しない(-Force で解除)
$MaxConsecutiveErrors = 2   # 404 以外のエラーがこの回数続いたら通信をやめる
$Max404Streak = 5           # txt の 404 がこの回数続いたら通信をやめる(最初の 3 件が全部 404 でもやめる)
$MaxProfileFetch = 20       # 1 回の実行で取る個人ページ(PHP。漢字・かなだけの名前の Twitter 用)の上限。残りは次回
$MasterMaxAgeDays = 7       # master_music.txt を取り直す間隔
$ProfileMaxAgeDays = 3650   # 個人ページ(Twitter)はほぼ変わらないので取り直さない

# SA の 9 譜面の並び(曲別ページの列順)
$SpDiffs = @("beginner", "basic", "difficult", "expert", "challenge")
$DpDiffs = @("basic", "difficult", "expert", "challenge")

# テーマの所属エリアキー(Scripts/02 ThemePrefs.lua の AREA_LIST)→ SA のエリア表記
$AreaKeyToSa = [ordered]@{
    "CTY-JP" = "日本"; "CTY-HK" = "香港"; "CTY-KR" = "韓国"; "CTY-TW" = "台湾"; "CTY-TH" = "タイ"
    "CTY-SG" = "シンガポール"; "CTY-PH" = "フィリピン"; "CTY-ID" = "インドネシア"
    "CTY-AU" = "オーストラリア"; "CTY-NZ" = "ニュージーランド"; "CTY-CA" = "カナダ"
    "CTY-US" = "アメリカ"; "CTY-EU" = "ヨーロッパ"; "CTY-OVERSEAS" = "海外"
}
$JpPrefs = @("北海道", "青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県", "茨城県", "栃木県", "群馬県",
             "埼玉県", "千葉県", "東京都", "神奈川県", "新潟県", "富山県", "石川県", "福井県", "山梨県", "長野県",
             "岐阜県", "静岡県", "愛知県", "三重県", "滋賀県", "京都府", "大阪府", "兵庫県", "奈良県", "和歌山県",
             "鳥取県", "島根県", "岡山県", "広島県", "山口県", "徳島県", "香川県", "愛媛県", "高知県", "福岡県",
             "佐賀県", "長崎県", "熊本県", "大分県", "宮崎県", "鹿児島県", "沖縄県")
for ($i = 0; $i -lt $JpPrefs.Count; $i++) {
    $AreaKeyToSa["JP-{0:D2}" -f ($i + 1)] = $JpPrefs[$i]
}
# 米国の州は SA に無い(「アメリカ」でひとまとめ)。US-xx はすべて「アメリカ」に倒す。
$UsStates = @("AL","AK","AZ","AR","CA","CO","CT","DE","DC","FL","GA","HI","ID","IL","IN","IA","KS",
              "KY","LA","ME","MD","MA","MI","MN","MS","MO","MT","NE","NV","NH","NJ","NM","NY","NC",
              "ND","OH","OK","OR","PA","RI","SC","SD","TN","TX","UT","VT","VA","WA","WV","WI","WY")
foreach ($s in $UsStates) { $AreaKeyToSa["US-$s"] = "アメリカ" }

# 曲名の手動対応表(正規化前の #TITLE → SA の index)。自動照合で外れたものだけ足す。
$TitleOverrides = @{
    # "BOOM BOOM DOLLAR (K.O.G G3 MIX)" = 123
}

$FcName = @{ 1 = "fc"; 2 = "pfc"; 3 = "mfc" }
$SpCols = @("Gsp", "Bsp", "Dsp", "Esp", "Csp")     # BEGINNER BASIC DIFFICULT EXPERT CHALLENGE
$DpCols = @("Bdp", "Ddp", "Edp", "Cdp")
$SeqIndex = @{ 0 = "beginner"; 1 = "basic"; 2 = "difficult"; 3 = "expert"; 4 = "challenge" }

$Sjis = [System.Text.Encoding]::GetEncoding("shift_jis")
$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)

# ---------------------------------------------------------------- HTTP
# IMPORTANT(2026-10-13): SA サーバーは弱い。つながらない・エラーが続くときは**その場で通信をやめる**。
# $script:NetDown が立ったら以後の Invoke-SaFetch はすべて失敗を返す(やり直さない)。
$script:LastRequest = Get-Date "1970-01-01"
$script:NetDown = $false
$script:NetDownReason = ""
$script:Requests = 0
$script:ConsecutiveErrors = 0

function Invoke-SaFetch {
    # 戻り値: @{ Ok; Status; Bytes; Error }。例外は投げない。
    param([string]$Url)
    if ($script:NetDown) { return @{ Ok = $false; Status = 0; Bytes = $null; Error = "network stopped" } }
    $wait = $RequestInterval - ((Get-Date) - $script:LastRequest).TotalSeconds
    if ($wait -gt 0) { Start-Sleep -Milliseconds ([int]($wait * 1000)) }
    $script:Requests++
    $res = @{ Ok = $false; Status = 0; Bytes = $null; Error = "" }
    $resp = $null
    try {
        $req = [System.Net.HttpWebRequest]::Create($Url)
        $req.UserAgent = $UA
        $req.Timeout = $RequestTimeoutSec * 1000
        $req.ReadWriteTimeout = $RequestTimeoutSec * 1000
        $req.AutomaticDecompression = [System.Net.DecompressionMethods]::GZip -bor [System.Net.DecompressionMethods]::Deflate
        $req.KeepAlive = $true
        $resp = $req.GetResponse()
        $ms = New-Object System.IO.MemoryStream
        $st = $resp.GetResponseStream()
        $st.CopyTo($ms)
        $st.Close()
        $res.Bytes = $ms.ToArray()
        $res.Status = [int]$resp.StatusCode
        $res.Ok = $true
        $script:ConsecutiveErrors = 0
    } catch [System.Net.WebException] {
        $we = $_.Exception
        if ($we.Response) {
            $res.Status = [int]$we.Response.StatusCode
            try { $we.Response.Close() } catch {}
        }
        $res.Error = $we.Message
        if ($res.Status -eq 404) {
            $script:ConsecutiveErrors = 0      # その人のファイルが無いだけ
        } else {
            $script:ConsecutiveErrors++
            # タイムアウト / 接続できない / 5xx はサーバー側の不調とみなして即座にやめる
            $fatal = ($res.Status -eq 0) -or ($res.Status -ge 500) -or ($script:ConsecutiveErrors -ge $MaxConsecutiveErrors)
            if ($fatal) {
                $script:NetDown = $true
                $script:NetDownReason = ("{0} (status {1}) {2}" -f $Url, $res.Status, $we.Message)
                Write-Host ("通信をやめます: {0}" -f $script:NetDownReason)
            }
        }
    } catch {
        $res.Error = $_.Exception.Message
        $script:NetDown = $true
        $script:NetDownReason = ("{0} {1}" -f $Url, $res.Error)
        Write-Host ("通信をやめます: {0}" -f $script:NetDownReason)
    } finally {
        if ($resp) { try { $resp.Close() } catch {} }
        $script:LastRequest = Get-Date
    }
    return $res
}

function ConvertTo-DecodedHtml {
    param([byte[]]$Bytes)
    # 先頭 4000 バイトを Latin1(1 バイト = 1 文字)として読み、charset= を探す
    $head = [System.Text.Encoding]::GetEncoding("ISO-8859-1").GetString($Bytes, 0, [Math]::Min(4000, $Bytes.Length))
    $encNames = @()
    $m = [regex]::Match($head, 'charset=["'']?([A-Za-z0-9_\-]+)')
    if ($m.Success) { $encNames += $m.Groups[1].Value }
    $encNames += @("utf-8", "shift_jis", "euc-jp")
    foreach ($name in $encNames) {
        try {
            $enc = [System.Text.Encoding]::GetEncoding($name)
            return $enc.GetString($Bytes)
        } catch { continue }
    }
    return [System.Text.Encoding]::UTF8.GetString($Bytes)
}

function Get-SaCachedFetch {
    # キャッシュが新しければそれ。古ければ取りに行き、失敗したら古いキャッシュでも返す(無ければ $null)。
    param([string]$Name, [string]$Url, [int]$MaxAgeDays, [switch]$NoNetwork)
    New-Item -ItemType Directory -Force -Path $CacheDir | Out-Null
    $path = Join-Path $CacheDir $Name
    $have = Test-Path $path
    if ($have) {
        $age = (Get-Date) - (Get-Item $path).LastWriteTime
        if ($NoNetwork -or $age.TotalDays -lt $MaxAgeDays) {
            return @{ Bytes = [System.IO.File]::ReadAllBytes($path); Cached = $true }
        }
    }
    if (-not $NoNetwork) {
        $r = Invoke-SaFetch -Url $Url
        if ($r.Ok) {
            [System.IO.File]::WriteAllBytes($path, $r.Bytes)
            return @{ Bytes = $r.Bytes; Cached = $false }
        }
    }
    if ($have) { return @{ Bytes = [System.IO.File]::ReadAllBytes($path); Cached = $true } }
    return $null
}

# ---------------------------------------------------------------- SA の解析
function ConvertFrom-SaMaster {
    param([byte[]]$Bytes)
    $txt = $Sjis.GetString($Bytes)
    $out = @{}
    foreach ($line in ($txt -split "`r?`n")) {
        if (-not $line) { continue }
        $f = $line -split "`t"
        if ($f.Count -lt 13) { continue }
        $idx = [int]$f[0]
        $levels = @()
        for ($c = 2; $c -le 10; $c++) { $levels += [int]$f[$c] }
        $out[$idx] = @{
            index = $idx; konami_id = $f[1]; levels = $levels
            title = [System.Net.WebUtility]::HtmlDecode($f[11]); artist = [System.Net.WebUtility]::HtmlDecode($f[12])
        }
    }
    return $out
}

# ---- JS 配列の読み出し(ページは JS で組み立てられ、データは  name = new Array('a', 1, ...)  に入っている)
#
# IMPORTANT(2026-09-20): 最初の実装は Python 版と同じ「1 文字ずつ読む while ループ」で書いたが、
# 実機のフル実行で 13 分経っても終わらず、CPU 使用時間が経過時間とほぼ同じ(ネットワーク待ちではなく
# 純粋な CPU 律速)になっていた。原因は PowerShell の**インタプリタのループ 1 回あたりのコストが重い**こと
# (Python の同じアルゴリズムなら問題にならない量でも、要素数が数千に達する配列(登録者 4,234 人分の
# スコア列など)を 1 曲・1 列につき 1 文字ずつ舐めると、1,280 曲 x 約 20 列 x 数千文字が積み上がる)。
# 対策: **境界探しとトークン分割の両方を .NET の正規表現(コンパイル済みネイティブコード)に肩代わりさせ、
# PowerShell 側のループ回数を「文字数」ではなく「トークン数」まで減らす**。
# クォート内の値に "(" ")" が来ても(曲名の "(K.O.G G3 MIX)" 等)正しく処理できるよう、クォート文字列を
# 正規表現の中で丸ごとマッチさせてから外側の走査へ渡す(このデータには Array(...) の入れ子は無いので、
# クォートの外側で最初に現れる ")" が配列の終端という前提で良い。バランス括弧の追跡は不要)。
function Get-JsArray {
    param([string]$Text, [string]$Name)
    # トップページは  dsName = new Array();  と空で宣言してから後で中身を入れ直すので、
    # 中身のある宣言(最後のもの)を採る
    $pattern = "\b" + [regex]::Escape($Name) + "\s*=\s*new Array\("
    $matches = [regex]::Matches($Text, $pattern)
    if ($matches.Count -eq 0) { return $null }
    $m = $matches[$matches.Count - 1]
    $rest = $Text.Substring($m.Index + $m.Length)
    # 配列の中身(クォート文字列 or それ以外)を、外側で最初に来る ")" の手前までまとめて 1 回で切り出す
    $boundary = [regex]::Match($rest, "^((?:'(?:[^'\\]|\\.)*'|`"(?:[^`"\\]|\\.)*`"|[^()'`"])*)\)", [Text.RegularExpressions.RegexOptions]::Singleline)
    if (-not $boundary.Success) { return $null }
    $content = $boundary.Groups[1].Value
    # トークンに分ける(1 要素 = 1 回の正規表現マッチ。文字ごとではなくトークンごとに PowerShell へ戻るので速い)
    $tokenMatches = [regex]::Matches($content, "'(?:[^'\\]|\\.)*'|`"(?:[^`"\\]|\\.)*`"|[^,]+")
    $res = New-Object System.Collections.Generic.List[object]
    foreach ($tm in $tokenMatches) {
        $raw = $tm.Value
        $qc = $raw.Length -ge 2 -and $raw[0] -eq $raw[$raw.Length - 1] -and ($raw[0] -eq "'" -or $raw[0] -eq '"')
        if ($qc) {
            # クォート文字列: "\X" は Python 版と同じく「バックスラッシュを落として X をそのまま残す」
            $inner = [regex]::Replace($raw.Substring(1, $raw.Length - 2), '\\(.)', '$1')
            $res.Add([System.Net.WebUtility]::HtmlDecode($inner))
        } else {
            # 素のトークン: 空(カンマの直後にもう一つカンマ、等)は Python 版と同じく黙って捨てる
            $tok = $raw.Trim()
            if (-not $tok) { continue }
            $iv = 0; $dv = 0.0
            if ([int]::TryParse($tok, [ref]$iv)) { $res.Add($iv) }
            elseif ([double]::TryParse($tok, [System.Globalization.NumberStyles]::Float, [System.Globalization.CultureInfo]::InvariantCulture, [ref]$dv)) { $res.Add($dv) }
            else { $res.Add($tok) }
        }
    }
    return $res
}

function ConvertTo-SaScoreInt {
    param($S)
    $s = ($S.ToString()) -replace ",", ""
    $s = $s.Trim()
    $v = 0
    if ($s -match '^\d+$' -and [long]::TryParse($s, [ref]$v)) { return $v }
    return $null
}

function ConvertFrom-SaTopPage {
    param([byte[]]$Bytes)
    $txt = ConvertTo-DecodedHtml -Bytes $Bytes
    $codes = Get-JsArray -Text $txt -Name "dsDdrcode"; if (-not $codes) { $codes = @() }
    $names = Get-JsArray -Text $txt -Name "dsName"; if (-not $names) { $names = @() }
    $areas = Get-JsArray -Text $txt -Name "dsArea"; if (-not $areas) { $areas = @() }
    $skill = Get-JsArray -Text $txt -Name "dsSkill"; if (-not $skill) { $skill = @() }
    $upd = Get-JsArray -Text $txt -Name "dsUpdate"; if (-not $upd) { $upd = @() }
    $out = @{}
    for ($i = 0; $i -lt $codes.Count; $i++) {
        $name = if ($i -lt $names.Count) { $names[$i].ToString() } else { "" }
        $area = if ($i -lt $areas.Count) { $areas[$i].ToString() } else { "" }
        $sk = if ($i -lt $skill.Count) { [double]$skill[$i] } else { 0.0 }
        $up = if ($i -lt $upd.Count) { $upd[$i].ToString() } else { "" }
        $out[$codes[$i].ToString()] = @{ name = $name; area = $area; skill = $sk; update = $up }
    }
    return $out
}

function Get-SaProfileTwitter {
    param([byte[]]$Bytes)
    $txt = ConvertTo-DecodedHtml -Bytes $Bytes
    $m = [regex]::Match($txt, "sTwitter\s*=\s*'([^']*)'")
    if ($m.Success) { return [System.Net.WebUtility]::HtmlDecode($m.Groups[1].Value).Trim() }
    return ""
}

# ---------------------------------------------------------------- 名前の正規化(ユーザー指定 2026-09-16)
# 本家のダンサーネームは 8 文字以内・英大文字と数字・記号は . - ? ! $ & + とスペースだけ(2026-09-16 ユーザー確認)。次の順で寄せる:
#   1. 小文字は大文字へ / @ と _ は - へ
#   2. 漢字・かな・使えない記号は落とす(= 漢字と英字の混在なら英字部分だけ)
#   3. 何も残らない(漢字・かなだけ)なら Twitter アカウント(@ を除く)の先頭 8 文字
#   4. Twitter も無ければ元の名前のまま(表示側の maxwidth で潰れるだけ)
$NameMax = 8
$NameMinAlpha = 2          # 英数字がこれ未満しか残らない名前(「けつばんP」→ "P")は「かな・漢字だけ」とみなして Twitter へ倒す
$NameAllowedPattern = '[^A-Z0-9.\-?!$&+ ]'   # 本家で使える記号は . - ? ! $ & + とスペース(2026-09-16 ユーザー確認)

function ConvertTo-NfkcUpper {
    param([string]$S)
    if (-not $S) { return "" }
    $norm = $S.Normalize([Text.NormalizationForm]::FormKC)
    return $norm.ToUpperInvariant().Replace("@", "-").Replace("_", "-")
}

function Get-ThemeName {
    param([string]$Name, [string]$Twitter, [string]$Code)
    $s = ([regex]::Replace((ConvertTo-NfkcUpper $Name), $NameAllowedPattern, "")).Trim()
    if (($s -replace " ", "").Length -ge $NameMinAlpha) {
        return $s.Substring(0, [Math]::Min($NameMax, $s.Length))
    }
    if ($Twitter) {
        # Python 版と同じ順序: NFKC + 大文字化 → 先頭の @ だけを落とす(lstrip)→ _ を - へ → 使えない記号を除去
        $twNorm = $Twitter.Normalize([Text.NormalizationForm]::FormKC).ToUpperInvariant().TrimStart("@").Replace("_", "-")
        $tw = [regex]::Replace($twNorm, $NameAllowedPattern, "").Trim()
        if ($tw) { return $tw.Substring(0, [Math]::Min($NameMax, $tw.Length)) }
    }
    if ($s) { return $s.Substring(0, [Math]::Min($NameMax, $s.Length)) }
    if ($Code -and $Code -match '^\d{8}$') { return $Code }
    $fallback = if ($Name) { $Name } else { "" }
    return $fallback.Substring(0, [Math]::Min($NameMax, $fallback.Length))
}

function Test-SaNeedsTwitter {
    param([string]$Name)
    $s = ([regex]::Replace((ConvertTo-NfkcUpper $Name), $NameAllowedPattern, "")).Replace(" ", "")
    return ($s.Length -lt $NameMinAlpha)
}

# ---------------------------------------------------------------- 曲の照合
function ConvertTo-NormTitle {
    param([string]$T)
    $t = [System.Net.WebUtility]::HtmlDecode($(if ($T) { $T } else { "" }))
    $t = $t.Normalize([Text.NormalizationForm]::FormKC).ToLowerInvariant()
    $t = [regex]::Replace($t, '[\s　]+', "")
    $t = $t.Replace("~", "〜").Replace("～", "〜")
    $t = [regex]::Replace($t, "[’'‘`´]", "'")
    return $t
}

function ConvertTo-LooseTitle {
    param([string]$T)
    # 記号を全部落とした比較用(K.O.G G3 と K.O.G. G3 のような差を吸収)
    return [regex]::Replace((ConvertTo-NormTitle $T), '[^0-9a-z぀-ヿ一-鿿]+', "")
}

function Read-SimfileTitle {
    param([string]$SongDir)
    foreach ($ext in @(".ssc", ".sm", ".dwi")) {
        $files = Get-ChildItem -Path $SongDir -File | Where-Object { $_.Extension -ieq $ext } | Sort-Object Name
        foreach ($fi in $files) {
            $bytes = [System.IO.File]::ReadAllBytes($fi.FullName)
            if ($bytes.Length -gt 20000) { $bytes = $bytes[0..19999] }
            $s = $null
            foreach ($encName in @("utf-8", "shift_jis", "ISO-8859-1")) {
                try {
                    if ($encName -eq "utf-8") {
                        # BOM 付き UTF-8 も含めて読む(utf-8-sig 相当)
                        $s = [System.Text.Encoding]::UTF8.GetString($bytes)
                    } else {
                        $s = [System.Text.Encoding]::GetEncoding($encName).GetString($bytes)
                    }
                    break
                } catch { continue }
            }
            if (-not $s) { continue }
            $m = [regex]::Match($s, '#TITLE:([^;]*);')
            if ($m.Success) { return $m.Groups[1].Value.Trim() }
        }
    }
    return $null
}

# 曲の置き場(2026-09-24)。インストール直下の Songs/ に加えて、Save/Preferences.ini の AdditionalSongFolders
# (カンマ区切り)も探す。エンジンは後者を /AdditionalSongs/ に載せるので、キーもその形にする
# (Song:GetSongDir() が返す形。テーマ側は末尾の「グループ/曲フォルダ」でも引けるので、形が違っても当たる)。
function Get-SongRoots {
    $roots = New-Object System.Collections.Generic.List[object]
    if (Test-Path $SongsDir) { $roots.Add(@{ Path = $SongsDir; Prefix = "/Songs" }) }
    $extra = @()
    try {
        foreach ($line in (Get-Content -Path $PrefsIni -Encoding UTF8)) {
            if ($line -match '^\s*AdditionalSongFolders\s*=\s*(.*)$') { $extra = $Matches[1] -split ',' }
        }
    } catch {}
    foreach ($e in ($extra + $SongsExtra)) {
        $p = ([string]$e).Trim().Trim('"')
        if (-not $p) { continue }
        if (-not [System.IO.Path]::IsPathRooted($p)) { $p = Join-Path $RootDir $p }
        if (Test-Path $p) {
            $roots.Add(@{ Path = $p; Prefix = "/AdditionalSongs" })
        } else {
            Write-Host "WARNING: song folder not found: $p"
        }
    }
    foreach ($r in $roots) { Write-Host ("song folder: {0}  ({1})" -f $r.Path, $r.Prefix) }
    return $roots
}

function Get-MatchedSongs {
    param([hashtable]$Master)
    $byNorm = @{}
    $byLoose = @{}
    foreach ($idx in $Master.Keys) {
        $m = $Master[$idx]
        $kn = ConvertTo-NormTitle $m.title
        if (-not $byNorm.ContainsKey($kn)) { $byNorm[$kn] = New-Object System.Collections.Generic.List[int] }
        $byNorm[$kn].Add($idx)
        $kl = ConvertTo-LooseTitle $m.title
        if (-not $byLoose.ContainsKey($kl)) { $byLoose[$kl] = New-Object System.Collections.Generic.List[int] }
        $byLoose[$kl].Add($idx)
    }
    $songs = @{}
    $unmatched = New-Object System.Collections.Generic.List[object]
    $ambiguous = New-Object System.Collections.Generic.List[object]
    $seenTail = New-Object System.Collections.Generic.HashSet[string]
    foreach ($root in (Get-SongRoots)) {
    foreach ($g in (Get-ChildItem -Path $root.Path -Directory | Sort-Object Name)) {
        foreach ($s in (Get-ChildItem -Path $g.FullName -Directory | Sort-Object Name)) {
            # 同じ「グループ/曲フォルダ」が複数の置き場にあるときは先に見つけた方(エンジンも先の方を使う)
            if (-not $seenTail.Add(("$($g.Name)/$($s.Name)").ToLowerInvariant())) { continue }
            $title = Read-SimfileTitle -SongDir $s.FullName
            if ($null -eq $title) { continue }
            $key = "$($root.Prefix)/$($g.Name)/$($s.Name)/"
            if ($TitleOverrides.ContainsKey($title)) {
                $songs[$key] = $TitleOverrides[$title]
                continue
            }
            $cands = $null
            $kn = ConvertTo-NormTitle $title
            if ($byNorm.ContainsKey($kn)) { $cands = $byNorm[$kn] }
            if (-not $cands) {
                $kl = ConvertTo-LooseTitle $title
                if ($byLoose.ContainsKey($kl)) { $cands = $byLoose[$kl] }
            }
            if (-not $cands -or $cands.Count -eq 0) {
                $unmatched.Add(@($key, $title))
            } elseif ($cands.Count -eq 1) {
                $songs[$key] = $cands[0]
            } else {
                # 同名が複数(LA BAMBA / La Bamba 等)。大文字小文字まで一致するものを優先、無ければ先頭
                $exact = @($cands | Where-Object { $Master[$_].title -eq $title })
                $chosen = if ($exact.Count -gt 0) { $exact[0] } else { $cands[0] }
                $songs[$key] = $chosen
                $ambiguous.Add(@($key, $title, $cands))
            }
        }
    }
    }
    return @{ Songs = $songs; Unmatched = $unmatched; Ambiguous = $ambiguous }
}

# ---------------------------------------------------------------- Lua 出力
function ConvertTo-LuaString {
    param([string]$S)
    if (-not $S) { $S = "" }
    $S = $S.Replace("\", "\\").Replace('"', '\"').Replace("`n", "\n").Replace("`r", "")
    return '"' + $S + '"'
}

function ConvertTo-RecLua {
    param([hashtable]$Rec)
    $parts = New-Object System.Collections.Generic.List[string]
    $parts.Add("score={0}" -f [int]$Rec.score)
    $nm = if ($Rec.ContainsKey("theme_name") -and $Rec.theme_name) { $Rec.theme_name } else { $Rec.name }
    $parts.Add("name=" + (ConvertTo-LuaString $nm))
    $parts.Add("raw=" + (ConvertTo-LuaString $Rec.name))
    $parts.Add("code=" + (ConvertTo-LuaString $Rec.code))
    $parts.Add("ties={0}" -f [int]$Rec.ties)
    if ($Rec.ContainsKey("fc") -and $Rec.fc) { $parts.Add("fc=" + (ConvertTo-LuaString $Rec.fc)) }
    if ($Rec.ContainsKey("date") -and $Rec.date) { $parts.Add("date=" + (ConvertTo-LuaString $Rec.date)) }
    if ($Rec.ContainsKey("area") -and $Rec.area) { $parts.Add("area=" + (ConvertTo-LuaString $Rec.area)) }
    return "{" + ($parts -join ",") + "}"
}

function Write-SaLua {
    param(
        [string]$Path, [string]$Generated, [hashtable]$Master, [hashtable]$Songs,
        [hashtable]$National, [hashtable]$Areas, [hashtable]$Rivals, [hashtable]$Dancers
    )
    $L = New-Object System.Collections.Generic.List[string]
    $L.Add("-- SKILL ATTACK の全国 1 位 / エリア 1 位。Tools_skillattack.ps1 が生成する(手で編集しない)。")
    $L.Add("-- 生成: $Generated   母集団は SA 登録者(本家の全国とは違う)")
    $L.Add("return {")
    $L.Add("  generated = " + (ConvertTo-LuaString $Generated) + ",")
    $L.Add("  songs = {")
    foreach ($key in ($Songs.Keys | Sort-Object)) {
        $L.Add("    [" + (ConvertTo-LuaString $key) + "] = " + [int]$Songs[$key] + ",")
    }
    $L.Add("  },")

    function Emit-Block {
        param([string]$Name, [hashtable]$Table)
        $L.Add("  $Name = {")
        foreach ($idx in ($Table.Keys | Sort-Object)) {
            $charts = $Table[$idx]
            if (-not $charts -or $charts.Count -eq 0) { continue }
            $L.Add("    [$idx] = { title=" + (ConvertTo-LuaString $Master[$idx].title) + ",")
            foreach ($style in @("sp", "dp")) {
                $diffs = if ($style -eq "sp") { $SpDiffs } else { $DpDiffs }
                $items = New-Object System.Collections.Generic.List[string]
                foreach ($d in $diffs) {
                    $ck = "$style|$d"
                    if ($charts.ContainsKey($ck)) { $items.Add("$d=" + (ConvertTo-RecLua $charts[$ck])) }
                }
                if ($items.Count -gt 0) { $L.Add("      $style = { " + ($items -join ", ") + " },") }
            }
            $L.Add("    },")
        }
        $L.Add("  },")
    }

    Emit-Block -Name "national" -Table $National
    $L.Add("  area = {")
    foreach ($akey in ($Areas.Keys | Sort-Object)) {
        $saname = if ($AreaKeyToSa.Contains($akey)) { $AreaKeyToSa[$akey] } else { $akey }
        $L.Add("    [" + (ConvertTo-LuaString $akey) + "] = { saname=" + (ConvertTo-LuaString $saname) + ", charts = {")
        $table = $Areas[$akey]
        foreach ($idx in ($table.Keys | Sort-Object)) {
            $charts = $table[$idx]
            if (-not $charts -or $charts.Count -eq 0) { continue }
            $L.Add("      [$idx] = {")
            foreach ($style in @("sp", "dp")) {
                $diffs = if ($style -eq "sp") { $SpDiffs } else { $DpDiffs }
                $items = New-Object System.Collections.Generic.List[string]
                foreach ($d in $diffs) {
                    $ck = "$style|$d"
                    if ($charts.ContainsKey($ck)) { $items.Add("$d=" + (ConvertTo-RecLua $charts[$ck])) }
                }
                if ($items.Count -gt 0) { $L.Add("        $style = { " + ($items -join ", ") + " },") }
            }
            $L.Add("      },")
        }
        $L.Add("    } },")
    }
    $L.Add("  },")

    # rivals: [code] = { name=<生の名前>, area=<SA のエリア名>, charts = { [songIndex] = { sp=..., dp=... } } }
    # (national/area と違い「勝者選び」は無い。その本人の記録をそのまま出すだけ)
    $L.Add("  rivals = {")
    foreach ($code in ($Rivals.Keys | Sort-Object)) {
        $table = $Rivals[$code]
        if (-not $table -or $table.Count -eq 0) { continue }
        $info = if ($Dancers.ContainsKey($code)) { $Dancers[$code] } else { @{} }
        $infoName = if ($info.ContainsKey("name")) { $info["name"] } else { "" }
        $infoArea = if ($info.ContainsKey("area")) { $info["area"] } else { "" }
        $L.Add("    [" + (ConvertTo-LuaString $code) + "] = { name=" + (ConvertTo-LuaString $infoName) + ", area=" + (ConvertTo-LuaString $infoArea) + ", charts = {")
        foreach ($idx in ($table.Keys | Sort-Object)) {
            $charts = $table[$idx]
            if (-not $charts -or $charts.Count -eq 0) { continue }
            $L.Add("      [$idx] = {")
            foreach ($style in @("sp", "dp")) {
                $diffs = if ($style -eq "sp") { $SpDiffs } else { $DpDiffs }
                $items = New-Object System.Collections.Generic.List[string]
                foreach ($d in $diffs) {
                    $ck = "$style|$d"
                    if ($charts.ContainsKey($ck)) { $items.Add("$d=" + (ConvertTo-RecLua $charts[$ck])) }
                }
                if ($items.Count -gt 0) { $L.Add("        $style = { " + ($items -join ", ") + " },") }
            }
            $L.Add("      },")
        }
        $L.Add("    } },")
    }
    $L.Add("  },")
    $L.Add("}")
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Path) | Out-Null
    [System.IO.File]::WriteAllText($Path, (($L -join "`n") + "`n"), $Utf8NoBom)
}

# ---------------------------------------------------------------- main
function Read-SaAreaPref {
    try {
        $v = (Get-Content -Path $AreaPref -Raw -Encoding UTF8).Trim()
        return $v
    } catch { return "" }
}

# PLAYER SETTING の RIVAL1〜3 に登録された SA コードを集める(全ローカルプロファイル横断)。
# 保存形式は Scripts/03 OptionRow.lua の SetGameSettingRival() と合わせて  ["Rival1"] = "SA:12345678"。
# Lua を実行せずテキストで拾う(このファイルの形は 1 行 1 キーで安定しているため。→ CLAUDE.md の既存の作法)。
function Get-ConfiguredRivals {
    $codes = New-Object System.Collections.Generic.HashSet[string]
    if (-not (Test-Path $LocalProfilesDir)) { return $codes }
    foreach ($dir in (Get-ChildItem -Path $LocalProfilesDir -Directory)) {
        $path = Join-Path $dir.FullName "DDRProfileData.lua"
        if (-not (Test-Path $path)) { continue }
        try { $txt = Get-Content -Path $path -Raw -Encoding UTF8 } catch { continue }
        foreach ($m in [regex]::Matches($txt, '\["Rival[123]"\]\s*=\s*"SA:(\d+)"')) {
            [void]$codes.Add($m.Groups[1].Value)
        }
    }
    return $codes
}

function Write-SaDancersLua {
    param([string]$Path, [hashtable]$Dancers)
    <#
    Save/SkillAttack/sa_dancers.lua : { [code] = { name=..., area=... }, ... } 全登録者ぶん。
    PLAYER SETTING の DDR-CODE 登録パネルが、登録直後にその場で名前を確認表示するための軽量データ。
    生の名前のまま(本家のダンサーネーム規則への整形は sa_top.lua の rivals ブロックにだけ持つ)。
    #>
    $L = New-Object System.Collections.Generic.List[string]
    $L.Add("-- SKILL ATTACK の登録者一覧(コード → 名前・エリア)。Tools_skillattack.ps1 が生成する(手で編集しない)。")
    $L.Add("-- RIVAL の DDR-CODE 登録パネルが、登録直後の名前確認だけに使う。")
    $L.Add("return {")
    foreach ($code in ($Dancers.Keys | Sort-Object)) {
        $d = $Dancers[$code]
        $nm = if ($d.ContainsKey("name")) { $d["name"] } else { "" }
        $ar = if ($d.ContainsKey("area")) { $d["area"] } else { "" }
        $L.Add("  [" + (ConvertTo-LuaString $code) + "] = { name=" + (ConvertTo-LuaString $nm) + ", area=" + (ConvertTo-LuaString $ar) + " },")
    }
    $L.Add("}")
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Path) | Out-Null
    [System.IO.File]::WriteAllText($Path, (($L -join "`n") + "`n"), $Utf8NoBom)
}

function Read-SaDancersJson {
    if (-not (Test-Path $DancersJson)) { return @{} }
    $raw = Get-Content -Path $DancersJson -Raw -Encoding UTF8
    if (-not $raw) { return @{} }
    $obj = $raw | ConvertFrom-Json
    $out = @{}
    foreach ($p in $obj.PSObject.Properties) {
        $v = $p.Value
        $h = @{}
        foreach ($vp in $v.PSObject.Properties) { $h[$vp.Name] = $vp.Value }
        $out[$p.Name] = $h
    }
    return $out
}

function Write-SaDancersJson {
    param([hashtable]$Dancers)
    # Python 版と同じ形式(フラットな { code: { name, area, skill, update, twitter? } })を維持する。
    $ordered = [ordered]@{}
    foreach ($k in ($Dancers.Keys | Sort-Object)) { $ordered[$k] = $Dancers[$k] }
    $json = $ordered | ConvertTo-Json -Depth 5 -Compress
    [System.IO.File]::WriteAllText($DancersJson, $json, $Utf8NoBom)
}

# ---------------------------------------------------------------- 手元データの状態
function Read-JsonHash {
    param([string]$Path)
    $out = @{}
    if (-not (Test-Path $Path)) { return $out }
    try {
        $raw = Get-Content -Path $Path -Raw -Encoding UTF8
        if (-not $raw) { return $out }
        $obj = $raw | ConvertFrom-Json
        foreach ($p in $obj.PSObject.Properties) { $out[$p.Name] = $p.Value }
    } catch {}
    return $out
}

function Write-JsonHash {
    param([string]$Path, [hashtable]$H)
    $ordered = [ordered]@{}
    foreach ($k in ($H.Keys | Sort-Object)) { $ordered[$k] = $H[$k] }
    [System.IO.File]::WriteAllText($Path, ($ordered | ConvertTo-Json -Depth 4 -Compress), $Utf8NoBom)
}

$script:StatusLines = New-Object System.Collections.Generic.List[string]
function Add-Status {
    param([string]$S)
    Write-Host $S
    $script:StatusLines.Add($S)
}
function Write-Status {
    [System.IO.File]::WriteAllText($StatusTxt, (($script:StatusLines -join "`n") + "`n"), $Utf8NoBom)
}

# ================================================================== main
New-Item -ItemType Directory -Force -Path $SaveDir | Out-Null
Add-Type -TypeDefinition ([System.IO.File]::ReadAllText($EngineCs))
$logAction = [Action[string]] { param($m) Write-Host $m }

# 0) 通信するかどうか
$netState = Read-JsonHash $NetStateJson
$useNet = -not $Offline
if ($useNet -and -not $Force -and $netState.ContainsKey("last_attempt")) {
    try {
        $last = [datetime]::ParseExact([string]$netState["last_attempt"], "yyyy-MM-dd HH:mm:ss", [Globalization.CultureInfo]::InvariantCulture)
        $hours = ((Get-Date) - $last).TotalHours
        if ($hours -lt $MinHoursBetweenRuns) {
            $useNet = $false
            Add-Status ("前回の通信({0})から {1:F1} 時間しか経っていないため、SKILL ATTACK にはつながず手元のデータで作り直します。" -f $netState["last_attempt"], $hours)
        }
    } catch {}
}
if ($Offline) { Add-Status "手元のデータだけで作り直します(通信なし)。" }
if ($useNet) {
    # 失敗しても「試みた」ことを先に記録する(つながらないサーバーに何度も行かないため)
    $netState["last_attempt"] = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    Write-JsonHash $NetStateJson $netState
}

# 1) 登録者一覧(トップページの JS 配列に全員分: 名前・エリア・スキル・最終更新日)。1 回だけ
$dancers = Read-SaDancersJson
$top = @{}
if ($useNet) {
    $r = Invoke-SaFetch -Url $Base
    if ($r.Ok) {
        $top = ConvertFrom-SaTopPage -Bytes $r.Bytes
        if ($top.Count -eq 0) {
            Add-Status "トップページから登録者を読めませんでした(ページの形が変わった可能性)。通信をやめます。"
            $script:NetDown = $true
            $script:NetDownReason = "top page unreadable"
        }
    } else {
        Add-Status ("SKILL ATTACK につながりませんでした: {0}" -f $r.Error)
    }
}
if ($top.Count -gt 0) {
    foreach ($code in $top.Keys) {
        $d = $top[$code]
        $old = if ($dancers.ContainsKey($code)) { $dancers[$code] } else { @{} }
        # エリアが空になった人は以前の値を残す(消えるより残るほうが害が少ない)
        if (-not $d.area -and $old.ContainsKey("area") -and $old.area) { $d.area = $old.area }
        if ($old.ContainsKey("twitter")) { $d.twitter = $old.twitter }
        $dancers[$code] = $d
    }
    Write-SaDancersJson -Dancers $dancers
    Write-SaDancersLua -Path $DancersLua -Dancers $dancers
}
# 集計の対象: 最新のトップページにいる人(取れなければ前回の一覧)
$activeCodes = if ($top.Count -gt 0) { @($top.Keys) } else { @($dancers.Keys) }
Write-Host ("dancers: top page {0}, known {1}, used {2}" -f $top.Count, $dancers.Count, $activeCodes.Count)
if ($AreaOnly) { Write-Status; return }
if ($dancers.Count -eq 0) {
    Add-Status "登録者一覧がありません(初回で SKILL ATTACK につながらない)。何も作れませんでした。"
    Write-Status; exit 1
}

# 2) 曲マスター(静的ファイル)
$noNet = (-not $useNet) -or $script:NetDown
$r = Get-SaCachedFetch -Name "master_music.txt" -Url ($Base + "data/master_music.txt") -MaxAgeDays $MasterMaxAgeDays -NoNetwork:$noNet
if (-not $r) {
    Add-Status "曲マスター(master_music.txt)がありません。何も作れませんでした。"
    Write-Status; exit 1
}
$master = ConvertFrom-SaMaster -Bytes $r.Bytes
Write-Host ("master: {0} songs ({1})" -f $master.Count, $(if ($r.Cached) { "cache" } else { "fetched" }))

# 3) 曲の照合
$matchResult = Get-MatchedSongs -Master $master
$songs = $matchResult.Songs
$unmatched = $matchResult.Unmatched
$ambiguous = $matchResult.Ambiguous
$lines = New-Object System.Collections.Generic.List[string]
$lines.Add("# Songs/ にあって SA の曲マスターに照合できなかった曲(削除曲・表記違い)。TITLE_OVERRIDES で手動対応できる")
foreach ($pair in $unmatched) { $lines.Add("$($pair[0])`t$($pair[1])") }
if ($ambiguous.Count -gt 0) {
    $lines.Add("# 同名が複数あり先頭を採ったもの")
    foreach ($t in $ambiguous) { $lines.Add("$($t[0])`t$($t[1])`t$($t[2] -join ',')") }
}
[System.IO.File]::WriteAllText($UnmatchedTxt, (($lines -join "`n") + "`n"), $Utf8NoBom)
Write-Host ("songs: matched {0} / unmatched {1} / ambiguous {2}  -> {3}" -f $songs.Count, $unmatched.Count, $ambiguous.Count, $UnmatchedTxt)

# 4) エリアの対象
$areaKeys = @($Area | Where-Object { $_ })
if ($areaKeys.Count -eq 0) {
    $pref = Read-SaAreaPref
    if ($pref) { $areaKeys = @($pref) }
}
foreach ($k in $areaKeys) {
    if (-not $AreaKeyToSa.Contains($k)) { Write-Host "WARNING: unknown area key $k" }
}
$areaSa = @{}
foreach ($k in $areaKeys) { $areaSa[$k] = if ($AreaKeyToSa.Contains($k)) { $AreaKeyToSa[$k] } else { $null } }
Write-Host ("area keys: {0}" -f $(if ($areaSa.Count -gt 0) { ($areaSa.Keys -join ',') } else { "(none)" }))

# 5) ライバル
$rivalCodes = New-Object System.Collections.Generic.HashSet[string]
foreach ($c in $Rival) { if ($c) { [void]$rivalCodes.Add($c) } }
foreach ($c in (Get-ConfiguredRivals)) { [void]$rivalCodes.Add($c) }
Write-Host ("rival codes: {0}" -f $(if ($rivalCodes.Count -gt 0) { ($rivalCodes | Sort-Object) -join ',' } else { "(none)" }))

# 6) 手元のデータ(db)。初回は旧版の曲別ページのキャッシュから作る(通信なし)
New-Item -ItemType Directory -Force -Path $DbDir | Out-Null
$dbState = Read-JsonHash $DbStateJson     # code → そのデータを取ったときのトップページの最終更新日
$hasDb = @(Get-ChildItem -Path $DbDir -Filter "score_*.txt" -File -ErrorAction SilentlyContinue | Select-Object -First 1).Count -gt 0
if (-not $hasDb) {
    $musicFiles = @(Get-ChildItem -Path $CacheDir -Filter "music_*.html" -File -ErrorAction SilentlyContinue)
    if ($musicFiles.Count -gt 0) {
        # 種の時点 = 曲別ページを取った最初の日の 0 時(取得に 1 時間ほどかかるので、その日に更新した人は取り直しの対象になる)
        $seedStamp = ($musicFiles | Measure-Object -Property LastWriteTime -Minimum).Minimum.ToString("yyyy/MM/dd 00:00")
        Add-Status ("初回: 旧版の曲別ページのキャッシュ {0} 件から手元のデータを作ります(通信なし。十数分かかります)。基準 {1}" -f $musicFiles.Count, $seedStamp)
        $n = [SaEngine]::SeedFromMusicCache($CacheDir, $DbDir, $logAction)
        Add-Status ("  {0} 人ぶんの手元データを作りました" -f $n)
    }
}
# 状態の無い手元データ(種、または別の PC からコピーしたもの)には「種の時点」を入れる。
# 入れないと全員が「更新あり」に見えて取り直しになる。
$noState = @(Get-ChildItem -Path $DbDir -Filter "score_*.txt" -File -ErrorAction SilentlyContinue | Where-Object { -not $dbState.ContainsKey($_.BaseName.Substring(6)) })
$musicFiles = @(Get-ChildItem -Path $CacheDir -Filter "music_*.html" -File -ErrorAction SilentlyContinue)
$seedStamp = ""
if ($musicFiles.Count -gt 0) { $seedStamp = ($musicFiles | Measure-Object -Property LastWriteTime -Minimum).Minimum.ToString("yyyy/MM/dd 00:00") }
if ($noState.Count -gt 0) {
    $stamp = if ($seedStamp) { $seedStamp } else { ($noState | Measure-Object -Property LastWriteTime -Minimum).Minimum.ToString("yyyy/MM/dd 00:00") }
    foreach ($f in $noState) { $dbState[$f.BaseName.Substring(6)] = $stamp }
    Write-JsonHash $DbStateJson $dbState
    Write-Host ("db state: {0} 人に基準 {1} を入れました" -f $noState.Count, $stamp)
}
# 種に記録の無い登録者(スキル 0 の人など。2026-10 時点で約 700 人)も、種の時点より後に更新していなければ
# 「その時点で記録なし」として刻印する。入れないと初回の通信でその人数ぶんの空の txt を取りに行く。
if ($seedStamp) {
    $added = 0
    foreach ($code in @($dancers.Keys)) {
        if ($dbState.ContainsKey($code)) { continue }
        $u = if ($dancers[$code].ContainsKey("update")) { [string]$dancers[$code].update } else { "" }
        if ([string]::CompareOrdinal($u, $seedStamp) -le 0) { $dbState[$code] = $seedStamp; $added++ }
    }
    if ($added -gt 0) {
        Write-JsonHash $DbStateJson $dbState
        Write-Host ("db state: 種に記録の無い {0} 人に基準 {1} を入れました(取得しない)" -f $added, $seedStamp)
    }
}

# 7) 差分取得: 前回から最終更新日が進んだ人の txt だけ取る(静的ファイル。PHP は通らない)
if ($useNet -and -not $script:NetDown -and $top.Count -gt 0) {
    $need = New-Object System.Collections.Generic.List[object]
    foreach ($code in $top.Keys) {
        $upd = [string]$top[$code].update
        $prev = if ($dbState.ContainsKey($code)) { [string]$dbState[$code] } else { "" }
        $stale = $Refresh -or (-not $dbState.ContainsKey($code)) -or ($upd -and ([string]::CompareOrdinal($upd, $prev) -gt 0))
        if ($stale) {
            # ライバルを最優先、その後は最近更新した人から
            $prio = if ($rivalCodes.Contains($code)) { "9999" } else { $upd }
            $need.Add(@{ code = $code; upd = $upd; prio = $prio })
        }
    }
    $todo = @($need | Sort-Object -Property @{ Expression = { $_.prio }; Descending = $true })
    $limitN = [Math]::Min($todo.Count, [Math]::Max(0, $MaxFetch))
    Add-Status ("更新があった人: {0} 人。今回取るのは {1} 人(間隔 {2} 秒)" -f $todo.Count, $limitN, $RequestInterval)
    $got = 0; $missing = 0; $badFmt = 0; $keptFc = 0; $streak404 = 0
    $streakPrev = New-Object System.Collections.Generic.List[object]
    $t0 = Get-Date
    for ($i = 0; $i -lt $limitN; $i++) {
        if ($script:NetDown) { break }
        $code = $todo[$i].code
        $url = $Base + "data/dancer/$code/score_$code.txt"
        $r = Invoke-SaFetch -Url $url
        if ($r.Ok) {
            $err = ""
            $rows = [SaEngine]::ParseTxt($r.Bytes, $code, [ref]$err)
            if ($null -eq $rows) {
                $badFmt++
                Write-Host ("  {0}: 形式が想定と違うため保存しません({1})" -f $code, $err)
                if ($badFmt -ge 3 -and $got -eq 0) {
                    $script:NetDown = $true
                    $script:NetDownReason = "txt の形式が想定と違う(3 人続けて)。ツールの更新が必要"
                    Add-Status ("通信をやめます: {0}" -f $script:NetDownReason)
                }
                continue
            }
            $path = Join-Path $DbDir "score_$code.txt"
            $kept = 0
            $bytes = [SaEngine]::MergeKeepFc($r.Bytes, $path, $code, [ref]$kept)
            $keptFc += $kept
            [System.IO.File]::WriteAllBytes($path, $bytes)
            $dbState[$code] = $todo[$i].upd
            $got++
            $streak404 = 0
            $streakPrev.Clear()
        } elseif ($r.Status -eq 404) {
            # その人の txt が無い(記録が無い人)。次回は最終更新日が進むまで取らない。
            # 手元のデータは消さない(SA の URL の形が変わったときに全員ぶん消えるのを防ぐ。退会した人はトップページから
            # 消えるので集計から外れる)。404 が続くなら URL が変わった疑いがあるので、その場で通信をやめる。
            $streakPrev.Add(@($code, $(if ($dbState.ContainsKey($code)) { $dbState[$code] } else { $null })))
            $dbState[$code] = $todo[$i].upd
            $missing++
            $streak404++
            if ($streak404 -ge $Max404Streak -or ($missing -ge 3 -and $got -eq 0)) {
                # 続いた 404 は「その人に txt が無い」と決めつけず、状態を戻して次回また取る
                foreach ($p in $streakPrev) {
                    if ($null -eq $p[1]) { $dbState.Remove($p[0]) } else { $dbState[$p[0]] = $p[1] }
                }
                $script:NetDown = $true
                $script:NetDownReason = ("txt が {0} 回続けて見つからない(404)。SA の URL が変わった可能性。ツールの更新が必要" -f $streak404)
                Add-Status ("通信をやめます: {0}" -f $script:NetDownReason)
            }
        }
        if ((($i + 1) % 25 -eq 0) -or ($i + 1 -eq $limitN)) {
            Write-JsonHash $DbStateJson $dbState
            Write-Host ("  {0}/{1}  ({2:F0}s)" -f ($i + 1), $limitN, ((Get-Date) - $t0).TotalSeconds)
        }
    }
    Write-JsonHash $DbStateJson $dbState
    $left = $todo.Count - $got - $missing
    Add-Status ("txt 取得: {0} 人 / 無し {1} / 形式違い {2} / 残り {3} 人(次回に回します)" -f $got, $missing, $badFmt, [Math]::Max(0, $left))
    if ($keptFc -gt 0) { Write-Host ("  (同点のまま FC の段を前のデータから残したもの {0} 譜面)" -f $keptFc) }
}

# 8) 手元のデータから 1 位を計算
$wanted = @($songs.Values | Sort-Object -Unique)
if ($Limit -gt 0) { $wanted = $wanted[0..([Math]::Min($Limit, $wanted.Count) - 1)] }
$wantIdx = New-Object 'System.Collections.Generic.HashSet[int]'
foreach ($idx in $wanted) { [void]$wantIdx.Add([int]$idx) }
$codeArr = [string[]]@($activeCodes)
$areaArr = New-Object string[] $codeArr.Count
$updArr = New-Object string[] $codeArr.Count
$skillArr = New-Object double[] $codeArr.Count
for ($i = 0; $i -lt $codeArr.Count; $i++) {
    $d = if ($dancers.ContainsKey($codeArr[$i])) { $dancers[$codeArr[$i]] } else { @{} }
    $areaArr[$i] = if ($d.ContainsKey("area") -and $d.area) { [string]$d.area } else { "" }
    # 日時の無い記録(種)の同点判定に使う「その人の最終更新日」。手元データの基準日より新しい日付は使わない
    # (基準日より後に更新した人の、種の古い記録が「最新の更新者」扱いになるのを防ぐ)
    $upd = if ($d.ContainsKey("update") -and $d.update) { [string]$d.update } else { "" }
    if ($dbState.ContainsKey($codeArr[$i])) {
        $st = [string]$dbState[$codeArr[$i]]
        if ($st -and [string]::CompareOrdinal($upd, $st) -gt 0) { $upd = $st }
    }
    $updArr[$i] = $upd
    $skillArr[$i] = if ($d.ContainsKey("skill")) { [double]$d.skill } else { 0.0 }
}
$wantAreas = [string[]]@($areaSa.Values | Where-Object { $_ } | Sort-Object -Unique)
$t0 = Get-Date
$records = [SaEngine]::Compute($DbDir, $codeArr, $areaArr, $updArr, $skillArr, $wantAreas, [string[]]@($rivalCodes), $wantIdx, $logAction)
Write-Host ("compute: {0} records ({1:F1}s)" -f $records.Count, ((Get-Date) - $t0).TotalSeconds)

$colKey = @("sp|beginner", "sp|basic", "sp|difficult", "sp|expert", "sp|challenge", "dp|basic", "dp|difficult", "dp|expert", "dp|challenge")
$national = @{}
$areas = @{}
foreach ($k in $areaKeys) { $areas[$k] = @{} }
$rivals = @{}
foreach ($c in $rivalCodes) { $rivals[$c] = @{} }
foreach ($rec in $records) {
    $code = $rec.Code
    $d = if ($dancers.ContainsKey($code)) { $dancers[$code] } else { @{} }
    $name = if ($d.ContainsKey("name")) { [string]$d.name } else { "" }
    $h = @{ score = $rec.Score; name = $name; code = $code; ties = $rec.Ties }
    if ($FcName.ContainsKey([int]$rec.Fc)) { $h.fc = $FcName[[int]$rec.Fc] }
    if ($rec.Date) { $h.date = $rec.Date }
    $ck = $colKey[$rec.Col]
    $idx = [int]$rec.Idx
    switch ($rec.Kind) {
        "national" {
            if ($d.ContainsKey("area") -and $d.area) { $h.area = [string]$d.area }
            if (-not $national.ContainsKey($idx)) { $national[$idx] = @{} }
            $national[$idx][$ck] = $h
        }
        "area" {
            $h.area = $rec.Key
            foreach ($k in $areaKeys) {
                if ($areaSa[$k] -ne $rec.Key) { continue }
                if (-not $areas[$k].ContainsKey($idx)) { $areas[$k][$idx] = @{} }
                $areas[$k][$idx][$ck] = $h.Clone()
            }
        }
        "rival" {
            if ($d.ContainsKey("area") -and $d.area) { $h.area = [string]$d.area }
            if (-not $rivals[$code].ContainsKey($idx)) { $rivals[$code][$idx] = @{} }
            $rivals[$code][$idx][$ck] = $h
        }
    }
}

foreach ($code in ($rivalCodes | Sort-Object)) {
    if (-not $dancers.ContainsKey($code)) {
        Write-Host ("WARNING: rival code {0} は SA の登録者一覧に見つかりません(誤入力の可能性)" -f $code)
    } elseif ($rivals[$code].Count -eq 0) {
        $nm = if ($dancers[$code].ContainsKey("name")) { $dancers[$code].name } else { "" }
        Write-Host ("WARNING: rival code {0} ({1}) はどの照合済み曲にも記録がありません" -f $code, $nm)
    }
}

# 9) 名前の正規化(→ theme_name)。漢字・かなだけの 1 位は個人ページから Twitter を取る(1 人 1 回だけ。以後は dancers.json の控え)
$winners = @{}
foreach ($table in (@($national) + @($areas.Values) + @($rivals.Values))) {
    foreach ($charts in $table.Values) {
        foreach ($rec in $charts.Values) { $winners[$rec.code] = $rec.name }
    }
}
$needTw = @($winners.Keys | Where-Object {
    (Test-SaNeedsTwitter $winners[$_]) -and -not ($dancers.ContainsKey($_) -and $dancers[$_].ContainsKey("twitter"))
})
Write-Host ("names: winners {0}, kana/kanji-only needing twitter lookup {1}" -f $winners.Count, $needTw.Count)
$dancersChanged = $false
$noNet = (-not $useNet) -or $script:NetDown
$profileBudget = $MaxProfileFetch
foreach ($code in $needTw) {
    if ($script:NetDown) { break }
    $cached = Test-Path (Join-Path $CacheDir "profile_$code.html")
    if (-not $cached -and -not $noNet) {
        if ($profileBudget -le 0) { continue }      # 残りは次に通信する回で取る
        $profileBudget--
    }
    $r = Get-SaCachedFetch -Name "profile_$code.html" -Url ($Base + "dancer_profile.php?ddrcode=$code") -MaxAgeDays $ProfileMaxAgeDays -NoNetwork:$noNet
    if (-not $r) { continue }      # 通信しない回は控えを作らない(次に通信する回で取る)
    $tw = Get-SaProfileTwitter -Bytes $r.Bytes
    if (-not $dancers.ContainsKey($code)) { $dancers[$code] = @{} }
    $dancers[$code].twitter = $tw
    $dancersChanged = $true
}
if ($dancersChanged) {
    Write-SaDancersJson -Dancers $dancers
    Write-SaDancersLua -Path $DancersLua -Dancers $dancers
}
foreach ($table in (@($national) + @($areas.Values) + @($rivals.Values))) {
    foreach ($charts in $table.Values) {
        foreach ($rec in $charts.Values) {
            $tw = if ($dancers.ContainsKey($rec.code) -and $dancers[$rec.code].ContainsKey("twitter")) { $dancers[$rec.code].twitter } else { "" }
            $rec.theme_name = Get-ThemeName -Name $rec.name -Twitter $tw -Code $rec.code
        }
    }
}

$generated = Get-Date -Format "yyyy-MM-dd HH:mm"
Write-SaLua -Path $Out -Generated $generated -Master $master -Songs $songs -National $national -Areas $areas -Rivals $rivals -Dancers $dancers
$rivalWithData = @($rivalCodes | Where-Object { $rivals[$_].Count -gt 0 }).Count
Write-Host ("rivals: {0} codes configured, {1} with matched data" -f $rivalCodes.Count, $rivalWithData)
Add-Status ("sa_top.lua を作りました({0})。全国 1 位 {1} 曲 / リクエスト {2} 回" -f $generated, $national.Count, $script:Requests)
if ($useNet -and $script:NetDown) {
    Add-Status "※ 途中で通信をやめました。手元のデータで作っています(前回までのデータは失われていません)。"
    $netState["last_error"] = $script:NetDownReason
    Write-JsonHash $NetStateJson $netState
    Write-Status
    exit 2
}
Write-Status
exit 0
