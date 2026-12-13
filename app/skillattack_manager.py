from games import game_path, describe
"""Japanese SkillAttack settings and staged cache rebuilds."""
import base64
import json
from datetime import datetime
from pathlib import Path
import re
import subprocess
import tempfile
import queue
import time
import os
import tkinter as tk
from tkinter import ttk

from material_transaction import replace, stopped
from setup_windows import attach, center_on_workarea
import setup_messages as messages

RUNTIME = Path(__file__).parent / 'runtime/skillattack'
PREFECTURES = '北海道 青森県 岩手県 宮城県 秋田県 山形県 福島県 茨城県 栃木県 群馬県 埼玉県 千葉県 東京都 神奈川県 新潟県 富山県 石川県 福井県 山梨県 長野県 岐阜県 静岡県 愛知県 三重県 滋賀県 京都府 大阪府 兵庫県 奈良県 和歌山県 鳥取県 島根県 岡山県 広島県 山口県 徳島県 香川県 愛媛県 高知県 福岡県 佐賀県 長崎県 熊本県 大分県 宮崎県 鹿児島県 沖縄県'.split()
AREAS = {f'JP-{i:02}': name for i, name in enumerate(PREFECTURES, 1)}
AREAS.update(dict(zip(('CTY-JP','CTY-HK','CTY-KR','CTY-TW','CTY-TH','CTY-SG','CTY-PH','CTY-ID','CTY-AU','CTY-NZ','CTY-CA','CTY-US','CTY-EU','CTY-OVERSEAS'), '日本 香港 韓国 台湾 タイ シンガポール フィリピン インドネシア オーストラリア ニュージーランド カナダ アメリカ ヨーロッパ 海外'.split())))


def directory(root):
    return game_path(root, 'Save/SkillAttack')


def config(root):
    path = directory(root) / 'manager-display.tsv'
    if not path.exists():
        legacy = game_path(root, 'Save/UserPrefs/DDR A3 - Advanced Iteration/SkillAttackArea.cfg')
        code = legacy.read_text(encoding='utf-8-sig').strip().strip('"') if legacy.is_file() else ''
        return ([code] if code else []), {}
    rows = [line.split('\t') for line in path.read_text(encoding='utf-8').splitlines()]
    return [r[1] for r in rows if len(r)==2 and r[0]=='area'], {r[1]: r[2:] for r in rows if len(r)==4 and r[0]=='alias'}


def save(root, areas, aliases):
    stopped()
    d = directory(root);d.mkdir(parents=True, exist_ok=True)
    path = d / 'manager-display.tsv'
    if path.exists():replace(d/'manager-display.previous.tsv', path.read_bytes())
    rows = ['version\t1', *['area\t'+a for a in areas]]
    rows += ['\t'.join(('alias', code, *value)) for code, value in sorted(aliases.items())]
    replace(path, ('\n'.join(rows)+'\n').encode('utf-8'))


def rival_candidates(root):
    path = directory(root) / 'manager-rivals.tsv'
    if path.is_file():
        return sorted(set(re.findall(r'(?m)^rival\t([0-9]{8})$', path.read_text(encoding='utf-8-sig'))))
    # Carry forward existing profile selections until the first explicit pool save.
    codes = set()
    for profile in (game_path(root, 'Save/LocalProfiles')).glob('*/DDRProfileData.lua'):
        codes.update(re.findall(r'\["Rival[123]"\]\s*=\s*"SA:([0-9]{8})"', profile.read_text(encoding='utf-8-sig')))
    return sorted(codes)


def save_rival_candidates(root, codes):
    stopped()
    if any(not re.fullmatch(r'[0-9]{8}', c) for c in codes):
        raise ValueError('ダンサーコードは8桁の数字で入力してください。')
    path = directory(root)/'manager-rivals.tsv'
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():replace(path.with_name('manager-rivals.previous.tsv'), path.read_bytes())
    replace(path, ('version\t1\n'+''.join('rival\t'+c+'\n' for c in sorted(set(codes)))).encode('utf-8'))


def dancers(root):
    path=directory(root)/'dancers.json'
    return json.loads(path.read_text(encoding='utf-8-sig')) if path.is_file() else {}


def candidate_warning(root):
    """Explain when a saved candidate still has no generated, selectable data."""
    codes=set(rival_candidates(root))
    if not codes:return ''
    folder=directory(root);path=folder/'sa_top.lua'
    raw=path.read_text(encoding='utf-8-sig')if path.is_file()else ''
    rivals=raw.split('rivals = {',1)[-1]if 'rivals = {'in raw else ''
    quoted=r'"(?:\\.|[^"\\])*"'
    generated=set(re.findall(r'\["([0-9]{8})"\]\s*=\s*\{\s*name='+quoted+r'\s*,\s*(?:area='+quoted+r'\s*,\s*)?charts\s*=\s*\{\s*\[',rivals))
    missing=codes-generated
    if not missing:return ''
    uncached=[c for c in missing if not(folder/'db'/('score_'+c+'.txt')).is_file()]
    if uncached:return 'RIVAL候補のスコアデータが未取得です。「サーバーから更新」を実行してください。'
    return 'RIVAL候補に、このゲームの楽曲・譜面と対応するスコアがありません。選択肢には対応する記録がある候補だけが表示されます。'


def rebuild(root, offline, progress=None):
    stopped()
    d = directory(root);d.mkdir(parents=True, exist_ok=True)
    areas, _ = config(root)
    quote = lambda t: "'" + str(t).replace("'", "''") + "'"
    script = RUNTIME / 'Tools_skillattack.ps1'
    with tempfile.TemporaryDirectory(dir=d) as tmp:
        output = Path(tmp) / 'sa_top.lua'
        command = f"$ProgressPreference='SilentlyContinue'; & {quote(script)} -TargetRoot {quote(root)} -DataDir {quote(d)} -Out {quote(output)}"
        if offline:command += ' -Offline'
        if areas:command += ' -Area @(' + ','.join(map(quote, areas)) + ')'
        rivals=rival_candidates(root)
        if rivals:command += ' -Rival @(' + ','.join(map(quote, rivals)) + ')'
        # Redirect Write-Host's information stream before PowerShell serializes it
        # to CLIXML; use plain console lines for both live progress and the log.
        command += ' *>&1 | ForEach-Object { [Console]::WriteLine($_.ToString()) }; if ($LASTEXITCODE) { exit $LASTEXITCODE }'
        encoded = base64.b64encode(command.encode('utf-16-le')).decode('ascii')
        with (d/'manager-last.log').open('wb') as log:
            process=subprocess.Popen(['powershell.exe','-NoProfile','-ExecutionPolicy','RemoteSigned','-OutputFormat','Text','-EncodedCommand',encoded], cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                for line in process.stdout:
                    log.write(line);log.flush()
                    if progress:progress(line.decode('utf-8',errors='replace').strip())
                code=process.wait()
            finally:
                process.stdout.close()
                if process.poll()is None:process.terminate();process.wait()
        if code or not output.is_file():
            raise RuntimeError('順位データを再生成できませんでした（前回のデータは保持されています）。「ログを開く」から詳細を確認してください。')
        raw = output.read_bytes()
        if not raw.lstrip().startswith((b'--', b'return')) or b'national' not in raw:
            raise ValueError('生成された順位データの形式を確認できませんでした。')
        stopped()
        if (d/'sa_top.lua').is_file():replace(d/'sa_top.previous.lua',(d/'sa_top.lua').read_bytes())
        replace(d/'sa_top.lua', raw)
    return '順位データを更新しました。'


def build(app, pane):
    footer = ttk.Frame(pane);footer.pack(side='bottom', fill='x')
    status = tk.StringVar(master=pane)
    from setup_windows import fit_note
    status_label=ttk.Label(pane,textvariable=status);status_label.pack(fill='x',anchor='w',pady=5);fit_note(status_label)
    state=tk.StringVar(master=pane);state_label=ttk.Label(pane,textvariable=state);state_label.pack(fill='x',anchor='w',pady=(0,5));fit_note(state_label)
    progress=ttk.Progressbar(pane,mode='indeterminate')
    job={'running':False,'events':queue.Queue(),'timer':None,'started':0,'phase':'','controls':[]}
    from skillattack_roster import Roster,needs_rebuild,prepare,latest_backup
    import content_transaction as tx
    def root():return Path(app.path.get()).resolve()
    def changes():
        if not hasattr(app,'skillattack'):return
        dirty=roster.dirty();save_button.configure(style='Accent.TButton'if dirty else'TButton',state='normal'if dirty else'disabled')
        if not job['running']:
            offline_button.configure(style='Accent.TButton'if ready_data()and(needs_rebuild(directory(root()))or dirty)else'TButton')
            if dirty:state.set('未保存の変更があります。「変更を保存」で反映してください。');state_label.configure(foreground='#995b00')
    roster=Roster(app,pane,changes)
    def ready_data():
        d=directory(root());return (d/'dancers.json').is_file()and(d/'cache/master_music.txt').is_file()and(d/'db').is_dir()
    def load(*_,reset=False):
        roster.load(root(),reset=reset);p=directory(root())/'sa_top.lua'
        status.set('全国1位・エリア1位・RIVAL記録をゲーム内に反映します。最終生成日時：'+(datetime.fromtimestamp(p.stat().st_mtime).strftime('%Y-%m-%d %H:%M')if p.is_file()else'なし'))
        ready=ready_data()
        if not job['running']:
            offline_button.configure(style='Accent.TButton'if ready and needs_rebuild(directory(root()))else'TButton',state='normal'if ready else'disabled')
            online_button.configure(style='TButton'if ready else'Accent.TButton')
            state.set('保存済みデータを読み込みました。必要に応じて順位データの再生成を実行できます。'if ready else'保存済みデータが不足しています。「サーバーから更新」を実行するか、Save/SkillAttack フォルダを確認してください。');state_label.configure(foreground='#14765d'if ready else'#995b00')
        changes()
    def store(after=None):
        if app.busy:return
        if roster.editor:
            roster.editor.event_generate('<Return>')
            if roster.editor:return
        r=root();areas,aliases,codes=roster.snapshot()
        try:plan=prepare(r,areas,aliases,codes)
        except ValueError as error:messages.showerror('SkillAttack',str(error),parent=pane);return
        if not plan['changes']:
            if after:after()
            return
        if not messages.askokcancel('SkillAttack','表示設定とRIVAL候補をまとめて保存します。\n対象エリア：'+str(len(areas))+'件 ／ 表示名の上書き：'+str(len(aliases))+'人 ／ RIVAL候補：'+str(len(codes))+'人\n※各プロフィールのRIVAL 1～3選択自体は変更されません。',parent=pane):return
        def done(_):
            load(reset=True)
            if after:after()
            elif ready_data():generate(True)
            else:
                state.set('設定を保存しました。ゲーム内へ反映するには「サーバーから更新」を実行してください。');state_label.configure(foreground='#995b00')
        app.work(lambda:tx.apply(plan),done)
    def generate(offline):
        if job['running']or app.busy:
            if not job['running']:state.set('別の処理が実行中です。完了してから再生成してください。')
            return
        if roster.editor:
            roster.editor.event_generate('<Return>')
            if roster.editor:return
        if roster.dirty():store(after=lambda:generate(offline));return
        r=root()
        job.update(running=True,events=queue.Queue(),started=time.monotonic(),phase='保存済みデータを読み込んでいます'if offline else'サーバーの更新を確認しています')
        state_label.configure(foreground='#087f91');progress.pack(fill='x',after=state_label,pady=(0,8));progress.start(15)
        job['controls']=[(c,c.instate(['disabled']))for c in descendants(pane)if isinstance(c,(ttk.Button,ttk.Entry,ttk.Combobox))]
        for control,_ in job['controls']:control.state(['disabled'])
        active=offline_button if offline else online_button;active.configure(text='再生成中…'if offline else'更新中…')
        def tick():
            if not job['running']or not pane.winfo_exists():return
            try:
                while True:
                    line=job['events'].get_nowait()
                    if line.startswith('song folder:'):job['phase']='曲フォルダを照合しています'
                    elif line.startswith('songs:'):job['phase']='スコアを集計しています'
                    elif line.startswith('  db:')or line.startswith('db:'):job['phase']='順位を計算しています'
                    elif line.startswith('compute:'):job['phase']='順位データを書き出しています'
            except queue.Empty:pass
            state.set('処理中：'+job['phase']+' ／ 経過 '+str(int(time.monotonic()-job['started']))+'秒')
            job['timer']=pane.after(250,tick)
        tick()
        def run():
            try:return True,rebuild(r,offline,job['events'].put)
            except Exception as error:return False,app.friendly(str(error))if hasattr(app,'friendly')else str(error)
        def done(result):
            job['running']=False
            if job['timer']:pane.after_cancel(job['timer']);job['timer']=None
            progress.stop();progress.pack_forget()
            for control,disabled in job['controls']:
                if control.winfo_exists():control.state(['disabled']if disabled else['!disabled'])
            offline_button.configure(text='手元のデータで再生成');online_button.configure(text='サーバーから更新')
            load();ok,message=result
            warning=candidate_warning(r)if ok else ''
            hint=warning or ('ゲームを起動中の場合は、次のプレイ開始時に反映されます。'if ok else '')
            state.set(('完了：'if ok else'失敗：')+message+' ／ 経過 '+str(int(time.monotonic()-job['started']))+'秒'+(('\n'+hint)if hint else ''))
            state_label.configure(foreground='#995b00'if warning else'#14765d'if ok else'#ae3932')
        app.work(run,done)
    def undo():
        if app.busy:return
        folder=latest_backup(directory(root()))
        if folder is None:
            d=directory(root());legacy=[(d/(name+'.previous.tsv'),d/(name+'.tsv'))for name in ('manager-display','manager-rivals')if(d/(name+'.previous.tsv')).is_file()]
            if not legacy:messages.showinfo('SkillAttack','復元できるバックアップが見つかりません。',parent=pane);return
            plan=tx.plan(legacy,[d],'SkillAttack旧形式の設定復元')
            if messages.askokcancel('SkillAttack','旧形式のバックアップから表示設定とRIVAL候補を復元します（未保存の編集内容は破棄されます）。',parent=pane):app.work(lambda:tx.apply(plan),lambda _:load(reset=True))
            return
        if messages.askokcancel('SkillAttack','前回保存する前の表示設定とRIVAL候補へ戻します（未保存の編集内容は破棄されます）。',parent=pane):app.work(lambda:tx.restore(folder),lambda _:load(reset=True))

    def descendants(parent):
        for child in parent.winfo_children():yield child;yield from descendants(child)
    buttons=[]
    for title,command,hint in (('手元のデータで再生成',lambda:generate(True),'保存済みのスコアデータから順位を再生成します（通信は行いません）'),('サーバーから更新',lambda:generate(False),'SkillAttackサーバーから最新データを取得して順位を再生成します'),('直前の設定を復元',undo,'表示設定とRIVAL候補を前回保存する前の状態へ戻します'),('変更を保存',store,'編集した対象エリア・ゲーム内表示名・RIVAL候補をファイルへ保存します')):
        button=ttk.Button(footer,text=title,command=command);button.pack(side='left',padx=4);buttons.append(button);messages.tooltip(button,hint)
    offline_button,online_button,restore_button,save_button=buttons
    def open_log():
        path=directory(root())/'manager-last.log'
        if path.is_file():os.startfile(path)
        else:messages.showinfo('SkillAttack','まだ実行ログがありません。',parent=pane)
    log_button=ttk.Button(footer,text='ログを開く',command=open_log);log_button.pack(side='left',padx=4)
    from types import SimpleNamespace
    app.skillattack=SimpleNamespace(status=state,job=job,offline_button=offline_button,online_button=online_button,progress=progress,roster=roster,save_button=save_button,load=load)
    def cleanup(event):
        if event.widget==pane and job['timer']:pane.after_cancel(job['timer']);job['timer']=None
    pane.bind('<Destroy>',cleanup,add='+')
    app.path.trace_add('write',load);load()
