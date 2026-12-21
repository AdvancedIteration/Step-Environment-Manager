"""Course edits preserve unrelated CRS fields and record cache invalidation."""
import sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]))
import course_references as c
class CourseEditing(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  (self.root/'Courses/G').mkdir(parents=True);self.path=self.root/'Courses/G/Test.crs'
  self.raw=b'// approved text\r\n#COURSE:Test;\r\n#STYLE:DOUBLE;\r\n#SONG:Old:HEAVY:1.5x,DARK;\r\n#SONG:Keep:Medium:2x;\r\n'
  self.path.write_bytes(self.raw)
  self.songs=[dict(Dir='old',SimPath='old.sm',Group='G',FolderName='Old',Title='Old',Charts=[dict(Style='dance-double',Difficulty='Hard',Meter=12,HasSteps=True),dict(Style='dance-double',Difficulty='Medium',Meter=9,HasSteps=True)]),dict(Dir='new',SimPath='new.sm',Group='G',FolderName='New',Title='New',Charts=[dict(Style='dance-double',Difficulty='Medium',Meter=11,HasSteps=True)]),dict(Dir='single',SimPath='s.sm',Group='G',FolderName='Single',Title='Single',Charts=[dict(Style='dance-single',Difficulty='Medium',Meter=7,HasSteps=True)])]
  self.catalog=c.Catalog(self.songs)
  self.patches=[patch.object(c,'course_paths',return_value=[self.path]),patch.object(c,'stopped'),patch.object(c,'history',return_value=self.root/'history'),patch.object(c,'containers',return_value=[('Courses',self.root/'Courses')]),patch('managed_updates.record_paths')]
  for p in self.patches:p.start()
  self.course=c.scan(self.root,self.catalog)[0]
 def tearDown(self):
  for p in reversed(self.patches):p.stop()
  self.tmp.cleanup()
 def test_difficulty_only_preserves_modifiers_other_slots_and_line_endings(self):
  result=c.repair(self.course,0,self.songs[0],self.catalog,'Medium')
  self.assertEqual(result,self.raw.replace(b'#SONG:Old:HEAVY:',b'#SONG:G/Old:Medium:'))
  c.apply(self.root,self.course,result);backup=next((self.root/'history').iterdir());c.restore(self.root,backup);self.assertEqual(self.path.read_bytes(),self.raw)
 def test_new_song_and_difficulty_are_validated_together(self):
  with self.assertRaises(ValueError):c.repair(self.course,0,self.songs[1],self.catalog)
  result=c.repair(self.course,0,self.songs[1],self.catalog,'Medium');self.assertIn(b'#SONG:G/New:Medium:1.5x,DARK;',result)
  with self.assertRaises(ValueError):c.repair(self.course,0,self.songs[2],self.catalog,'Medium')
  for bad in ('ANOTHER','Medium;#SONG:bad','2-8'):
   with self.assertRaises(ValueError):c.repair(self.course,0,self.songs[1],self.catalog,bad)
 def test_legacy_difficulty_and_range_can_be_retained(self):
  self.assertIn(b':HEAVY:1.5x,DARK;',c.repair(self.course,0,self.songs[0],self.catalog))
  self.path.write_bytes(self.raw.replace(b':HEAVY:',b':8-12:'));row=c.scan(self.root,self.catalog)[0]
  self.assertIn(b':8-12:1.5x,DARK;',c.repair(row,0,self.songs[0],self.catalog))
 def test_grand_prix_is_between_a20_plus_and_a3(self):
  from group_layout import CANONICAL
  for i,name in enumerate(CANONICAL,1):self.assertEqual(c.series(name),i,name)
  self.assertEqual(c.series('19 - DDR A3'),20)
  self.assertEqual(c.series('20 - DDR WORLD'),21)
  songs=[dict(Group=g) for g in CANONICAL[-3:]]
  self.assertEqual(c.initial_matches(songs,'19 - DDR GRAND PRIX'),songs[:1])
  self.assertEqual(c.initial_matches(songs,'19 - DDR A3'),songs[:2])
 def test_series_scope_and_restore(self):
  first=dict(self.songs[0],Group='03 - DDR 3rdMIX')
  later=dict(first,Dir='later',Group='12 - DDR X2')
  remix=dict(first,Dir='remix',FolderName='Old Remix',Subtitle='Remix')
  cat=c.Catalog([later,remix,first])
  self.assertEqual(len(cat.matches('Old')),2)
  self.assertEqual(cat.matches('Old Remix'),[remix])
  self.assertFalse(cat.matches('Ol'))
  for group in ['12 - DDR X2','CS','01 - DDR 1st']:
   self.assertIsNone(next(cat.slots(self.raw.decode(),group))['proposed'])
  self.assertEqual(c.series('19 - DDR A3'),c.series('20 - DDR A3'))
  slots=list(cat.slots(self.raw.decode(),'04 - DDR 4thMIX'))
  edits=c.reference_changes([dict(self.course,slots=slots)])
  self.assertEqual(edits[0][1],self.raw.replace(b'Old:',b'03 - DDR 3rdMIX/Old:'))
  backup=c.apply_difficulties(self.root,edits,kind='references')
  self.assertEqual(self.path.read_bytes(),edits[0][1])
  c.restore(self.root,backup)
  self.assertEqual(self.path.read_bytes(),self.raw)
 def test_explicit_and_dynamic_refs_never_batch(self):
  cat=c.Catalog([dict(self.songs[0],Group='03 - DDR 3rdMIX'),dict(self.songs[0],Group='12 - DDR X2',Dir='future')])
  for ref in ('*','random','03 - DDR 3rdMIX/*','12 - DDR X2/Old','Old:Challenge','Old:UNKNOWN'):
   self.assertIsNone(next(cat.slots('#SONG:'+ref+';','03 - DDR 3rdMIX'))['proposed'])
 def test_empty_difficulty_can_be_set(self):
  self.path.write_bytes(b'#COURSE:Test;\n#STYLE:DOUBLE;\n#SONG:Old;')
  row=c.scan(self.root,self.catalog)[0];self.assertIn(b'#SONG:G/Old:Medium;',c.repair(row,0,self.songs[0],self.catalog,'Medium'))
 def test_retirement_marks_content_revision(self):
  with patch('managed_updates.record_paths')as changed:
   c.apply(self.root,self.course);changed.assert_any_call([self.path]);self.assertFalse(self.path.exists())
 def test_edited_source_is_not_overwritten(self):
  result=c.repair(self.course,0,self.songs[0],self.catalog,'Medium');self.path.write_bytes(self.raw+b'// later edit')
  with self.assertRaises(ValueError):c.apply(self.root,self.course,result)
if __name__=='__main__':unittest.main()
