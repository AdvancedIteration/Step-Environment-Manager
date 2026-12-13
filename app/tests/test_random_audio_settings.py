import sys,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]))
import random_audio_settings as settings
import random_audio_manager as manager
import library_backend

class Settings(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name);self.songs=self.root/'Songs';self.target=self.songs/'Group/Main';self.target.mkdir(parents=True);self.source=self.songs/'Group/Other';self.source.mkdir()
  self.folder=self.target/'Random';self.folder.mkdir();self.sim=self.target/'main.ssc';self.raw=b'#PREVIEW:Random/preview.wav;\n#MUSIC:main.ogg;\n#SAMPLESTART:38.59;\n#NOTEDATA:;\n#NOTES:1000;';self.sim.write_bytes(self.raw)
  for name,raw in [('original.ogg',b'updated-original'),('alternate.ogg',b'alternate'),('preview.wav',b'preview'),('selection.tsv',b'*\tweight\t3\t1\n')]: (self.folder/name).write_bytes(raw)
  (self.target/'main.ogg').write_bytes(b'alternate-currently-playing')
  self.hist=self.root/'history';self.backup=self.hist/'initial';self.backup.mkdir(parents=True);(self.backup/'applied').touch()
  self.record=dict(sim=str(self.sim),source=str(self.source),mode='keep',virtual='Songs/Group/Other/',folder=str(self.folder),music=str(self.target/'main.ogg'))
  self.save_record()
  self.patch(manager,'history',return_value=self.hist);self.patch(library_backend,'song_roots',return_value=[self.songs]);self.patch('material_transaction.stopped');self.patch(manager,'refresh_song_cache');self.patch('optional_songs.song_roots',return_value=[self.songs])
 def patch(self,target,name=None,**kwargs):
  p=patch(target,**kwargs) if isinstance(target,str) else patch.object(target,name,**kwargs);v=p.start();self.addCleanup(p.stop);return v
 def save_record(self): (self.backup/'record.json').write_text(json.dumps(self.record),encoding='utf-8')
 def link(self):return settings.links(self.root)[0]
 def test_settings_keep_media_and_per_difficulty_weights(self):
  settings.change(self.root,self.link(),[('*','weight',3,1),('Difficulty_Hard','other',1,5)])
  self.assertEqual((self.folder/'selection.tsv').read_text(),'*\tweight\t3\t1\nDifficulty_Hard\tother\t1\t5\n');self.assertEqual(self.sim.read_bytes(),self.raw)
  self.assertEqual((self.folder/'original.ogg').read_bytes(),b'updated-original')
 def test_cancel_preserves_updated_chart_and_original_audio(self):
  settings.change(self.root,self.link())
  self.assertEqual(self.sim.read_bytes(),self.raw.replace(b'#PREVIEW:Random/preview.wav;\n',b''));self.assertEqual((self.target/'main.ogg').read_bytes(),b'updated-original');self.assertFalse(self.folder.exists());self.assertEqual(settings.links(self.root),[]);self.assertTrue(self.source.exists());self.assertFalse(list(self.target.glob('*.sm')))
 def test_retired_source_collision_and_return(self):
  self.record['mode']='retire';self.save_record()
  with self.assertRaises(ValueError):settings.change(self.root,self.link(),reveal=True)
  self.assertTrue(self.folder.exists());self.source.rmdir();(self.backup/'retired').mkdir();(self.backup/'retired/song.sm').write_text('source')
  settings.change(self.root,self.link(),reveal=True)
  self.assertEqual((self.source/'song.sm').read_text(),'source')
 def test_hidden_source_unhide_only_its_entry(self):
  self.record['mode']='hide';self.save_record();prefs=self.root/'prefs.ini';prefs.write_text('[Options]\nDisabledSongs=Songs/Group/Other/;Songs/Group/Unrelated/\nFastLoad=1\n')
  self.patch('games.game_path',return_value=prefs)
  settings.change(self.root,self.link(),reveal=True)
  self.assertEqual(prefs.read_text(),'[Options]\nDisabledSongs=Songs/Group/Unrelated/\nFastLoad=1\n')
 def test_failure_rolls_back_files_and_random_folder(self):
  self.patch(manager,'refresh_song_cache',side_effect=OSError('test'))
  with self.assertRaises(OSError):settings.change(self.root,self.link())
  self.assertEqual(self.sim.read_bytes(),self.raw);self.assertTrue(self.folder.exists());self.assertEqual((self.target/'main.ogg').read_bytes(),b'alternate-currently-playing');self.assertTrue((self.backup/'applied').exists())
 def test_pair_annotation_and_stale_settings(self):
  rows=[dict(Dir=str(p))for p in (self.target,self.source,self.songs/'Group/Unrelated')];settings.annotate(self.root,rows)
  self.assertIn('random_link',rows[0]);self.assertIn('random_link',rows[1]);self.assertNotIn('random_link',rows[2]);self.assertIsNotNone(settings.selected_link(self.root,rows[:2]));self.assertIsNone(settings.selected_link(self.root,rows))
  with self.assertRaises(ValueError):settings.change(self.root,self.link(),[('*','weight',1,1)],expected=b'old')

if __name__=='__main__':unittest.main()
