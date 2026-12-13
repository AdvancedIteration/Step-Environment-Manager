import sys,json,unittest,copy
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]))
import source_order as order,song_sources as sources
class OrderTests(unittest.TestCase):
 def defaults(self):
  with patch.object(sources,'FILE',Path('missing-source-fixture.json')):data=sources.load()
  order.initialize(data);return data
 def test_chronological_default(self):
  data=self.defaults();self.assertEqual([r['id']for r in data['categories'][:10]],[37,32,353,352,354,346,38,345,344,39]);self.assertEqual(data['categories'][2]['group'],'02.10 - DDR 2ndMIX CLUB VERSION')
 def test_move_across_main(self):
  data=self.defaults();i=next(i for i,r in enumerate(data['categories'])if r['id']==346);target=next(i for i,r in enumerate(data['categories'])if r['id']==38);order.move(data,i,target);self.assertTrue(next(r for r in data['categories']if r['id']==346)['group'].startswith('03.10'))
 def test_preserve_name_and_roundtrip(self):
  data=self.defaults();r=next(r for r in data['categories']if r['id']==345);r.update(keep_name=True,group='DDR Solo 2000');order.move(data,data['categories'].index(r),2);self.assertEqual(r['group'],'DDR Solo 2000');saved=json.loads(json.dumps(data));order.initialize(saved);self.assertEqual(saved,data)
 def test_migrate_saved_names(self):
  with patch.object(sources,'FILE',Path('missing-source-fixture.json')):data=sources.load()
  before={r['id']:r['group']for r in data['categories']};order.initialize(data,True);self.assertTrue(all(r['group']==before[r['id']]for r in data['categories']))
 def test_auto_number_off(self):
  data=self.defaults();data['auto_number']=False;before={r['id']:r['group']for r in data['categories']};order.move(data,2,8);self.assertTrue(all(r['group']==before[r['id']]for r in data['categories']))
if __name__=='__main__':unittest.main()
