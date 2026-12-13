import sys, unittest, tempfile, json, hashlib
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]))
import character_materials as chars, stage_versions, material_local, material_transaction

def sha(data):return hashlib.sha256(data).hexdigest()

class Materials(unittest.TestCase):
 def test_both_layouts_missing_and_custom_selector(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);repo=root/'Characters/DanceRepo';repo.mkdir(parents=True)
   conf=root/'known.json';conf.write_text(json.dumps({'flat':{'F Breath.txt':[sha(b'old')]},'super-phase-1.1':{'F/F King.txt':[sha(b'new')],'DRoutines.lua':[sha(b'known')]}}))
   with patch.object(chars,'DATA',conf):
    (repo/'F Breath.txt').write_bytes(b'old');self.assertFalse(chars.inspect([root/'Characters'])['missing'])
    (repo/'F').mkdir();(repo/'F/F King.txt').write_bytes(b'new')
    self.assertEqual(chars.inspect([root/'Characters'])['missing'],['Characters/DanceRepo/DRoutines.lua'])
    (repo/'DRoutines.lua').write_bytes(b'custom')
    self.assertEqual(chars.inspect([root/'Characters'])['different'],['Characters/DanceRepo/DRoutines.lua'])
    self.assertEqual((repo/'DRoutines.lua').read_bytes(),b'custom')
 def test_stage_variant_does_not_downgrade_or_accept_unknown(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);file=root/'DanceStages/S/Map.txt';file.parent.mkdir(parents=True);file.write_bytes(b'new')
   conf=root/'known.json';conf.write_text(json.dumps({'files':{'DanceStages/S/Map.txt':{'baseline':sha(b'old'),'accepted':[{'sha256':sha(b'new'),'size':3}]}}}))
   entry={'path':'DanceStages/S/Map.txt','sha256':sha(b'old'),'size':3}
   with patch.object(stage_versions,'DATA',conf),patch.object(stage_versions,'game_path',side_effect=lambda r,p:Path(r)/p):
    self.assertEqual(stage_versions.entries(root,[entry])[0]['sha256'],sha(b'new'))
    file.write_bytes(b'custom');self.assertEqual(stage_versions.entries(root,[entry]),[entry])
    other=dict(entry,sha256='other-theme');file.write_bytes(b'new')
    self.assertEqual(stage_versions.entries(root,[other]),[other])
 def test_recognized_variant_is_not_in_local_repair_plan(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);target=root/'DanceStages/S/Map.txt';target.parent.mkdir(parents=True);target.write_bytes(b'new')
   item=dict(path='DanceStages/S/Map.txt',sha256=sha(b'new'),size=3)
   with patch.object(material_local,'entries',return_value=[item]),patch.object(material_local,'rules',return_value={}),patch('capture05.enabled',return_value=False):
    plan=material_local.plan(root,'stage');self.assertEqual(plan['changes'],[]);self.assertEqual(plan['blocked'],[])

if __name__=='__main__':unittest.main()
