import sys,tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]))
import random_audio_manager as ra, song_consolidation as sc
class CacheRefresh(unittest.TestCase):
 def test_old_flat_cache_is_discarded_and_only_once_per_ssc(self):
  with tempfile.TemporaryDirectory()as temp:
   root=Path(temp);app=root/'app';app.mkdir();song=root/'Songs/G/Song';(song/'Random').mkdir(parents=True);(song/'Random/selection.tsv').write_text('*\tweight\t3\t1\n');(song/'Random/original.ogg').write_bytes(b'OggS');sim=song/'song.ssc';sim.write_text('#VERSION:0.83;');cache=root/'Cache/Songs/Songs_G_Song.ofcache';cache.parent.mkdir(parents=True);cache.write_bytes(b'old .sm reference')
   with patch.object(ra,'__file__',str(app/'random_audio_manager.py')),patch.object(ra,'song_roots',return_value=[root/'Songs']),patch('song_cache_refresh.stopped'),patch.object(sc,'song_roots',return_value=[root/'Songs']),patch.object(sc,'BACKUPS',root/'backups'),patch('managed_updates.record_paths')as record:
    ra.refresh_installed_caches(root);self.assertFalse(cache.exists());self.assertEqual(sum(c.args[0]==[song]for c in record.call_args_list),1)
    cache.write_bytes(b'rebuilt .ssc');ra.refresh_installed_caches(root);self.assertTrue(cache.exists());self.assertEqual(sum(c.args[0]==[song]for c in record.call_args_list),1)
    sim.write_text('#VERSION:0.83;#TITLE:Updated;');ra.refresh_installed_caches(root);self.assertFalse(cache.exists());self.assertEqual(sum(c.args[0]==[song]for c in record.call_args_list),2)
if __name__=='__main__':unittest.main()
