import sys,unittest,tempfile,os
from pathlib import Path
from contextlib import ExitStack
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]))
import save_group as share,save_sync_backend as backend

def data(card='',method='Key',extra=''):
 return 'return { ["CardID"] = "'+card+'", ["LoginMethod"] = "'+method+'", ["Other"] = 12, '+extra+'}\n'

class LoginSharing(unittest.TestCase):
 def test_old_preview_must_be_rebuilt(self):
  with self.assertRaisesRegex(ValueError,'共有案が古い'):backend.apply.__wrapped__({})
 def test_destination_credentials_and_disabled_state_survive(self):
  latest=data('KEY:N','Key');local=data('KEY:B','Select')
  merged=share.preserve_login(latest,local)
  self.assertEqual(share.login_field(merged,'CardID'),'"KEY:B"')
  self.assertEqual(share.login_field(merged,'LoginMethod'),'"Select"')
  self.assertIn('["Other"] = 12',merged)

 def test_new_profile_is_select_only_even_if_source_has_no_card_field(self):
  for latest in (data('KEY:B'), 'return { ["Other"] = 12 }'):
   merged=share.preserve_login(latest,'')
   self.assertEqual(share.login_field(merged,'CardID'),'""')
   self.assertEqual(share.login_field(merged,'LoginMethod'),'"Select"')

 def test_legacy_key_and_physical_card_are_preserved(self):
  for card,method in [('KEY:b','Key'),('NFC:FeliCa:0011223344556677','Card')]:
   merged=share.preserve_login('return {}','return { CardID = "'+card+'" }')
   self.assertEqual(share.login_field(merged,'LoginMethod'),'"'+method+'"')
   self.assertEqual(share.login_field(merged,'CardID'),'"'+card+'"')

 def test_only_active_duplicate_keys_are_disabled(self):
  with tempfile.TemporaryDirectory()as tmp:
   stage=Path(tmp)
   inputs={'A':data('KEY:B'),'B':data('KEY:b'),'C':data('KEY:B','Select'),'D':data('KEY:N'),'E':data('NFC:FeliCa:0011223344556677','Card')}
   for name,text in inputs.items():
    p=stage/'Save/LocalProfiles'/name/'DDRProfileData.lua';p.parent.mkdir(parents=True);p.write_text(text,encoding='utf-8')
   changes=share.disable_duplicate_login_keys(stage)
   self.assertEqual(len(changes),2)
   for name in ('A','B'):
    text=(stage/'Save/LocalProfiles'/name/'DDRProfileData.lua').read_text(encoding='utf-8')
    self.assertEqual(share.login_field(text,'LoginMethod'),'"Select"')
    self.assertEqual(share.login_field(text,'CardID'),'""')
   for name in ('C','D','E'):self.assertEqual((stage/'Save/LocalProfiles'/name/'DDRProfileData.lua').read_text(encoding='utf-8'),inputs[name])

 def test_plan_apply_restore_preserve_each_games_bindings(self):
  with tempfile.TemporaryDirectory()as tmp,ExitStack()as mocks:
   base=Path(tmp);roots=[base/'game0',base/'game1'];manager=base/'manager';manager.mkdir()
   def create(index,name,guid,text):
    p=roots[index]/'Save/LocalProfiles'/name;p.mkdir(parents=True,exist_ok=True)
    (p/'Stats.xml').write_text('<Stats><Guid>'+guid+'</Guid><DisplayName>'+guid+'</DisplayName></Stats>')
    (p/'DDRProfileData.lua').write_text(text,encoding='utf-8')
   create(0,'00000000','A',data('KEY:B'))
   create(1,'00000000','A',data('KEY:B','Select'))
   create(1,'00000001','B',data('KEY:B'))
   os.utime(roots[0]/'Save/LocalProfiles/00000000/DDRProfileData.lua',(2000000000,2000000000))
   originals=[share.file_map(r)for r in roots]
   describe=lambda r:dict(save=str(Path(r)/'Save'),family='outfox',version='0.5.0',additional=[],options={})
   class Process:
    returncode=0
    def communicate(self,timeout=None):return b'',b''
   for target,value in [('save_group.HERE',manager),('save_group.STATE',manager/'save-sync-state'),('save_sync_backend.STATE',manager/'save-sync-state'),('save_sync_backend.BACKUPS',base/'backups')]:mocks.enter_context(patch(target,value))
   mocks.enter_context(patch.object(share,'describe',side_effect=describe))
   mocks.enter_context(patch.object(share,'mounts',return_value=[]))
   mocks.enter_context(patch.object(share,'registry',return_value={}))
   for mod in (share,backend):
    mocks.enter_context(patch.object(mod,'game_path',side_effect=lambda r,p:Path(r)/p))
    mocks.enter_context(patch.object(mod,'stopped'))
   mocks.enter_context(patch.object(share.subprocess,'Popen',return_value=Process()))
   mocks.enter_context(patch('managed_edits.record'));mocks.enter_context(patch('managed_updates.record_paths'))
   plan=share.plan(roots)
   self.assertEqual([share.file_map(r)for r in roots],originals,'preview must not modify real saves')
   backup=backend.apply.__wrapped__(plan)
   for index,root in enumerate(roots):
    p=root/'Save/LocalProfiles/00000000/DDRProfileData.lua'
    self.assertEqual(share.login_field(p.read_text(),'LoginMethod'),'"Key"'if index==0 else '"Select"')
    imported=root/'Save/LocalProfiles/00000001/DDRProfileData.lua'
    self.assertEqual(share.login_field(imported.read_text(),'LoginMethod'),'"Select"'if index==0 else '"Key"')
   backend.restore.__wrapped__(backup)
   self.assertEqual([share.file_map(r)for r in roots],originals,'restore must recover original login settings too')

if __name__=='__main__':unittest.main()
