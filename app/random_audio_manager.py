from games import game_path, describe
"""Configure the song-local RandomAudio bridge from a reviewed duplicate pair."""
from collections import Counter
from pathlib import Path
import importlib.util
import json
import os
import re
import shutil
import tkinter as tk
from tkinter import ttk
import uuid

import course_references as courses
import library_backend as library
from material_check import engine_version
from material_transaction import replace, stopped
from optional_songs import song_roots
from setup_windows import attach, center_on_workarea
import setup_messages as messages

WORKER = Path(__file__).parent/'runtime/random-audio/worker.py'
TIMING = re.compile(r'#(NOTEDATA|OFFSET|BPMS|STOPS|FREEZES|DELAYS|WARPS|TIMESIGNATURES|TICKCOUNTS|COMBOS|SPEEDS|SCROLLS|FAKES|ATTACKS):([^;]*);',re.I)
spec = importlib.util.spec_from_file_location('random_audio_worker', WORKER)
worker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)


def inspect(root, a, b):
    if not preview_supported(root):raise ValueError('使用中のテーマに試聴用の互換修正が必要です。テーマを更新してください。')
    from simfile_equivalence import compare_files
    report=compare_files(a['SimPath'],b['SimPath'])
    mounted=worker.songs_roots(root,None)
    if not any(Path(a['Dir']).resolve().is_relative_to(base) for base in mounted.values()):
        raise ValueError('統合先の追加Songsフォルダをゲーム内のパスに対応付けられません。')
    for row in (a,b):
        directory = library.validate_song(root,row['Dir'])
        media = Path(row['MusicPath']).resolve()
        if media.parent!=directory or media.suffix.lower()!='.ogg':
            raise ValueError('曲フォルダ直下の .ogg 音源ファイルのみ対応しています。')
        worker.read_ogg(media)
        text,_=library.decode(Path(row['SimPath']).read_bytes())
        chart_sections=re.split(r'(?i)#NOTEDATA\s*:',text)[1:]
        if any(re.search(r'(?i)#MUSIC\s*:\s*[^;\s][^;]*;',section) for section in chart_sections):
            raise ValueError('譜面ごとに音源を指定している曲は一本化できません。')
    sim=Path(a['SimPath'])
    if sim.suffix.lower() not in ('.sm','.ssc'):raise ValueError('SMまたはSSC譜面を選択してください。')
    charts=[p for p in sim.parent.iterdir()if p.suffix.lower()in ('.sm','.ssc')]
    if len(charts)!=1:raise ValueError('同じ曲フォルダに複数のSM・SSCがあります。統合先の譜面を1つに整理してください。')
    return report


def history(root):return game_path(root, 'Save/SongManager/random-audio-history')


def plan(root, a, b, disposition, rules, rows):
    equivalence=inspect(root,a,b)
    target = Path(a['Dir']).resolve();source = Path(b['Dir']).resolve()
    if target==source or (target/'Random').exists():
        raise ValueError('別の曲を選ぶか、既存のランダム音源設定を復元してください。')
    if disposition=='hide' and not (engine_version(root) or '').startswith('0.5.0'):
        raise ValueError('選曲画面での非表示機能は OutFox 0.5.0 で利用できます。')
    uses=[];course_changes=[];catalog=courses.Catalog(rows)
    if disposition!='keep':
        for course in courses.scan(root,catalog):
            edits=[]
            for i,slot in enumerate(course['slots'],1):
                candidates=slot['eligible'] if slot['dynamic'] else slot['matches']
                if any(Path(s['Dir']).resolve()==source for s in candidates) and (not slot['dynamic'] or len(candidates)==1):
                    target_matches=catalog.matches(catalog.token(a))
                    pair={source,target}
                    if (slot['dynamic']or any(c in catalog.token(a)for c in ':;\\\r\n')or not catalog.eligible(a,slot['difficulty'],slot['style'])
                        or any(Path(s['Dir']).resolve()not in pair for s in candidates)
                        or len(target_matches)!=1 or Path(target_matches[0]['Dir']).resolve()!=target):
                        uses.append(f"{course['title']} #{i}")
                    else:edits.append((slot['start'],slot['end'],catalog.token(a)))
            if edits:
                text=course['text']
                for start,end,value in sorted(edits,reverse=True):text=text[:start]+value+text[end:]
                course_changes.append(dict(path=str(course['path']),before=course['raw'],after=text.encode(course['encoding'])))
        if uses:raise ValueError('コースの参照先を統合先へ自動変更できません。先に参照先を修復するか、統合元の曲を残す設定にしてください。\n'+'\n'.join(uses[:20]))
    sim=Path(a['SimPath']).resolve();original=sim.read_bytes();text,encoding=library.decode(original)
    converted_from=None
    if sim.suffix.lower()=='.sm':
        from song_updates import _sm_to_ssc
        from simfile_equivalence import parse,compare_parsed
        raw=_sm_to_ssc(text.encode('utf-8'));converted_text=raw.decode('utf-8')
        compare_parsed(parse(text),parse(converted_text))
        converted_from=sim;sim=sim.with_suffix('.ssc');text=converted_text;encoding='utf-8'
        if sim.exists():raise ValueError('変換先SSCが既に存在します。')
    segments=re.split(r'(?i)(#NOTEDATA\s*:|#NOTES\s*:)',text,maxsplit=1)
    header=segments[0];preview_config=preview_settings(header,target/'Random/original.ogg')
    preview='#PREVIEW:Random/preview.wav;'
    if re.search(r'(?im)^\s*#PREVIEW\s*:[^;]*;',header):
        header=re.sub(r'(?im)^([ \t]*)#PREVIEW\s*:[^;]*;',lambda m:m[1]+preview,header)
    else:header=preview+('\r\n' if '\r\n' in text else '\n')+header
    prefs=game_path(root, 'Save/Preferences.ini');pref_before=pref_after=virtual=None
    if disposition=='hide':
        mount=next((r for r in song_roots(root) if source.is_relative_to(r)),None)
        worker_roots=worker.songs_roots(root,None)
        label=next((name for name,path in worker_roots.items() if path==mount),None)
        if not label:raise ValueError('ゲーム内の曲パスを1つに特定できません。')
        virtual=f'{label.split("#",1)[0]}/{source.relative_to(mount).as_posix()}/'
        if ';' in virtual:raise ValueError('非表示設定に使えない曲パスです。')
        pref_before=prefs.read_bytes();pref,enc=library.decode(pref_before)
        match=re.search(r'(?im)^(DisabledSongs=)([^\r\n]*)',pref)
        if not match:raise ValueError('DisabledSongsを確認できません。')
        keys=[x for x in match[2].split(';') if x]
        normalized=lambda s:s.replace('\\','/').strip('/').casefold()
        if normalized(virtual) not in {normalized(s) for s in keys}:keys.append(virtual)
        pref_after=(pref[:match.start(2)]+';'.join(keys)+pref[match.end(2):]).encode(enc)
    return dict(root=root,a=a,b=b,rows=rows,mode=disposition,rules=rules,target=target,source=source,sim=sim,virtual=virtual,course_changes=course_changes,
                original=original,converted_from=converted_from,equivalence=equivalence,preview=preview_config,after=(header+''.join(segments[1:])).encode(encoding),pref_before=pref_before,pref_after=pref_after,
                audio=[courses.fingerprint(Path(r['MusicPath']).read_bytes()) for r in (a,b)])


def refresh_song_cache(root,folder):
    from song_cache_refresh import invalidate
    from managed_updates import record_paths
    invalidate(root,folder)
    record_paths([folder])

def preview_settings(text,source):
    import math
    header=re.split(r'(?i)#(?:NOTEDATA|NOTES)\s*:',text,maxsplit=1)[0]
    def number(tag,default):
        match=re.search(r'(?im)^\s*#'+tag+r'\s*:([^;]*);',header)
        value=float(match[1].strip())if match else default
        if not math.isfinite(value):raise ValueError('試聴の開始位置・長さが不正です。')
        return value
    return dict(source=str(source),start=max(0,number('SAMPLESTART',0)),length=number('SAMPLELENGTH',15))

def preview_supported(root):
    try:
        d=describe(root);path=game_path(root,'Appearance/Themes/'+d['theme']+'/Scripts/07 RandomAudio.lua')
        return 'function DDRRandomAudioPreviewStart(' in path.read_text(encoding='utf-8-sig')
    except (OSError,ValueError):return False

def make_preview(folder,settings):
    from random_audio_preview import render
    destination=Path(folder)/'preview.wav';temporary=destination.with_name('.preview-'+uuid.uuid4().hex+'.wav')
    try:
        render(settings['source'],temporary,settings['start'],settings['length'])
        os.replace(temporary,destination)
    finally:temporary.unlink(missing_ok=True)
    return courses.fingerprint(destination.read_bytes())

class PreviewMigrationConflict(ValueError):
    """An optional legacy preview migration would overwrite changed content."""


def repair_preview(root,sim):
    """Upgrade only the managed full-file preview, retaining restoration history."""
    raw=sim.read_bytes();text,encoding=library.decode(raw)
    pattern=r'(?im)^([ \t]*)#PREVIEW\s*:\s*Random/(original\.ogg|preview\.wav)\s*;'
    match=re.search(pattern,text)
    if not match:return False
    stopped();folder=sim.parent/'Random'
    from games import registry
    histories={history(root)}
    for game in registry()['games']:
        try:histories.add(history(game['root']))
        except (OSError,ValueError):continue
    records=[]
    candidates={p.resolve()for folder in histories for p in folder.glob('*/record.json')}
    for record in candidates:
        if not(record.parent/'applied').exists():continue
        data=json.loads(record.read_text(encoding='utf-8'))
        if Path(data.get('sim','')).resolve()==sim.resolve():
            if data.get('after')!=courses.fingerprint(raw):
                if match[2].lower()=='preview.wav':return False
                raise PreviewMigrationConflict('ランダム化後に譜面が編集されています。試聴修正を中止しました。')
            records.append((record,record.read_bytes(),data))
    preview=folder/'preview.wav';prior=preview.read_bytes()if preview.exists()else None
    if match[2].lower()=='preview.wav':
        if not records:return False
        if all(data.get('preview_version',0)>=2 for _,_,data in records):return False
        if prior is not None and any(data.get('preview_sha256')!=courses.fingerprint(prior)for _,_,data in records):
            raise PreviewMigrationConflict('適用後に試聴音源が変更されています。')
    elif prior is not None:raise PreviewMigrationConflict('試聴用ファイルが既に存在します。内容を確認してください。')
    backup=history(root)/('preview-'+uuid.uuid4().hex);backup.mkdir(parents=True)
    (backup/'before.ssc').write_bytes(raw)
    if prior is not None:(backup/'before-preview.wav').write_bytes(prior)
    updated=re.sub(pattern,lambda m:m[1]+'#PREVIEW:Random/preview.wav;',text).encode(encoding)
    try:
        digest=make_preview(folder,preview_settings(text,folder/'original.ogg'))
        replace(sim,updated)
        for record,before,data in records:
            data.update(after=courses.fingerprint(updated),preview_sha256=digest,preview_version=2)
            replace(record,json.dumps(data,ensure_ascii=False).encode('utf-8'))
        (backup/'migration.json').write_text(json.dumps(dict(sim=str(sim),after=courses.fingerprint(updated),preview_sha256=digest)),encoding='utf-8')
    except BaseException:
        if sim.read_bytes()==updated:replace(sim,raw)
        if prior is None:preview.unlink(missing_ok=True)
        else:replace(preview,prior)
        for record,before,data in records:replace(record,before)
        raise
    return True


def refresh_installed_caches(root):
    """One-time repair for managed SSCs created before cache invalidation existed."""
    state_path=Path(__file__).with_name('random-audio-cache-state.json')
    try:state=json.loads(state_path.read_text(encoding='utf-8'))
    except (OSError,ValueError):state={}
    changed=False;deferred=[]
    for base in song_roots(root):
        for settings in base.glob('*/*/Random/selection.tsv'):
            folder=settings.parent.parent
            if not(settings.parent/'original.ogg').is_file():continue
            charts=list(folder.glob('*.ssc'))
            if len(charts)!=1:continue
            sim=charts[0]
            try:
                repaired=repair_preview(root,sim)if preview_supported(root)else False
            except PreviewMigrationConflict as error:
                # Preview migration is optional. Retain changed files and still
                # invalidate stale song caches before allowing the game to load.
                repaired=False
                deferred.append(dict(sim=str(sim.resolve()),reason=str(error)))
            key=str(Path(root).resolve())+'|'+str(sim.resolve())
            digest=courses.fingerprint(sim.read_bytes())
            if state.get(key)==digest and not repaired:continue
            refresh_song_cache(root,folder);state[key]=digest;changed=True
    if changed:replace(state_path,json.dumps(state,ensure_ascii=False).encode('utf-8'))
    report=state_path.parent/'logs/random-preview-migration.json'
    if deferred or report.exists():
        report.parent.mkdir(parents=True,exist_ok=True)
        replace(report,json.dumps(dict(root=str(Path(root).resolve()),deferred=deferred),ensure_ascii=False,indent=2).encode('utf-8'))


def apply(proposal):
    stopped()
    p=proposal;root=p['root']
    if plan(root,p['a'],p['b'],p['mode'],p['rules'],p['rows'])!=p:
        raise ValueError('確認後に曲データまたは設定が変更されました。もう一度確認してください。')
    backup=history(root)/uuid.uuid4().hex;backup.mkdir(parents=True)
    sim=p['sim'];folder=p['target']/'Random';prefs=game_path(root, 'Save/Preferences.ini')
    (backup/'before.ssc').write_bytes(p['original'])
    course_records=[]
    for index,change in enumerate(p['course_changes']):
        (backup/f'course-{index}.before').write_bytes(change['before'])
        course_records.append(dict(path=change['path'],before=courses.fingerprint(change['before']),after=courses.fingerprint(change['after'])))
    if p['pref_before'] is not None:(backup/'before.ini').write_bytes(p['pref_before'])
    (backup/'record.json').write_text(json.dumps(dict(sim=str(sim),folder=str(folder),source=str(p['source']),music=p['a']['MusicPath'],
        mode=p['mode'],converted_from=str(p['converted_from'])if p['converted_from']else None,virtual=p['virtual'],audio=p['audio'],courses=course_records,after=courses.fingerprint(p['after']),preferences=courses.fingerprint(p['pref_after']) if p['pref_after'] is not None else None),ensure_ascii=False),encoding='utf-8')
    created=False
    try:
        folder.mkdir()
        created=True
        for row,name,expected in zip((p['a'],p['b']),('original.ogg','alternate.ogg'),p['audio']):
            raw=worker.read_ogg(Path(row['MusicPath']))
            if courses.fingerprint(raw)!=expected:raise ValueError('音源が変更されました。')
            (folder/name).write_bytes(raw)
        preview_sha=make_preview(folder,p['preview'])
        record=json.loads((backup/'record.json').read_text(encoding='utf-8'));record.update(preview_sha256=preview_sha,preview_version=2)
        replace(backup/'record.json',json.dumps(record,ensure_ascii=False).encode('utf-8'))
        (folder/'selection.tsv').write_text('\n'.join('\t'.join(map(str,row)) for row in p['rules'])+'\n',encoding='ascii')
        replace(sim,p['after'])
        if p['converted_from']:
            if p['converted_from'].read_bytes()!=p['original']:raise ValueError('変換元SMが変更されました。')
            p['converted_from'].unlink()
        if p['pref_after'] is not None:replace(prefs,p['pref_after'])
        for change in p['course_changes']:replace(Path(change['path']),change['after'])
        if p['mode']=='retire':shutil.move(str(p['source']),str(backup/'retired'))
        refresh_song_cache(root,p['target'])
        (backup/'applied').touch()
    except BaseException:
        for change in p['course_changes']:
            path=Path(change['path'])
            if path.is_file()and path.read_bytes()==change['after']:replace(path,change['before'])
        if (backup/'retired').exists() and not p['source'].exists():shutil.move(str(backup/'retired'),str(p['source']))
        if p['converted_from']:
            replace(p['converted_from'],p['original'])
            if sim.exists()and sim.read_bytes()==p['after']:sim.unlink()
        elif sim.exists()and sim.read_bytes()==p['after']:replace(sim,p['original'])
        if p['pref_after'] is not None and prefs.read_bytes()==p['pref_after']:replace(prefs,p['pref_before'])
        if created:
            for name in ('original.ogg','alternate.ogg','selection.tsv','preview.wav'):(folder/name).unlink(missing_ok=True)
            if not any(folder.iterdir()):folder.rmdir()
        raise
    return backup


def restore(root, backup):
    stopped()
    record=json.loads((backup/'record.json').read_text(encoding='utf-8'))
    sim,folder,source,music=(Path(record[k]).resolve() for k in ('sim','folder','source','music'))
    main=library.validate_song(root,sim.parent)
    if folder!=main/'Random' or music.parent!=main or not (backup/'applied').exists():raise ValueError('復元先を確認できません。')
    expected_files={'original.ogg','alternate.ogg','selection.tsv'}|({'preview.wav'}if record.get('preview_sha256')else set())
    if courses.fingerprint(sim.read_bytes())!=record['after'] or {p.name for p in folder.iterdir()}!=expected_files:
        raise ValueError('適用後に曲の構成が変更されています。')
    if record.get('preview_sha256')and courses.fingerprint((folder/'preview.wav').read_bytes())!=record['preview_sha256']:
        raise ValueError('適用後に試聴音源が変更されています。')
    if any(courses.fingerprint((folder/name).read_bytes())!=expected for name,expected in zip(('original.ogg','alternate.ogg'),record['audio'])):
        raise ValueError('適用後に候補の音源が変更されています。')
    if courses.fingerprint(music.read_bytes()) not in record['audio']:
        raise ValueError('適用後に再生用音源が変更されています。')
    retired=backup/'retired';prefs=game_path(root, 'Save/Preferences.ini')
    if record['mode']=='retire' and (source.exists() or not retired.is_dir() or not any(source.is_relative_to(r) for r in song_roots(root))):
        raise ValueError('退避曲の復元先を確認できません。')
    converted=Path(record['converted_from'])if record.get('converted_from')else None
    if converted and (converted.parent!=main or converted.suffix.lower()!='.sm'or converted.exists()):raise ValueError('変換元SMの復元先に別ファイルがあります。')
    course_restores=[];allowed_courses=set(courses.course_paths(root))
    for index,change in enumerate(record.get('courses',[])):
        path=Path(change['path']).resolve();raw=(backup/f'course-{index}.before').read_bytes()
        if path not in allowed_courses or courses.fingerprint(raw)!=change['before']or courses.fingerprint(path.read_bytes())!=change['after']:
            raise ValueError('適用後にコースが変更されているため復元を中止しました。')
        course_restores.append((path,raw))
    oldprefs=None
    if record['preferences'] is not None:
        oldprefs=(backup/'before.ini').read_bytes()
        # Undo only this song's availability, preserving unrelated settings.
        current,enc=library.decode(prefs.read_bytes());prior,_=library.decode(oldprefs)
        pat=r'(?im)^(DisabledSongs=)([^\r\n]*)'
        cm=re.search(pat,current);pm=re.search(pat,prior)
        if not cm or not pm:raise ValueError('非表示設定を復元できません。')
        oldkeys=set(pm[2].split(';'))
        normalized=lambda key:key.replace('\\','/').strip('/').casefold()
        keys=[k for k in cm[2].split(';') if k in oldkeys or normalized(k)!=normalized(record['virtual'])]
        oldprefs=(current[:cm.start(2)]+';'.join(keys)+current[cm.end(2):]).encode(enc)
    replace(music,(folder/'original.ogg').read_bytes())
    replace(converted or sim,(backup/'before.ssc').read_bytes())
    if converted:sim.unlink()
    if oldprefs is not None:replace(prefs,oldprefs)
    for path,raw in course_restores:replace(path,raw)
    if retired.exists():shutil.move(str(retired),str(source))
    shutil.move(str(folder),str(backup/'random'))
    refresh_song_cache(root,main)
    (backup/'applied').unlink()


def configure(page, frame):
    app=page.app;root=Path(app.path.get()).resolve()
    if app.busy:return
    try:
        rows=page.selected(frame)
        from random_audio_settings import selected_link,dialog
        existing=selected_link(root,rows)
        if existing:return dialog(page,existing)
        if len(rows)!=2 or rows[1]['Dir'] not in (rows[0].get('duplicate') or {}).get('audio_pairs',[]):
            raise ValueError('「音源違い」として検出された2曲にチェックを入れてください。')
    except ValueError as error:
        messages.showerror('ランダム音源',str(error),parent=app.window);return
    win=attach(app,tk.Toplevel(app.window));win.title('ランダム音源');win.geometry('980x600')
    keep=tk.IntVar(master=win);remove=tk.BooleanVar(master=win);disposition=tk.StringVar(master=win,value='retire')
    modes={'確率':'weight','交互':'alternate','元音源':'original','別音源':'other'}
    default=tk.StringVar(master=win,value='確率')
    overrides={tier:tk.StringVar(master=win) for tier in ('Beginner','Easy','Medium','Hard','Challenge')}
    weights=[tk.StringVar(master=win,value='1') for _ in range(2)]
    checked=tk.BooleanVar(master=win)
    ttk.Label(win,text='各曲の処理を選択してください。統合先は1曲です。').pack(anchor='w',padx=12,pady=6)
    supports_hide=(engine_version(root)or'').startswith('0.5.0')
    choices=['統合先として残す','別フォルダで残す','退避']+(['非表示']if supports_hide else[])
    actions=[tk.StringVar(master=win,value=choices[0]),tk.StringVar(master=win,value=choices[1])]
    updating=[False]
    def choose(i,*_):
        if updating[0]:return
        updating[0]=True
        try:
            if actions[i].get()==choices[0]:
                if actions[1-i].get()==choices[0]:actions[1-i].set(choices[1])
                keep.set(i)
            elif keep.get()==i:
                actions[1-i].set(choices[0]);keep.set(1-i)
            other=actions[1-keep.get()].get()
            remove.set(other in ('退避','非表示'));disposition.set('hide'if other=='非表示'else'retire')
        finally:updating[0]=False
    for i,row in enumerate(rows):
        line=ttk.Frame(win);line.pack(fill='x',padx=12,pady=4);line.columnconfigure(0,weight=1)
        ttk.Label(line,text=f"{row['Group']} / {row['Title']}   スコア {row['duplicate']['records']}").grid(row=0,column=0,sticky='w')
        ttk.Label(line,text=row['FolderName']).grid(row=1,column=0,sticky='w')
        ttk.Combobox(line,textvariable=actions[i],values=choices,state='readonly',width=24).grid(row=0,column=1,padx=8)
        ttk.Button(line,text='試聴',command=lambda row=row:os.startfile(str(library.validate_song(root,row['Dir'])/Path(row['MusicPath']).name))).grid(row=0,column=2)
        actions[i].trace_add('write',lambda *args,i=i:choose(i))
    win._random_actions=actions
    for title,value,items in [('基本ルール',default,list(modes))]:
        line=ttk.Frame(win);line.pack(fill='x',padx=12,pady=6)
        ttk.Label(line,text=title).pack(side='left');ttk.Combobox(line,values=items,state='readonly',textvariable=value,width=15).pack(side='left',padx=8)
    tiers=ttk.LabelFrame(win,text='難易度別ルール',padding=6);tiers.pack(fill='x',padx=12,pady=5)
    for tier,value in overrides.items():
        item=ttk.Frame(tiers);item.pack(side='left',padx=3)
        ttk.Label(item,text=tier).pack(anchor='w')
        ttk.Combobox(item,values=['',*modes],state='readonly',textvariable=value,width=10).pack()
    line=ttk.Frame(win);line.pack(fill='x',padx=12,pady=6)
    for title,value in zip(('元音源の重み','別音源の重み'),weights):
        ttk.Label(line,text=title).pack(side='left');ttk.Spinbox(line,from_=0,to=1000,width=5,textvariable=value).pack(side='left',padx=8)
    ttk.Checkbutton(win,text='序盤・中盤・終盤で音源の同期を確認した',variable=checked).pack(anchor='w',padx=12)

    def review():
        if app.busy:return
        if not checked.get():
            messages.showinfo('ランダム音源','適用前に両音源の同期を確認してください。',parent=win);return
        a,b=rows[keep.get()],rows[1-keep.get()]
        try:
            x,y=(int(v.get()) for v in weights)
            if not 0<=x<=1000 or not 0<=y<=1000 or x+y==0:raise ValueError('抽選の重み（比率）に有効な数値を入力してください。')
        except ValueError as error:messages.showerror('ランダム音源',str(error),parent=win);return
        rules=[('*',modes[default.get()],x,y)]
        rules.extend(('Difficulty_'+tier,modes[value.get()],x,y) for tier,value in overrides.items() if value.get())
        mode=disposition.get() if remove.get() else 'keep'
        def ready(p):
            if not win.winfo_exists():return
            report=p['equivalence'];extra='\n'.join(report['corrections'])or'補正なし'
            conversion='\nSM→SSCへ変換し、元SMはバックアップ後に曲フォルダから除去します。'if p['converted_from']else''
            course_info=('\nコースの参照先を統合先へ変更します：\n'+'\n'.join(c['path']for c in p['course_changes']))if p['course_changes']else''
            mode_label={'keep':'残す','retire':'退避','hide':'非表示'}[mode]
            detail=f"[残す] {a['Group']} / {a['FolderName']}\n[{mode_label}] {b['Group']} / {b['FolderName']}\nノーツ一致。終端時刻の推定差 {report['end_delta_seconds']:.6f} 秒。\n{extra}{conversion}\n元曲のスコアは元の曲IDに残ります。{course_info}"
            if messages.askokcancel('ランダム音源を適用', detail,parent=win):
                win.destroy();app.work(lambda:apply(p),lambda _:page.after_edit([p['target'],p['source']]))
        app.work(lambda:plan(root,a,b,mode,rules,page.rows),ready)

    ttk.Button(win,text='変更案を確認',command=review).pack(side='bottom',anchor='e',padx=12,pady=10)
    win.after_idle(lambda:center_on_workarea(win,980,600) if win.winfo_exists() else None)
    return win


def restore_dialog(page):
    app=page.app;root=Path(app.path.get()).resolve()
    if app.busy:return
    records=sorted(history(root).glob('*/applied'),key=lambda p:p.stat().st_mtime,reverse=True)
    win=attach(app,tk.Toplevel(app.window));win.title('ランダム音源設定を復元');win.geometry('760x400')
    bar=ttk.Frame(win);bar.pack(side='bottom',fill='x')
    tree=app.table(win,('file',),('譜面ファイル',),(680,),8)
    for i,p in enumerate(records):tree.insert('','end',iid=str(i),values=(json.loads((p.parent/'record.json').read_text(encoding='utf-8'))['sim'],))
    def undo():
        selected=tree.selection()
        if selected and messages.askokcancel('復元',tree.set(selected[0],'file'),parent=win):
            path=records[int(selected[0])].parent;win.destroy();app.work(lambda:restore(root,path),lambda _:page.after_edit())
    ttk.Button(bar,text='復元',command=undo).pack(side='right')
