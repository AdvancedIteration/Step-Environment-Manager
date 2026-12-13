"""Isolated regression checks for library presentation and course batch safety."""
import sys,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]))
def write(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data.encode()if isinstance(data,str)else data);return path
def engine(path):
    write(path/'Program/OutFox.exe',b'fixture');write(path/'Save/Preferences.ini','[Options]\nTheme=DDR A3 - Advanced Iteration\n');(path/'Songs').mkdir();(path/'Courses').mkdir();return path
import course_references as courses
import theme_profile
from table_helpers import library_path

class Improvements(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.base=Path(self.temp.name);self.root=engine(self.base/'game')
    def tearDown(self):self.temp.cleanup()
    def test_compact_paths_with_additional_mount(self):
        shared=self.base/'custom-library';write(shared/'01 - DDR First/Song/test.sm','fixture')
        pref=self.root/'Save/Preferences.ini';pref.write_text(pref.read_text()+'AdditionalSongFolders='+str(shared)+'\n')
        self.assertEqual(library_path(self.root,shared/'01 - DDR First/Song','Songs'),'Songs/01 - DDR First/Song')
        self.assertEqual(library_path(self.root,self.root/'Courses/Dan/course.crs','Courses'),'Courses/Dan/course.crs')
    def test_course_batch_rolls_back(self):
        paths=[write(self.root/f'Courses/G/{i}.crs',f'#COURSE:C{i};\n#SONG:missing:Hard;')for i in range(2)]
        rows=courses.scan(self.root,courses.Catalog([]));before=[p.read_bytes()for p in paths];real=courses.apply
        def fail(root,course):
            if course['path']==paths[1]:raise OSError('fixture failure')
            return real(root,course)
        with patch.object(courses,'stopped'),patch.object(courses,'apply',side_effect=fail),self.assertRaises(OSError):courses.retire_many(self.root,rows)
        self.assertEqual([p.read_bytes()for p in paths],before)
        self.assertFalse(list(courses.history(self.root).glob('*/applied')))
    def test_sources_are_data_only(self):
        data=dict(schema_version=1,id='example',sources={'skin':dict(name='Skin',url='https://example.com/skin',installer='sch')},assets=[dict(id='skin',name='Skin',scope='noteskins',path='dance/Example',source='skin')])
        self.assertEqual(theme_profile.validate(data,'Example')['sources']['skin']['installer'],'sch')
        for bad in ('file:///C:/something','javascript:alert(1)','https://user:secret@example.com/'):
            data['sources']['skin']['url']=bad
            with self.assertRaises(ValueError):theme_profile.validate(data,'Example')
        data['sources']['skin']['url']='https://example.com/skin';data['sources']['skin']['installer']='script'
        with self.assertRaises(ValueError):theme_profile.validate(data,'Example')

if __name__=='__main__':unittest.main(verbosity=2)
