import sys,tempfile,unittest,json,copy
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).parents[1]))
import song_updates as updates,library_ui,library_backend as backend
import update_metadata as metadata
from test_manager_batch import Isolated,put,SM

class PartialDownloads(Isolated):
 def test_failed_song_does_not_discard_other_downloads(self):
  rows=[]
  for i in (1,2,3):
   folder=self.root/'Songs/G'/str(i);put(folder/'song.sm',SM)
   rows.append(dict(id=i,title='Test',folder=str(folder),group='G',mapping_explicit=True))
  new=put(self.base/'remote.sm',SM.replace('150;','150.1;'))
  class Client:
   def check(self):pass
   def detail(self,i):return dict(files=[dict(kind='SM',url=str(i))],dates={})
   def fetch(self,url):
    if url=='2':raise OSError('download failed')
    return new,dict(name='song.sm',sha256='remote')
  plan=updates.prepare(self.root,rows,Client())
  self.assertEqual([s['id']for s in plan['songs']],[1,3]);self.assertEqual(plan['download_errors'][0]['id'],2)
  self.assertEqual(Path(rows[0]['folder'],'song.sm').read_text(),SM)
  for i in range(len(plan['conflicts'])):updates.resolve_conflict(plan,i,'upstream')
  updates.apply(plan)
  self.assertEqual(Path(rows[0]['folder'],'song.sm').read_text(),new.read_text())
  self.assertEqual(Path(rows[1]['folder'],'song.sm').read_text(),SM)
  self.assertEqual(Path(rows[2]['folder'],'song.sm').read_text(),new.read_text())
 def test_failed_asset_never_applies_half_a_song(self):
  folder=self.root/'Songs/G/Test';put(folder/'song.sm',SM)
  source=put(self.base/'remote.sm',SM+'#GENRE:changed;')
  class Client:
   def check(self):pass
   def detail(self,i):return dict(files=[dict(kind='SM',url='sm'),dict(kind='OGG',url='audio')],dates={})
   def fetch(self,url):
    if url=='audio':raise OSError('audio failed')
    return source,dict(name='song.sm',sha256='remote')
  with self.assertRaisesRegex(ValueError,'audio failed'):updates.prepare(self.root,[dict(id=1,title='Test',folder=str(folder),group='G',mapping_explicit=True)],Client())
  self.assertEqual((folder/'song.sm').read_text(),SM);self.assertFalse(updates.HISTORY.exists())

class LightRefresh(unittest.TestCase):
 def test_edit_refreshes_rows_without_full_scan(self):
  with tempfile.TemporaryDirectory()as tmp:
   base=Path(tmp);folder=base/'G/Song';folder.mkdir(parents=True);sim=folder/'song.ssc';sim.write_text('#TITLE:New;#GENRE:Edited;#MUSIC:song.ogg;#NOTEDATA:;#NOTES:1000;')
   retired=base/'G/Retired'
   status=SimpleNamespace(set=lambda text:None)
   page=SimpleNamespace(rows=[dict(Dir=str(folder),SimPath=str(folder/'old.sm')),dict(Dir=str(retired))],frames=[],status=status,app=SimpleNamespace(path=SimpleNamespace(get=lambda:tmp)))
   with patch('random_audio_settings.annotate')as annotate,patch.object(backend,'scan')as scan:
    library_ui.LibraryPage.after_edit(page,[folder]);scan.assert_not_called();annotate.assert_called_once()
   self.assertEqual(len(page.rows),1);self.assertEqual(page.rows[0]['Title'],'New');self.assertEqual(page.rows[0]['Genre'],'Edited');self.assertEqual(page.rows[0]['SimPath'],str(sim))

class ResumeRecent(Isolated):
 def test_resume_recent_feed_and_server_clock_skew(self):
  import threading
  from test_update_metadata import snap
  categories=[dict(id=7,group='G')];now=10000000000.
  class Client:
   def __init__(self):self.calls=[];self.cancel_once=True
   def check(self):pass
   def latest(self):return dict(rows=[dict(id=i,category=7,interval=(now-2,now+2))for i in (1,2)])
   def category(self,i):return dict(songs=[dict(id=i,title='Test'+str(i))for i in (1,2)])
   def detail(self,i):
    self.calls.append(i)
    if i==2 and self.cancel_once:self.cancel_once=False;raise InterruptedError()
    return dict(snap(),observed=now-10)
   def snapshot(self,p,previous):return p
  with patch.object(metadata,'STATE',self.base/'checks.json'),patch.object(metadata.time,'time',return_value=now):
   client=Client()
   with self.assertRaises(InterruptedError):metadata.refresh(self.root,categories,client)
   # New client simulates restarting the tool. The feed still lists both as new.
   client=Client();client.cancel_once=False
   progress=[];phases=[]
   result=metadata.refresh(self.root,categories,client,lambda n,total,row:progress.append(n),phase=phases.append)
   self.assertEqual(min(progress),1);self.assertEqual(max(progress),2);self.assertTrue(any("確認済み 1 / 2"in text for text in phases))
   self.assertEqual(client.calls,[2]);self.assertEqual(len(result),2)
   scope=metadata.read(metadata.STATE,{})['scopes'][metadata.scope_key(self.root,categories)]
   self.assertEqual(scope['started'],0)

class ErrorDisplay(unittest.TestCase):
 def test_powershell_error_retains_reason_and_log_path(self):
  from setup_gui import SetupApp
  error="Script could not be loaded\nPSSecurityException\nFullyQualifiedErrorId : UnauthorizedAccess\nC:/fixture/error.txt"
  shown=SetupApp.friendly(SimpleNamespace(),error)
  self.assertIn('Script could not be loaded',shown);self.assertIn('error.txt',shown)

if __name__=='__main__':unittest.main()
