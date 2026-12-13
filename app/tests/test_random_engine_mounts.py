import sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]))
import games,random_audio_manager as ra,session_launcher
class Mounts(unittest.TestCase):
 def test_itg_split_mounts_and_worker_path(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);main=root/'Songs';ro=root/'Shared';rw=root/'Writable';courses=root/'CoursesShared'
   for path in (main,ro,rw,courses):path.mkdir()
   folder=ro/'G/Song';(folder/'Random').mkdir(parents=True)
   for name in ('original.ogg','alternate.ogg'):(folder/'Random'/name).write_bytes(b'OggS'+b'x'*30)
   d=dict(root=str(root),additional=[],options=dict(AdditionalSongFoldersReadOnly=str(ro),AdditionalSongFoldersWritable=str(rw),AdditionalCourseFoldersReadOnly=str(courses)))
   with patch.object(games,'describe',return_value=d):
    self.assertEqual(games.mounts(root,'Songs'),[main,ro,rw]);self.assertIn(courses,games.mounts(root,'Courses'))
    mounts=ra.worker.songs_roots(root,None)
    self.assertEqual(ra.worker.audio_paths(mounts,'/Songs/G/Song/song.ogg','alternate.ogg')[0],folder/'song.ogg')
    with patch.object(session_launcher,'HERE',root),patch.object(session_launcher.subprocess,'Popen')as launch:
     session_launcher.start_audio_worker(root,123)
     self.assertEqual(launch.call_count,1);self.assertIn('--attach-pid',launch.call_args.args[0])
 def test_stepmania_legacy_mount_keeps_virtual_name(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);shared=root/'Shared';shared.mkdir()
   with patch.object(games,'describe',return_value=dict(root=str(root),additional=[],options=dict(AdditionalSongFolders=str(shared)))):
    self.assertEqual(ra.worker.songs_roots(root,None)['AdditionalSongs'],shared)
 def test_outfox_additional_root_preserved(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);other=root/'Other';(other/'Songs').mkdir(parents=True)
   with patch.object(games,'describe',return_value=dict(root=str(root),additional=[str(other)],options={})):
    self.assertEqual(ra.worker.songs_roots(root,None)['Songs#2'],other/'Songs')
if __name__=='__main__':unittest.main()
