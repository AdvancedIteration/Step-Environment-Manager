import sys, queue, tempfile, unittest, threading, time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import library_backend as backend, course_references as courses
from setup_gui import SetupApp

class Checks(unittest.TestCase):
    def test_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/'Program').mkdir()
            (p/'song♡.ssc').touch()
            (p/'test♥.ogg').touch()
            (p/'テスト☆.sm').touch()
            for game in ('StepMania','ITGMania','OutFox'):
                exe=p/'Program'/(game+'.exe')
                exe.touch()
                with patch('ctypes.windll.kernel32.GetACP',return_value=932):
                    row=dict(Dir=tmp,Issues=[])
                    backend.check_names(row,backend.stepmania_codec(p))
                self.assertEqual(len(row['Issues']),2 if game=='StepMania' else 0)
                exe.unlink()

    def test_difficulty(self):
        for label,value in [('BEGINNER','Beginner'),('BASIC','Easy'),('DIFFICULT','Medium'),('EXPERT','Hard'),('CHALLENGE','Challenge')]:
            self.assertEqual(backend.suggest_level(label,''),value)
            self.assertEqual(backend.SAVE_LEVEL[backend.DDR_LABELS[value]],value)
        text='#SONG:G/X:EXPERT:1.5x;\r\n#SONG:G/Y:Hard:;'
        row=dict(text=text,encoding='utf8',raw=text.encode())
        self.assertEqual(courses.difficulty_changes([row],{'expert':'Hard'})[0][1],text.replace('EXPERT','Hard').encode())
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            for ext,data in [('sm','#NOTES:dance-single::MANIAC:8:0:\n1000;'),('ssc','#NOTEDATA:;\n#STEPSTYPE:dance-single;\n#DIFFICULTY:MANIAC;\n#METER:8;')]:
                (p/('test.'+ext)).write_text(data)
            with patch.object(backend,'validate_song',return_value=p):
                plan=backend.level_plan(p,[dict(Dir=tmp)])
            self.assertEqual(len(plan['changes']),2)
            after=backend.finish_levels(plan,[['Hard'],['Hard']])
            for item in after['changes']:
                self.assertEqual(bytes.fromhex(item['data']),Path(item['path']).read_bytes().replace(b'MANIAC',b'Hard'))

    def test_parallel(self):
        for first in ('inspection','transfer'):
            app=SetupApp.__new__(SetupApp)
            app.busy=False;app.jobs=set();app.events=queue.Queue()
            app.library=Mock();app.window=Mock();app.window.focus_get.return_value=None
            app.set_busy=lambda v:setattr(app,'busy',v)
            gates={job:threading.Event() for job in ('transfer','inspection')}
            done=[]
            for k,g in gates.items():
                app.work(lambda g=g:g.wait(4),lambda _,k=k:done.append(k),job=k)
            self.assertEqual(app.jobs,set(gates))
            app.work(lambda:None,done.append)
            app.work(lambda:None,done.append,job='inspection')
            for job in (first, next(k for k in gates if k!=first)):
                gates[job].set()
                deadline=time.monotonic()+2
                while app.events.empty() and time.monotonic()<deadline:time.sleep(.01)
                app.poll()
                self.assertEqual(app.busy,job==first)
            self.assertEqual(done,['inspection','transfer'])
