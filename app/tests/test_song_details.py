"""Shared detail integration with isolated song files; no installed songs are edited."""
import sys,tempfile,json,unittest,re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]))
from launch_setup import configure_tk_runtime
configure_tk_runtime()
import tkinter as tk
from tkinter import ttk
import setup_i18n as i18n, song_details as details, library_backend as backend
import managed_edits,managed_updates,storage_policy,setup_messages

def children(widget):
    for child in widget.winfo_children():yield child;yield from children(child)

class SongDetails(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.base=Path(self.tmp.name);self.root=self.base/'game'
        (self.root/'Save').mkdir(parents=True);(self.root/'Program').mkdir();(self.root/'Program/OutFox.exe').write_bytes(b'fixture')
        (self.root/'Save/Preferences.ini').write_text('[Options]\nTheme=Example\n')
        self.folder=self.root/'Songs/01 - DDR Test/Song';self.folder.mkdir(parents=True)
        self.sim=self.folder/'song.sm';self.sim.write_text('#TITLE:Test;\n#ARTIST:Artist;\n#BPMS:0=119;\n#GENRE:Old;\n#NOTES:dance-single::Easy:7:0,0,0,0,0:\n1000\n0000\n0000\n0000;\n',encoding='utf-8')
        self.patches=[patch.object(backend,'BACKUPS',self.base/'backups'),patch.object(backend,'stopped'),patch.object(managed_edits,'FILE',self.base/'edits.json'),patch.object(managed_updates,'record_paths'),patch('song_cache_refresh.invalidate'),patch.object(details,'artwork',return_value=[])]
        for p in self.patches:p.start()
        i18n.install('ja');self.w=tk.Tk();self.w.withdraw();self.errors=[];self.w.report_callback_exception=lambda *args:self.errors.append(args)
        self.app=SimpleNamespace(window=self.w,path=tk.StringVar(value=str(self.root)),busy=False,work=lambda fn,cb:cb(fn()))
    def tearDown(self):
        self.w.update();self.w.destroy()
        for p in reversed(self.patches):p.stop()
        self.tmp.cleanup()
    def show(self,row=None,**kw):
        pop=details.open_details(self.app,row or details.read_local(self.root,self.folder),**kw);pop.withdraw();self.w.update();return pop
    def button(self,pop,text):return next(c for c in children(pop)if isinstance(c,ttk.Button)and c.cget('text')==text)
    def test_metadata_links_and_genre_review_backup(self):
        row=details.read_local(self.root,self.folder);self.assertEqual(row['DisplayBpm'],'119');self.assertEqual(details.chart_values(row,'dance-single','easy'),'Lv 7');self.assertEqual(details.chart_values(row,'dance-double','hard'),'—')
        pop=self.show(row);tabs=next(c for c in children(pop)if isinstance(c,ttk.Notebook));self.assertEqual([tabs.tab(t,'text')for t in tabs.tabs()],['基本情報','参照・問題','DanceStage動画','技術情報'])
        group=next(c for c in children(pop)if c.winfo_class()=='TLabel'and str(c.tk.call(c._w,'cget','-text'))=='01 - DDR Test')
        sim=next(c for c in children(pop)if c.winfo_class()=='TLabel'and str(c.tk.call(c._w,'cget','-text'))=='song.sm')
        self.assertEqual((group.master.grid_info()['row'],sim.master.grid_info()['row']),(0,2))
        self.assertEqual(str(ttk.Style(pop).lookup('SongCard.TFrame','relief')),'flat')
        with patch.object(details.os,'startfile')as launch:
            # Invoke the bound Tcl callback, without pretending this is physical keyboard input.
            for label in(group,sim):
                command=re.search(r'\[([^\s]+)',label.bind('<Return>'))[1]
                label.tk.call(command,0,0,0,0,0,0,0,0,0,0,'',0,'Return',0,label._w,'2',0,0,0)
            self.assertEqual([Path(c.args[0])for c in launch.call_args_list],[self.folder.parent,self.sim])
        box=next(c for c in children(pop)if isinstance(c,ttk.Combobox));save=self.button(pop,'保存');box.set('Custom genre');self.w.update();self.assertFalse(save.instate(['disabled']))
        with patch.object(setup_messages,'askokcancel',return_value=False):save.invoke()
        self.assertIn('#GENRE:Old;',self.sim.read_text())
        with patch.object(setup_messages,'askokcancel',return_value=True):save.invoke()
        self.assertIn('#GENRE:Custom genre;',self.sim.read_text());self.assertEqual(row['Genre'],'Custom genre');self.assertTrue(list((self.base/'backups').glob('*/complete')))
        box.set('ジャンル無し')
        with patch.object(setup_messages,'askokcancel',return_value=True):save.invoke()
        self.assertNotIn('#GENRE:',self.sim.read_text());data,changed=managed_edits.restore_tags(self.sim,b'#TITLE:Update;\n#GENRE:Upstream;');self.assertTrue(changed);self.assertNotIn(b'#GENRE:',data)
        self.assertFalse(self.errors,self.errors)
    def test_languages_and_unknown_remote(self):
        for lang in('ja','en','ko'):
            i18n.set_language(lang);pop=self.show(dict(Title='Raw 日本語 Title',Group='Actual group',Charts=None,Issues=None),remote=dict(id=123,title='Raw title',group='Group',status='未導入'))
            tabs=next(c for c in children(pop)if isinstance(c,ttk.Notebook));self.assertEqual(tabs.tab(tabs.tabs()[0],'text'),i18n.translate('基本情報'))
            self.assertEqual([str(c.cget('state'))for c in children(pop)if isinstance(c,ttk.Combobox)],['disabled'])
            self.assertEqual(details.chart_values(dict(Charts=None),'dance-single','easy'),'未取得')
            self.assertTrue(any(c.tk.call(c._w,'cget','-text')=='Raw 日本語 Title'for c in children(pop)if c.winfo_class()=='TLabel'))
            self.assertEqual(pop.tk.splitlist(ttk.Style(pop).lookup('Song.TLabel','font'))[0],{'ja':'SEM Noto Sans JP','en':'Verdana','ko':'Pretendard'}[lang])
            pop.destroy()
        self.assertEqual(details.ziv_url(dict(id=123)),'https://zenius-i-vanisher.com/v5.2/viewsimfile.php?simfileid=123')
        for bad in(None,'a','1&bad=2',0,-1):self.assertIsNone(details.ziv_url(dict(id=bad)))
        self.assertFalse(self.errors,self.errors)
    def test_artwork_priority_and_other_charts(self):
        self.patches[-1].stop()
        for name in('cover.jpg','banner.png'):(self.folder/name).write_bytes(b'fixture')
        self.sim.write_text(self.sim.read_text()+'\n#JACKET:cover.jpg;\n#BANNER:banner.png;')
        row=details.read_local(self.root,self.folder);self.assertEqual(details.artwork(row),self.folder/'cover.jpg')
        (self.folder/'cover.jpg').unlink();self.assertEqual(details.artwork(row),self.folder/'banner.png')
        self.sim.write_text(self.sim.read_text()+'\n#NOTES:dance-solo::Hard:9:0,0,0,0,0:100000;')
        self.assertEqual(len(details.read_local(self.root,self.folder)['Charts']),2)
    def test_update_page_routes_and_ziv_browser(self):
        from song_update_ui import SongUpdatePage
        page=object.__new__(SongUpdatePage);page.app=self.app;page.app.library=SimpleNamespace(rows=[]);page.tree=SimpleNamespace(focus=lambda:'0');page.rows=[dict(id=101,title='Upstream',group='Group',folder=str(self.folder))]
        with patch.object(details,'open_details')as show,patch('webbrowser.open')as browser:
            page.details();self.assertEqual(show.call_args.args[1]['Title'],'Test');self.assertEqual(show.call_args.kwargs['remote']['id'],101)
            page.open_ziv();browser.assert_called_once_with('https://zenius-i-vanisher.com/v5.2/viewsimfile.php?simfileid=101')
            page.rows[0]['folder']=None;page.details();self.assertIsNone(show.call_args.args[1]['Charts'])
        page.render=lambda:None;page.page='updates';page.app.tabs=SimpleNamespace(select=lambda x:None)
        with patch.object(page,'prepare')as prepare:
            window=SimpleNamespace(destroy=lambda:None);page.download_detail(page.rows[0],window)
            self.assertEqual(page.checked,{0});prepare.assert_called_once()

    def test_typing_from_no_genre_and_busy_release(self):
        import time
        for lang in('ja','en','ko'):
            i18n.set_language(lang);self.sim.write_text('#TITLE:Test;\n#ARTIST:Artist;\n')
            pop=self.show();box=next(c for c in children(pop)if isinstance(c,ttk.Combobox));save=self.button(pop,'保存')
            self.assertTrue(save.instate(['disabled']));box.delete(0,'end');box.insert(0,'Manual genre');self.w.update();self.assertFalse(save.instate(['disabled']))
            self.app.busy=True;box.delete(0,'end');box.insert(0,'Another genre');self.w.update();self.app.busy=False
            deadline=time.monotonic()+.22
            while time.monotonic()<deadline:self.w.update();time.sleep(.01)
            self.assertFalse(save.instate(['disabled']))
            with patch.object(setup_messages,'askokcancel',return_value=True):save.invoke()
            self.assertIn('#GENRE:Another genre;',self.sim.read_text());self.assertFalse(any(c.cget('style')=='SongTitle.TLabel'for c in children(pop)if c.winfo_class()=='TLabel'));pop.destroy()
        self.assertFalse(self.errors,self.errors)

if __name__=='__main__':unittest.main(verbosity=2)
