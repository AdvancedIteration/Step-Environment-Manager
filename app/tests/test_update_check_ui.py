"""Tk worker lifecycle tests; no physical input or external requests."""
import sys,tempfile,unittest,time,json,copy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]))
from launch_setup import configure_tk_runtime
configure_tk_runtime()
import tkinter as tk
from tkinter import ttk
import setup_i18n,update_metadata as model,song_sources,song_updates
from song_update_ui import SongUpdatePage
from setup_gui import SetupApp

class UpdateUI(unittest.TestCase):
    def test_background_opt_in_filters_and_stale_target(self):
        setup_i18n.install('en')
        with tempfile.TemporaryDirectory()as temporary:
            base=Path(temporary);root=base/'game';(root/'Program').mkdir(parents=True);(root/'Program/OutFox.exe').write_bytes(b'fixture');(root/'Save').mkdir();(root/'Save/Preferences.ini').write_text('[Options]\n');folder=root/'Songs/G/Test';folder.mkdir(parents=True);(folder/'test.sm').write_text('#TITLE:Test;\n#ARTIST:Artist;')
            window=tk.Tk();window.withdraw();errors=[];window.report_callback_exception=lambda *a:errors.append(a)
            app=SimpleNamespace(window=window,path=tk.StringVar(value=str(root)),busy=False);app.tabs=ttk.Notebook(window);app.tabs.pack();pane=ttk.Frame(app.tabs);app.tabs.add(pane,text='Updates');other=ttk.Frame(app.tabs);app.tabs.add(other,text='Other');app.table=lambda *args:SetupApp.table(app,*args)
            class Client:
                calls=0
                def __init__(self,cancel):self.cancel=cancel
                def check(self):
                    if self.cancel.is_set():raise InterruptedError()
                def category(self,i):Client.calls+=1;return dict(songs=[dict(id=1,title='Test')])
                def detail(self,i):return dict(observed=time.time(),activity='',files=[dict(kind='SM',url='https://zenius-i-vanisher.com/x/test.sm',size='',age='1 day ago',head={'last-modified':__import__('email.utils',fromlist=['formatdate']).formatdate(time.time(),usegmt=True)})])
                def snapshot(self,page,prior):return page
            with patch.object(model,'STATE',base/'checks.json'),patch.object(model,'SETTINGS',base/'settings.json'),patch.object(song_updates,'HISTORY',base/'history.json'),patch.object(song_sources,'load_for',return_value=dict(categories=[dict(id=1,title='Example',group='G',enabled=True)])),patch.object(model,'MetadataClient',Client):
                page=SongUpdatePage(app,pane);window.update();page.metadata.startup();self.assertEqual(Client.calls,0);self.assertFalse(page.metadata.auto.get())
                page.metadata.auto.set(True)
                with patch('material_transaction.replace',side_effect=lambda p,d:Path(p).write_bytes(d)):page.metadata.save_setting()
                self.assertTrue(model.automatic());page.metadata.startup();self.assertFalse(app.busy);app.tabs.select(other)
                deadline=time.monotonic()+3
                while (page.metadata.running or page.metadata.awaiting is not None)and time.monotonic()<deadline:window.update();time.sleep(.02)
                self.assertEqual(Client.calls,1);self.assertEqual(app.tabs.select(),str(other));self.assertEqual(len(page.tree.get_children()),1)
                page.metadata.filter.set('スキップ');page.render();self.assertFalse(page.tree.get_children());page.metadata.show();self.assertEqual(page.metadata.filter.get(),'通知対象')
                self.assertTrue(page.metadata.show_button.winfo_manager());self.assertEqual(page.metadata_button.cget('text'),'更新情報確認')
                # Filtering preserves checked rows outside the visible subset.
                original_rows=copy.deepcopy(page.rows)
                page.rows.append(dict(page.rows[0],id=2,title='Hidden',update_kind='skipped'))
                page.checked={1};page.metadata.filter.set('通知対象');page.render();self.assertEqual(page.checked,{1})
                page.tree.selection_add('0');page.selection_changed();self.assertEqual(page.checked,{0,1})
                page.metadata.filter.set('全曲');page.render();self.assertEqual(page.checked,{0,1})
                page.rows=original_rows;page.checked.clear();page.render()
                import setup_messages
                page.tree.selection_set('0');page.metadata.running=True;page.metadata.cancel.clear();serial=page.metadata.serial
                with patch.object(setup_messages,'askokcancel',return_value=True):page.metadata.dismiss()
                self.assertTrue(page.metadata.running);self.assertFalse(page.metadata.cancel.is_set());self.assertEqual(page.metadata.serial,serial)
                page.metadata.filter.set('全曲');page.render();page.tree.selection_set('0');page.selection_changed()
                with patch.object(setup_messages,'askokcancel',return_value=True):page.metadata.exclude_selected()
                self.assertFalse(page.tree.get_children());self.assertFalse(page.checked)
                page.metadata.filter.set('スキップ');page.render();self.assertFalse(page.tree.get_children())
                manager=page.metadata.manage_exclusions()
                self.assertEqual(manager.title(),'除外した曲を管理…')
                self.assertTrue(page.metadata.change_exclusions(page.rows,False,manager))
                manager.destroy()
                page.metadata.filter.set('全曲');page.render();self.assertEqual(len(page.tree.get_children()),1)
                page.metadata.stop();self.assertEqual(page.metadata_button.cget('text'),'確認を再開');self.assertTrue(page.metadata.cancel.is_set())
                bars=[c for c in page.tree.master.winfo_children()if isinstance(c,ttk.Scrollbar)];self.assertEqual({b.pack_info()['side']for b in bars},{'right','bottom'})
                page.configure_sources();window.update()
                dialog=next(w for w in window.winfo_children()if isinstance(w,tk.Toplevel))
                def all_children(w):
                    for c in w.winfo_children():yield c;yield from all_children(c)
                buttons=[c for c in all_children(dialog)if isinstance(c,ttk.Button)];next(b for b in buttons if b.cget('text')=='全解除').invoke();tree=next(c for c in all_children(dialog)if isinstance(c,ttk.Treeview));self.assertEqual(tree.item('0','values')[0],'☐')
                next(b for b in buttons if b.cget('text')=='全選択').invoke();self.assertEqual(tree.item('0','values')[0],'☑');dialog.destroy()
                old=page.metadata.serial;original=copy.deepcopy(page.rows);page.metadata.target_changed();page.metadata.events.put((old,'done',[dict(id=99,title='stale')]))
                page.metadata.poll();self.assertEqual(page.rows,original);self.assertTrue(page.metadata.cancel.is_set())
                window.update();window.destroy();self.assertFalse(errors,errors)

    def test_remaining_time_labels(self):
        from update_check_ui import eta_text
        setup_i18n.set_language('ja')
        self.assertIn('計算中',eta_text(None));self.assertIn('2分',eta_text(65));self.assertIn('1時間 1分',eta_text(3660))

if __name__=='__main__':unittest.main(verbosity=2)
