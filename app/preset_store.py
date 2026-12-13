"""Data-only presets: shared catalog values, reviewed native+Theme preference plans."""
from pathlib import Path
import json
import hashlib
import tempfile
from games import HERE,describe,game_path
from content_transaction import plan as file_plan,apply,restore

FOLDER=HERE/'presets'

def latest_backup(root):
    from content_transaction import BACKUPS
    choices=[]
    for path in BACKUPS.glob('*/plan.json'):
        try:
            p=json.loads(path.read_text(encoding='utf-8'))
            if p.get('preset')and p.get('root')==str(Path(root).resolve())and(path.parent/'complete').exists()and not(path.parent/'restored').exists():choices.append(path.parent)
        except(OSError,ValueError):pass
    return max(choices,key=lambda p:p.stat().st_mtime)if choices else None

def presets(root=None):
    if root is not None:
        from theme_profile import load
        profile=load(root)
        return [p for p in profile.get('presets',[]) if describe(root)['family'] in p['engines']] if profile else []
    result=[]
    for p in sorted(FOLDER.glob('*.json')):
        value=json.loads(p.read_text(encoding='utf-8'))
        if value.get('schema_version')!=1 or not isinstance(value.get('native'),dict) or not isinstance(value.get('theme_values'),dict):raise ValueError('推奨設定プリセットの形式が不正です：'+p.name)
        for key in value['theme_values']:
            if not key.replace('_','').isalnum():raise ValueError('初期設定名が不正です。')
        result.append(value)
    return result

def selected(identifier,root=None):
    try:return next(p for p in presets(root) if p['id']==identifier)
    except StopIteration:raise ValueError('選択中のテーマに対応するプリセットがありません。')

def default(root):
    from theme_profile import load
    profile=load(root);choices=presets(root)
    from theme_target import settings
    identifier=settings(root).get('preset')or(profile or{}).get('default_preset')
    return next((p for p in choices if p['id']==identifier),choices[0]if choices else None)if profile else None

def prepare(root,identifier,overrides=None,missing_only=False,activate_theme=False,staged_only=False):
    from preferences_setup import plan as native_plan
    d=describe(root);preset=selected(identifier,root)
    if d['family'] not in preset['engines']:raise ValueError('このゲーム用のプリセットではありません。')
    themeName=preset['theme'];stage=__import__('storage_policy').workspace('manager-preset-');items=[];details=[]
    values={}if staged_only else{k:v for k,v in preset['native'].items() if k in d['options']}
    if d['family']!='outfox':values.pop('GimmickMode',None)
    if overrides:values.update(overrides.get('native',{}))
    if activate_theme:values['Theme']=themeName
    else:values.pop('Theme',None)
    from preferences_ui import menu_ready
    if values.get('OnlyDedicatedMenuButtons')=='1' and not menu_ready(root):values.pop('OnlyDedicatedMenuButtons')
    if not missing_only and values:
        n=native_plan(root,values);p=stage/'Preferences.ini';p.write_bytes(bytes.fromhex(n['content']));items.append((p,game_path(root,'Save/Preferences.ini')));details.extend(n['changes'])
    cfg=game_path(root,'Save/UserPrefs')/themeName
    if not missing_only and 'Vsync' in values:
        from vsync_settings import THEME,MARKER
        if themeName==THEME:
            marker=stage/MARKER;marker.write_bytes(b'done');items.append((marker,cfg/MARKER))
    themeValues={}if staged_only else dict(preset['theme_values']);themeValues.update((overrides or {}).get('theme_values',{}))
    from theme_profile import load
    from theme_profile import settings_ui
    ui=settings_ui(load(root),preset)
    if staged_only and any(k not in ui.get('options',{})or str(v).strip()not in ui['options'][k]or k in ui.get('hide_theme',[])for k,v in themeValues.items()):raise ValueError('テーマ定義で指定された選択肢から値を選んでください。')
    themeValues={k:v for k,v in themeValues.items()if k not in ui.get('hide_theme',[])}
    if missing_only:
        values={};themeValues={k:v for k,v in themeValues.items()if not(cfg/(k+'.cfg')).exists()}
    from theme_profile import inspect
    from settings_catalog import noteskins
    if values.get('NoteSkin')and values['NoteSkin']not in noteskins(root):raise ValueError('先に推奨NoteSkinを導入してください。')
    if themeValues.get('OptionRowGameplayBackground','').strip()=='DanceStages':
        assets=inspect(root)
        from theme_profile import load
        stage_ids={'theme:'+a['id']for a in(load(root)or{}).get('assets',[])if a['scope']=='stages'}
        available=any(r['entries']for k,r in assets.items()if k in stage_ids)if stage_ids else __import__('asset_inventory').inspect(root)['stage']['entries']
        if not available:raise ValueError('先にDanceStagesを導入してください。「素材の確認・導入」画面から配布元を確認できます。')
    for key,value in themeValues.items():
        if not key.replace('_','').isalnum() or '\0' in str(value):raise ValueError('テーマ設定が不正です。')
        target=cfg/(key+'.cfg')
        if missing_only and target.exists():continue
        p=stage/(key+'.cfg');p.write_text(str(value),encoding='utf-8');items.append((p,target))
    p=file_plan(items,[game_path(root,'Save')],preset['name']);p.update(root=str(Path(root).resolve()),preset=identifier,details=details)
    return p

def audit(root):
    d=describe(root);values={}
    from theme_target import name
    for p in (game_path(root,'Save/UserPrefs')/name(root)).glob('*.cfg'):values[p.stem]=p.read_text(encoding='utf-8-sig',errors='replace')
    standard=default(root)or dict(native={},theme_values={})
    from native_settings import catalog,OWNED
    generated=catalog(root)
    return dict(game=d['label'],native=[dict(key=k,current=d['options'].get(k),generated=generated.get(k),recommended=standard['native'].get(k),status='supported' if k in generated else 'unverified',owner=OWNED.get(k,'engine')) for k in sorted(set(d['options'])|set(standard['native']))],theme=[dict(key=k,current=values.get(k),recommended=standard['theme_values'].get(k),status='missing' if k not in values else 'set') for k in sorted(set(values)|set(standard['theme_values']))])

def panel(app,parent):
    import tkinter as tk
    from tkinter import ttk
    from tkinter.scrolledtext import ScrolledText
    import setup_messages as msg
    from setup_windows import attach
    from settings_presentation import label,value,reason
    bar=ttk.Frame(parent);bar.pack(fill='x',before=parent.winfo_children()[0] if parent.winfo_children() else None,pady=(0,8))
    choices=[];name=tk.StringVar();box=ttk.Combobox(bar,textvariable=name,state='readonly',width=25);box.pack(side='left')
    source=tk.StringVar()
    def reload(*_):
        try:
            choices[:]=presets(app.path.get());p=default(app.path.get());name.set(p['name']if p else'')
            source.set(f'テーマ内の定義：{str(__import__('theme_profile').location(app.path.get()))}'if p else'このテーマには推奨設定の定義がありません。')
        except (ValueError,OSError,TypeError)as e:choices.clear();name.set('');source.set(str(e))
        box.configure(values=[p['name']for p in choices],state='readonly'if choices else'disabled')
        for button in preset_buttons:button.configure(state='normal'if choices else'disabled')
    app.reload_theme_presets=reload
    def changed(_=None):
        if app.busy:return
        choice=next((p for p in choices if p['name']==name.get()),None)
        if not choice:return
        from theme_target import save,name as theme_name
        try:
            if app.preferences.updates()or app.preferences.theme_changes():
                if not msg.askokcancel('プリセットの変更','未適用の変更を破棄してプリセットを変更しますか？',parent=app.window):reload();return
            save(app.path.get(),theme_name(app.path.get()),choice['id']);app.preferences.reload()
        except Exception as e:msg.showerror('プリセット',str(e),parent=app.window)
    box.bind('<<ComboboxSelected>>',changed)
    def report():
        data=audit(app.path.get());window=tk.Toplevel(app.window);window.title('初期値・対応状況');window.geometry('1000x620');attach(app,window)
        ttk.Label(window,text='現在の設定値・ゲーム本体の初期値・選択中プリセットの推奨値を比較します（この画面では設定は変更されません）。「未設定」はまだ保存されていない項目、「未検証」はこのゲーム本体での動作が未確認の項目です。',wraplength=930,padding=12).pack(anchor='w')
        table=app.table(window,('area','name','current','default','recommend','state'),('分類','設定項目','現在値','本体の初期値','選択プリセットの推奨値','状態'),(90,230,180,180,180,120),15)
        for area in ('native','theme'):
            for i,r in enumerate(data[area]):
                if r['recommended'] is None:continue
                table.insert('','end',iid=area+str(i),values=('本体'if area=='native'else'Theme',label(r['key']),value(r['key'],r['current']),value(r['key'],r.get('generated'))if area=='native'else'テーマ管理',value(r['key'],r['recommended']),{'supported':'確認済み','unverified':'未検証','missing':'未設定','set':'設定済み'}[r['status']]))
    report_button=ttk.Button(bar,text='初期値・対応状況',command=report);report_button.pack(side='left')
    msg.tooltip(report_button,'現在の設定値・ゲーム本体の初期値・選択中プリセットの推奨値を比較します（設定は変更されません）')
    from native_settings import open_editor
    details_button=ttk.Button(bar,text='本体設定の詳細…',command=lambda:open_editor(app));details_button.pack(side='left',padx=6)
    msg.tooltip(details_button,'ゲーム本体の詳細設定（Preferences.ini）を説明付きで確認・編集します')
    def missing():
        root=app.path.get()
        def ready(p):
            if not p['changes']:return msg.showinfo('未設定項目の補完','未設定のテーマ項目はありません。',parent=app.window)
            if msg.askokcancel('未設定項目の補完',f'現在の設定値はそのまま残し、未設定のテーマ項目のみ追加します。\n{'\n'.join((c['path'] for c in p['changes']))}',parent=app.window):app.work(lambda:apply(p),lambda _:app.preferences.reload())
        p=default(root)
        if p:app.work(lambda:prepare(root,p['id'],missing_only=True),ready)
    missing_button=ttk.Button(bar,text='未設定の項目のみ補完…',command=missing);missing_button.pack(side='left',padx=6)
    msg.tooltip(missing_button,'現在の設定値はそのまま残し、まだ保存されていないテーマ設定のみ追加します')
    preset_buttons=(report_button,missing_button)
    msg.tooltip(box,'編集対象テーマの Manager/theme.json から推奨設定を読み込みます。定義ファイルがないテーマでは推奨値は表示されません（プリセットを選択しただけでは設定は変更されません）。')
    app.path.trace_add('write',reload);reload()
