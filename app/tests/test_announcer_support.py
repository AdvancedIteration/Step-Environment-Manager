"""Isolated announcer presence and reviewed mapping regression tests."""
import sys,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import announcer_support as audio
import material_local,material_transaction as tx,managed_edits

class AnnouncerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)/'game'
        self.manager=self.root/'Appearance/Themes/Example/Manager'
        self.manager.mkdir(parents=True)
        self.rules={'schema_version':1,'versions':[dict(name='DDR 1st Mix',aliases=['DDR 1st Mix','1st MIX'],required=['gameplay ready','evaluation a'])]}
        (self.manager/'announcers.json').write_text(json.dumps(self.rules))
        self.patches=[patch.object(managed_edits,'FILE',Path(self.tmp.name)/'managed-edits.json'),patch.object(audio,'location',side_effect=lambda root:Path(root)/'Appearance/Themes/Example/Manager/manager.json'),patch.object(audio,'describe',return_value={'additional':[]})]
        for p in self.patches:p.start()
    def tearDown(self):
        for p in reversed(self.patches):p.stop()
        self.tmp.cleanup()
    def files(self,name='1st MIX',ext='.wav'):
        folder=self.root/'Announcers'/name
        for scene in self.rules['versions'][0]['required']:
            p=folder/scene/('custom voice'+ext);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'fixture')
        return folder
    def test_alias_extension_filename_and_partial(self):
        folder=self.files()
        result=audio.inspect(self.root,self.rules)
        self.assertEqual(result['counts']['matched'],2)
        self.assertEqual(result['counts']['missing'],0)
        (folder/'gameplay ready/custom voice.wav').rename(folder/'gameplay ready/other name.OGG')
        self.assertEqual(audio.inspect(self.root,self.rules)['counts']['matched'],2)
        (folder/'evaluation a/custom voice.wav').unlink()
        self.assertEqual(audio.inspect(self.root,self.rules)['counts']['missing'],1)
    def test_multiple_choices_persist_and_restore(self):
        one=self.files();self.files('DDR 1st Mix','.mp3')
        self.assertTrue(audio.inspect(self.root,self.rules)['blocked'])
        reviewed=audio.plan(self.root,{'DDR 1st Mix':str(one.resolve())})
        with patch.object(tx,'stopped'),patch('managed_updates.record_paths'):
            backup=tx.apply(reviewed,Path(self.tmp.name)/'backups')
            self.assertEqual(audio.inspect(self.root,self.rules)['state'],'matched')
            self.assertFalse(audio.plan(self.root)['changes'])
            tx.restore(self.root,reviewed['key'],Path(self.tmp.name)/'backups')
        self.assertFalse(audio.mapping_path(self.root).exists())
    def test_tamper_and_missing_folder_rejected(self):
        folder=self.files()
        reviewed=audio.plan(self.root)
        stage=Path(reviewed['source'])
        (stage/'announcer-map.lua').write_text('return {}')
        with self.assertRaises(ValueError):audio.replan(self.root,stage)
        reviewed=audio.plan(self.root)
        folder.rename(folder.with_name('Unrelated'))
        with self.assertRaises(ValueError):audio.replan(self.root,reviewed['source'])

if __name__=='__main__':unittest.main()
