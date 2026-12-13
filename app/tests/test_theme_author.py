"""Author edits use isolated Theme files, reviewed transactions and retained drafts."""
import copy,json,unittest
from pathlib import Path
from unittest.mock import patch
import test_theme_settings as fixture
import theme_author as author,theme_profile,content_transaction as tx

class AuthorTests(unittest.TestCase):
    setUp=fixture.ThemeTests.setUp
    tearDown=fixture.ThemeTests.tearDown
    def test_save_restore_preserves_game_and_other_definition_fields(self):
        path=theme_profile.location(self.root);before=path.read_bytes();prefs=self.pref.read_bytes();data=theme_profile.load(self.root)
        data['presets'][0]['native']['SongsPerPlay']='5'
        data['presets'][0]['visibility']={'hide_native':['SongsPerPlay'],'hide_theme':['TimingMode']}
        p=author.prepare(self.root,data,tx.digest_file(path));self.assertEqual(len(p['changes']),1)
        backup=tx.apply(p);saved=theme_profile.load(self.root)
        self.assertEqual(saved,data);self.assertEqual(self.pref.read_bytes(),prefs)
        self.assertEqual(saved['presets'][1],json.loads(before)['presets'][1]);self.assertEqual(saved['assets'],json.loads(before)['assets'])
        tx.restore(backup);self.assertEqual(path.read_bytes(),before)
    def test_stale_and_invalid_edits_do_not_write(self):
        path=theme_profile.location(self.root);before=path.read_bytes();data=theme_profile.load(self.root)
        with self.assertRaises(ValueError):author.prepare(self.root,data,'stale')
        data['presets'][0]['visibility']={'hide_native':['Typo']}
        with self.assertRaises(ValueError):author.prepare(self.root,data,tx.digest_file(path))
        data['presets'][0].pop('visibility');data['presets'][0]['theme_values']['TimingMode']='unknown'
        with self.assertRaises(ValueError):author.prepare(self.root,data,tx.digest_file(path))
        self.assertEqual(path.read_bytes(),before)
    def test_author_entry_drafts_visibility_and_exit(self):
        from launch_setup import configure_tk_runtime
        configure_tk_runtime()
        import tkinter as tk
        from tkinter import ttk
        from types import SimpleNamespace
        from setup_gui import SetupApp
        import setup_messages as msg,theme_target as target,setup_i18n
        setup_i18n.install('ja');window=tk.Tk();window.withdraw();errors=[];window.report_callback_exception=lambda *a:errors.append(a)
        try:
            tabs=ttk.Notebook(window);tabs.pack();page=ttk.Frame(tabs);tabs.add(page,text='Theme');children=ttk.Notebook(page);children.pack();normal=ttk.Frame(children);children.add(normal,text='Normal')
            app=SimpleNamespace(window=window,path=tk.StringVar(value=str(self.root)),theme_context=tk.StringVar(),busy=False,tabs=tabs,theme_page=page)
            app.table=lambda *args:SetupApp.table(app,*args)
            p=author.AuthorPage(app,children);window.update()
            with patch.object(msg,'askokcancel',return_value=False)as prompt:
                children.select(p.page);window.update();self.assertEqual(children.select(),str(normal));self.assertTrue(prompt.called)
            with patch.object(msg,'askokcancel',return_value=True):children.select(p.page);window.update()
            ident=next(i for i,x in p.items.items()if x==('native','SongsPerPlay'));p.tree.focus(ident);p.toggle()
            self.assertIn('SongsPerPlay',theme_profile.settings_ui(p.data,p.current())['hide_native'])
            target.save(self.root,'Beta');app.theme_context.set('Beta');target.save(self.root,'Alpha');app.theme_context.set('Alpha')
            self.assertTrue(p.dirty());self.assertIn('SongsPerPlay',theme_profile.settings_ui(p.data,p.current())['hide_native'])
            with patch.object(msg,'askokcancel',return_value=False):self.assertFalse(p.confirm_exit())
            with patch.object(msg,'askokcancel',return_value=True):self.assertTrue(p.confirm_exit())
            with patch.object(author.simpledialog,'askstring',return_value='Copy'):p.duplicate()
            self.assertEqual(p.current()['name'],'Copy');p.make_default();self.assertEqual(p.data['default_preset'],p.current()['id'])
            p.current()['native']['SongsPerPlay']='7'
            p.box.tk.call(p.box._w,'current',0);p.box.event_generate('<<ComboboxSelected>>');window.update()
            self.assertNotEqual(p.current()['name'],'Copy')
            p.box.tk.call(p.box._w,'current',len(p.data['presets'])-1);p.box.event_generate('<<ComboboxSelected>>');window.update()
            ident=next(i for i,x in p.items.items()if x==('native','SongsPerPlay'))
            self.assertEqual(p.tree.set(ident,'rec'),'7')
            window.deiconify();window.geometry('1040x716')
            tabs.pack_configure(fill='both',expand=True);children.pack_configure(fill='both',expand=True);window.update()
            footer=p.save_button.master
            self.assertGreaterEqual(footer.winfo_height(),p.save_button.winfo_reqheight())
            self.assertLessEqual(footer.winfo_rooty()+footer.winfo_height(),p.page.winfo_rooty()+p.page.winfo_height())

            theme_profile.validate(p.data,'Alpha');self.assertFalse(errors,errors)
        finally:window.destroy()
    def test_dynamic_tooltip_uses_current_state(self):
        from launch_setup import configure_tk_runtime
        configure_tk_runtime()
        import tkinter as tk
        from tkinter import ttk
        import setup_messages as msg,time
        window=tk.Tk();state=['first'];b=ttk.Button(window,text='Test');b.pack();window.update()
        try:
            msg.tooltip(b,lambda:state[0]);b.event_generate('<Enter>');state[0]='second';time.sleep(.48);window.update()
            tips=[c for c in b.winfo_children()if isinstance(c,tk.Toplevel)];self.assertEqual(len(tips),1)
            self.assertEqual(tips[0].winfo_children()[0].cget('text'),'second');b.event_generate('<Leave>');window.update();self.assertFalse(b.winfo_children())
        finally:window.destroy()

if __name__=='__main__':unittest.main(verbosity=2)
