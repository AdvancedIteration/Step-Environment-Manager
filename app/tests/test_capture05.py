import sys,unittest,tempfile,copy
from pathlib import Path
from contextlib import ExitStack,contextmanager
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]))
import capture05,material_local,material_transaction as tx

class CapturePatch(unittest.TestCase):
 def test_supported_engines_require_unique_overwrite_packet(self):
  old=[dict(path=capture05.PREFIX+n,sha256='old',size=1)for n in ['LoaderA.lua','Movie1.mp4','Movie2.mp4','Movie3.mp4']]
  for family,version,required in [('outfox','0.5.0',4),('outfox','0.5-git-71b3e5ec00',4),('outfox','0.4.19',4),('outfox','0.4-git-4411ed50a9',4),('outfox','0.6.0',3),('itgmania','1.3.0',4),('stepmania','5.1.0',4)]:
   with patch('games.describe',return_value=dict(family=family,version=version)):
    result=capture05.entries('root',old)
    self.assertEqual(len(result),required);self.assertEqual(len({e['path']for e in result}),required)
    self.assertFalse(any('SEM-Phase'in e['path']for e in result))

 def test_repair_payload_hashes(self):
  for e in capture05.config()['files']:
   data=(material_local.DATA/e['sha256']).read_bytes()
   self.assertEqual(len(data),e['size']);self.assertEqual(tx.digest(data),e['sha256'])

 @contextmanager
 def fixture(self,family='outfox',version='0.5.0',legacy=False):
  with tempfile.TemporaryDirectory()as tmp,ExitStack()as mocks:
   root=Path(tmp);stage=root/'DanceStages/(X) CAPTURE ME';stage.mkdir(parents=True)
   config=copy.deepcopy(capture05.config());movie=b'original movie fixture';config['source_sha256']=tx.digest(movie)
   for allowed in config['movie_before'].values():allowed.append(tx.digest(movie))
   loader=next((material_local.DATA/h).read_bytes()for h in reversed(config['loader_before'])if (material_local.DATA/h).exists())
   originals={'LoaderA.lua':loader,**{f'Movie{i}.mp4':movie for i in range(1,4)}}
   if legacy:
    originals.update({Path(p).name:(material_local.DATA/hashes[0]).read_bytes()for p,hashes in config['legacy_files'].items()})
   for name,data in originals.items():(stage/name).write_bytes(data)
   description=dict(family=family,version=version,root=str(root))
   for name,value in [('games.describe',description),('material_local.describe',description),('material_local.engine_version',version),('capture05.config',config),('material_local.entries',config['files'])]:
    mocks.enter_context(patch(name,return_value=value))
   mocks.enter_context(patch('material_transaction.stopped'))
   mocks.enter_context(patch('managed_updates.record_paths'))
   staging=root/'staging';staging.mkdir()
   mocks.enter_context(patch.object(material_local.tempfile,'mkdtemp',return_value=str(staging)))
   yield root,stage,config,originals

 def test_raw_and_legacy_upgrade_restore_all_engines(self):
  for family,version in [('outfox','0.4.19'),('outfox','0.5.0'),('stepmania','5.1.0'),('itgmania','1.3.0')]:
   for legacy in (False,True):
    with self.subTest(family=family,legacy=legacy),self.fixture(family,version,legacy)as(root,stage,config,originals):
     self.assertTrue(capture05.source_valid(root))
     plan=material_local.plan(root,'stage');self.assertFalse(plan['blocked']);self.assertEqual(len(plan['changes']),7 if legacy else 4)
     tx.apply(plan,root/'backups')
     self.assertIn(b'SEM_CAPTURE_OVERWRITE_V4',(stage/'LoaderA.lua').read_bytes())
     for e in config['files']:self.assertEqual(tx.digest((stage/Path(e['path']).name).read_bytes()),e['sha256'])
     self.assertFalse(list(stage.glob('SEM-Phase*')));self.assertTrue(capture05.source_valid(root))
     self.assertFalse(material_local.plan(root,'stage')['changes'])
     tx.restore(root,'stage-local',root/'backups')
     self.assertEqual(set(p.name for p in stage.iterdir()),set(originals))
     for name,data in originals.items():self.assertEqual((stage/name).read_bytes(),data)

 def test_unknown_movie_blocks_and_preserves_old_packet(self):
  with self.fixture(legacy=True)as(root,stage,config,originals):
   (stage/'Movie2.mp4').write_bytes(b'user edited')
   plan=material_local.plan(root,'stage')
   self.assertTrue(any(e['path'].endswith('Movie2.mp4')for e in plan['blocked']))
   self.assertFalse(plan['changes'],'Never install a partial overwrite packet')

 def test_unknown_old_video_is_preserved(self):
  with self.fixture(legacy=True)as(root,stage,config,originals):
   path=stage/'SEM-Phase13.mp4';path.write_bytes(b'user edited')
   plan=material_local.plan(root,'stage');tx.apply(plan,root/'backups')
   self.assertEqual(path.read_bytes(),b'user edited')

 def test_changed_or_missing_packet_refuses_old_video_removal(self):
  with self.fixture(legacy=True)as(root,stage,config,originals):
   plan=material_local.plan(root,'stage')
   (Path(plan['source'])/config['files'][1]['path']).unlink()
   with self.assertRaises((FileNotFoundError,ValueError)):tx.apply(plan,root/'backups')
   for name,data in originals.items():self.assertEqual((stage/name).read_bytes(),data)

if __name__=='__main__':unittest.main()
