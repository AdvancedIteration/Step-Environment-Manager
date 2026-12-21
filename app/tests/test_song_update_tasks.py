"""Durable update snapshots and atomic per-song review, without external I/O."""
import sys,unittest,hashlib,json,io,copy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]))
import test_manager_batch as fixtures
put,SM=fixtures.put,fixtures.SM
import song_updates as updates,song_update_tasks as tasks,storage_policy
from ziv_client import Client,BASE

class TaskFixture(unittest.TestCase):
    def setUp(self):
        fixtures.Isolated.setUp(self)
        self.stack.enter_context(patch.object(tasks,'ROOT',self.base/'jobs'))
        self.stack.enter_context(patch.object(tasks,'IMPORTED',self.base/'imported'))
        self.stack.enter_context(patch.object(Client,'metadata_snapshot',return_value=None))
        self.calls=[];self.fail=None;self.rows=[]
        for i in (1,2):
            folder=self.root/'Songs/G'/str(i);put(folder/'song.sm',SM);put(folder/'song.ogg',b'old audio')
            self.rows.append(dict(id=i,title='Test '+str(i),folder=str(folder),group='G',mapping_explicit=True))
        self.payload={}
        for i in (1,2):
            self.payload[BASE+'/v5.2/viewsimfile.php?simfileid='+str(i)]=('<h1>Test</h1>Simfile File Download<a href="/song'+str(i)+'.sm">SM</a><a href="/song'+str(i)+'.ogg">OGG</a>Simfile Progress Information').encode()
            self.payload[BASE+'/song'+str(i)+'.sm']=(SM+'#GENRE:updated;').encode()
            self.payload[BASE+'/song'+str(i)+'.ogg']=b'new audio'
    def opener(self,request,**kwargs):
        url=request.full_url;self.calls.append(url)
        if self.fail:raise self.fail
        data=self.payload[url]
        class Response(io.BytesIO):
            headers={'Content-Disposition':'attachment; filename="song'+('.sm' if url.endswith('.sm') else '.ogg')+'"'} if not 'viewsimfile.php' in url else {}
            def geturl(self):return url
        return Response(data)
    def client(self):return Client(cache=self.base/'session-downloads',opener=self.opener)
    tearDown=fixtures.Isolated.tearDown

class DurableUpdates(TaskFixture):
    def test_partial_apply_restart_reuses_all_downloads_and_finishes(self):
        p=tasks.prepare(self.root,self.rows,self.client());self.assertEqual(len(p['conflicts']),4)
        first=updates.song_key(p['songs'][0]);second=updates.song_key(p['songs'][1])
        for c in p['conflicts']:
            if updates.entry_song(p,c)==first:c['action']='upstream'
        self.assertEqual(updates.ready_songs(p,{first,second}),{first})
        tasks.save_plan(p);backup,selected=tasks.apply(p,{first})
        self.assertEqual(len(selected['songs']),1);self.assertEqual(len(p['songs']),1)
        self.assertEqual((Path(self.rows[0]['folder'])/'song.ogg').read_bytes(),b'new audio')
        self.assertEqual((Path(self.rows[1]['folder'])/'song.ogg').read_bytes(),b'old audio')
        self.assertEqual(set(updates.history()['songs']),{'1'})
        self.assertEqual(len(tasks.pending(self.root)[0]['rows']),1)
        storage_policy.finish();count=len(self.calls);self.fail=AssertionError('Network request during resume')
        q=tasks.prepare(self.root,[],self.client(),p['task_id']);self.assertEqual(len(self.calls),count)
        for c in q['conflicts']:c['action']='upstream'
        tasks.apply(q,{second});self.assertFalse(tasks.pending(self.root));self.assertFalse((tasks.folder(p['task_id'])/'downloads').exists())
        self.assertEqual(set(updates.history()['songs']),{'1','2'})
    def test_keep_decision_survives_resume_but_local_edits_require_review(self):
        p=tasks.prepare(self.root,self.rows[:1],self.client())
        p['conflicts'][0]['action']='keep';tasks.save_plan(p)
        q=tasks.prepare(self.root,[],self.client(),p['task_id']);self.assertEqual(q['conflicts'][0]['action'],'keep')
        put(q['conflicts'][0]['path'],SM+'#GENRE:local changed;')
        r=tasks.prepare(self.root,[],self.client(),p['task_id']);self.assertFalse(r['conflicts'][0].get('action'))
    def test_unresolved_song_never_partially_writes(self):
        p=tasks.prepare(self.root,self.rows[:1],self.client());p['conflicts'][0]['action']='upstream'
        with self.assertRaises(ValueError):tasks.apply(p,{updates.song_key(p['songs'][0])})
        self.assertEqual((Path(self.rows[0]['folder'])/'song.sm').read_text(),SM)
        self.assertFalse(updates.HISTORY.exists())
    def test_import_old_cache_verifies_payload_and_uses_it_without_requests(self):
        old=self.base/'retired/sessions/old/downloads';old.mkdir(parents=True)
        for url,raw in self.payload.items():
            key=hashlib.sha256(url.encode()).hexdigest();put(old/key,raw)
            put(old/(key+'.json'),json.dumps(dict(url=url,name=url.split('/')[-1],sha256=hashlib.sha256(raw).hexdigest(),size=len(raw))))
        # A corrupt download and unrelated private settings must not be imported.
        url='https://invalid.example/bad';key=hashlib.sha256(url.encode()).hexdigest();put(old/key,b'bad');put(old/(key+'.json'),json.dumps(dict(url=url,sha256='invalid')));put(old/'session.json','{"pid":123}')
        self.assertEqual(tasks.import_cache(self.base/'retired'),len(self.payload))
        self.fail=AssertionError('Re-downloaded imported file')
        p=tasks.prepare(self.root,self.rows,self.client());self.assertEqual(len(p['songs']),2);self.assertFalse(self.calls)
        self.assertFalse((tasks.IMPORTED/'session.json').exists());self.assertFalse((tasks.IMPORTED/key).exists())
        self.fail=None
        self.payload[BASE+'/song2.sm']=(SM+'#GENRE:newer upstream;').encode()
        fresh=tasks.prepare(self.root,self.rows[1:],self.client())
        self.assertTrue(self.calls)
        self.assertTrue(any('newer upstream' in Path(c['source']).read_text() for c in fresh['conflicts'] if Path(c['source']).suffix=='.sm'))
    def test_interrupted_download_is_retained_and_resumable(self):
        original=self.opener
        def interrupted(request,**kwargs):
            if 'simfileid=2' in request.full_url:raise InterruptedError('test pause')
            return original(request,**kwargs)
        client=Client(cache=self.base/'old',opener=interrupted)
        p=tasks.prepare(self.root,self.rows,client);self.assertTrue(p['download_interrupted']);self.assertEqual(len(p['songs']),1)
        storage_policy.finish();self.assertTrue((tasks.folder(p['task_id'])/'task.json').is_file())
        q=tasks.prepare(self.root,[],self.client(),p['task_id']);self.assertEqual(len(q['songs']),2)
    def test_review_checkpoint_before_remaining_download(self):
        def opener(request,**kwargs):
            if 'simfileid=2' in request.full_url:raise InterruptedError()
            return self.opener(request,**kwargs)
        p=tasks.prepare(self.root,self.rows,Client(cache=self.base/'old',opener=opener))
        saved=tasks.read(p['task_id'])['plan']
        count=len(self.calls)
        for c in saved['conflicts']:c['action']='upstream'
        ticks=[]
        tasks.apply(saved,{updates.song_key(saved['songs'][0])},lambda n,t:ticks.append((n,t)))
        self.assertEqual(count,len(self.calls))
        self.assertEqual(ticks[-1][0],ticks[-1][1])
        self.assertEqual(len(tasks.pending(self.root)[0]['rows']),1)
        q=tasks.prepare(self.root,[],self.client(),p['task_id'])
        self.assertEqual([str(s['id']) for s in q['songs']],['2'])

    def test_source_changed_after_review_is_rejected(self):
        p=tasks.prepare(self.root,self.rows[:1],self.client())
        for c in p['conflicts']:c['action']='upstream'
        put(p['conflicts'][0]['source'],b'tampered')
        with self.assertRaises(ValueError):tasks.apply(p,{updates.song_key(p['songs'][0])})
        self.assertEqual((Path(self.rows[0]['folder'])/'song.sm').read_text(),SM)
    def test_discard_removes_only_its_task(self):
        p=tasks.prepare(self.root,self.rows[:1],self.client())
        other=tasks.prepare(self.root,self.rows[1:],self.client())
        tasks.discard(p['task_id'])
        self.assertFalse(tasks.folder(p['task_id']).exists());self.assertTrue(tasks.folder(other['task_id']).exists())
        self.assertEqual((Path(self.rows[0]['folder'])/'song.sm').read_text(),SM)

class GroupedReview(TaskFixture):
    def test_thousand_file_decisions_are_applied_to_both_collapsed_songs(self):
        from launch_setup import configure_tk_runtime
        configure_tk_runtime()
        import tkinter as tk
        import song_update_review as ui
        from setup_gui import SetupApp
        p=tasks.prepare(self.root,self.rows,self.client());original=p['conflicts'];p['conflicts']=[]
        for song,template in zip(p['songs'],(original[0],original[2])):
            for i in range(500):
                entry=copy.deepcopy(template);entry['path']=str(Path(song['folder'])/('file'+str(i)+'.sm'));entry.pop('song_key',None);p['conflicts'].append(entry)
        window=tk.Tk();window.withdraw();app=SimpleNamespace(window=window,path=tk.StringVar(master=window,value=str(self.root)),busy=False)
        app.table=lambda *args:SetupApp.table(app,*args);page=SimpleNamespace(app=app)
        try:
            with patch.object(ui,'registry',return_value={'games':[]}):review=ui.Review(page,p)
            review.select_all(True);review.decide('upstream')
            self.assertEqual(len(review.tree.get_children()),2)
            self.assertEqual([len(review.tree.get_children(n)) for n in review.tree.get_children()],[500,500])
            self.assertTrue(all(c.get('action')=='upstream' for c in p['conflicts']))
            self.assertEqual(len(updates.ready_songs(p,review.checked)),2)
        finally:window.destroy()
    def test_song_groups_multi_selection_keep_open_state_and_partial_apply(self):
        from launch_setup import configure_tk_runtime
        configure_tk_runtime()
        import tkinter as tk
        import song_update_review as ui
        from setup_gui import SetupApp
        from tkinter import ttk
        p=tasks.prepare(self.root,self.rows,self.client());window=tk.Tk();window.withdraw();errors=[];window.report_callback_exception=lambda *args:errors.append(args)
        app=SimpleNamespace(window=window,path=tk.StringVar(master=window,value=str(self.root)),busy=False)
        app.table=lambda *args:SetupApp.table(app,*args)
        page=SimpleNamespace(app=app,metadata=SimpleNamespace(applied=lambda p:None),status=tk.StringVar(master=window))
        app.work=lambda work,done:done(work())
        try:
            with patch.object(ui,'registry',return_value={'games':[]}):review=ui.Review(page,p)
            window.update();parents=review.tree.get_children();self.assertEqual(len(parents),2)
            self.assertTrue(all(not review.tree.item(n,'open') for n in parents))
            self.assertTrue(all(len(review.tree.get_children(n))==2 for n in parents))
            review.tree.item(parents[0],open=True);review.tree.selection_set(parents);review.decide('upstream')
            self.assertTrue(all(c['action']=='upstream' for c in p['conflicts']));self.assertTrue(review.tree.item(parents[0],'open'))
            self.assertEqual(set(review.tree.selection()),set(parents))
            review.select_all(False);review.checked={updates.song_key(p['songs'][0])};review.redraw()
            with patch.object(ui.msg,'askokcancel',return_value=True):review.commit()
            self.assertEqual(len(review.tree.get_children()),1);self.assertEqual(len(tasks.pending(self.root)[0]['rows']),1)
            review.close();window.update();self.assertFalse(errors)
        finally:window.destroy()

class ProgressVisibility(unittest.TestCase):
    def test_confirmation_poll_does_not_hide_download_progress(self):
        import song_update_ui as ui
        page=SimpleNamespace(checked={0},rows=[dict(id=1,title='Test',folder='C:/fixture/Songs/G/Test')],metadata=SimpleNamespace(stop=lambda:None),communicating=False,review=lambda p:None,status=SimpleNamespace(set=lambda value:None))
        page.destination_explicit=False
        page.with_destination=lambda row:ui.SongUpdatePage.with_destination(page,row)
        page.app=SimpleNamespace(busy=False,path=SimpleNamespace(get=lambda:'C:/fixture'),window=None,work=lambda work,done,job:self.assertTrue(page.communicating and job=='transfer'))
        def client():page.communicating=True;return object()
        page.client=client
        def confirm(*a,**kw):page.communicating=False;return True
        with patch.object(ui.msg,'askokcancel',side_effect=confirm):ui.SongUpdatePage.prepare(page)

if __name__=='__main__':unittest.main(verbosity=2)
