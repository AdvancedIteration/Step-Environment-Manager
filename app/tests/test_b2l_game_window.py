"""Execute the real launch branches with a fake Start-Process, no hardware/game."""
import base64,json,subprocess,sys,tempfile,unittest
from pathlib import Path
APP=Path(__file__).resolve().parents[1]

@unittest.skipUnless(sys.platform=='win32','Windows PowerShell launch semantics')
class GameWindow(unittest.TestCase):
    def test_game_is_normal_helpers_hidden_and_reception_only_does_not_launch(self):
        with tempfile.TemporaryDirectory()as temp:
            output=Path(temp)/'result.json'
            quote=lambda value:"'"+str(value).replace("'","''")+"'"
            script=r'''
$ErrorActionPreference='Stop'
$tokens=$null;$errors=$null
$ast=[Management.Automation.Language.Parser]::ParseFile(SCRIPT,[ref]$tokens,[ref]$errors)
if($errors.Count){throw ($errors|Out-String)}
$launch=$ast.Find({param($n) $n -is [Management.Automation.Language.IfStatementAst] -and $n.Clauses.Count -eq 1 -and $n.Clauses[0].Item1.Extent.Text -eq '$LaunchGame'},$true)
if(!$launch){throw 'Missing game launch branch'}
$commands=@($ast.FindAll({param($n) $n -is [Management.Automation.Language.CommandAst] -and $n.GetCommandName() -eq 'Start-Process'},$true))
$calls=[Collections.Generic.List[object]]::new()
function Start-Process {
 param([string]$FilePath,[string]$WindowStyle,[string]$WorkingDirectory,[switch]$PassThru,[string[]]$ArgumentList,[string]$RedirectStandardOutput,[string]$RedirectStandardError)
 $calls.Add(@{file=$FilePath;style=$WindowStyle;cwd=$WorkingDirectory;args=$ArgumentList})
 [pscustomobject]@{Id=777}
}
$gameExe='C:/fixture/Program/OutFox.exe';$runtimeRoot='C:/fixture'
$LaunchGame=$false
. ([scriptblock]::Create($launch.Extent.Text))
$noLaunchCalls=$calls.Count
$LaunchGame=$true
. ([scriptblock]::Create($launch.Extent.Text))
$gameId=$game.Id
$python='C:/fixture/app/python/python.exe';$probe='C:/fixture/app/runtime/card-probe.py';$cardOut='stdout.log';$cardErr='stderr.log'
foreach($command in $commands){
 if($command.CommandElements[1].Extent.Text -eq '$python'){& ([scriptblock]::Create($command.Extent.Text))|Out-Null}
}
$result=@{receptionOnlyCalls=$noLaunchCalls;gameId=$gameId;calls=@($calls.ToArray())}
[IO.File]::WriteAllText(OUTPUT,($result|ConvertTo-Json -Depth 8),[Text.UTF8Encoding]::new($false))
'''.replace('SCRIPT',quote(APP/'Start-B2L.ps1')).replace('OUTPUT',quote(output))
            result=subprocess.run(['powershell.exe','-NoProfile','-EncodedCommand',base64.b64encode(script.encode('utf-16-le')).decode('ascii')],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
            self.assertEqual(result.returncode,0,result.stderr)
            data=json.loads(output.read_text(encoding='utf-8'))
            self.assertEqual(data['receptionOnlyCalls'],0)
            self.assertEqual(data['gameId'],777)
            self.assertEqual(len(data['calls']),2)
            game,helper=data['calls']
            self.assertEqual(game['style'],'Normal')
            self.assertEqual(game['file'],'C:/fixture/Program/OutFox.exe')
            self.assertEqual(game['cwd'],'C:/fixture')
            self.assertEqual(helper['style'],'Hidden')
            self.assertIn('--active',helper['args'])

if __name__=='__main__':unittest.main()
