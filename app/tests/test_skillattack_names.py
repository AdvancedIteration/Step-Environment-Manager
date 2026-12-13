"""Name conversion preview, unsupported names and manual override indication."""
import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]))
from skillattack_names import presentation,automatic

class NamesTests(unittest.TestCase):
    def test_conversion_order_and_eight_character_limit(self):
        samples=[('alice','','ALICE'),('漢字','@test_user','TEST-USE'),('かな','','12345678'),('けつばんP','','P'),('けつばんP','@account','ACCOUNT'),('漢字AB','@account','AB'),('ＡＢＣ＠ｘ＿ｙ','','ABC-X-Y'),('VeryLongName','','VERYLONG'),('!?','','!?'),('ß','','12345678'),('ı','','12345678'),('ſ','','S'),('ﬃ','','FFI')]
        for name,tw,want in samples:
            with self.subTest(name=name):self.assertEqual(automatic(name,tw,'12345678')[0],want)
    def test_missing_twitter_is_distinct_from_known_empty(self):
        info=presentation({'name':'かな'},'12345678');self.assertTrue(info['needs_edit']);self.assertEqual(info['display'],'12345678');self.assertIn('登録の有無は不明',info['tooltip'])
        info=presentation({'name':'かな','twitter':''},'12345678');self.assertIn('保存データでは未登録',info['tooltip'])
        info=presentation({'name':'かな','twitter':'@test_user'},'12345678');self.assertIn('@test_user',info['tooltip']);self.assertEqual(info['display'],'TEST-USE')
    def test_manual_override_does_not_change_registered_name(self):
        person={'name':'漢字','twitter':'@source'};info=presentation(person,'12345678','CUSTOM')
        self.assertEqual(info['raw'],'漢字');self.assertEqual(info['display'],'CUSTOM');self.assertFalse(info['needs_edit']);self.assertIn('解除した場合：SOURCE',info['tooltip'])
        self.assertTrue(presentation(person,'12345678','未対応')['needs_edit']);self.assertTrue(presentation(person,'12345678','TOO-LONG-NAME')['needs_edit']);self.assertFalse(presentation({'name':'alice'},'12345678')['needs_edit'])

if __name__=='__main__':unittest.main(verbosity=2)
