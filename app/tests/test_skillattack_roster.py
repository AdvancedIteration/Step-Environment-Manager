"""Area browsing, cross-area search, inline edits and atomic candidate settings."""
import sys,json,time,unittest,copy,os
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).parents[1]))
import test_skillattack_status as fixture
import skillattack_manager as sa,skillattack_roster as roster,content_transaction as tx

class RosterTests(unittest.TestCase):
    setUp=fixture.StatusTests.setUp
    tearDown=fixture.StatusTests.tearDown
    def test_save_and_restore_are_atomic_and_rebuild_emphasis(self):
        (self.data/'manager-display.tsv').write_text('version\t1\narea\tJP-13\n');before=(self.data/'manager-display.tsv').read_bytes()
        p=roster.prepare(self.root,['JP-13'],{'12345678':['Alias','JP-14']},{'12345678'})
        with patch.object(tx,'stopped'),patch.object(tx,'BACKUPS',self.root/'backups'),patch('managed_updates.record_paths'),patch('material_transaction.replace',side_effect=lambda p,b:Path(p).write_bytes(b)):
            backup=tx.apply(p);self.assertEqual(sa.config(self.root),(['JP-13'],{'12345678':['Alias','JP-14']}));self.assertEqual(sa.rival_candidates(self.root),['12345678']);self.assertEqual(roster.latest_backup(self.data),Path(backup))
            tx.restore(backup);self.assertEqual((self.data/'manager-display.tsv').read_bytes(),before);self.assertFalse((self.data/'manager-rivals.tsv').exists())
        with self.assertRaises(ValueError):roster.prepare(self.root,['JP-13','JP-13'],{},set())
        with self.assertRaises(ValueError):roster.prepare(self.root,[],{'12345678':['bad\nname','']},set())
        self.assertTrue(roster.needs_rebuild(self.data));output=self.data/'sa_top.lua';output.write_text('return {}');future=time.time()+10;os.utime(output,(future,future));self.assertFalse(roster.needs_rebuild(self.data));os.utime(self.data/'manager-display.tsv',(future+1,future+1));self.assertTrue(roster.needs_rebuild(self.data))
    def test_roster_areas_global_search_edit_candidates_and_drafts(self):
        from launch_setup import configure_tk_runtime
        configure_tk_runtime()
        import tkinter as tk
        from tkinter import ttk
        import setup_i18n
        from setup_gui import SetupApp
        setup_i18n.install('ja');w=tk.Tk();w.geometry('1040x716');errors=[];w.report_callback_exception=lambda *a:errors.append(a)
        app=SimpleNamespace(window=w,path=tk.StringVar(value=str(self.root)),busy=False);app.table=lambda *args:SetupApp.table(app,*args);app.work=lambda fn,cb:cb(fn());pane=ttk.Frame(w);pane.pack(fill='both',expand=True)
        people={'12345678':dict(name='Alice',area='東京都'),'23456789':dict(name='Bob',area='大阪府'),'34567890':dict(name='Carol',area='神奈川県')};(self.data/'dancers.json').write_text(json.dumps(people));(self.data/'manager-display.tsv').write_text('version\t1\narea\tJP-13\narea\tJP-14\n');(self.data/'sa_top.lua').write_text('return {}');future=time.time()+10;os.utime(self.data/'sa_top.lua',(future,future))
        try:
            sa.build(app,pane);w.update();w.focus_force();w.update();view=app.skillattack;r=view.roster
            self.assertEqual(set(r.tree.get_children()),{'12345678','34567890'});self.assertEqual(view.offline_button.cget('style'),'TButton')
            r.scope.set(r.area_labels['JP-14']);self.assertEqual(r.tree.get_children(),('34567890',));r.query.set('Bob');time.sleep(.2);w.update();self.assertEqual(r.tree.get_children(),('23456789',))
            r.tree.selection_set('23456789');r.set_candidate(True);self.assertIn('23456789',r.candidates);self.assertTrue(r.dirty());self.assertEqual(view.save_button.cget('style'),'Accent.TButton')
            r.scope.set('RIVAL候補');r.query.set('');r.render();self.assertEqual(r.tree.get_children(),('23456789',));r.tree.selection_set('23456789');w.update();r.edit('name');w.update();self.assertIsNotNone(r.editor);r.editor.delete(0,'end');r.editor.insert(0,'Bobby');r.editor.event_generate('<Return>');w.update();self.assertEqual(r.aliases['23456789'][0],'Bobby')
            r.tree.selection_set('23456789');r.edit('name');w.update();r.editor.delete(0,'end');r.editor.insert(0,'Discard');r.editor.event_generate('<Escape>');w.update();self.assertEqual(r.aliases['23456789'][0],'Bobby')
            view.load();self.assertIn('23456789',r.candidates);self.assertEqual(r.aliases['23456789'][0],'Bobby')
            with patch.object(sa.messages,'askokcancel',return_value=True),patch.object(tx,'stopped'),patch.object(tx,'BACKUPS',self.root/'backups'),patch('managed_updates.record_paths'),patch.object(sa,'rebuild',return_value='順位データを更新しました。')as rebuild:
                view.save_button.invoke();rebuild.assert_called_once()
            self.assertFalse(r.dirty());self.assertEqual(sa.rival_candidates(self.root),['23456789']);self.assertEqual(sa.config(self.root)[1]['23456789'][0],'Bobby');self.assertFalse(errors,errors)
        finally:w.destroy()

    def test_name_columns_warning_hover_and_override(self):
        from launch_setup import configure_tk_runtime
        configure_tk_runtime()
        import tkinter as tk
        from tkinter import ttk
        import setup_i18n
        from setup_gui import SetupApp
        setup_i18n.install('ja');w=tk.Tk();w.geometry('1040x716');errors=[];w.report_callback_exception=lambda *a:errors.append(a)
        app=SimpleNamespace(window=w,path=tk.StringVar(value=str(self.root)),busy=False);app.table=lambda *args:SetupApp.table(app,*args);pane=ttk.Frame(w);pane.pack(fill='both',expand=True)
        (self.data/'dancers.json').write_text(json.dumps({'12345678':dict(name='漢字',area='東京都',twitter='@test_user'),'23456789':dict(name='ALEX',area='東京都')}));(self.data/'manager-display.tsv').write_text('version\t1\narea\tJP-13\n')
        try:
            sa.build(app,pane);w.update();w.focus_force();w.update();r=app.skillattack.roster
            self.assertEqual(r.tree.set('23456789','name'),'ALEX');self.assertEqual(r.tree.set('23456789','game'),'')
            self.assertEqual(r.tree.set('12345678','name'),'漢字');self.assertEqual(r.tree.set('12345678','game'),'TEST-USE');self.assertIn('needs-name',r.tree.item('12345678','tags'))
            x,y,width,height=r.tree.bbox('12345678','name');event=SimpleNamespace(x=x+width//2,y=y+height//2,x_root=r.tree.winfo_rootx()+x+width//2,y_root=r.tree.winfo_rooty()+y+height//2);r.hover(event);time.sleep(.48);w.update();self.assertIsNotNone(r.tip)
            text=r.tip.winfo_children()[0].cget('text');self.assertIn('@test_user',text);self.assertIn('TEST-USE',text)
            r.hide_tip();self.assertIsNone(r.tip);r.tree.selection_set('12345678');r.edit('name');w.update();self.assertEqual(r.editor.get(),'TEST-USE');r.editor.delete(0,'end');r.editor.insert(0,'CUSTOM');r.editor.event_generate('<Return>');w.update()
            self.assertEqual(r.tree.set('12345678','name'),'漢字');self.assertEqual(r.tree.set('12345678','game'),'CUSTOM');self.assertNotIn('needs-name',r.tree.item('12345678','tags'));self.assertIn('edited',r.tree.item('12345678','tags'));self.assertFalse(errors,errors)
        finally:w.destroy()

if __name__=='__main__':unittest.main(verbosity=2)
