"""Metadata-only transport, classification, history and UI lifecycle acceptance tests."""
import sys,json,tempfile,unittest,threading,os,time,copy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]))
import update_metadata as m,song_updates as updates
URL='https://zenius-i-vanisher.com/simfiles/Test/test.sm'
NOW=1796112000.
HTML='''<table><tr><th>Simfile General Information</th></tr><tr><td>Last Activity</td><td>2 days ago (2026-11-29 01:30pm)</td></tr>
<tr><th>Simfile File Download</th></tr><tr><td>SM</td><td><a href="/simfiles/Test/test.sm">SM</a> (12.25 KiB) <span>2 days ago</span></td></tr>
<tr><th>Simfile Progress Information</th></tr><tr><td>Comments</td><td>2029-12-31 fake update date</td></tr></table>'''
def snap(stamp=NOW-86400,etag='v1',age='1 day ago'):
    from email.utils import formatdate
    return dict(observed=NOW,activity='2026-11-29 01:30pm',files=[dict(kind='SM',url=URL,size='12.25 KiB',interval=m.age_interval(age,NOW),age=age,head={'last-modified':formatdate(stamp,usegmt=True),'etag':etag})])

class MetadataTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.base=Path(self.tmp.name);self.folder=self.base/'Songs/G/Test';self.folder.mkdir(parents=True);self.local=self.folder/'test.sm';self.local.write_text('fixture');os.utime(self.local,(NOW-86400*60,NOW-86400*60))
        self.row=dict(id=1,title='Test',group='G',folder=str(self.folder));self.patches=[patch.object(m,'STATE',self.base/'checks.json'),patch.object(m,'SETTINGS',self.base/'settings.json'),patch.object(updates,'HISTORY',self.base/'history.json')]
        for p in self.patches:p.start()
    def tearDown(self):
        for p in reversed(self.patches):p.stop()
        self.tmp.cleanup()
    def test_scoped_page_dates(self):
        data=m.parse_page(HTML,m.BASE+'viewsimfile.php?simfileid=1',NOW)
        self.assertEqual(data['activity'],'2026-11-29 01:30pm');self.assertEqual(len(data['files']),1);self.assertNotIn('2029',json.dumps(data));self.assertEqual(data['files'][0]['url'],URL)

    def test_latest_and_resume_then_incremental(self):
        feed=m.parse_latest('<table><tr><td><a href="viewsimfile.php?simfileid=2">Other</a></td><td><a href="viewsimfilecategory.php?categoryid=7">DDR</a></td><td>2 hours ago</td></tr></table>',NOW)
        self.assertEqual(feed['rows'][0]['id'],2);self.assertEqual(feed['rows'][0]['category'],7)
        root=self.base;(root/'Program').mkdir();(root/'Program/OutFox.exe').write_bytes(b'fixture');(root/'Save').mkdir();(root/'Save/Preferences.ini').write_text('[Options]\n')
        self.local.write_text('#TITLE:Test;\n#ARTIST:A;');other=self.folder.parent/'Other';other.mkdir();(other/'test.sm').write_text('#TITLE:Other;\n#ARTIST:A;')
        class Client:
            calls=[];cancel_once=True;changed=False;categories=0;failed_feed=False
            def check(self):pass
            def latest(self):
                if self.failed_feed:raise ValueError('fixture')
                rows=[dict(id=999,category=999,interval=(0,10))]
                if self.changed:rows.append(dict(id=2,category=7,interval=(time.time()-2,time.time()+1)))
                return dict(observed=time.time(),rows=rows)
            def category(self,i):self.categories+=1;return dict(songs=[dict(id=1,title='Test'),dict(id=2,title='Other')])
            def detail(self,i):
                self.calls.append(i)
                if i==2 and self.cancel_once:self.cancel_once=False;raise InterruptedError()
                return dict(snap(),observed=time.time())
            def snapshot(self,page,prior):return page
        client=Client();categories=[dict(id=7,group='G')]
        with self.assertRaises(InterruptedError):m.refresh(root,categories,client)
        with patch('song_sources.load_for',return_value={'categories':[dict(categories[0],enabled=True)]}):self.assertTrue(m.has_pending(root))
        client=Client();client.cancel_once=False;client.calls=[];result=m.refresh(root,categories,client);self.assertEqual(client.calls,[2]);self.assertEqual(len(result),2)
        with patch('song_sources.load_for',return_value={'categories':[dict(categories[0],enabled=True)]}):self.assertFalse(m.has_pending(root))
        client.calls=[];count=client.categories;m.refresh(root,categories,client);self.assertFalse(client.calls);self.assertEqual(client.categories,count)
        client.changed=True;m.refresh(root,categories,client);self.assertEqual(client.calls,[2])
        client.calls=[];client.failed_feed=True;m.refresh(root,categories,client);self.assertEqual(set(client.calls),{1,2})
    def test_fresh_fallback_and_resume_with_equal_timestamps(self):
        # A completed observation may have exactly the next run's start time.
        # It is reusable for a real interrupted run, but not a fresh full scan.
        with patch.object(m.time,'time',return_value=NOW):self.test_latest_and_resume_then_incremental()
    def test_timezone_and_relative_intervals(self):
        self.assertEqual(m.epoch('Tue, 01 Dec 2026 09:00:00 GMT'),m.epoch('Tue, 01 Dec 2026 18:00:00 +0900'))
        a=m.age_interval('1.5 years ago',NOW);b=m.age_interval('18 months ago',NOW);self.assertLess(max(a[0],b[0]),min(a[1],b[1]))
        for unit in('seconds','minutes','hours','days','weeks','months','years'):self.assertIsNotNone(m.age_interval('2 '+unit+' ago',NOW))
    def test_initial_candidate_and_unmatched(self):
        self.assertEqual(m.classify(self.row,snap())['update_kind'],'candidate')
        os.utime(self.local,(NOW,NOW));self.assertEqual(m.classify(self.row,snap(NOW-70*86400,age='70 days ago'))['update_kind'],'unmatched')
        self.assertEqual(m.classify(self.row,snap())['update_kind'],'candidate')
    def test_uninstalled_only_recent(self):
        row=dict(self.row,folder='');self.assertEqual(m.classify(row,snap())['update_kind'],'new');self.assertEqual(m.classify(row,snap(NOW-100*86400,age='100 days ago'))['update_kind'],'unmatched')
    def test_apply_baseline_not_observation(self):
        baseline=snap();new=snap(etag='v2');m.remember(self.row,new)
        self.assertEqual(m.classify(self.row,new,baseline)['update_reason'],'ファイル更新候補');self.assertFalse(updates.HISTORY.exists())
        self.assertEqual(m.classify(self.row,baseline,baseline)['update_kind'],'none')
    def test_page_only_and_rounded_age(self):
        old=snap();new=copy.deepcopy(old);new['activity']='2026-12-01 01:30pm';self.assertIn('ページ',m.classify(self.row,new,old)['update_reason'])
        new=copy.deepcopy(old);new['files'][0]['age']='25 hours ago';new['files'][0]['interval']=m.age_interval('25 hours ago',NOW)
        self.assertEqual(m.classify(self.row,new,old)['update_kind'],'none');self.assertEqual(m.signature(old),m.signature(new))
    def test_dismiss_version_and_other_location(self):
        s=snap();row=dict(self.row,update_snapshot=s);m.dismiss([row]);value=m.read(m.STATE,{})['dismissed'][m.entry_key(row)]
        self.assertEqual(m.classify(row,s,dismissed=value)['update_kind'],'skipped');self.assertEqual(m.classify(row,snap(etag='v2'),dismissed=value)['update_kind'],'candidate')
        self.assertNotEqual(m.entry_key(row),m.entry_key(dict(row,folder=str(self.base/'Elsewhere'))))
    def test_exclusion_stays_across_source_and_folder_changes_until_restored(self):
        root=self.base/'game'
        other=self.base/'other'
        m.change_exclusions(root,[self.row],True)
        variant=dict(self.row,group='Renumbered',folder='')
        other_source=dict(self.row,id=2)
        class Client:
            calls=[]
            prior=None
            def check(self):pass
            def detail(self,i):
                self.calls.append(i)
                return snap(etag='v2')
            def snapshot(self,page,prior):
                self.prior=prior
                return page
        client=Client()
        results=m.check_rows([variant,other_source],client,root=root)
        self.assertEqual({row['id']:row['update_kind'] for row in results},{1:'excluded',2:'candidate'})
        self.assertEqual(client.calls,[2])
        self.assertFalse(m.excluded_songs(other))
        self.assertEqual(m.check_rows([variant],client,root=other)[0]['update_kind'],'new')
        self.assertEqual(m.excluded_songs(root)['1']['title'],'Test')
        m.change_exclusions(root,[variant],False)
        cached={m.entry_key(variant):snap(etag='v1')}
        restored=m.check_rows([variant],client,cached=cached,root=root)[0]
        self.assertEqual(client.calls,[2,1,1])
        self.assertIsNone(client.prior)
        self.assertEqual(restored['update_kind'],'new')
        self.assertEqual(m.song_policy(root),{})
    def test_head_failure_is_pending(self):
        s=snap();s['files'][0].update(head={},error='405',interval=None)
        self.assertEqual(m.classify(self.row,s,snap())['update_kind'],'pending')
    def test_transport_no_asset_get_or_head_body(self):
        requests=[]
        class Response:
            headers={'Date':'Tue, 01 Dec 2026 09:00:00 GMT','Last-Modified':'Sun, 29 Nov 2026 09:00:00 GMT','ETag':'v1'}
            def __init__(self,req):self.req=req;self.once=False
            def __enter__(self):return self
            def __exit__(self,*a):pass
            def geturl(self):return self.req.full_url
            def read(self,n):
                if self.req.get_method()=='HEAD':raise AssertionError('HEAD body read')
                if self.once:return b''
                self.once=True;return HTML.encode()
        def opener(req,**kw):requests.append((req.get_method(),req.full_url));return Response(req)
        client=m.MetadataClient(opener=opener)
        with patch.object(m,'_next',0):page=client.detail(1);result=client.snapshot(page)
        self.assertEqual([x[0]for x in requests],['GET','HEAD']);self.assertTrue(result['files'][0]['head'])
        with self.assertRaises(ValueError):client.request(URL,'GET')
        with self.assertRaises(ValueError):client.request('https://other.example/x','HEAD')
    def test_head_unsupported_and_cancellation(self):
        client=m.MetadataClient(opener=lambda *a,**kw:(_ for _ in()).throw(OSError('405')))
        with patch.object(m,'_next',0):result=client.snapshot(m.parse_page(HTML,m.BASE+'viewsimfile.php?simfileid=1',NOW))
        self.assertTrue(result['files'][0]['error']);client.cancel.set()
        with self.assertRaises(InterruptedError):client.snapshot(result)
    def test_shared_check_and_no_applied_write(self):
        class Client:
            calls=0
            def check(self):pass
            def detail(self,i):self.calls+=1;return snap()
            def snapshot(self,p,previous=None):return p
        client=Client();results=m.check_rows([self.row,dict(self.row)],client)
        self.assertEqual(client.calls,1);self.assertEqual(len(results),1);self.assertFalse(updates.HISTORY.exists());self.assertTrue(m.STATE.exists())
        class Canceled(Client):
            def check(self):raise InterruptedError()
        before=m.STATE.read_bytes()
        with self.assertRaises(InterruptedError):m.check_rows([self.row],Canceled())
        self.assertEqual(before,m.STATE.read_bytes())
    def test_settings_off_and_persistence(self):
        self.assertFalse(m.automatic())
        with patch('material_transaction.replace',side_effect=lambda p,d:Path(p).write_bytes(d)):m.set_automatic(True)
        self.assertTrue(m.automatic())
        with patch('material_transaction.replace',side_effect=lambda p,d:Path(p).write_bytes(d)):m.set_automatic(False)
        self.assertFalse(m.automatic())

    def test_old_head_cache_expires_and_manual_forces_refresh(self):
        old=snap(NOW-100*86400,age='100 days ago');old['files'][0]['head_checked']=NOW-3600;page=copy.deepcopy(old)
        client=m.MetadataClient()
        with patch.object(client,'request',return_value=({'etag':'new'},None))as request:
            current=client.snapshot(page,old);request.assert_not_called();self.assertEqual(current['files'][0]['head_checked'],NOW-3600)
            client.force=True;client.snapshot(page,old);self.assertEqual(request.call_count,1)
            client.force=False;page['observed']+=86401;client.snapshot(page,old);self.assertEqual(request.call_count,2)

    def test_four_engines_share_one_physical_library(self):
        self.local.write_text('#TITLE:Test;\n#ARTIST:Artist;')
        class Client:
            def check(self):pass
            def category(self,i):return {'songs':[dict(id=1,title='Test')]}
        found=[]
        for name,exe in [('OutFox04','OutFox.exe'),('OutFox05','OutFox.exe'),('ITGMania','ITGmania.exe'),('StepMania','StepMania.exe')]:
            root=self.base/name;(root/'Save').mkdir(parents=True);(root/'Program').mkdir();(root/'Program'/exe).write_bytes(b'fixture');(root/'Songs').mkdir()
            (root/'Save/Preferences.ini').write_text('[Options]\nAdditionalSongFolders='+str(self.folder.parents[1])+'\n')
            row=updates.scan(root,[dict(id=1,group='G')],Client())[0];found.append(row['folder'])
        self.assertTrue(all(Path(f).resolve()==self.folder.resolve()for f in found))

    def test_applied_metadata_rolls_back_with_song(self):
        import content_transaction as tx
        root=self.base/'engine';(root/'Program').mkdir(parents=True);(root/'Program/OutFox.exe').write_bytes(b'fixture');(root/'Save').mkdir();(root/'Save/Preferences.ini').write_text('[Options]\n');folder=root/'Songs/G/Test';folder.mkdir(parents=True)
        chart=folder/'test.sm';old=b'#TITLE:Test;\n#ARTIST:Artist;\n#BPMS:0=100;\n';chart.write_bytes(old);remote=self.base/'remote.sm';remote.write_bytes(old.replace(b'100',b'150'));calls=[]
        class Client:
            def check(self):pass
            def detail(self,i):return dict(dates=[],files=[dict(kind='SM',url=URL)])
            def metadata_snapshot(self,d):calls.append('headers');return snap()
            def fetch(self,url):calls.append('body');return remote,dict(name='test.sm',sha256=tx.digest_file(remote))
        with patch.object(tx,'BACKUPS',self.base/'backups'),patch.object(tx,'stopped'),patch('managed_updates.record_paths'):
            p=updates.prepare(root,[dict(id=1,title='Test',folder=str(folder),mapping_explicit=True)],Client())
            self.assertEqual(calls,['headers','body']);self.assertFalse(updates.HISTORY.exists())
            updates.resolve_conflict(p,0,'upstream');backup=updates.apply(p)
            applied=updates.history()['songs']['1']['metadata_locations'][str(folder.resolve()).casefold()];self.assertEqual(m.signature(applied),m.signature(snap()))
            tx.restore(backup);self.assertEqual(chart.read_bytes(),old);self.assertFalse(updates.HISTORY.exists())

if __name__=='__main__':unittest.main(verbosity=2)
