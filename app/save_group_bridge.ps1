param([Parameter(Mandatory=$true)][string]$Request)
$ErrorActionPreference='Stop'
$q=Get-Content -LiteralPath $Request -Raw -Encoding UTF8 | ConvertFrom-Json
. (Join-Path $PSScriptRoot 'runtime/integrated/save-core.ps1') -BuildOnly
function Normal($text,$fmt,$m) {
 return [ProdShareStats]::Normalize([ProdShareStats]::Load($text),$fmt,[string[]]$q.songRoots,[string[]]$m.songs,[string[]]$m.addSongs,[string[]]$m.courses,[string[]]$m.addCourses)
}
$canonical=@{songs=$q.songRoots;addSongs=@();courses=$q.courseRoots;addCourses=@()}
foreach($profile in $q.profiles){
 [ProdShareStats]::MaxScores=[int](($profile.targets | ForEach-Object {$_.maxScores} | Measure-Object -Maximum).Maximum)
 $globalFile=Join-Path $q.state ($profile.key+'.xml')
 $merged=$null
 if(Test-Path -LiteralPath $globalFile){$merged=[ProdShareStats]::Load([IO.File]::ReadAllText($globalFile))}
 $legacy=$null
 if($null -eq $merged -and $profile.legacy_baseline){$legacy=Normal ([IO.File]::ReadAllText($profile.legacy_baseline)) '04' $canonical;$merged=$legacy}
 foreach($item in $profile.sources){
  $doc=Normal ([IO.File]::ReadAllText($item.path)) '04' $canonical
  $baseline=$null;$baseFile=Join-Path $q.state ($profile.key+'-'+$item.engine+'.xml')
  if(Test-Path -LiteralPath $baseFile){$baseline=[ProdShareStats]::Load([IO.File]::ReadAllText($baseFile))}
  elseif($legacy -and $profile.legacy_engines -contains $item.engine){$baseline=$legacy}
  if($null -eq $merged){$merged=$doc}else{$merged=[ProdShareStats]::Merge($merged,$doc,$baseline,$true)}
 }
 if($null -eq $merged){continue}
 $flare=''
 foreach($source in $profile.sources){$fp=Join-Path (Split-Path -Parent $source.path) 'DDRFlareClears.lua';if(Test-Path -LiteralPath $fp){$flare=Merge-FlareText $flare ([IO.File]::ReadAllText($fp))}}
 foreach($item in $profile.targets){
  [ProdShareStats]::MaxScores=[int]$item.maxScores
  $out=[ProdShareStats]::Normalize($merged,$item.format,[string[]]$q.songRoots,[string[]]$item.mounts.songs,[string[]]$item.mounts.addSongs,[string[]]$item.mounts.courses,[string[]]$item.mounts.addCourses)
  if($item.family -ne 'outfox'){
   foreach($steps in $out.GetElementsByTagName('Steps')){foreach($attr in @('OnlineHash','OnlineDescription')){$steps.RemoveAttribute($attr)}}
  }
  if(Test-Path -LiteralPath $item.path){
   $before=[ProdShareStats]::Bests((Normal ([IO.File]::ReadAllText($item.path)) '04' $canonical))
   $after=[ProdShareStats]::Bests(([ProdShareStats]::Normalize($out,'04',[string[]]$q.songRoots,[string[]]$canonical.songs,@(),[string[]]$canonical.courses,@())))
   foreach($key in $before.Keys){if(-not $after.ContainsKey($key)-or $after[$key] -lt $before[$key]){throw 'Score regression detected'}}
  }
  [IO.Directory]::CreateDirectory((Split-Path -Parent $item.path))|Out-Null
  $profileFolder=Split-Path -Parent $item.path
  if($flare){[IO.File]::WriteAllText((Join-Path $profileFolder 'DDRFlareClears.lua'),$flare,[Text.UTF8Encoding]::new($false))}
  $mounts=@{Songs=$item.mounts.songs;AddSongs=$item.mounts.addSongs;Courses=$item.mounts.courses;AddCourses=$item.mounts.addCourses}
  foreach($lua in @(Get-ChildItem -LiteralPath $profileFolder -Filter 'DDR*.lua')){
   $fixed=Repair-LuaText ([IO.File]::ReadAllText($lua.FullName)) $mounts
   [IO.File]::WriteAllText($lua.FullName,$fixed.Text,[Text.UTF8Encoding]::new($false))
  }
  [IO.File]::WriteAllText($item.path,[ProdShareStats]::Serialize($out),[Text.UTF8Encoding]::new($false))
  [IO.File]::WriteAllText((Join-Path $q.state ($profile.key+'-'+$item.engine+'.xml')),[ProdShareStats]::Serialize($merged),[Text.UTF8Encoding]::new($false))
 }
 [IO.File]::WriteAllText($globalFile,[ProdShareStats]::Serialize($merged),[Text.UTF8Encoding]::new($false))
}

$failed=''
foreach($path in $q.failedPaths){if(Test-Path -LiteralPath $path){$failed=Merge-FailedScoresText $failed ([IO.File]::ReadAllText($path))}}
if($failed){foreach($path in $q.failedPaths){[IO.Directory]::CreateDirectory((Split-Path -Parent $path))|Out-Null;[IO.File]::WriteAllText($path,$failed,[Text.UTF8Encoding]::new($false))}}
