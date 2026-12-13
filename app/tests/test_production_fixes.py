"""Production regressions: DPI geometry, rival readiness and course references."""
import sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]))
import test_manager_batch as fixtures
put,SM=fixtures.put,fixtures.SM
import random_audio_manager as ra

class CourseRetargeting(unittest.TestCase):
    setUp=fixtures.Isolated.setUp
    tearDown=fixtures.Isolated.tearDown
    def songs(self):
        rows=[]
        for group in ('Old','New'):
            folder=self.root/'Songs'/group/'Song'
            rows.append(dict(Dir=str(folder),SimPath=str(put(folder/'song.sm',SM)),MusicPath=str(put(folder/'test.ogg',b'OggS'+bytes([80])*80)),Charts=[dict(Style='dance-single',Difficulty='Easy',Meter=3,HasSteps=True)],Title='Song',Group=group,FolderName='Song'))
        return rows
    def test_explicit_course_updates_and_restores_with_audio(self):
        rows=self.songs();course=put(self.root/'Courses/HIGHSPEED.crs','#COURSE:HIGHSPEED;\n#SONG:New/Song:Easy;\n');before=course.read_bytes()
        with patch.object(ra,'stopped'):
            plan=ra.plan(self.root,*rows,'retire',[('*','alternate',1,1)],rows)
            self.assertEqual(len(plan['course_changes']),1)
            backup=ra.apply(plan)
            self.assertIn(b'#SONG:Old/Song:Easy;',course.read_bytes());self.assertFalse(Path(rows[1]['Dir']).exists())
            # A later manual edit prevents restoration before any song is changed.
            changed=course.read_bytes();course.write_bytes(changed+b'// edit')
            with self.assertRaisesRegex(ValueError,'コース'):ra.restore(self.root,backup)
            self.assertTrue(plan['sim'].exists())
            course.write_bytes(changed);ra.restore(self.root,backup)
            self.assertEqual(course.read_bytes(),before);self.assertTrue(Path(rows[1]['Dir']).exists());self.assertTrue(Path(rows[0]['SimPath']).exists())
    def test_failed_retirement_rolls_back_course_and_song(self):
        rows=self.songs();course=put(self.root/'Courses/CHALLENGER.crs','#SONG:New/Song:Easy;');before=course.read_bytes()
        with patch.object(ra,'stopped'):
            plan=ra.plan(self.root,*rows,'retire',[('*','weight',1,1)],rows)
            with patch.object(ra.shutil,'move',side_effect=OSError('fixture')):
                with self.assertRaises(OSError):ra.apply(plan)
            self.assertEqual(course.read_bytes(),before);self.assertTrue(Path(rows[0]['SimPath']).exists());self.assertFalse(plan['sim'].exists());self.assertFalse((Path(rows[0]['Dir'])/'Random').exists())
    def test_dynamic_single_candidate_requires_explicit_review(self):
        rows=self.songs();put(self.root/'Courses/random.crs','#SONG:New/*:Easy;')
        with self.assertRaisesRegex(ValueError,'曲を残す'):ra.plan(self.root,*rows,'retire',[('*','weight',1,1)],rows)
        self.assertFalse(ra.plan(self.root,*rows,'keep',[('*','weight',1,1)],rows)['course_changes'])

class Presentation(unittest.TestCase):
    def test_geometry_tracks_dpi_once(self):
        from launch_setup import configure_tk_runtime
        configure_tk_runtime()
        import tkinter as tk
        import setup_windows as windows
        windows.install_geometry_scaling();window=tk.Tk();window.withdraw()
        try:
            with patch.object(windows,'display_scale',return_value=1.5),patch.object(window,'winfo_screenwidth',return_value=3000),patch.object(window,'winfo_screenheight',return_value=2000):
                window.geometry('600x400');window.update_idletasks();self.assertTrue(window.geometry().startswith('900x600'))
                windows.center_on_workarea(window,600,400);window.update_idletasks();self.assertTrue(window.geometry().startswith('900x600'))
        finally:window.destroy()

class RivalReadiness(unittest.TestCase):
    def test_missing_cache_empty_chart_and_generated_candidate(self):
        import tempfile,skillattack_manager as sa
        with tempfile.TemporaryDirectory()as temp,patch.object(sa,'directory',return_value=Path(temp)),patch.object(sa,'rival_candidates',return_value=['12345678']):
            folder=Path(temp)
            self.assertIn('サーバーから更新',sa.candidate_warning(temp))
            put(folder/'db/score_12345678.txt','fixture')
            put(folder/'sa_top.lua','return { rivals = { ["12345678"] = { name="A", charts = {} }, ["23456789"] = { name="B", charts = { [1] = {} } } } }')
            self.assertIn('対応するスコアがありません',sa.candidate_warning(temp))
            put(folder/'sa_top.lua','return { rivals = { ["12345678"] = { name="A", charts = { [1] = {} } } } }')
            self.assertEqual(sa.candidate_warning(temp),'')

if __name__=='__main__':unittest.main()
