import sys,tempfile,unittest,wave,struct,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]))
import random_audio_preview as preview,random_audio_manager as manager

def audio(path):
 data=struct.pack('<'+'h'*16000,*[i%20000-10000 for i in range(16000)])
 with wave.open(str(path),'wb')as f:f.setparams((1,2,8000,16000,'NONE',''));f.writeframes(data)
 return data

class Preview(unittest.TestCase):
 def test_exact_interval_without_changing_source(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);source=root/'元音源.ogg';data=audio(source);before=source.read_bytes();dest=root/'試聴.wav'
   result=preview.render(source,dest,.5,.25)
   with wave.open(str(dest),'rb')as f:self.assertEqual(f.getnframes(),2000);self.assertEqual(f.readframes(2000),data[4000*2:6000*2])
   self.assertEqual(source.read_bytes(),before);self.assertEqual(result['frames'],2000)
 def test_bad_interval_and_eof(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);source=root/'a.wav';audio(source)
   for start,length in ((3,1),(0,0),(float('nan'),1)):
    with self.assertRaises(ValueError):preview.render(source,root/'bad.wav',start,length)
 def test_migration_updates_restore_guard_and_preserves_notes(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);folder=root/'Song/Random';folder.mkdir(parents=True);audio(folder/'original.ogg');sim=folder.parent/'song.ssc'
   before=b'#PREVIEW:Random/original.ogg;\n#SAMPLESTART:0.5;\n#SAMPLELENGTH:0.25;\n#NOTEDATA:;\n#NOTES:1000\n0010;';sim.write_bytes(before)
   history=root/'history';record=history/'original/record.json';record.parent.mkdir(parents=True);record.write_text(json.dumps(dict(sim=str(sim),after=manager.courses.fingerprint(before))));(record.parent/'applied').touch()
   with patch.object(manager,'history',return_value=history),patch.object(manager,'stopped'),patch('managed_updates.record_paths'):
    self.assertTrue(manager.repair_preview(root,sim));self.assertFalse(manager.repair_preview(root,sim))
   self.assertEqual(sim.read_bytes(),before.replace(b'Random/original.ogg',b'Random/preview.wav'))
   data=json.loads(record.read_text());self.assertEqual(data['after'],manager.courses.fingerprint(sim.read_bytes()));self.assertEqual(data['preview_sha256'],manager.courses.fingerprint((folder/'preview.wav').read_bytes()))
   self.assertEqual(next(history.glob('preview-*/before.ssc')).read_bytes(),before)
   data['preview_version']=1;record.write_text(json.dumps(data))
   previous=(folder/'preview.wav').read_bytes()
   with patch.object(manager,'history',return_value=history),patch.object(manager,'stopped'),patch('managed_updates.record_paths'):
    self.assertTrue(manager.repair_preview(root,sim))
    self.assertFalse(manager.repair_preview(root,sim))
   self.assertEqual(json.loads(record.read_text())['preview_version'],2)
   self.assertEqual(next(history.glob('preview-*/before-preview.wav')).read_bytes(),previous)
 def test_user_edit_is_not_silently_migrated(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);folder=root/'Song/Random';folder.mkdir(parents=True);audio(folder/'original.ogg');sim=folder.parent/'song.ssc';sim.write_text('#PREVIEW:Random/original.ogg;\n#SAMPLESTART:1;')
   history=root/'history';r=history/'old';r.mkdir(parents=True);(r/'record.json').write_text(json.dumps(dict(sim=str(sim),after='old hash')));(r/'applied').touch()
   with patch.object(manager,'history',return_value=history),patch.object(manager,'stopped'),self.assertRaises(ValueError):manager.repair_preview(root,sim)
   self.assertFalse((folder/'preview.wav').exists())
if __name__=='__main__':unittest.main()
