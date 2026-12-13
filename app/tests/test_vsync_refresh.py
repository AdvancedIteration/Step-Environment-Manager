import sys,tempfile,json,unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).parents[1]))
import library_ui,random_audio_settings as randoms,preferences_setup as prefs,preset_store,vsync_settings,settings_catalog

class RefreshTests(unittest.TestCase):
 def test_missing_sim_paths_and_retired_rows_after_edits(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);one=root/'one';one.mkdir();(one/'new.ssc').write_text('#TITLE:Updated;#MUSIC:new.ogg;#NOTEDATA:;')
   blank=root/'blank';blank.mkdir();many=root/'many';many.mkdir();(many/'a.sm').write_text('');(many/'b.ssc').write_text('')
   page=SimpleNamespace(rows=[dict(Dir=str(one),SimPath=None),dict(Dir=str(blank),SimPath=None),dict(Dir=str(many),SimPath=None),dict(Dir=None,SimPath=None),dict(Dir=str(root/'retired'),SimPath=None)],frames=[],status=SimpleNamespace(set=lambda _:None),app=SimpleNamespace(path=SimpleNamespace(get=lambda:tmp)))
   with patch('random_audio_settings.annotate'),patch('library_backend.scan')as scan:
    library_ui.LibraryPage.after_edit(page,[None,one,blank,many]);scan.assert_not_called()
   self.assertEqual(len(page.rows),3);self.assertEqual(page.rows[0]['Title'],'Updated');self.assertEqual(Path(page.rows[0]['SimPath']).resolve(),(one/'new.ssc').resolve())
 def test_incomplete_history_does_not_break_annotation(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);receipt=root/'history/one';receipt.mkdir(parents=True);(receipt/'applied').touch();(receipt/'record.json').write_text(json.dumps(dict(sim=None,source=None)))
   rows=[dict(Dir=None)]
   with patch('random_audio_manager.history',return_value=root/'history'):
    self.assertEqual(randoms.links(root),[]);randoms.annotate(root,rows);self.assertIsNone(randoms.selected_link(root,rows))

class VsyncTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);(self.root/'Save').mkdir();self.file=self.root/'Save/Preferences.ini';self.file.write_text('[Options]\nTheme=DDR A3 - Advanced Iteration\nVsync=1\n')
  self.patch(prefs,'stopped');self.patch('theme_target.name',return_value=vsync_settings.THEME)
 def patch(self,target,name=None,**kw):
  p=patch(target,**kw)if isinstance(target,str)else patch.object(target,name,**kw);result=p.start();self.addCleanup(p.stop);return result
 def test_manual_off_saved_and_marked_to_survive_first_theme_boot(self):
  plan=prefs.plan(self.root,{'Vsync':'0'});prefs.apply(plan,self.root/'backup')
  self.assertIn('Vsync=0',self.file.read_text());self.assertEqual((self.root/'Save/UserPrefs'/vsync_settings.THEME/vsync_settings.MARKER).read_bytes(),b'done')
 def test_unchanged_explicit_off_is_also_remembered(self):
  self.file.write_text(self.file.read_text().replace('Vsync=1','Vsync=0'));plan=prefs.plan(self.root,{'Vsync':'0'});self.assertFalse(plan['changes']);prefs.apply(plan,self.root/'backup')
  self.assertTrue((self.root/'Save/UserPrefs'/vsync_settings.THEME/vsync_settings.MARKER).exists())
 def test_marker_write_failure_rolls_back_preferences(self):
  before=self.file.read_bytes();plan=prefs.plan(self.root,{'Vsync':'0'})
  with patch('vsync_settings.remember_choice',side_effect=OSError('fixture')):
   with self.assertRaises(OSError):prefs.apply(plan,self.root/'backup')
  self.assertEqual(self.file.read_bytes(),before)
 def test_preset_stages_explicit_off_marker_atomically(self):
  d=dict(family='outfox',options={'Vsync':'1'});preset=dict(id='standard',name='Fixture',theme=vsync_settings.THEME,engines=['outfox'],native={'Vsync':'1'},theme_values={})
  with patch.object(preset_store,'describe',return_value=d),patch.object(preset_store,'selected',return_value=preset),patch('theme_profile.load',return_value={}),patch('theme_profile.settings_ui',return_value={}),patch('storage_policy.workspace',return_value=self.root/'stage'):
   (self.root/'stage').mkdir();plan=preset_store.prepare(self.root,'standard',{'native':{'Vsync':'0'}},staged_only=True)
  destinations=[c['path']for c in plan['changes']];self.assertTrue(any(vsync_settings.MARKER in x for x in destinations));self.assertTrue(any('Preferences.ini'in x for x in destinations))
 def test_vsync_recommended_and_editable(self):
  row=next(r for r in settings_catalog.ROWS if r[0]=='Vsync');self.assertEqual(row[2],'1');self.assertEqual(row[3],('0','1'));self.assertIn('Vsync',settings_catalog.EDITABLE)

if __name__=='__main__':unittest.main()
