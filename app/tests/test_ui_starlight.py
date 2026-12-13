"""Presentation acceptance checks. Isolated Save, registry and no network/game launch."""
import json,sys,tempfile,time,unittest,os
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from launch_setup import configure_tk_runtime
configure_tk_runtime()
import tkinter as tk
from tkinter import ttk
import games,setup_i18n,ui_theme
from setup_gui import SetupApp

class StarlightUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix='manager-starlight-');base=Path(cls.tmp.name);root=base/'game'
        (root/'Program').mkdir(parents=True);(root/'Program/OutFox.exe').write_bytes(b'fixture')
        (root/'Save').mkdir();(root/'Songs').mkdir();(root/'Courses').mkdir()
        (root/'Save/Preferences.ini').write_text('[Options]\nTheme=Fixture\nGame=dance\nFastLoad=1\nSongsPerPlay=3\nCoinMode=0\nSoundVolume=0.5\n',encoding='utf-8')
        cls.ini=root/'Save/Preferences.ini';cls.before=cls.ini.read_bytes()
        reg=base/'games.json';reg.write_text(json.dumps({'schema_version':1,'games':[],'selected':None,'sync_groups':[]}))
        cls.defaults=[(games.registry,games.registry.__defaults__),(games.save_registry,games.save_registry.__defaults__),(games.register,games.register.__defaults__)]
        games.registry.__defaults__=(reg,);games.save_registry.__defaults__=(reg,);games.register.__defaults__=(None,reg)
        cls.patches=[patch('setup_i18n.load_language',return_value=os.environ.get('MANAGER_UI_TEST_LANGUAGE','ja')),patch('update_metadata.automatic',return_value=False),patch('games_ui.GameSelector.make_icons')]
        for p in cls.patches:p.start()
        cls.w=tk.Tk();cls.errors=[];cls.w.report_callback_exception=lambda *e:cls.errors.append(str(e))
        cls.a=SetupApp(cls.w,root);cls.a.launch.persist=lambda:None;cls.a.library.scanned=True;cls.w.update()
    @classmethod
    def tearDownClass(cls):
        cls.w.destroy()
        for p in reversed(cls.patches):p.stop()
        for f,d in cls.defaults:f.__defaults__=d
        cls.tmp.cleanup()
    def settle(self,seconds=.05):
        until=time.monotonic()+seconds
        while time.monotonic()<until:self.w.update();time.sleep(.005)
    def test_01_navigation_and_responsive_layout(self):
        a=self.a;self.w.geometry('1280x740');self.settle()
        self.assertTrue(a.sidebar.winfo_ismapped());self.assertEqual(a.tabs.cget('style'),'Workspace.TNotebook')
        self.assertTrue(a.header_controls.winfo_ismapped())
        self.assertTrue(a.language_box.winfo_ismapped())
        self.assertEqual(a.tabs.winfo_y(), 0)
        self.assertEqual(a.toolbar.pack_info()['in'], a.sidebar)
        self.assertLess(a.header_controls.winfo_rooty(), a.sidebar.winfo_rooty()+a.sidebar.winfo_height())
        self.assertGreaterEqual(a.header_controls.winfo_rootx(),a.sidebar.winfo_rootx())
        target=str(a.theme_page);a.navigation[target].invoke();self.settle()
        self.assertEqual(a.tabs.select(),target);self.assertEqual(a.navigation[target].cget('style'),'NavActive.TButton')
        self.w.geometry('1040x700');self.settle()
        self.assertFalse(a.sidebar.winfo_ismapped());self.assertEqual(a.tabs.cget('style'),'Compact.TNotebook');self.assertEqual(a.tabs.select(),target)
        self.w.geometry('1280x740');self.settle();self.assertTrue(a.sidebar.winfo_ismapped())
    def test_02_values_states_and_colors(self):
        v=tk.StringVar(master=self.w,value='未設定');b=ttk.Combobox(self.w,values=('未設定','ALL'),textvariable=v,state='readonly')
        b.set('ALL');self.assertEqual(v.get(),'ALL');self.assertEqual(b.get(),'ALL');self.assertEqual(str(b.cget('state')),'readonly');b.destroy()
        style=ttk.Style(self.w)
        self.assertEqual(style.lookup('TEntry','fieldbackground',('readonly',)),ui_theme.INPUT)
        self.assertEqual(ui_theme.color('#ae3932'),ui_theme.ERROR);self.assertEqual(ui_theme.color('#996000'),ui_theme.WARNING)
        self.assertEqual(ui_theme.color('#246747'),ui_theme.SUCCESS)
        self.assertEqual(ui_theme.adapt_options({'command':'unchanged','text':'#ffffff'})['text'],'#ffffff')
        self.assertEqual(style.lookup('TLabel','foreground'),ui_theme.TEXT)
        self.assertIn(setup_i18n.ui_font()[0],style.lookup('TLabel','font'))
    def test_03_fixed_headers_and_drafts(self):
        a=self.a;p=a.preferences;a.tabs.select(a.theme_page);self.settle()
        for column in range(4):
            self.assertLessEqual(abs(p.fixed_header.grid_bbox(column,0)[0]-p.content.grid_bbox(column,0)[0]),2)
        p.apply_button.configure(state='normal');self.settle(.6);self.assertEqual(a.draft_indicator.get(),'未保存の変更あり')
        p.apply_button.configure(state='disabled');self.settle(.6);self.assertEqual(a.draft_indicator.get(),'')
        a.busy=True;self.settle(.6);self.assertEqual(a.global_status.get(),'処理中…');a.busy=False
    def test_04_dialog_and_callback_integrity(self):
        from help_ui import open_help
        pop=open_help(self.a);self.w.update()
        self.assertEqual(pop.cget('background'),ui_theme.PANEL);pop.destroy()
        self.assertEqual(self.ini.read_bytes(),self.before)
        self.assertEqual(self.errors,[])

    def test_05_song_details_editability_and_bounds(self):
        from song_details import open_details
        folder=self.ini.parent.parent/'Songs/01 - DDR Test/Fixture';folder.mkdir(parents=True,exist_ok=True)
        sim=folder/'fixture.sm';sim.write_text('#TITLE:Fixture;#ARTIST:Artist;#BPMS:0=120;',encoding='utf-8')
        pop=open_details(self.a,dict(Dir=str(folder),SimPath=str(sim),Group=folder.parent.name,Title='Fixture',Artist='Artist',Genre='',Charts=[dict(Style='dance-single',Difficulty='easy',Meter='3')],Issues=[],DisplayBpm='120'))
        self.settle()
        def descendants(w):
            for child in w.winfo_children():yield child;yield from descendants(child)
        children=list(descendants(pop))
        box=next(w for w in children if isinstance(w,ttk.Combobox))
        save=next(w for w in children if isinstance(w,ttk.Button)and w.cget('text')=='保存')
        self.assertTrue(save.instate(['disabled']));box.set('Custom genre');self.settle();self.assertFalse(save.instate(['disabled']))
        for w in children:
            if w.winfo_ismapped():
                self.assertLessEqual(w.winfo_rootx()+w.winfo_width(),pop.winfo_rootx()+pop.winfo_width()+1)
                self.assertLessEqual(w.winfo_rooty()+w.winfo_height(),pop.winfo_rooty()+pop.winfo_height()+1)
        pop.destroy();self.assertEqual(self.ini.read_bytes(),self.before);self.assertEqual(self.errors,[])

if __name__=='__main__':unittest.main()
