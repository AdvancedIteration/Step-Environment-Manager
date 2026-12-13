"""Theme work targets, dynamic presets and material guards with isolated files."""
from pathlib import Path
import sys,tempfile,json,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]))
import theme_target as target,theme_profile,preset_store,archive_import,content_transaction as tx

class ThemeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.base=Path(self.tmp.name);self.root=self.base/'game';(self.root/'Program').mkdir(parents=True);(self.root/'Program/OutFox.exe').write_bytes(b'fixture');(self.root/'Save').mkdir();self.pref=self.root/'Save/Preferences.ini';self.pref.write_text('[Options]\nTheme=Alpha\nSongsPerPlay=3\nGimmickMode=0\nDefaultModifiers=\n')
        self.themes=self.root/'Appearance/Themes'
        for name in('Alpha','Beta'):
            area=self.themes/name;(area/'Manager').mkdir(parents=True);(area/'metrics.ini').write_text('[Global]\n')
            presets=[dict(id=code,name=code,description='Fixture',schema_version=1,theme=name,engines=['outfox'],native={'Theme':name,'SongsPerPlay':number},theme_values={'TimingMode':code})for code,number in(('standard','3'),('alternate','4'))]
            (area/'Manager/manager.json').write_text(json.dumps(dict(schema_version=1,id=name,presets=presets,default_preset='standard',settings_ui=dict(hide_native=['Theme'],options={'TimingMode':['standard','alternate','manual']}),assets=[dict(id='stages',name='Stages',scope='stages',path='*')])) )
        self.patches=[patch.object(target,'FILE',self.base/'targets.json'),patch('material_transaction.replace',side_effect=lambda p,d:Path(p).write_bytes(d)),patch.object(tx,'BACKUPS',self.base/'backups'),patch.object(tx,'stopped'),patch('managed_updates.record_paths')]
        for p in self.patches:p.start()
    def tearDown(self):
        for p in reversed(self.patches):p.stop()
        self.tmp.cleanup()
    def test_target_and_preset_persist_without_game_write(self):
        before=self.pref.read_bytes();target.save(self.root,'Beta','alternate');self.assertEqual(theme_profile.load(self.root)['id'],'Beta');self.assertEqual(preset_store.default(self.root)['id'],'alternate');self.assertEqual(self.pref.read_bytes(),before)
        target.save(self.root,'Alpha','standard');target.save(self.root,'Beta');self.assertEqual(preset_store.default(self.root)['id'],'alternate')
        with self.assertRaises(ValueError):target.save(self.root,'../Outside')
    def test_apply_activation_is_opt_in_and_restore_is_atomic(self):
        target.save(self.root,'Beta');before=self.pref.read_bytes();p=preset_store.prepare(self.root,'alternate');self.assertEqual(self.pref.read_bytes(),before)
        planned=Path(next(c['source']for c in p['changes']if c['path']==str(self.pref.resolve()))).read_text(encoding='utf-8-sig');self.assertIn('Theme=Alpha',planned.replace(' ',''))
        p=preset_store.prepare(self.root,'alternate',activate_theme=True);backup=tx.apply(p);self.assertEqual(preset_store.latest_backup(self.root),Path(backup));self.assertIn('Theme=Beta',self.pref.read_text(encoding='utf-8-sig').replace(' ',''));self.assertTrue((self.root/'Save/UserPrefs/Beta/TimingMode.cfg').exists());tx.restore(backup);self.assertEqual(self.pref.read_bytes(),before);self.assertFalse((self.root/'Save/UserPrefs/Beta/TimingMode.cfg').exists());self.assertIsNone(preset_store.latest_backup(self.root))
    def test_missing_noteskin_and_stages_are_guarded(self):
        target.save(self.root,'Beta')
        with patch('settings_catalog.noteskins',return_value=[]),self.assertRaises(ValueError):preset_store.prepare(self.root,'standard',dict(native={'NoteSkin':'MissingSkin'}))
        with self.assertRaises(ValueError):preset_store.prepare(self.root,'standard',dict(theme_values={'OptionRowGameplayBackground':'DanceStages'}))
        cfg=self.root/'Save/UserPrefs/Beta';cfg.mkdir(parents=True);(cfg/'OptionRowGameplayBackground.cfg').write_text('Off')
        missing=preset_store.prepare(self.root,'standard',dict(theme_values={'OptionRowGameplayBackground':'DanceStages'}),missing_only=True)
        self.assertFalse(any(c['path'].endswith('OptionRowGameplayBackground.cfg')for c in missing['changes']))
        (self.root/'DanceStages/Fixture').mkdir(parents=True);(self.root/'DanceStages/Fixture/default.lua').write_text('fixture')
        plan=preset_store.prepare(self.root,'standard',dict(theme_values={'OptionRowGameplayBackground':'DanceStages'}));self.assertTrue(plan['changes'])
    def test_staged_only_preserves_unselected_preset_values(self):
        target.save(self.root,'Beta');p=preset_store.prepare(self.root,'alternate',dict(native={},theme_values={'TimingMode':'manual'}),staged_only=True)
        self.assertEqual(len(p['changes']),1);self.assertTrue(p['changes'][0]['path'].endswith('Beta\\TimingMode.cfg'))
    def test_additional_theme_can_be_prepared_for_activation(self):
        extra=self.base/'shared';area=extra/'Themes/Gamma';(area/'Manager').mkdir(parents=True);(area/'metrics.ini').write_text('[Global]\n')
        data=json.loads((self.themes/'Beta/Manager/manager.json').read_text());data['id']='Gamma'
        for p in data['presets']:p['theme']='Gamma';p['native']['Theme']='Gamma'
        (area/'Manager/manager.json').write_text(json.dumps(data));self.pref.write_text(self.pref.read_text()+'AdditionalFolders='+str(extra)+'\n');target.save(self.root,'Gamma')
        self.assertEqual(theme_profile.load(self.root)['id'],'Gamma');p=preset_store.prepare(self.root,'alternate',activate_theme=True)
        source=next(c['source']for c in p['changes']if c['path']==str(self.pref.resolve()));self.assertIn('Theme=Gamma',Path(source).read_text(encoding='utf-8-sig').replace(' ',''))
    def test_ui_definitions_reject_invalid_choices_and_references(self):
        import copy
        data=theme_profile.load(self.root)
        for ui in ({'hide_native':['NoSuchRow']},{'hide_theme':['Missing']},{'options':{'Unknown':['x']}},{'options':{'TimingMode':[]}},{'options':{'TimingMode':['alternate']}},{'options':{'TimingMode':['standard','alternate']},'labels':{'TimingMode':{'standard':'same','alternate':'same'}}}):
            bad=copy.deepcopy(data);bad['settings_ui']=ui
            with self.assertRaises(ValueError):theme_profile.validate(bad,'Alpha')
    def test_apply_activation_question_and_fixed_header(self):
        from launch_setup import configure_tk_runtime
        configure_tk_runtime()
        import tkinter as tk
        from tkinter import ttk
        from types import SimpleNamespace
        import setup_i18n,setup_messages
        from preferences_ui import PreferencePage
        setup_i18n.install('ja');window=tk.Tk();window.withdraw();plans=[];app=SimpleNamespace(window=window,path=tk.StringVar(value=str(self.root)),busy=False,theme_settings=object(),work=lambda fn,cb:plans.append(fn()))
        page=ttk.Frame(window);page.pack();target.save(self.root,'Beta');app.preferences=PreferencePage(app,page);window.update();p=app.preferences
        self.assertFalse(p.rows['Theme']['editor'].winfo_manager());self.assertIsNot(p.fixed_header.master,p.canvas);self.assertEqual(len(p.fixed_header.winfo_children()),4)
        p.recommend()
        with patch.object(setup_messages,'askokcancel',return_value=False)as prompt:p.apply();self.assertEqual(prompt.call_count,1)
        self.assertFalse(any(c['path']==str(self.pref.resolve())for c in plans[-1]['changes']))
        with patch.object(setup_messages,'askokcancel',return_value=True):p.apply()
        self.assertTrue(any(c['path']==str(self.pref.resolve())for c in plans[-1]['changes']))
        target.save(self.root,'Alpha');p.reload();p.recommend()
        with patch.object(setup_messages,'askokcancel')as prompt:p.apply();prompt.assert_not_called()
        window.update();window.destroy()
    def test_preference_table_updates_after_preset_selection(self):
        from launch_setup import configure_tk_runtime
        configure_tk_runtime()
        import tkinter as tk
        from tkinter import ttk
        from types import SimpleNamespace
        from preferences_ui import PreferencePage
        import setup_i18n
        setup_i18n.install('ja');window=tk.Tk();window.withdraw();errors=[];window.report_callback_exception=lambda *a:errors.append(a)
        app=SimpleNamespace(window=window,path=tk.StringVar(value=str(self.root)),busy=False);page=ttk.Frame(window);page.pack();app.preferences=PreferencePage(app,page);target.save(self.root,'Beta');window.update();self.assertEqual(app.preferences.theme_rows['TimingMode']['rec'],'standard')
        target.save(self.root,'Beta','alternate');app.preferences.reload();self.assertEqual(app.preferences.rows['SongsPerPlay']['rec'],'4');self.assertEqual(app.preferences.theme_rows['TimingMode']['rec'],'alternate');self.assertFalse(app.preferences.theme_changes())
        preset_store.panel(app,page)
        def children(widget):
            for c in widget.winfo_children():yield c;yield from children(c)
        box=next(c for c in children(page)if isinstance(c,ttk.Combobox)and tuple(c.cget('values'))==('standard','alternate'))
        box.set('standard');box.event_generate('<<ComboboxSelected>>');window.update();self.assertEqual(app.preferences.rows['SongsPerPlay']['rec'],'3');self.assertEqual(app.preferences.theme_rows['TimingMode']['rec'],'standard')
        box.set('alternate');box.event_generate('<<ComboboxSelected>>');window.update();app.preferences.recommend();self.assertEqual(app.preferences.theme_changes()['TimingMode'],'alternate');window.update();window.destroy();self.assertFalse(errors,errors)

if __name__=='__main__':unittest.main(verbosity=2)
