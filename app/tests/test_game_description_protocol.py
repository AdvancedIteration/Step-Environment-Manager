"""Game JSON must survive Windows PowerShell 5.1 native-output decoding."""
import base64,json,subprocess,sys,tempfile,unittest
from pathlib import Path
APP=Path(__file__).resolve().parents[1]

@unittest.skipUnless(sys.platform=='win32','Windows PowerShell transport')
class GameDescriptionProtocol(unittest.TestCase):
    def test_unicode_preferences_paths_and_native_powershell_pipe(self):
        with tempfile.TemporaryDirectory()as temp:
            base=Path(temp);root=base/'ゲーム한글';(root/'Program').mkdir(parents=True);(root/'Save').mkdir()
            (root/'Program/OutFox.exe').write_bytes(b'fixture')
            device='DDR_CONTROLLER_P1|B2L P2 controller|キーボード'
            (root/'Save/Preferences.ini').write_text('[Options]\nTheme=DDR A3 - Advanced Iteration\nLastSeenInputDevices='+device+'\n',encoding='utf-8')
            command=[sys.executable,'-B','-X','utf8',str(APP/'games.py'),'--describe',str(root)]
            result=subprocess.run(command,capture_output=True,check=True)
            self.assertTrue(result.stdout.isascii())
            payload=json.loads(result.stdout)
            self.assertEqual(payload['options']['LastSeenInputDevices'],device)
            # Reproduce the previous UTF-8 -> CP932 parse failure without hardware.
            previous=json.dumps(payload,ensure_ascii=False).encode('utf-8').decode('cp932',errors='replace')
            try:corrupted=json.loads(previous)
            except json.JSONDecodeError:pass
            else:self.assertNotEqual(corrupted,payload)
            quote=lambda value:"'"+str(value).replace("'","''")+"'"
            for page in (932,65001,1252):
                output=base/f'result-{page}.json'
                script=("$ErrorActionPreference='Stop';[Console]::OutputEncoding=[Text.Encoding]::GetEncoding("+str(page)+
                        ");$value=(& "+quote(sys.executable)+" -B -X utf8 "+quote(APP/'games.py')+" --describe "+quote(root)+
                        " | ConvertFrom-Json);if($LASTEXITCODE -ne 0){throw 'Python failed'};"+
                        "[IO.File]::WriteAllText("+quote(output)+",($value|ConvertTo-Json -Depth 10),[Text.UTF8Encoding]::new($false))")
                native=subprocess.run(['powershell.exe','-NoProfile','-EncodedCommand',base64.b64encode(script.encode('utf-16-le')).decode('ascii')],capture_output=True)
                self.assertEqual(native.returncode,0,native.stderr)
                restored=json.loads(output.read_text(encoding='utf-8'))
                self.assertEqual(restored['root'],str(root.resolve()))
                self.assertEqual(restored['options']['LastSeenInputDevices'],device)

if __name__=='__main__':unittest.main()
