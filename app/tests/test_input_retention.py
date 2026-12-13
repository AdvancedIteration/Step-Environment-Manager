import sys,json,tempfile,unittest,os,time
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]))
import controller_profiles as cp,storage_policy as storage,content_transaction as tx,course_references as courses

class Changes(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.base=Path(self.tmp.name);self.root=self.base/'game'
        (self.root/'Program').mkdir(parents=True);(self.root/'Program/OutFox.exe').write_bytes(b'fixture');(self.root/'Save').mkdir();(self.root/'Save/Preferences.ini').write_text('[Options]\nTheme=Example\n');(self.root/'Songs').mkdir();(self.root/'Courses').mkdir()
        self.patches=[patch.object(cp,'FILE',self.base/'profiles.json'),patch.object(storage,'ROOT',self.base/'sessions'),patch.object(storage,'_session',None),patch.object(tx,'BACKUPS',self.base/'backups/content'),patch.object(tx,'stopped')]
        for p in self.patches:p.start()
    def tearDown(self):
        storage.finish()
        for p in reversed(self.patches):p.stop()
        self.tmp.cleanup()
    def test_old_difficulty_and_search(self):
        song=dict(Dir='a',SimPath='a.sm',Group='DDR',FolderName='AFRONOVA PRIMEVAL',Title='AFRONOVA PRIMEVAL',Charts=[dict(HasSteps=True,Style='dance-single',Difficulty='Medium',Meter=8)])
        catalog=courses.Catalog([song]);matches,eligible=courses.search(catalog,'afronova primeval','TRICK','dance-single')
        self.assertEqual((len(matches),len(eligible)),(1,1));self.assertEqual(courses.reference_query('DDR/AFRONOVA PRIMEVAL'),'AFRONOVA PRIMEVAL')
        self.assertEqual(len(courses.search(catalog,'AFRONOVA-PRIMEVAL','TRICK','dance-single')[1]),1)
        self.assertEqual(len(courses.search(catalog,'AFRONOVA','Challenge','dance-single')[0]),1);self.assertFalse(courses.search(catalog,'AFRONOVA','Challenge','dance-single')[1])
    def test_plain_panel_swap_without_vjoy(self):
        keymap=self.root/'Save/Keymaps.ini';keymap.write_text('[dance]\n1_Left=Joy1_Button 1:Key_a\n2_Left=Joy2_Button 4\n1_Start=Key_enter\n')
        profile=dict(kind='pad',input='directinput',auto_check=True,features=dict(keypad=False,card_reader=False),bindings={'P1':dict(identity=r'USB\VID_A&PID_B\one',joy=1),'P2':dict(identity=r'USB\VID_A&PID_B\two',joy=2)},synchronized=False)
        cp.FILE.write_text(json.dumps(dict(schema_version=1,games={str(self.root.resolve()):profile})))
        devices=[dict(path='one',joy=2,buttons=4),dict(path='two',joy=1,buttons=4)]
        with patch.object(cp,'inventory',return_value=devices),patch.object(cp,'ancestor_ids',side_effect=lambda p:[profile['bindings']['P1'if p=='one'else'P2']['identity']]):
            p=cp.plan(self.root);self.assertTrue(p['review']);cp.apply(p)
            self.assertIn('1_Left=Joy2_Button 1:Key_a',keymap.read_text());self.assertIn('2_Left=Joy1_Button 4',keymap.read_text());self.assertIn('1_Start=Key_enter',keymap.read_text());self.assertFalse(cp.plan(self.root)['changed'])
        with patch.object(cp,'inventory',return_value=[]),self.assertRaises(ValueError):cp.plan(self.root)
    def test_success_removes_only_own_downloads(self):
        original=self.base/'original.zip';original.write_bytes(b'keep')
        current=storage.session();(storage.cache()/'download').write_bytes(b'cache');(storage.workspace('ziv-')/'unpacked').write_bytes(b'temp')
        storage.finish();self.assertFalse(current.exists());self.assertEqual(original.read_bytes(),b'keep')
    def test_optional_helper_start_flags(self):
        import session_launcher as launcher,settings_audit,check_environment,sync_joy_numbers,plan_initial_setup,managed_updates
        manager=self.base/'manager';manager.mkdir();config=self.base/'devices.json';config.write_text('{}')
        with ExitStack()as stack:
            for obj,name,value in((launcher,'HERE',manager),(launcher,'inventory',lambda:[]),(launcher,'retire_previous',lambda v:v),(launcher.engine_bridge,'validate_exclusive_target',lambda *a:None),(launcher,'engine_version',lambda r:'0.4.19'),(launcher.engine_bridge,'inspect',lambda r:dict(ready_for_hardware_preflight=True,foundation_supported=True)),(launcher,'sync_saves_if_requested',lambda p:None),(launcher,'start_audio_worker',lambda *a:None),(managed_updates,'prepare_launch',lambda r:None),(settings_audit,'begin',lambda *a:str(manager/'audit'))):stack.enter_context(patch.object(obj,name,value))
            sync=stack.enter_context(patch.object(sync_joy_numbers,'plan_sync',return_value=dict(updated='fixture',roles={},review_changed_keymap=False)))
            stack.enter_context(patch.object(plan_initial_setup,'create_plan',return_value=dict(changes=[],blocked=[])))
            checked=stack.enter_context(patch.object(check_environment,'check',return_value=dict(summary=dict(error=0))))
            launches=[]
            def child(command,**kwargs):
                launches.append(kwargs['env']);ready=Path(command[command.index('-ReadyFile')+1]);ready.write_text(json.dumps(dict(state='ready',game=None)))
                return type('Process',(),dict(pid=9999,poll=lambda self:None))()
            stack.enter_context(patch.object(launcher.subprocess,'Popen',side_effect=child))
            for keypad,card in((True,False),(False,True)):
                cp.FILE.write_text(json.dumps(dict(schema_version=1,games={str(self.root.resolve()):dict(auto_check=False,input='directinput',features=dict(keypad=keypad,card_reader=card))})))
                launcher.start(dict(root=str(self.root),b2l=True,config=str(config)))
                self.assertEqual(launches[-1]['MANAGER_USE_KEYPAD'],'1'if keypad else'0');self.assertEqual(launches[-1]['MANAGER_USE_CARD'],'1'if card else'0')
                self.assertEqual(checked.call_args.kwargs['features'],dict(keypad=keypad,card_reader=card))
            self.assertEqual(sync.call_count,1)
    def test_failure_seven_days_and_active_protection(self):
        current=storage.session();(storage.cache()/'download').write_bytes(b'cache');storage.failed('fixture');storage.finish();self.assertTrue(current.exists())
        marker=current/'session.json';record=json.loads(marker.read_text());record['started']=record['closed']=time.time()-8*storage.DAY;marker.write_text(json.dumps(record))
        active=storage.ROOT/'active';active.mkdir();(active/'session.json').write_text(json.dumps(dict(pid=os.getpid(),started=time.time()-8*storage.DAY)))
        storage.maintenance();self.assertFalse(current.exists());self.assertTrue(active.exists())
    def test_crash_cache_starts_retention_when_detected(self):
        storage.ROOT.mkdir();crash=storage.ROOT/'crash';crash.mkdir();(crash/'session.json').write_text(json.dumps(dict(pid=0,started=time.time()-20*storage.DAY)))
        storage.maintenance();self.assertTrue(crash.exists());self.assertLess(time.time()-json.loads((crash/'session.json').read_text())['closed'],5)
    def test_backup_generation_and_revalidation(self):
        for i in range(5):
            folder=self.base/'backups/content'/str(i);folder.mkdir(parents=True);(folder/'plan.json').write_text(json.dumps(dict(root=str(self.root),description='fixture')));(folder/'complete').touch();os.utime(folder,(time.time()-(40+i)*storage.DAY,)*2)
        incomplete=self.base/'backups/content/incomplete';incomplete.mkdir();(incomplete/'plan.json').write_text('{}')
        rows=storage.candidates(self.base);eligible=[r for r in rows if not r['protected']];self.assertEqual(len(eligible),2)
        target=Path(eligible[0]['path'])/'plan.json';target.write_text(target.read_text()+' ')
        with self.assertRaises(ValueError):storage.cleanup(eligible,self.base)
        eligible=[r for r in storage.candidates(self.base)if not r['protected']]
        storage.cleanup(eligible,self.base);self.assertTrue(incomplete.exists());self.assertEqual(len(storage.candidates(self.base)),4)

if __name__=='__main__':unittest.main(verbosity=2)
