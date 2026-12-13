"""Run real Tk widgets with isolated Save and mocked external operations."""
import time
from unittest.mock import patch
import test_ui_starlight as fixture


class PublicUI(fixture.StarlightUI):
    def test_09_saved_b2l_expansion_stays_below_toggle(self):
        from types import SimpleNamespace
        from pathlib import Path
        import tempfile
        import launch_ui
        for enabled in (False,True):
            for sharing in (False,True):
                pop=fixture.tk.Toplevel(self.w);pop.geometry('1000x700')
                pane=fixture.ttk.Frame(pop);pane.pack(fill='both',expand=True)
                app=SimpleNamespace(window=pop,path=self.a.path,busy=False)
                record={'games':[dict(id='fixture',root=self.a.path.get(),label='Fixture',launch=dict(b2l=enabled,sync_ids=['fixture']if sharing else[]))]}
                with tempfile.TemporaryDirectory() as folder,patch('launch_ui.registry',return_value=record),patch('session_launcher.HERE',Path(folder)),patch('controller_profiles.load',return_value=None),patch.object(launch_ui.LaunchPage,'refresh_readiness'):
                    view=launch_ui.LaunchPage(app,pane);self.settle()
                    def check():
                        order=view.content.pack_slaves()
                        if enabled:
                            self.assertEqual(order.index(view.b2l_details),order.index(view.b2l_toggle)+1)
                            self.assertGreaterEqual(view.b2l_details.winfo_y(),view.b2l_toggle.winfo_y()+view.b2l_toggle.winfo_height())
                        else:self.assertFalse(view.b2l_details.winfo_manager())
                        if sharing:self.assertEqual(order.index(view.savesbox),order.index(view.share_toggle)+1)
                        else:self.assertFalse(view.savesbox.winfo_manager())
                    check()
                    view.load_target();self.settle();check()
                    view.b2l.set(not enabled);view.toggle_details()
                    view.b2l.set(enabled);view.toggle_details();self.settle();check()
                    with patch('controller_profiles.load',return_value={'features':{'keypad':False,'card_reader':False}}):
                        view.load_target();self.settle()
                        self.assertFalse(view.b2l_toggle.winfo_manager())
                        self.assertFalse(view.b2l_details.winfo_manager())
                    view.load_target();self.settle();check()
                pop.destroy()
        self.assertEqual(self.errors,[])

    def test_08_link_fonts_legends_and_expanded_prose(self):
        from tkinter.font import Font
        from setup_i18n import language,translate
        from release_info import SUPPORT_URL,REPOSITORY_URL,strings
        from launch_ui import sentence_lines
        self.w.geometry('1280x740');self.settle()
        a=self.a
        for link in (a.release_version,a.release_support):
            link.event_generate('<Enter>');self.settle()
            self.assertTrue(Font(root=self.w,font=link.cget('font')).actual('underline'))
            self.assertEqual(int(link.cget('underline')),-1)
            link.event_generate('<Leave>');self.settle()
            self.assertFalse(Font(root=self.w,font=link.cget('font')).actual('underline'))
        def descendants(w):
            for child in w.winfo_children():yield child;yield from descendants(child)
        squares=[w for w in descendants(a.preferences.legend) if isinstance(w,fixture.ttk.Label) and w.cget('text')=='■']
        self.assertEqual([str(w.cget('foreground')) for w in squares],[fixture.ui_theme.SUCCESS,fixture.ui_theme.WARNING,fixture.ui_theme.ACCENT])
        popup=fixture.tk.Toplevel(self.w);popup.geometry('420x180')
        legend=fixture.ui_theme.color_legend(popup,[(fixture.ui_theme.WARNING,'要確認・変換候補'),(fixture.ui_theme.ACCENT,'手動設定あり')],prefix='ゲーム内表示名の空欄：登録名と同じ')
        legend.pack(fill='x');self.settle()
        for item in legend.winfo_children():
            self.assertLessEqual(item.winfo_x()+item.winfo_width(),legend.winfo_width())
            self.assertLessEqual(item.winfo_y()+item.winfo_height(),legend.winfo_height())
        popup.destroy()
        launch=a.launch;a.tabs.select(a.launch_page if hasattr(a,'launch_page') else launch.content.master.master.master)
        launch.b2l.set(True);launch.sharing.set(True);launch.toggle_details();self.settle()
        for parent in (launch.b2l_details,launch.savesbox):
            text=[w.tk.call(w._w,'cget','-text') for w in parent.winfo_children() if isinstance(w,fixture.ttk.Label) and '\n' in str(w.tk.call(w._w,'cget','-text'))]
            self.assertTrue(text)
        self.assertEqual(sentence_lines('First sentence. Version 0.4.19 stays intact.'),'First sentence.\nVersion 0.4.19 stays intact.')
        if language()=='ja':
            r=a.skillattack.roster
            texts=[str(w.cget('text')) for w in descendants(r.legend) if isinstance(w,fixture.ttk.Label)]
            self.assertNotIn('橙', ''.join(texts));self.assertNotIn('行にカーソル', ''.join(texts))
        self.assertEqual(self.errors,[])

    def test_06_identity_and_help(self):
        from help_ui import open_help
        import release_info
        self.w.geometry('1280x740');self.settle()
        a=self.a
        self.assertTrue(a.release_panel.winfo_ismapped())
        self.assertGreater(a.release_panel.winfo_y(),a.header_controls.winfo_y())
        self.assertLessEqual(a.release_panel.winfo_y()+a.release_panel.winfo_height(),a.sidebar.winfo_height())
        with patch('webbrowser.open') as browser:
            a.release_version.event_generate('<Return>');self.settle()
            # Bindings are also directly callable by a real pointer click; no browser is opened in tests.
            a.release_version.event_generate('<Button-1>');self.settle()
            self.assertEqual(browser.call_args.args[0],release_info.REPOSITORY_URL)
            a.release_support.event_generate('<Button-1>');self.settle()
            self.assertEqual(browser.call_args.args[0],release_info.SUPPORT_URL)
        pop=open_help(a);self.settle()
        children=[]
        def collect(w):
            for child in w.winfo_children():children.append(child);collect(child)
        collect(pop)
        button=next(w for w in children if isinstance(w,fixture.ttk.Button) and w.cget('text')==release_info.strings()['check'])
        with patch('release_info.latest',return_value={'state':'current'}):
            button.invoke();self.settle(.3)
            self.assertFalse(button.instate(['disabled']))
        pop.destroy();self.settle()
        self.assertEqual(self.errors,[])

    def test_07_tooltip_preserves_hover_and_focus(self):
        from setup_messages import tooltip
        import ctypes
        from ctypes import wintypes
        user=ctypes.WinDLL('user32');user.GetForegroundWindow.restype=wintypes.HWND
        pop=fixture.tk.Toplevel(self.w);pop.geometry('400x200+350+200')
        box=fixture.ttk.Entry(pop);box.pack()
        button=fixture.ttk.Button(pop,text='Hover fixture',style='Accent.TButton');button.pack(pady=25)
        tooltip(button,'Tooltip fixture')
        pop.lift();box.focus_force();self.settle()
        point=(button.winfo_rootx()+30,button.winfo_rooty()+10)
        # Inject pointer geometry because the unattended Windows desktop may
        # reject SetCursorPos. Tooltip mapping and activation are real Tk/Win32.
        with patch.object(button,'winfo_pointerxy',side_effect=lambda:point):
            button.event_generate('<Enter>');self.settle(.25)
            foreground=user.GetForegroundWindow()
            self.assertTrue(button.instate(['active']))
            self.settle(.6)
            self.assertTrue(button.instate(['active']))
            self.assertEqual(user.GetForegroundWindow(),foreground)
            self.assertEqual(pop.focus_get(),box)
            tips=[w for w in button.winfo_children() if isinstance(w,fixture.tk.Toplevel)]
            self.assertTrue(tips)
            point=(0,0)
            button.event_generate('<Leave>');self.settle(.2)
            self.assertFalse(button.instate(['active']))
        pop.destroy();self.settle()
        self.assertEqual(self.errors,[])


if __name__=='__main__':fixture.unittest.main()
