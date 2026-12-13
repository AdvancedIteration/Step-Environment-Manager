"""Visible SkillAttack jobs, failures, readiness and live subprocess logs."""
from pathlib import Path
import sys,tempfile,unittest,time,json,io,base64
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).parents[1]))
import skillattack_manager as sa

class StatusTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.data=self.root/'Save/SkillAttack';(self.data/'cache').mkdir(parents=True);(self.data/'db').mkdir();(self.data/'dancers.json').write_text('{}');(self.data/'cache/master_music.txt').write_text('fixture')
        self.patch=patch.object(sa,'directory',return_value=self.data);self.patch.start()
    def tearDown(self):self.patch.stop();self.tmp.cleanup()
    def test_backend_streams_plain_log_and_preserves_previous_result(self):
        (self.data/'sa_top.lua').write_bytes(b'return {national={old=true}}')
        captured=[]
        class Process:
            def __init__(inner,args,**kwargs):
                captured.extend(args);command=base64.b64decode(args[-1]).decode('utf-16-le');self.assertIn('-DataDir',command);self.assertIn('-Offline',command)
                import re
                output=Path(re.search(r"-Out '([^']+)'",command)[1]);output.write_bytes(b'return {national={new=true}}');inner.stdout=io.BytesIO(b'songs: matched 1\ncompute: 9 records\n')
            def wait(inner):return 0
            def poll(inner):return 0
        events=[]
        with patch.object(sa,'stopped'),patch.object(sa,'rival_candidates',return_value=[]),patch.object(sa.subprocess,'Popen',Process),patch.object(sa,'replace',side_effect=lambda p,b:Path(p).write_bytes(b)):
            self.assertEqual(sa.rebuild(self.root,True,events.append),'順位データを更新しました。')
        self.assertIn('Text',captured);self.assertEqual(events,['songs: matched 1','compute: 9 records']);self.assertIn(b'songs:',(self.data/'manager-last.log').read_bytes());self.assertIn(b'old=true',(self.data/'sa_top.previous.lua').read_bytes());self.assertIn(b'new=true',(self.data/'sa_top.lua').read_bytes())
    def test_backend_failure_keeps_old_result_and_reports_error(self):
        (self.data/'sa_top.lua').write_bytes(b'old')
        class Process:
            def __init__(inner,*args,**kwargs):inner.stdout=io.BytesIO(b'failure\n')
            def wait(inner):return 1
            def poll(inner):return 1
        with patch.object(sa,'stopped'),patch.object(sa,'rival_candidates',return_value=[]),patch.object(sa.subprocess,'Popen',Process):
            with self.assertRaisesRegex(RuntimeError,'ログを開く'):sa.rebuild(self.root,True)
        self.assertEqual((self.data/'sa_top.lua').read_bytes(),b'old')
    def test_button_shows_running_success_failure_and_busy_guard(self):
        from launch_setup import configure_tk_runtime
        configure_tk_runtime()
        import tkinter as tk
        from tkinter import ttk
        import setup_i18n
        from setup_gui import SetupApp
        setup_i18n.install('ja');w=tk.Tk();w.withdraw();errors=[];w.report_callback_exception=lambda *a:errors.append(a)
        app=SimpleNamespace(window=w,path=tk.StringVar(value=str(self.root)),busy=False);pending=[];app.work=lambda fn,callback:pending.append((fn,callback));app.table=lambda *a:SetupApp.table(app,*a)
        pane=ttk.Frame(w);pane.pack()
        try:
            sa.build(app,pane);w.update();view=app.skillattack;b=view.offline_button
            self.assertEqual(b.cget('style'),'Accent.TButton');b.invoke();self.assertIn('処理中',view.status.get());self.assertTrue(view.job['running']);self.assertTrue(b.instate(['disabled']));self.assertEqual(b.cget('text'),'再生成中…')
            with patch.object(sa,'rebuild',side_effect=lambda root,offline,progress:(progress('songs: matched 1'),'順位データを更新しました。')[1]):result=pending[-1][0]()
            time.sleep(.3);w.update();self.assertIn('スコアを集計',view.status.get());pending[-1][1](result);self.assertIn('完了：',view.status.get());self.assertFalse(view.job['running']);self.assertFalse(b.instate(['disabled']));self.assertFalse(view.progress.winfo_manager())
            b.invoke()
            with patch.object(sa,'rebuild',side_effect=RuntimeError('fixture failed')):result=pending[-1][0]()
            pending[-1][1](result);self.assertIn('失敗：fixture failed',view.status.get());self.assertFalse(view.job['running'])
            app.busy=True;count=len(pending);b.invoke();self.assertEqual(count,len(pending));self.assertIn('別の処理',view.status.get());app.busy=False
            (self.data/'cache/master_music.txt').unlink();app.path.set(str(self.root));self.assertTrue(b.instate(['disabled']));self.assertIn('不足',view.status.get());self.assertEqual(view.online_button.cget('style'),'Accent.TButton');self.assertFalse(errors,errors)
        finally:w.destroy()

if __name__=='__main__':unittest.main(verbosity=2)
