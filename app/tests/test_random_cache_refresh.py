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
 def test_updated_legacy_chart_defers_preview_but_refreshes_all_caches(self):
  with tempfile.TemporaryDirectory()as temp:
   root=Path(temp);app=root/'app';app.mkdir();songs=root/'Songs'
   song=songs/'G/Updated';random=song/'Random';random.mkdir(parents=True)
   (random/'selection.tsv').write_text('*\tweight\t1\t1\n');(random/'original.ogg').write_bytes(b'original audio')
   sim=song/'song.ssc';raw=b'#PREVIEW:Random/original.ogg;\n#TITLE:Updated upstream;';sim.write_bytes(raw)
   history=root/'history';receipt=history/'applied-update';receipt.mkdir(parents=True)
   record=receipt/'record.json';record.write_text(json.dumps(dict(sim=str(sim),after='previous chart hash')));before=record.read_bytes();(receipt/'applied').touch()
   other=songs/'G/Other';(other/'Random').mkdir(parents=True);(other/'Random/selection.tsv').write_text('*\tweight\t1\t1\n');(other/'Random/original.ogg').write_bytes(b'audio');(other/'song.ssc').write_text('#TITLE:Other;')
   with patch.object(ra,'__file__',str(app/'random_audio_manager.py')),patch.object(ra,'song_roots',return_value=[songs]),patch.object(ra,'history',return_value=history),patch('games.registry',return_value={'games':[]}),patch.object(ra,'stopped'),patch.object(ra,'preview_supported',return_value=True),patch.object(ra,'refresh_song_cache')as refresh,patch.object(ra,'make_preview')as render:
    ra.refresh_installed_caches(root)
    self.assertEqual({c.args[1]for c in refresh.call_args_list},{song,other});render.assert_not_called()
   self.assertEqual(sim.read_bytes(),raw);self.assertEqual(record.read_bytes(),before);self.assertFalse((random/'preview.wav').exists())
   report=json.loads((app/'logs/random-preview-migration.json').read_text(encoding='utf-8'))
   self.assertEqual(len(report['deferred']),1);self.assertEqual(report['deferred'][0]['sim'],str(sim.resolve()))
   self.assertIn('譜面が編集',report['deferred'][0]['reason'])

 def test_unrelated_preview_errors_still_stop_launch_preparation(self):
  with tempfile.TemporaryDirectory()as temp:
   root=Path(temp);song=root/'Songs/G/Song';(song/'Random').mkdir(parents=True)
   (song/'Random/selection.tsv').write_text('*\tweight\t1\t1\n');(song/'Random/original.ogg').write_bytes(b'audio');(song/'song.ssc').write_text('#TITLE:Song;')
   with patch.object(ra,'__file__',str(root/'random_audio_manager.py')),patch.object(ra,'song_roots',return_value=[root/'Songs']),patch.object(ra,'preview_supported',return_value=True),patch.object(ra,'repair_preview',side_effect=ValueError('invalid sample length')),patch.object(ra,'refresh_song_cache')as refresh:
    with self.assertRaisesRegex(ValueError,'invalid sample length'):ra.refresh_installed_caches(root)
    refresh.assert_not_called()
if __name__=='__main__':unittest.main()
