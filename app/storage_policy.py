"""Session-owned downloads and reviewed retention of completed backup records."""
from pathlib import Path
import atexit,ctypes,json,os,shutil,time,uuid,re,subprocess,sys
from datetime import datetime
from games import HERE,registry,describe
from operation_lock import exclusive

ROOT=HERE/'cache/sessions'
_session=None
DAY=86400

def live(pid):
    if pid==os.getpid():return True
    try:
        from ctypes import wintypes as w
        kernel=ctypes.WinDLL('kernel32',use_last_error=True);kernel.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];kernel.OpenProcess.restype=w.HANDLE
        kernel.CloseHandle.argtypes=[w.HANDLE];kernel.GetExitCodeProcess.argtypes=[w.HANDLE,ctypes.POINTER(w.DWORD)]
        handle=kernel.OpenProcess(0x1000,False,pid)
        if not handle:return False
        try:
            result=w.DWORD();return bool(kernel.GetExitCodeProcess(handle,ctypes.byref(result)))and result.value==259
        finally:kernel.CloseHandle(handle)
    except(OSError,AttributeError,TypeError):return True

def remove_owned(path,base):
    path=Path(path);base=Path(base)
    if base.is_symlink()or base.is_junction()or path.parent.resolve()!=base.resolve()or path.is_symlink()or path.is_junction()or not path.resolve().is_relative_to(base.resolve()):raise ValueError('整理対象が管理フォルダの範囲外にあります。')
    for parent,dirs,files in os.walk(path,followlinks=False):
        if any((Path(parent)/n).is_symlink()or(Path(parent)/n).is_junction()for n in dirs+files):raise ValueError('シンボリックリンクやジャンクションを含む一時フォルダは自動削除の対象から除外されます。')
    shutil.rmtree(path)

def maintenance():
    if not ROOT.is_dir()or ROOT.is_symlink()or ROOT.is_junction():return
    for p in ROOT.iterdir():
        try:
            if not p.is_dir()or p.is_symlink()or p.is_junction():continue
            record=json.loads((p/'session.json').read_text(encoding='utf-8'))
            if live(record['pid']):continue
            if 'closed'not in record:
                record.update(closed=time.time(),failed=True,pid=0);(p/'session.json').write_text(json.dumps(record),encoding='utf-8');continue
            if time.time()-record['closed']<7*DAY:continue
            remove_owned(p,ROOT)
        except(OSError,ValueError,KeyError,TypeError):pass

def session():
    global _session
    if _session is None:
        maintenance();_session=ROOT/uuid.uuid4().hex;_session.mkdir(parents=True)
        (_session/'session.json').write_text(json.dumps(dict(pid=os.getpid(),started=time.time(),failed=False)),encoding='utf-8')
        atexit.register(finish)
    return _session

def workspace(prefix):
    p=session()/'work'/(prefix+uuid.uuid4().hex);p.mkdir(parents=True);return p

def cache():
    p=session()/'downloads';p.mkdir(exist_ok=True);return p

def restore_cached(key,destination):
    if not re.fullmatch('[a-f0-9]{64}',key):return
    destination=Path(destination)
    if not destination.resolve().is_relative_to(session().resolve()):return
    sources=[]
    for folder in ROOT.iterdir():
        if folder==_session or folder.is_symlink()or folder.is_junction():continue
        try:
            record=json.loads((folder/'session.json').read_text(encoding='utf-8'))
            stamp=record.get('closed',record.get('failed_at',record['started']))
            if not live(record['pid'])and time.time()-stamp<7*DAY:sources.append((stamp,folder/'downloads'))
        except(OSError,ValueError,KeyError):pass
    sources.append((0,HERE/'cache/ziv'))
    for stamp,source in sorted(sources,reverse=True):
        try:
            if(source/key).is_file()and(source/(key+'.json')).is_file():
                shutil.copy2(source/key,destination/key);shutil.copy2(source/(key+'.json'),destination/(key+'.json'));return
        except OSError:continue

def download_receipt(meta):
    try:
        path=HERE/'logs/download-history.json';path.parent.mkdir(exist_ok=True)
        rows=json.loads(path.read_text(encoding='utf-8'))if path.exists()else[]
        rows.append(dict(meta,time=datetime.now().astimezone().isoformat()))
        from material_transaction import replace
        replace(path,json.dumps(rows[-500:],ensure_ascii=False).encode('utf-8'))
    except(OSError,ValueError,TypeError):pass

def failed(error):
    if _session is None:return
    path=_session/'session.json';record=json.loads(path.read_text(encoding='utf-8'));record.update(failed=True,failed_at=time.time(),error=str(error)[-2000:]);path.write_text(json.dumps(record,ensure_ascii=False),encoding='utf-8')

def finish():
    global _session
    if _session is None or not _session.exists():return
    p=_session
    try:
        record=json.loads((p/'session.json').read_text(encoding='utf-8'))
        if record.get('failed'):
            record.update(pid=0,closed=time.time());(p/'session.json').write_text(json.dumps(record,ensure_ascii=False),encoding='utf-8')
        else:remove_owned(p,ROOT)
    except(OSError,ValueError,KeyError,TypeError):pass
    _session=None

def size(path):return sum(p.stat().st_size for p in path.rglob('*')if p.is_file()and not p.is_symlink())

def other_manager():
    env=os.environ.copy();env['MANAGER_MAINT_EXE']=sys.executable;env['MANAGER_MAINT_PID']=str(os.getpid())
    command="@(Get-CimInstance Win32_Process | Where-Object {$_.ExecutablePath -eq $env:MANAGER_MAINT_EXE -and $_.ProcessId -ne [int]$env:MANAGER_MAINT_PID}).Count"
    try:
        p=subprocess.run(['powershell.exe','-NoProfile','-Command',command],env=env,capture_output=True,text=True,timeout=15,creationflags=subprocess.CREATE_NO_WINDOW)
        return p.returncode!=0 or int(p.stdout.strip())>0
    except(OSError,ValueError,subprocess.TimeoutExpired):return True

def candidates(base=HERE):
    """Protect incomplete transactions, restoration in progress, and all live state."""
    base=Path(base);roots=[];course_owners={}
    for folder in (base/'backups').iterdir()if(base/'backups').is_dir()else[]:
        if folder.is_dir():
            if any((folder/n).exists()for n in('complete','plan.json','transaction.json','registration.json')):roots.append(folder)
            else:roots.extend(p for p in folder.iterdir()if p.is_dir())
    if base.resolve()==HERE.resolve():
        from course_references import history
        for game in registry()['games']:
            area=history(game['root'])
            if area.is_dir():
                for folder in area.iterdir():
                    if folder.is_dir():roots.append(folder);course_owners[str(folder.resolve())]=game['label']
    records=[]
    for folder in roots:
        if folder.is_symlink()or folder.is_junction():continue
        source=next((folder/n for n in('plan.json','transaction.json','registration.json')if(folder/n).is_file()),None)
        if source is None:continue
        try:
            data=json.loads(source.read_text(encoding='utf-8'));games=data.get('roots')or[data.get('root','')];games=games if isinstance(games,list)else[games]
            course_owner=course_owners.get(str(folder.resolve()))
            if course_owner:games=[course_owner]
            names=[Path(g).name for g in games if g];action=data.get('description')or('コース参照の変更・退避'if course_owner else folder.parent.name)
            if not names and base.resolve()==HERE.resolve():
                sample=[Path(c['path']).resolve()for c in data.get('changes',[])[:32]if c.get('path')]
                for game in registry()['games']:
                    areas=[Path(game[k]).resolve()for k in('root','save','themes','noteskins')if game.get(k)]
                    if any(p.is_relative_to(a)for p in sample for a in areas):names.append(game['label'])
                games=names
            complete=(folder/'complete').exists()or bool(course_owner and(folder/'applied').exists())
            protect=not complete or(folder/'restoring.json').exists()and not(folder/'restored').exists()
            stamp=folder.stat().st_mtime;signature=max((p.stat().st_mtime_ns for p in folder.rglob('*')if p.is_file()),default=0);records.append(dict(path=str(folder.resolve()),base=str(folder.parent.resolve()),name=action,games=' / '.join(names)or'共有素材・設定',date=datetime.fromtimestamp(stamp).strftime('%Y-%m-%d %H:%M'),stamp=stamp,signature=signature,size=size(folder),protected=protect,reason='未完了・復元中'if protect else'',group=(folder.parent.name,action,tuple(games))))
        except(OSError,ValueError,TypeError):continue
    groups={r['group']for r in records}
    for group in groups:
        rows=sorted((r for r in records if r['group']==group and not r['protected']),key=lambda r:r['stamp'],reverse=True)
        for i,r in enumerate(rows):
            if i<3 or time.time()-r['stamp']<30*DAY:r.update(protected=True,reason='最新3世代・30日以内')
            else:r['reason']='整理候補'
    legacy=base/'cache/ziv'
    if legacy.is_dir()and not legacy.is_junction()and not legacy.is_symlink():
        unknown=any(not re.fullmatch(r'[a-f0-9]{64}(?:\.json|\.part)?',p.name)or not p.is_file()or p.is_symlink()for p in legacy.iterdir())
        occupied=other_manager()if base.resolve()==HERE.resolve()else False
        stamp=legacy.stat().st_mtime
        records.append(dict(path=str(legacy.resolve()),base=str(legacy.parent.resolve()),name='旧ダウンロードキャッシュ',games='Manager',date=datetime.fromtimestamp(stamp).strftime('%Y-%m-%d %H:%M'),stamp=stamp,signature=max((p.stat().st_mtime_ns for p in legacy.iterdir()),default=0),size=size(legacy),protected=unknown or occupied,reason='使用中・判定不可'if unknown or occupied else'整理候補',group=('download',)))
    return sorted(records,key=lambda r:r['stamp'],reverse=True)

@exclusive('Content')
def cleanup(reviewed,base=HERE):
    if Path(base).resolve()==HERE.resolve()and other_manager():raise ValueError('他の管理ツール画面や入力受付プロセスを終了してから実行してください。')
    current={r['path']:r for r in candidates(base)}
    for row in reviewed:
        now=current.get(row['path'])
        if not now or now['protected']or now!=row:raise ValueError('保管データの状態が変化しました。整理候補をもう一度確認してください。')
    for row in reviewed:remove_owned(Path(row['path']),Path(row['base']))

def open_dialog(app):
    import tkinter as tk
    from tkinter import ttk
    import setup_messages as msg
    from setup_windows import attach
    if app.busy:return
    window=attach(app,tk.Toplevel(app.window));window.title('保管データの整理');window.geometry('980x590');body=ttk.Frame(window,padding=12);body.pack(fill='both',expand=True)
    ttk.Label(body,text='未完了の楽曲更新は保持します。それ以外の作業用の一時ダウンロードは正常終了時に自動削除されます（エラー発生時は7日間保持）。元のZIPファイルや導入済みの素材は削除されません。バックアップは最新3世代および作成から30日以内のものが保護されます。',wraplength=920).pack(anchor='w')
    status=tk.StringVar(value='バックアップを確認中…');ttk.Label(body,textvariable=status).pack(anchor='w',pady=6)
    tree=app.table(body,('check','date','name','games','size','reason'),('✓','日時','操作','対象','容量','状態'),(35,140,220,220,95,190),12);checked=set();rows=[]
    def render():
        tree.delete(*tree.get_children())
        for i,r in enumerate(rows):tree.insert('','end',iid=str(i),values=('☑'if i in checked else'☐',r['date'],r['name'],r['games'],f"{r['size']/1024**2:.1f} MiB",r['reason']))
        remove.configure(state='normal'if checked else'disabled',style='Accent.TButton'if checked else'TButton')
    def loaded(value):
        if not window.winfo_exists():return
        rows[:]=value;status.set(str(sum(not r['protected']for r in rows))+'件の整理候補');render()
    def toggle(event):
        key=tree.identify_row(event.y)
        if key and not rows[int(key)]['protected']:
            i=int(key)
            if i in checked:checked.remove(i)
            else:checked.add(i)
            render()
    tree.bind('<Button-1>',toggle)
    from table_helpers import range_checks
    range_checks(tree,lambda keys:(checked.update(int(k)for k in keys if not rows[int(k)]['protected']),render()),lambda:app.busy)
    def run():
        if app.busy:return
        selected=[rows[i]for i in checked]
        if selected and msg.askokcancel('バックアップの整理',f'{len(selected)}件（計 {sum((r['size'] for r in selected)) / 1024 ** 2:.1f} MiB）の古いバックアップを削除します。削除したバックアップからは元に戻せなくなります。',parent=window):app.work(lambda:cleanup(selected),lambda _:(checked.clear(),app.work(candidates,loaded)))
    remove=ttk.Button(body,text='選択した古いバックアップを削除',command=run,state='disabled');remove.pack(side='right',pady=10)
    app.work(candidates,loaded);return window
