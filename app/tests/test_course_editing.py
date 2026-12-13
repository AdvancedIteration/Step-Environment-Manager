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
