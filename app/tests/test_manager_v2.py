"""Isolated acceptance fixtures. Never edit installed profiles or song files."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import io,json,tempfile,unittest,zipfile,hashlib,itertools,gzip
from unittest.mock import patch
import games,archive_import,content_transaction as tx,song_updates as updates,song_sources,managed_updates as cache,managed_edits
from ziv_client import parse_category,parse_detail,Client

SM='#TITLE:Test;\n#ARTIST:Artist;\n#MUSIC:test.ogg;\n#BPMS:0=120;\n#NOTES:dance-single::Easy:3:0,0,0,0,0:\n1000\n0000\n0000\n0000\n;\n'
def write(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data.encode() if isinstance(data,str) else data);return path
def engine(folder,name='OutFox.exe'):
    write(folder/'Program'/name,b'fixture');write(folder/'Save/Preferences.ini','[Options]\nTheme=DDR A3 - Advanced Iteration\nFastLoad=1\nFastLoadAdditionalSongs=1\nMaxHighScoresPerListForPlayer=3\nMaxHighScoresPerListForMachine=10\n')
    (folder/'Songs').mkdir();(folder/'Courses').mkdir();return folder
def stats(score=100,count=1,fmt=False,course=False):
    st="ChartType='dance_single' Difficulty='Easy' StepsType='StepsType_Dance_Single' MD5Hash='x'" if fmt else "StepsType='dance-single' Difficulty='Easy'"
    return f"<Stats><GeneralData><Guid>same-guid</Guid><DisplayName>Fixture</DisplayName><TotalSessions>{count}</TotalSessions></GeneralData><SongScores><Song Dir='Songs/01 - DDR Test/Test/'><Steps {st}><HighScoreList><NumTimesPlayed>{count}</NumTimesPlayed><HighScore><Name>AAA</Name><Grade>Tier01</Grade><Score>{score}</Score><PercentDP>0.9</PercentDP><DateTime>2026-11-30 12:00:00</DateTime></HighScore></HighScoreList></Steps></Song></SongScores></Stats>"

class Isolated(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='manager-v2-');self.base=Path(self.temp.name);self.reg=self.base/'games.json'
        self.old=games.REGISTRY
        self.regpatch=patch.object(games,'registry',lambda path=None:json.loads(self.reg.read_text()) if self.reg.exists() else {'schema_version':1,'games':[],'selected':None,'sync_groups':[]});self.regpatch.start()
        self.patches=[patch.object(cache,'registry',lambda:games.registry()),patch.object(cache,'STATE',self.base/'revisions.json'),patch.object(managed_edits,'FILE',self.base/'edits.json'),patch.object(updates,'HISTORY',self.base/'history.json'),patch.object(tx,'BACKUPS',self.base/'backups')]
        for p in self.patches:p.start()
        self.root=engine(self.base/'game')
    def tearDown(self):
        for p in reversed(self.patches):p.stop()
        self.regpatch.stop();self.temp.cleanup()
    def register(self,roots):
        write(self.reg,json.dumps({'schema_version':1,'games':[dict(games.describe(r),id=str(i)) for i,r in enumerate(roots)],'selected':'0','sync_groups':[]}))
    def test_mount_realpath(self):
        extra=self.base/'shared';extra.mkdir();p=self.root/'Save/Preferences.ini';p.write_text(p.read_text()+'AdditionalSongFolders='+str(extra)+'\n');self.assertIn(extra,games.mounts(self.root,'Songs'))
    def test_theme_owned_definition(self):
        import theme_profile,preset_store
        self.assertIsNone(theme_profile.load(self.root))
        self.assertEqual(preset_store.presets(self.root),[])
        theme=games.game_path(self.root,'Appearance/Themes/DDR A3 - Advanced Iteration')
        data=dict(schema_version=1,id='fixture',default_preset='test',presets=[dict(schema_version=1,id='test',name='Fixture',description='Fixture only',theme='DDR A3 - Advanced Iteration',engines=['outfox'],native={'FastLoad':'1'},theme_values={'OptionSet':'ALL'})],assets=[dict(id='art',name='Art',scope='theme',path='Graphics/banner.png',kind='file')])
        definition=write(theme/'Manager/manager.json',json.dumps(data))
        write(theme/'Graphics/banner.png',b'fixture')
        before=(self.root/'Save/Preferences.ini').read_bytes()
        self.assertEqual(preset_store.default(self.root)['id'],'test')
        self.assertEqual(theme_profile.default_mode(self.root),'テーマ素材の確認')
        self.assertEqual(len(theme_profile.inspect(self.root)['theme:art']['entries']),1)
        p=preset_store.prepare(self.root,'test');self.assertTrue(p['changes'])
        self.assertEqual(before,(self.root/'Save/Preferences.ini').read_bytes())
        self.assertFalse((self.root/'Save/UserPrefs/DDR A3 - Advanced Iteration/OptionSet.cfg').exists())
        data['assets'][0]['path']='../outside';definition.write_text(json.dumps(data))
        with self.assertRaises(ValueError):theme_profile.load(self.root)
        data['assets'][0]['path']='Graphics/banner.png';data['presets'][0]['theme']='Another Theme';definition.write_text(json.dumps(data))
        with self.assertRaises(ValueError):theme_profile.load(self.root)
        definition.write_text('{broken')
        self.assertEqual(theme_profile.default_mode(self.root),'素材の存在確認')
    def test_new_song_configured_destination(self):
        shared=self.base/'shared';write(shared/'G/Existing/test.sm',SM)
        pref=self.root/'Save/Preferences.ini';pref.write_text(pref.read_text()+'AdditionalSongFolders='+str(shared)+'\n')
        self.assertEqual(updates.destination_roots(self.root)[0],shared)
        archive=self.base/'new.zip'
        with zipfile.ZipFile(archive,'w')as z:z.writestr('New/test.sm',SM);z.writestr('New/test.ogg',b'fixture audio')
        class Fake:
            def check(s):pass
            def detail(s,i):return {'dates':[],'files':[{'kind':'ZIP','url':'zip'}]}
            def fetch(s,url):return archive,{}
        row=dict(id=9,title='New',group='G',folder='')
        p=updates.prepare(self.root,[row],Fake());self.assertTrue(all(Path(c['path']).is_relative_to(shared)for c in p['changes']))
        row['destination_base']=str(self.root/'Songs');p=updates.prepare(self.root,[row],Fake());self.assertTrue(all(Path(c['path']).is_relative_to(self.root/'Songs')for c in p['changes']))
        row['destination_base']=str(self.base/'unmounted')
        with self.assertRaises(ValueError):updates.prepare(self.root,[row],Fake())

        # A different series number must reuse the existing group in the other library.
        local_group=self.root/'Songs/09 - DDR SuperNOVA'
        local_group.mkdir()
        row=dict(id=9,title='New',group='13 - DDR SuperNOVA')
        prepared=updates.prepare(self.root,[row],Fake())
        self.assertEqual(Path(prepared['songs'][0]['folder']),local_group/'New')

        # The explicitly configured folder wins when the same series is in both libraries.
        shared_group=shared/'08 - DDR SuperNOVA'
        shared_group.mkdir()
        with self.assertRaisesRegex(ValueError,'追加先グループが複数'):
            updates.prepare(self.root,[row],Fake())
        category=dict(id=1,group=row['group'],destination_roots={str(self.root.resolve()).casefold():str(shared)})
        fake=Fake()
        fake.category=lambda _:dict(songs=[row])
        scanned=updates.scan(self.root,[category],fake)
        self.assertFalse(scanned[0]['folder'])
        self.assertEqual(scanned[0]['destination_base'],str(shared))
        planned=updates.prepare(self.root,scanned,fake)
        self.assertEqual(Path(planned['songs'][0]['folder']),shared_group/'New')
        import update_metadata
        with patch.object(update_metadata,'STATE',self.base/'checks.json'):
            update_metadata.change_exclusions(self.root,scanned,True)
            with patch.object(fake,'detail',side_effect=AssertionError('Excluded song was requested')):
                with self.assertRaisesRegex(ValueError,update_metadata.EXCLUDED):updates.prepare(self.root,scanned,fake)
            with self.assertRaisesRegex(ValueError,update_metadata.EXCLUDED):updates.finalize(planned)
    def test_cancel_sharing_during_conversion(self):
        import threading,subprocess,save_group
        other=engine(self.base/'other','StepMania.exe')
        for r in (self.root,other):write(r/'Save/LocalProfiles/00000000/Stats.xml',stats())
        before=[save_group.file_map(r)for r in (self.root,other)];flag=threading.Event()
        class Process:
            terminated=False
            def communicate(s,timeout=None):
                if timeout is not None:flag.set();raise subprocess.TimeoutExpired('fixture',timeout)
                return b'',b''
            def terminate(s):s.terminated=True
        process=Process()
        with patch.object(save_group,'stopped'),patch.object(save_group.subprocess,'Popen',return_value=process),self.assertRaises(InterruptedError):save_group.plan([self.root,other],cancel=flag)
        self.assertTrue(process.terminated);self.assertEqual(before,[save_group.file_map(r)for r in (self.root,other)])
    def test_all_engine_paths(self):
        for name in ('OutFox.exe','ITGmania.exe','StepMania.exe'):
            p=engine(self.base/name,name);d=games.describe(p);self.assertEqual(Path(d['exe']).name,name);self.assertEqual(games.game_path(p,'Save/Preferences.ini'),p/'Save/Preferences.ini')
    def test_zip_attacks(self):
        for name in ('../escape','C:/escape','/absolute','CON.txt','folder/../escape'):
            b=io.BytesIO()
            with zipfile.ZipFile(b,'w') as z:z.writestr(name,'x')
            with zipfile.ZipFile(b) as z,self.assertRaises(ValueError):archive_import.safe_entries(z)
    def test_archive_nested_and_undo(self):
        z=self.base/'movie.zip'
        with zipfile.ZipFile(z,'w') as f:f.writestr('top/deep/test.avi',b'RIFF'+bytes(4)+b'AVI '+bytes(20))
        p=archive_import.prepare(self.root,z,'selection');self.assertEqual(len(p['changes']),1);b=tx.apply(p);target=Path(p['changes'][0]['path']);self.assertTrue(target.exists());tx.restore(b);self.assertFalse(target.exists())
        with zipfile.ZipFile(z,'w') as f:f.writestr('bad.avi',b'not a movie')
        with self.assertRaises(ValueError):archive_import.prepare(self.root,z,'selection')
    def test_sch_excludes_legacy(self):
        z=self.base/'skins.zip'
        with zipfile.ZipFile(z,'w') as f:f.writestr('repo/--Legacy/NoteSkins/dance/SCH-A/metrics.ini','old');f.writestr('repo/NoteSkins/dance/SCH-A/metrics.ini','new')
        with patch('material_local.rules',return_value={}):p=archive_import.prepare(self.root,z,'sch')
        self.assertEqual(len(p['changes']),1);self.assertEqual(Path(p['changes'][0]['source']).read_text(),'new')
    def test_change_revalidation(self):
        a=write(self.base/'source','new');b=write(self.root/'Songs/a','old');p=tx.plan([(a,b)],[self.root/'Songs']);b.write_text('edited')
        with self.assertRaises(ValueError):tx.apply(p)
        self.assertEqual(b.read_text(),'edited')
    def test_atomic_rollback(self):
        a=write(self.base/'a','new');x=write(self.root/'Songs/x','old');y=write(self.root/'Songs/y','old');p=tx.plan([(a,x),(a,y)],[self.root/'Songs']);real=tx.copy_atomic;calls=[]
        def copy(s,t):
            calls.append(str(t))
            if Path(t)==y:raise OSError('fixture failure')
            real(s,t)
        with patch.object(tx,'copy_atomic',copy),self.assertRaises(OSError):tx.apply(p)
        self.assertEqual(x.read_text(),'old');self.assertEqual(y.read_text(),'old')
    def test_interrupted_restore_retry(self):
        a=write(self.base/'a','new');x=write(self.root/'Songs/x','old');y=write(self.root/'Songs/y','old')
        backup=tx.apply(tx.plan([(a,x),(a,y)],[self.root/'Songs']));real=tx.copy_atomic
        def fail(s,t):
            if Path(t)==x:raise OSError('restore interruption')
            real(s,t)
        with patch.object(tx,'copy_atomic',fail),self.assertRaises(OSError):tx.restore(backup)
        self.assertEqual(y.read_text(),'old');tx.restore(backup);self.assertEqual(x.read_text(),'old')
    def test_audio_multiple_mounts(self):
        import importlib.util
        spec=importlib.util.spec_from_file_location('audio_fixture',Path(__file__).resolve().parents[1]/'runtime/random-audio/worker.py');audio=importlib.util.module_from_spec(spec);spec.loader.exec_module(audio)
        first=self.base/'extra1';second=self.base/'extra2';first.mkdir();second.mkdir();write(second/'G/S/Random/other.ogg',b'OggS'+bytes(30))
        roots={'AdditionalSongs':first.resolve(),'AdditionalSongs#2':second.resolve()}
        target,_,_=audio.audio_paths(roots,'/AdditionalSongs/G/S/main.ogg','other.ogg');self.assertEqual(target,second/'G/S/main.ogg')
        write(first/'G/S/Random/other.ogg',b'OggS'+bytes(30))
        with self.assertRaises(ValueError):audio.audio_paths(roots,'/AdditionalSongs/G/S/main.ogg','other.ogg')
    def test_cache_shared_per_game(self):
        self.register([self.root]);p=write(self.root/'Songs/G/S/a.sm',SM);cache.record_paths([p]);self.assertTrue(cache.prepare_launch(self.root)['dirty']);self.assertIn('FastLoad=0',(self.root/'Save/Preferences.ini').read_text());write(self.root/'Save/ManagerContentLoaded.txt',cache.fingerprint(self.root));self.assertFalse(cache.prepare_launch(self.root)['dirty']);self.assertIn('FastLoad=1',(self.root/'Save/Preferences.ini').read_text())
    def test_cache_external_not_detected(self):
        self.register([self.root]);write(self.root/'Songs/G/S/a.sm',SM);self.assertFalse(cache.prepare_launch(self.root)['dirty'])
    def test_subnumber(self):
        self.assertGreater(song_sources.group_key('02.10 - DDR LINK'),song_sources.group_key('02 - DDR 2ndMIX'));self.assertLess(song_sources.group_key('02.40 - DDR Solo'),song_sources.group_key('03 - DDR 3rdMIX'))
    def test_owned_tags(self):
        p=self.root/'Songs/a.sm';managed_edits.record(p,SM.encode(),(SM+'#GENRE:J-POP;').encode());data,used=managed_edits.restore_tags(p,(SM+'#GENRE:Other;').encode());self.assertTrue(used);self.assertIn(b'#GENRE:J-POP;',data)
    def test_parser_fixtures(self):
        c=parse_category('<h1>DDR</h1><a href="viewsimfile.php?simfileid=12">Test</a>','https://zenius-i-vanisher.com/v5.2/viewsimfilecategory.php?categoryid=1');self.assertEqual(c['songs'][0]['id'],12)
        d=parse_detail('<h1>Test / Artist</h1>Simfile File Download<a href="song.sm">SM</a><a href="song.ogg">OGG</a>Simfile Progress Information','https://zenius-i-vanisher.com/v5.2/viewsimfile.php?simfileid=12');self.assertEqual(len(d['files']),2)
    def test_updates_conflict_repeat_and_undo(self):
        local=self.root/'Songs/G/S';chart=write(local/'test.sm',SM);remote=write(self.base/'remote.sm',SM.replace('120','150'));asset=write(self.base/'test.ogg',b'audio')
        class Fake:
            def check(s):pass
            def detail(s,i):return {'dates':['2020-01-01'],'files':[{'kind':'SM','url':'sm'},{'kind':'OGG','url':'ogg'}]}
            def fetch(s,url):
                p=remote if url=='sm' else asset;return p,{'name':'test.sm' if url=='sm' else 'test.ogg','sha256':tx.digest_file(p)}
        rows=[{'id':1,'folder':str(local),'group':'G','title':'Test'}];p=updates.prepare(self.root,rows,Fake());self.assertEqual(len(p['conflicts']),1);updates.resolve_conflict(p,0,'upstream');backup=updates.apply(p);self.assertEqual(chart.read_text(),remote.read_text());p=updates.prepare(self.root,rows,Fake());self.assertEqual(len(p['changes'])+len(p['conflicts']),0);tx.restore(backup);self.assertEqual(chart.read_text(),SM)
    def test_sm_updates_effective_ssc(self):
        local=self.root/'Songs/G/S';write(local/'test.sm',SM);write(local/'test.ssc',updates._sm_to_ssc(SM.encode()));remote=write(self.base/'remote.sm',SM.replace('120','155'))
        class Fake:
            def check(s):pass
            def detail(s,i):return {'dates':[],'files':[{'kind':'SM','url':'sm'}]}
            def fetch(s,url):return remote,{'name':'test.sm','sha256':tx.digest_file(remote)}
        p=updates.prepare(self.root,[{'id':2,'folder':str(local),'group':'G','title':'Test'}],Fake());self.assertEqual(Path(p['conflicts'][0]['path']).suffix,'.ssc')
    def test_save_pairs_and_four(self):
        import save_group,save_sync_backend as saves
        for module,key,value in ((save_group,'STATE',self.base/'sync-state'),(saves,'STATE',self.base/'sync-state'),(saves,'BACKUPS',self.base/'sync-backups')):
            p=patch.object(module,key,value);p.start();self.addCleanup(p.stop)
        versions=patch.object(games,'read_version',lambda exe:'0.5.0' if Path(exe).parents[1].name=='1' else '0.4.19');versions.start();self.addCleanup(versions.stop)
        roots=[]
        for i,name in enumerate(('OutFox.exe','OutFox.exe','ITGmania.exe','StepMania.exe')):
            r=engine(self.base/str(i),name);write(r/'Songs/01 - DDR Test/Test/test.sm',SM);write(r/'Save/LocalProfiles/00000000/Stats.xml',stats(100+i*100,1+i,i==1));write(r/'Save/LocalProfiles/00000000/DDRProfileData.lua','return {["CardID"]="card'+str(i)+'"}\n');roots.append(r)
        write(roots[0]/'Save/ScreenFilter/same-guid.txt','0.8');write(roots[0]/'Save/ScreenFilter/guest.txt','0.2')
        write(roots[0]/'Save/MyGrooveRadar/same-guid_Stream.txt','80');write(roots[1]/'Save/MyGrooveRadar/same-guid_Stream.txt','50')
        write(roots[0]/'Save/PaseliBookkeeping.json','private')
        for pair in itertools.combinations(roots,2):
            p=save_group.plan(pair);self.assertTrue(p['changes'])
        p=save_group.plan(roots);b=saves.apply(p)
        for r in roots:
            self.assertEqual((r/'Save/ScreenFilter/same-guid.txt').read_text(),'0.8');self.assertEqual(float((r/'Save/MyGrooveRadar/same-guid_Stream.txt').read_text()),80)
        self.assertFalse((roots[1]/'Save/ScreenFilter/guest.txt').exists());self.assertFalse((roots[1]/'Save/PaseliBookkeeping.json').exists())
        for i,r in enumerate(roots):
            text=(r/'Save/LocalProfiles/00000000/Stats.xml').read_text();self.assertIn('<Score>400</Score>',text);self.assertIn('<TotalSessions>4</TotalSessions>',text);self.assertIn('card'+str(i),(r/'Save/LocalProfiles/00000000/DDRProfileData.lua').read_text())
            self.assertEqual('MD5Hash=' in text,i==1)
        again=save_group.plan(roots);saves.apply(again)
        for r in roots:self.assertIn('<TotalSessions>4</TotalSessions>',(r/'Save/LocalProfiles/00000000/Stats.xml').read_text())
        # A new session on one engine contributes once, then stops increasing.
        p=roots[2]/'Save/LocalProfiles/00000000/Stats.xml';p.write_text(p.read_text().replace('<TotalSessions>4</TotalSessions>','<TotalSessions>5</TotalSessions>'))
        saves.apply(save_group.plan(roots));saves.apply(save_group.plan(roots))
        for r in roots:self.assertIn('<TotalSessions>5</TotalSessions>',(r/'Save/LocalProfiles/00000000/Stats.xml').read_text())
    def test_compressed_profile_create_and_restore(self):
        import save_group,save_sync_backend as saves
        for module,key,value in ((save_group,'STATE',self.base/'sync-state'),(saves,'STATE',self.base/'sync-state'),(saves,'BACKUPS',self.base/'sync-backups')):
            p=patch.object(module,key,value);p.start();self.addCleanup(p.stop)
        other=engine(self.base/'other','StepMania.exe')
        original=gzip.compress(stats(500).encode());source=self.root/'Save/LocalProfiles/00000000'
        write(source/'Stats.xml.gz',original);write(source/'DDRProfileData.lua','return {["CardID"]="private-card"}\n')
        backup=saves.apply(save_group.plan([self.root,other]))
        self.assertIn('<Score>500</Score>',gzip.decompress((source/'Stats.xml.gz').read_bytes()).decode())
        created=other/'Save/LocalProfiles/00000000';self.assertTrue((created/'Stats.xml').exists());self.assertNotIn('private-card',(created/'DDRProfileData.lua').read_text())
        saves.restore(backup);self.assertEqual((source/'Stats.xml.gz').read_bytes(),original);self.assertFalse((created/'Stats.xml').exists())

if __name__=='__main__':unittest.main(verbosity=2)
