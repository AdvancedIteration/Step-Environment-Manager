"""Regressions for stale three-song course caches after song-only changes."""
import sys,json,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]))
import test_manager_v2 as fixtures
import managed_updates as cache
put=fixtures.write
class CourseCacheLaunch(unittest.TestCase):
 setUp=fixtures.Isolated.setUp
 tearDown=fixtures.Isolated.tearDown
 register=fixtures.Isolated.register
 def setup_cache(self):
  self.register([self.root]);self.manager=self.base/'manager';self.manager.mkdir()
  p=patch.object(cache,'HERE',self.manager);p.start();self.addCleanup(p.stop)
  p=patch('material_transaction.stopped');self.stopped=p.start();self.addCleanup(p.stop)
  return put(self.root/'Cache/Courses/Courses/Dan/a.crs.ofcache',b'#SONG:one:Hard;\n#SONG:two:Hard;\n#SONG:three:Hard;')
 def test_song_only_edit_retires_nested_course_cache_and_preserves_other_data(self):
  old=self.setup_cache();before=old.read_bytes()
  keep=[put(self.root/'Cache/song.db',b'song database'),put(self.root/'Cache/Textures/a',b'texture'),put(self.root/'Save/LocalProfiles/p/Stats.xml',b'scores')]
  snapshots=[p.read_bytes()for p in keep]
  song=put(self.root/'Songs/G/Missing/a.ogg',b'OggS');cache.record_paths([song]);result=cache.prepare_launch(self.root)
  self.assertTrue(result['dirty']);self.assertFalse((self.root/'Cache/Courses').exists())
  backup=Path(result['course_cache_backup']);self.assertEqual((backup/'Courses/Courses/Dan/a.crs.ofcache').read_bytes(),before)
  self.assertEqual(json.loads((backup/'receipt.json').read_text())['revision'],result['revision'])
  self.assertTrue((backup/'complete').exists());self.assertEqual([p.read_bytes()for p in keep],snapshots)
  self.assertIn('FastLoad=0',(self.root/'Save/Preferences.ini').read_text())
  rebuilt=put(old,b'four songs rebuilt');put(self.root/'Save/ManagerContentLoaded.txt',result['revision'])
  self.assertFalse(cache.prepare_launch(self.root)['dirty']);self.assertEqual(rebuilt.read_bytes(),b'four songs rebuilt')
 def test_course_edit_retires_flat_cache_without_existing_preferences(self):
  old=self.setup_cache();old.unlink();flat=put(self.root/'Cache/Courses/Courses_Dan_a.crs.ofcache',b'old')
  put(self.root/'portable.ini',b'');course=put(self.root/'Courses/Dan/a.crs','#SONG:four:Medium;');cache.record_paths([course]);(self.root/'Save/Preferences.ini').unlink()
  result=cache.prepare_launch(self.root);self.assertTrue(result['first_launch']);self.assertFalse(flat.exists());self.assertTrue((self.root/'Save/ManagerContentLoadRequest.txt').exists())
 def test_unchanged_launch_preserves_cache(self):
  old=self.setup_cache();self.assertFalse(cache.prepare_launch(self.root)['dirty']);self.assertTrue(old.exists());self.stopped.assert_not_called()
 def test_running_game_blocks_move_and_preference_changes(self):
  old=self.setup_cache();cache.record_paths([put(self.root/'Courses/a.crs','changed')]);before=(self.root/'Save/Preferences.ini').read_bytes();self.stopped.side_effect=RuntimeError('running')
  with self.assertRaises(RuntimeError):cache.prepare_launch(self.root)
  self.assertTrue(old.exists());self.assertEqual((self.root/'Save/Preferences.ini').read_bytes(),before)
 def test_shared_song_changes_refresh_each_engine_separately(self):
  old=self.setup_cache();other=fixtures.engine(self.base/'other','StepMania.exe');shared=self.base/'shared'
  for root in (self.root,other):
   p=root/'Save/Preferences.ini';p.write_bytes(p.read_bytes()+('AdditionalSongFolders='+str(shared)+'\n').encode())
  self.register([self.root,other]);second=put(other/'Cache/Courses/Courses_Dan_a.crs.ofcache',b'other old')
  cache.record_paths([put(shared/'G/S/a.sm','new song')]);one=cache.prepare_launch(self.root);self.assertTrue(second.exists());put(self.root/'Save/ManagerContentLoaded.txt',one['revision'])
  two=cache.prepare_launch(other);self.assertTrue(two['dirty']);self.assertFalse(second.exists());self.assertNotEqual(one['course_cache_backup'],two['course_cache_backup'])
if __name__=='__main__':unittest.main()
