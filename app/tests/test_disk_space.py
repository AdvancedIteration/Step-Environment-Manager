"""Full-drive failures use fixture volumes, never fill the user's drive."""
import errno
import hashlib
import io
import json
from pathlib import Path
import queue
import sys
import tempfile
from types import SimpleNamespace
import unittest
import zipfile
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).parents[1]))
import disk_space as space
import content_transaction as tx
import song_update_tasks as tasks
import song_updates as updates
from ziv_client import Client, BASE
from test_song_update_tasks import TaskFixture


class AllocationChecks(unittest.TestCase):
    def test_same_volume_requests_are_combined(self):
        with tempfile.TemporaryDirectory() as area, patch.object(space.shutil,'disk_usage',return_value=SimpleNamespace(free=space.MARGIN+150)):
            with self.assertRaises(space.SpacePaused):space.require([(Path(area)/'cache',100),(Path(area)/'game',100)])

    def test_known_download_size_checked_before_read_or_write(self):
        with tempfile.TemporaryDirectory() as area:
            response=io.BytesIO(b'not read');response.headers={'Content-Length':str(2*1024**2)}
            response.geturl=lambda:'https://example.invalid/music.ogg'
            client=Client(cache=area,opener=lambda *a,**kw:response)
            with patch.object(space.shutil,'disk_usage',return_value=SimpleNamespace(free=space.MARGIN+1024**2)):
                with self.assertRaises(space.SpacePaused):client.fetch('https://example.invalid/music.ogg')
            self.assertTrue(response.closed);self.assertFalse(list(Path(area).iterdir()))

    def test_stream_recheck_preserves_old_cache_and_removes_only_partial_file(self):
        with tempfile.TemporaryDirectory() as area:
            url='https://example.invalid/music.ogg';key=hashlib.sha256(url.encode()).hexdigest()
            old=Path(area)/key;old.write_bytes(b'old cached audio')
            meta=Path(area)/(key+'.json');meta.write_text(json.dumps(dict(url=url,sha256=hashlib.sha256(old.read_bytes()).hexdigest())))
            class Response(io.BytesIO):
                headers={}
                def geturl(self):return url
            response=Response(b'a'*(6*1024**2));client=Client(cache=area,opener=lambda *a,**kw:response)
            with patch.object(space.shutil,'disk_usage',side_effect=[SimpleNamespace(free=space.MARGIN+10*1024**2),SimpleNamespace(free=space.MARGIN+10*1024**2),SimpleNamespace(free=0)]):
                with self.assertRaises(space.SpacePaused):client.fetch(url)
            self.assertEqual(old.read_bytes(),b'old cached audio');self.assertTrue(meta.is_file());self.assertFalse(old.with_suffix('.part').exists())

    def test_worker_delivers_error_even_if_diagnostic_write_also_fails(self):
        from setup_gui import SetupApp
        events=queue.Queue();states=[]
        app=SimpleNamespace(jobs=set(),library=unittest.mock.Mock(),busy=False,window=SimpleNamespace(focus_get=lambda:None),events=events,set_busy=states.append)
        def full():raise OSError(errno.ENOSPC,'disk full')
        with patch('storage_policy.failed',side_effect=OSError(errno.ENOSPC,'logs also full')):
            SetupApp.work(app,full,lambda result:None)
            job,owner,callback,result,error=events.get(timeout=3)
        self.assertIn('disk full',error);self.assertIsNone(result)

    def test_pause_notification_clears_busy_without_reporting_cancellation(self):
        import setup_gui as gui
        statuses=[];states=[];events=queue.Queue();owner=SimpleNamespace(winfo_exists=lambda:True)
        events.put(('exclusive',owner,None,None,str(space.SpacePaused('fixture'))))
        app=SimpleNamespace(jobs={'exclusive'},library=unittest.mock.Mock(),events=events,set_busy=states.append,status=SimpleNamespace(set=statuses.append),window=SimpleNamespace(after=lambda *args:None),error_owner=owner,friendly=lambda error:error,poll=lambda:None)
        with patch.object(gui.messagebox,'showinfo') as notice,patch.object(gui.messagebox,'showerror') as error:
            gui.SetupApp.poll(app)
        self.assertEqual(states,[False]);self.assertEqual(statuses,[space.PAUSED]);notice.assert_called_once();error.assert_not_called()

    def test_pause_text_is_translated_in_all_supported_languages(self):
        import setup_i18n as i18n
        original=i18n.language()
        try:
            for lang,expected in [('ja','空き容量不足'),('en','Paused due'),('ko','디스크 공간')]:
                i18n.set_language(lang);self.assertIn(expected,i18n.translate(str(space.SpacePaused('fixture',100,50))))
                if lang!='ja':self.assertNotIn('必要な空き容量',i18n.translate(str(space.SpacePaused('fixture',100,50))))
        finally:i18n.set_language(original)

    def test_zip_expanded_size_checked_before_extracting(self):
        from test_manager_batch import SM,put
        with tempfile.TemporaryDirectory() as area:
            area=Path(area);archive=area/'song.zip';root=area/'game';(root/'Songs').mkdir(parents=True)
            with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
                z.writestr('Test/song.sm',SM);z.writestr('Test/song.ogg',b'a'*(2*1024**2))
            fake=SimpleNamespace(check=lambda:None,detail=lambda i:dict(files=[dict(kind='ZIP',url='unused')],dates=[]),fetch=lambda url:(archive,{}))
            with patch.object(updates,'HISTORY',area/'history.json'),patch.object(space.shutil,'disk_usage',return_value=SimpleNamespace(free=space.MARGIN+1024**2)):
                with self.assertRaises(space.SpacePaused):updates._prepare_batch(root,[dict(id=1,title='Test',group='G')],fake,workspace=area/'stage',bases=[root/'Songs'])
            self.assertFalse(list((area/'stage').rglob('song.sm')));self.assertFalse(list((root/'Songs').rglob('song.sm')))


class DurableSpacePause(TaskFixture):
    def test_completed_songs_survive_full_drive_and_resume_reuses_cached_files(self):
        normal=self.opener
        def full_on_second_audio(request,**kw):
            if request.full_url==BASE+'/song2.ogg':raise OSError(errno.ENOSPC,'fixture disk full')
            return normal(request,**kw)
        p=tasks.prepare(self.root,self.rows,Client(cache=self.base/'session',opener=full_on_second_audio))
        self.assertTrue(p['space_paused']);self.assertEqual(len(p['songs']),1)
        self.assertEqual(tasks.read(p['task_id'])['state'],'paused_space')
        first_calls=list(self.calls)
        q=tasks.prepare(self.root,[],self.client(),p['task_id'])
        self.assertEqual(len(q['songs']),2);self.assertFalse(q['space_paused'])
        for url in (BASE+'/song1.sm',BASE+'/song1.ogg',BASE+'/song2.sm'):
            self.assertEqual(self.calls.count(url),first_calls.count(url))
        self.assertEqual((Path(self.rows[0]['folder'])/'song.ogg').read_bytes(),b'old audio')

    def test_first_song_full_drive_still_has_a_resumable_task(self):
        self.fail=OSError(errno.ENOSPC,'fixture disk full')
        with self.assertRaises(space.SpacePaused):tasks.prepare(self.root,self.rows,self.client())
        records=tasks.pending(self.root);self.assertEqual(len(records),1);self.assertEqual(records[0]['state'],'paused_space')
        self.fail=None
        q=tasks.prepare(self.root,[],self.client(),records[0]['id']);self.assertEqual(len(q['songs']),2)

    def test_applying_prepared_songs_keeps_unfinished_downloads_paused(self):
        normal=self.opener
        def paused(request,**kw):
            if request.full_url==BASE+'/song2.ogg':raise OSError(errno.ENOSPC,'fixture full')
            return normal(request,**kw)
        p=tasks.prepare(self.root,self.rows,Client(cache=self.base/'session',opener=paused))
        for c in p['conflicts']:c['action']='upstream'
        tasks.apply(p,{updates.song_key(p['songs'][0])})
        record=tasks.read(p['task_id']);self.assertEqual(record['state'],'paused_space');self.assertEqual(len(record['rows']),1)
        q=tasks.prepare(self.root,[],self.client(),p['task_id']);self.assertEqual([s['id'] for s in q['songs']],[2])

    def test_emergency_reserve_is_released_to_commit_checkpoint(self):
        p=tasks.prepare(self.root,self.rows[:1],self.client());record=tasks.read(p['task_id']);area=tasks.folder(record['id'])
        self.assertGreater((area/'checkpoint.reserve').stat().st_size,0)
        original=space.atomic_write;calls=[]
        def write(path,data):
            calls.append(path)
            if len(calls)==1:raise OSError(errno.ENOSPC,'fixture disk full')
            self.assertFalse((area/'checkpoint.reserve').exists());original(path,data)
        record['state']='paused_space'
        with patch.object(space,'atomic_write',side_effect=write):tasks.save(record)
        self.assertEqual(tasks.read(record['id'])['state'],'paused_space');self.assertEqual(len(calls),2)

    def test_failed_checkpoint_keeps_last_committed_record(self):
        p=tasks.prepare(self.root,self.rows[:1],self.client());record=tasks.read(p['task_id']);before=(tasks.folder(record['id'])/'task.json').read_bytes()
        record['state']='paused_space'
        with patch.object(space.os,'replace',side_effect=OSError(errno.ENOSPC,'replace full')):
            with self.assertRaises(OSError):tasks.save(record)
        self.assertEqual((tasks.folder(record['id'])/'task.json').read_bytes(),before)
        self.assertFalse(list(tasks.folder(record['id']).glob('.checkpoint-*')))

    def test_apply_preflight_stops_before_backup_or_target_changes_and_can_retry(self):
        p=tasks.prepare(self.root,self.rows[:1],self.client())
        for c in p['conflicts']:c['action']='upstream'
        key=updates.song_key(p['songs'][0]);original=space.require
        def guard(requests):
            if any(Path(path)==tx.BACKUPS for path,size in requests):raise space.SpacePaused(tx.BACKUPS)
            return original(requests)
        with patch.object(space,'require',side_effect=guard):
            with self.assertRaises(space.SpacePaused):tasks.apply(p,{key})
        self.assertFalse(tx.BACKUPS.exists());self.assertFalse(updates.HISTORY.exists())
        self.assertEqual((Path(self.rows[0]['folder'])/'song.ogg').read_bytes(),b'old audio')
        self.assertEqual(tasks.read(p['task_id'])['state'],'paused_space')
        tasks.apply(p,{key});self.assertFalse(tasks.pending(self.root))

    def test_apply_capacity_includes_backups_and_same_volume_temporary_files(self):
        source=self.base/'source';source.write_bytes(b'new replacement longer')
        target=Path(self.rows[0]['folder'])/'song.ogg';p=tx.plan([(source,target)],[target.parent])
        old=target.stat().st_size
        with patch.object(space.shutil,'disk_usage',return_value=SimpleNamespace(free=space.MARGIN+source.stat().st_size)):
            with self.assertRaises(space.SpacePaused):tx.apply(p)
        self.assertEqual(target.read_bytes(),b'old audio');self.assertFalse(tx.BACKUPS.exists())

    def test_unexpected_full_drive_during_apply_rolls_back_written_files(self):
        folder=Path(self.rows[0]['folder']);one=folder/'song.ogg';two=folder/'other.ogg';two.write_bytes(b'other original')
        incoming=self.base/'incoming';incoming.write_bytes(b'new content');p=tx.plan([(incoming,one),(incoming,two)],[folder]);original=tx.copy_atomic
        def copy(source,target,check_space=True):
            if Path(target)==two:raise OSError(errno.ENOSPC,'other process filled disk')
            return original(source,target,check_space=check_space)
        with patch.object(tx,'copy_atomic',side_effect=copy):
            with self.assertRaises(OSError):tx.apply(p)
        self.assertEqual(one.read_bytes(),b'old audio');self.assertEqual(two.read_bytes(),b'other original')
        self.assertTrue(list(tx.BACKUPS.glob('*/plan.json')));self.assertFalse(list(tx.BACKUPS.glob('*/complete')))


if __name__=='__main__':unittest.main(verbosity=2)
