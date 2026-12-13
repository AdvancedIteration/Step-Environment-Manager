"""December batch acceptance. All writes and controller identities are fixtures."""
import sys,os,json,tempfile,unittest,random,zipfile,hashlib
from pathlib import Path
from contextlib import ExitStack
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import simfile_equivalence as eq,user_simfiles as user,song_updates as updates
import library_backend as library,content_transaction as tx,managed_updates,managed_edits,games,storage_policy

SM='#TITLE:Test;\n#ARTIST:Artist;\n#MUSIC:test.ogg;\n#OFFSET:0;\n#BPMS:0=150;\n#NOTES:dance-single::Easy:3:0,0,0,0,0:\n1000\n0000\n0010\n0000\n;\n'
def put(path,raw):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw.encode('utf-8')if isinstance(raw,str)else raw);return path

class Timing(unittest.TestCase):
    def compare(self,a,b):return eq.compare_parsed(eq.parse(a),eq.parse(b))
    def test_bpm_numeric_redundancy(self):
        report=self.compare(SM,SM.replace('0=150','0=150.000,12=150.00'))
        self.assertEqual(report['end_delta_seconds'],0)
    def test_bpm_small_difference_and_delta(self):
        report=self.compare(SM,SM.replace('0=150','0=150.007'))
        self.assertGreater(report['end_delta_seconds'],0);self.assertTrue(report['corrections'])
    def test_bpm_every_interval(self):
        with self.assertRaises(ValueError):self.compare(SM,SM.replace('0=150','0=150,1=151'))
    def test_bpm_exact_boundary(self):
        self.compare(SM,SM.replace('0=150','0=150.999999'))
        with self.assertRaises(ValueError):self.compare(SM,SM.replace('0=150','0=149'))
    def test_note_resolution(self):
        low='1000\n0000\n0010\n0000';high='1000\n0000\n0000\n0000\n0010\n0000\n0000\n0000'
        self.compare(SM,SM.replace(low,high))
    def test_shifted_note_rejected(self):
        with self.assertRaises(ValueError):self.compare(SM,SM.replace('1000\n0000','0000\n1000'))
    def test_hold_length_rejected(self):
        a=SM.replace('1000','2000').replace('0010','3000')
        with self.assertRaises(ValueError):self.compare(a,a.replace('3000\n0000','0000\n3000'))
    def test_offset_and_pauses(self):
        self.compare(SM,SM.replace('#OFFSET:0;','#OFFSET:0.001;'))
        with self.assertRaises(ValueError):self.compare(SM,SM.replace('#OFFSET:0;','#OFFSET:0.00101;'))
        self.compare(SM,SM+'#STOPS:2=0;')
        with self.assertRaises(ValueError):self.compare(SM,SM+'#STOPS:2=0.1;')
        self.compare(SM+'#STOPS:1=0.5;',SM+'#FREEZES:1.0000001=0.5005;')
    def test_other_timing_not_silently_changed(self):
        for tag in ('WARPS','FAKES','SCROLLS','TIMESIGNATURES'):
            with self.assertRaises(ValueError):self.compare(SM,SM+'#'+tag+':1=2;')
    def test_converter_notes_identity(self):
        after=updates._sm_to_ssc(SM.encode()).decode();self.compare(SM,after)
        left=eq.parse(SM)[1][0]['NOTES'].strip();right=eq.parse(after)[1][0]['NOTES']
        self.assertEqual(left,right);self.assertEqual(hashlib.md5(left.encode()).digest(),hashlib.md5(right.encode()).digest())
    def test_legacy_sm_aliases_and_identical_attacks(self):
        original=SM.replace('::Easy:', '::Basic:')+'#FREEZES:1=0.5;#ATTACKS:TIME=0:LEN=1:MODS=drunk;'
        converted=updates._sm_to_ssc(original.encode()).decode()
        self.assertIn('#DIFFICULTY:Easy;',converted);self.assertIn('#STOPS:1=0.5;',converted);self.compare(original,converted)
        with self.assertRaises(ValueError):self.compare(original,converted.replace('MODS=drunk','MODS=dizzy'))
    def test_chart_timing_is_effective(self):
        a=updates._sm_to_ssc(SM.encode()).decode()
        b=a.replace('#STEPSTYPE:', '#BPMS:0=150.007;\n#STEPSTYPE:')
        self.compare(a,b)
        with self.assertRaises(ValueError):self.compare(a,b.replace('150.007','155'))

class Sources(unittest.TestCase):
    def test_feed_and_last_editor(self):
        html='<table><tr><td><a href="viewsimfile.php?simfileid=12">Song</a></td><td><a href="viewsimfilecategory.php?categoryid=34">Pack</a></td><td>1 day ago</td></tr></table>'
        self.assertEqual(user.parse_feed(html,100000)[0]['category'],34)
        html='<a href="user?userid=99">Other</a><table><tr><td>Last Updated By</td><td><a href="user?userid=15">Editor</a></td></tr></table>'
        self.assertEqual(user.updated_by(html),dict(id=15,name='Editor'))
        self.assertIsNone(user.updated_by('<a href="user?userid=99">Commenter</a>'))
    def test_ids_and_sampling(self):
        self.assertEqual(user.ids('12 https://zenius-i-vanisher.com/v5.2/user?userid=15 12','userid'),[12,15])
        with self.assertRaises(ValueError):user.ids('https://invalid.example/?userid=12','userid')
        rows=[dict(folder=''if i<4 else'installed')for i in range(5)]
        sampled=user.sample_indices(rows,100,random.Random(1));self.assertEqual(sampled,{0,1,2,3})
        self.assertEqual(user.sample_indices(rows,0),set())
    def test_expiry_not_extended_or_adopt_existing(self):
        state={'installs':{}};song=dict(id=12,folder=str(Path('temp').resolve()),source_kind='user',retention_days=7,existed=True,files={'x.sm':dict(installed='a')})
        user.installation_record(state,song,'game',100);self.assertFalse(state['installs'])
        song['existed']=False;user.installation_record(state,song,'game',100)
        record=next(iter(state['installs'].values()));expiry=record['expires']
        song['existed']=True;user.installation_record(state,song,'game',10000)
        self.assertEqual(next(iter(state['installs'].values()))['expires'],expiry)

class Isolated(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.base=Path(self.temp.name);self.root=self.base/'game'
        put(self.root/'Program/OutFox.exe',b'fixture');put(self.root/'Save/Preferences.ini','[Options]\nTheme=Example\n');(self.root/'Songs').mkdir();(self.root/'Courses').mkdir()
        self.stack=ExitStack()
        for obj,key,value in [(user,'LEDGER',self.base/'installs.json'),(updates,'HISTORY',self.base/'updates.json'),(tx,'BACKUPS',self.base/'content'),(library,'BACKUPS',self.base/'library'),(managed_updates,'STATE',self.base/'revisions.json'),(managed_edits,'FILE',self.base/'edits.json'),(storage_policy,'ROOT',self.base/'workspace'),(storage_policy,'_session',None)]:self.stack.enter_context(patch.object(obj,key,value))
        for obj in (tx,library):self.stack.enter_context(patch.object(obj,'stopped'))
        self.stack.enter_context(patch('song_cache_refresh.stopped'))
        self.stack.enter_context(patch('random_audio_manager.preview_supported',return_value=True))
        def preview_fixture(folder,settings):
            raw=b'RIFF-preview-fixture';put(Path(folder)/'preview.wav',raw);return hashlib.sha256(raw).hexdigest()
        self.stack.enter_context(patch('random_audio_manager.make_preview',side_effect=preview_fixture))
        self.stack.enter_context(patch.object(games,'registry',return_value={'games':[],'selected':None}))
    def tearDown(self):
        storage_policy.finish();self.stack.close();self.temp.cleanup()
    def test_user_favorites_filter_pack_or_last_editor(self):
        feed=''.join('<tr><td><a href="viewsimfile.php?simfileid='+str(n)+'">Song'+str(n)+'</a></td><td><a href="viewsimfilecategory.php?categoryid='+str(category)+'">Pack</a></td><td>1 day ago</td></tr>'for n,category in ((12,34),(13,35),(14,36)))
        feed=put(self.base/'feed.html','<table>'+feed+'</table>')
        yes=put(self.base/'yes.html','<table><tr><td>Last Updated By</td><td><a href="user?userid=15">Favorite</a></td></tr></table>')
        no=put(self.base/'no.html','<table><tr><td>Last Updated By</td><td><a href="user?userid=99">Other</a></td></tr></table>')
        class Fake:
            def check(self):pass
            def fetch(self,url):return (feed if url==user.FEED else yes if url.endswith('=13')else no),{}
        config=dict(user.DEFAULT,categories=[34],users=[15],favorites_only=True)
        self.assertEqual([r['id']for r in user.catalog(config,Fake())],[12,13])
    def test_user_metadata_resumes_with_stable_category_and_no_duplicates(self):
        import update_metadata as model,time,song_sources
        config=dict(user.DEFAULT);categories=user.scope(config);now=time.time()
        class Fake:
            user_sources=True
            def check(self):pass
            def latest(self):return dict(rows=[dict(id=12,category=categories[0]['id'],interval=(now-2000,now-1000)),dict(id=13,category=categories[0]['id'],interval=(now-30,now+10))])
            def category(self,_):return dict(songs=[dict(id=n,category=34,title='Song'+str(n),source_kind='user',group=config['group'])for n in (12,13)])
            def detail(self,n):return dict(observed=now,activity='',files=[dict(kind='SM',url='https://zenius-i-vanisher.com/'+str(n)+'.sm',head={'etag':'tag'+str(n),'last-modified':''},size='',age='1 day ago')])
            def snapshot(self,page,prior=None):return page
        with patch.object(model,'STATE',self.base/'checks.json'),patch.object(song_sources,'load_for',return_value=dict(categories=[],mode='user',user=config)):
            a=model.refresh(self.root,categories,Fake());b=model.refresh(self.root,categories,Fake())
            self.assertEqual([r['category']for r in a],[34,34]);self.assertEqual(len(b),2)
            scope=model.read(model.STATE,{})['scopes'][model.scope_key(self.root,categories)]
            self.assertEqual(len(scope['catalog']),2);self.assertFalse(model.has_pending(self.root))
    def test_registration_saved_resets_unavailable_physical_source(self):
        import register_devices as rd,session_launcher as launcher
        from setup_gui import SetupApp
        from types import SimpleNamespace
        class Value:
            def __init__(self,value):self.value=value
            def get(self):return self.value
            def set(self,value):self.value=value
        identity='USB\\VID_1234&PID_5678\\SERIAL';buttons=dict(zip(('MenuUp','MenuRight','MenuDown','MenuLeft','Start'),range(1,6)))
        master=put(self.base/'app/devices.json',json.dumps(dict(schema_version=1,controllers={'P1':identity},active_sides=['P1'],button_layouts={'P1':dict(controller=identity,buttons=buttons)})))
        launch=SimpleNamespace(config=Value('物理2P → 1P'),persist=Mock(),selected_label='物理2P → 1P')
        app=SimpleNamespace(invalidate_plan=Mock(),launch=launch,diagnose=Mock(),status=Value(''))
        with patch.object(rd,'CONFIG',master),patch.object(launcher,'HERE',master.parent),patch.dict(os.environ,{}):
            SetupApp.devices_registered(app)
            self.assertEqual(launch.config.get(),'物理1P → 1P');self.assertEqual(os.environ['B2L_DEVICE_CONFIG'],launch.config_path)
            self.assertEqual(json.loads(Path(launch.config_path).read_text())['controllers'],{'P1':identity});launch.persist.assert_called_once()
    def test_controller_portability_and_explicit_master(self):
        from launch_setup import portable_config
        import controller_config as cc,register_devices as rd
        master=self.base/'app/devices.json';master.parent.mkdir()
        self.assertEqual(portable_config('C:/old/app/devices.json',master.parent),str(master.resolve()))
        identity='USB\\VID_1234&PID_5678\\SERIAL';buttons=dict(zip(cc.BUTTON_ROLES,range(1,6)))
        candidates=[dict(instance_id=identity,interfaces=[dict(buttons=32)])]
        with patch.object(rd,'CONFIG',master),patch.object(rd,'discover',return_value={'candidates':candidates}),patch.object(rd.subprocess,'run',return_value=Mock(returncode=0,stdout='')),patch.dict(os.environ,{'B2L_DEVICE_CONFIG':str(self.base/'stale.json')}):
            rd.save_registration({'P1':identity},None,{'P1':dict(controller=identity,buttons=buttons)})
            self.assertEqual(cc.load_anchors(master),{'P1':identity})
            with patch.dict(os.environ,{'B2L_DEVICE_CONFIG':str(master)}):self.assertEqual(cc.load_button_layouts(),{1:buttons})
            self.assertIsNone(rd.save_registration({'P1':identity},rd.config_hash(),{'P1':dict(controller=identity,buttons=buttons)}))
    def test_random_sm_conversion_restore_and_guard(self):
        import random_audio_manager as ra
        rows=[]
        for i in (1,2):
            folder=self.root/'Songs/G'/str(i);sim=put(folder/'song.sm',SM if i==1 else SM.replace('0=150','0=150.007'));music=put(folder/'test.ogg',b'OggS'+bytes([i])*80)
            rows.append(dict(Dir=str(folder),SimPath=str(sim),MusicPath=str(music),Charts=[],Title='Test',Group='G',FolderName=str(i)))
        with patch.object(ra,'stopped'),patch.object(ra.courses,'scan',return_value=[]):
            p=ra.plan(self.root,*rows,'keep',[('*','alternate',1,1)],rows);self.assertEqual(p['converted_from'],Path(rows[0]['SimPath']))
            backup=ra.apply(p);self.assertFalse(Path(rows[0]['SimPath']).exists());self.assertTrue(p['sim'].exists());self.assertIn(b'#PREVIEW:Random/preview.wav;',p['sim'].read_bytes())
            ra.restore(self.root,backup);self.assertEqual(Path(rows[0]['SimPath']).read_text(),SM);self.assertFalse(p['sim'].exists())
    def test_random_configuration_survives_upstream_sm_update(self):
        import random_audio_manager as ra
        rows=[]
        for i in (1,2):
            folder=self.root/'Songs/G'/str(i);sim=put(folder/'song.sm',SM);music=put(folder/'test.ogg',b'OggS'+bytes([i])*80)
            rows.append(dict(Dir=str(folder),SimPath=str(sim),MusicPath=str(music),Charts=[],Title='Test',Group='G',FolderName=str(i)))
        with patch.object(ra,'stopped'),patch.object(ra.courses,'scan',return_value=[]):
            p=ra.plan(self.root,*rows,'keep',[('*','alternate',1,1)],rows);original_backup=ra.apply(p)
            remote=put(self.base/'remote/song.sm',SM+'#GENRE:Remote;');media=put(self.base/'remote/test.ogg',b'OggSnew_audio')
            class Fake:
                def check(self):pass
                def detail(self,_):return dict(files=[dict(kind='SM',url='chart'),dict(kind='OGG',url='audio')],dates=[])
                def fetch(self,url):
                    path=remote if url=='chart'else media
                    return path,dict(name='song.sm'if url=='chart'else'test.ogg',sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            update=updates.prepare(self.root,[dict(id=12,folder=rows[0]['Dir'],title='Test',group='G',mapping_explicit=True)],Fake())
            for index in range(len(update['conflicts'])):updates.resolve_conflict(update,index,'upstream')
            backup=updates.apply(update);folder=Path(rows[0]['Dir'])
            self.assertTrue(update['random_updates']);self.assertFalse((folder/'song.sm').exists())
            self.assertIn(b'#PREVIEW:Random/preview.wav;',(folder/'song.ssc').read_bytes())
            self.assertEqual((folder/'Random/original.ogg').read_bytes(),media.read_bytes())
            self.assertEqual((folder/'Random/selection.tsv').read_text(),'*\talternate\t1\t1\n')
            tx.restore(backup);ra.restore(self.root,original_backup);self.assertTrue((folder/'song.sm').exists())
    def test_missing_registration_diagnosis_is_actionable(self):
        import check_environment as diagnostic,directinput_inventory
        put(self.root/'Save/Keymaps.ini','[dance]\n')
        with patch.dict(os.environ,{'B2L_DEVICE_CONFIG':str(self.base/'missing.json'),'ProgramFiles':str(self.base/'no-drivers')}),patch.object(directinput_inventory,'inventory',return_value=[]):
            result=diagnostic.check(self.root,dict(keypad=True,card_reader=True))
        checks=result['checks'];registration=next(c for c in checks if c['name']=='機器の登録')
        self.assertIn('機器を登録',registration['detail']);self.assertEqual(registration['status'],'error')
        self.assertFalse(any(c['name']in('hidapi / HINATA','USB左右識別','ボタン配列の登録','補助ファイル devices.json')for c in checks))
    def test_user_new_install_and_undo(self):
        archive=self.base/'new.zip'
        with zipfile.ZipFile(archive,'w')as z:z.writestr('Song/test.sm',SM);z.writestr('Song/test.ogg',b'OggSfixture')
        class Fake:
            def check(self):pass
            def detail(self,_):return dict(files=[dict(kind='ZIP',url='fixture')],dates=[])
            def fetch(self,_):return archive,{}
        row=dict(id=12,category=34,title='Test',group='Users',folder='',source_kind='user',retention_days=7)
        p=updates.prepare(self.root,[row],Fake());backup=updates.apply(p)
        record=next(iter(user.ledger()['installs'].values()));self.assertTrue(record['expires']);self.assertEqual(library.snapshot_folder(record['folder']),record['files'])
        tx.restore(backup);self.assertFalse(user.ledger()['installs'])
    def test_expiration_quarantine_restore_and_no_score_changes(self):
        import material_transaction,group_layout
        folder=self.root/'Songs/Users/Test';put(folder/'x.sm',SM);put(folder/'test.ogg',b'OggSfixture');score=put(self.root/'Save/LocalProfiles/P/Stats.xml','<Stats/>')
        record=dict(root=str(self.root),folder=str(folder),id=12,installed=0,expires=1,files=library.snapshot_folder(folder));key=str(folder).casefold()
        put(user.LEDGER,json.dumps({'installs':{key:record}}))
        presentation=dict(folder=str(folder),status='既存曲',retention_days=99);user.decorate(presentation);self.assertEqual(presentation['retention_until'],1);self.assertIn('保管期限',presentation['status'])
        with patch.object(material_transaction,'stopped'),patch.object(group_layout,'related_roots',return_value=[self.root]):
            self.assertEqual(user.maintain(now=2)[0][0],'retired');self.assertFalse(folder.exists());self.assertEqual(score.read_text(),'<Stats/>')
            backup=Path(user.ledger()['installs'][key]['backup']);library.restore(backup);user.maintain(now=3)
            self.assertTrue(folder.exists());self.assertIsNone(user.ledger()['installs'][key]['expires'])
    def test_expiration_retains_edits_and_courses(self):
        import material_transaction,group_layout
        folder=self.root/'Songs/Users/Test';put(folder/'x.sm',SM);key=str(folder).casefold()
        record=dict(root=str(self.root),folder=str(folder),id=12,installed=0,expires=1,files=library.snapshot_folder(folder));put(user.LEDGER,json.dumps({'installs':{key:record}}))
        with patch.object(material_transaction,'stopped'),patch.object(group_layout,'related_roots',return_value=[self.root]):
            put(folder/'edited.txt','custom');self.assertEqual(user.maintain(now=2)[0][0],'kept');(folder/'edited.txt').unlink()
            put(self.root/'Courses/G/test.crs','#SONG:Users/Test:Easy;');self.assertEqual(user.maintain(now=2)[0][0],'kept');self.assertTrue(folder.exists())
    def test_expiration_delete_only_owned_backup_after_30_days(self):
        import material_transaction,group_layout
        folder=self.root/'Songs/Users/Test';put(folder/'x.sm',SM);key=str(folder).casefold()
        record=dict(root=str(self.root),folder=str(folder),id=12,installed=0,expires=1,files=library.snapshot_folder(folder));put(user.LEDGER,json.dumps({'installs':{key:record}}))
        with patch.object(material_transaction,'stopped'),patch.object(group_layout,'related_roots',return_value=[self.root]):
            user.maintain(now=2);backup=Path(user.ledger()['installs'][key]['backup'])
            user.maintain(now=3);self.assertTrue(backup.exists())
            self.assertEqual(user.maintain(now=31*86400)[0][0],'deleted');self.assertFalse(backup.exists())
    def test_group_relocation_updates_saved_mapping_cache_and_score(self):
        import group_layout as gl
        folder=self.root/'Songs/DDR SOLO/Yellow Candy';put(folder/'x.sm',SM)
        target=self.root/'Songs/03.10 - DDR Solo 2000/Fuchinkan Candy'
        before='<Stats><GeneralData><LastSong>songs/DDR SOLO/Yellow Candy</LastSong></GeneralData><SongScores><Song Dir="Songs/DDR SOLO/Yellow Candy/"><Steps Difficulty="Easy"/></Song></SongScores></Stats>'
        score=put(self.root/'Save/LocalProfiles/P/Stats.xml',before)
        meta=self.base/'song-update-checks.json';put(meta,json.dumps({'observations':{'12|'+str(folder).casefold():{'folder':str(folder)}}}))
        put(self.base/'song-update-history.json',json.dumps({'manual_mappings':{'root|34|12':{'folder':str(folder)}}}))
        with patch.object(gl,'HERE',self.base),patch.object(gl,'BACKUPS',self.base/'groups'),patch.object(gl,'related_roots',return_value=[self.root]),patch.object(gl,'stopped'):
            p=gl.plan(self.root,[],song_moves=[dict(source=str(folder),target=str(target))]);backup=gl.apply(p)
            self.assertTrue(target.exists());self.assertIn('Songs/03.10 - DDR Solo 2000/Fuchinkan Candy/',score.read_text());self.assertIn('<LastSong>Songs/03.10 - DDR Solo 2000/Fuchinkan Candy</LastSong>',score.read_text())
            self.assertIn(str(target).casefold(),next(iter(json.loads(meta.read_text())['observations'])))
            gl.restore(backup);self.assertTrue(folder.exists());self.assertEqual(score.read_text(),before)

if __name__=='__main__':unittest.main()
