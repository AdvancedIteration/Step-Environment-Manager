"""Native preferences verified against fresh saves of the exact engine build."""
from pathlib import Path
import json,re
from games import HERE,describe

DATA=HERE/'runtime/native-defaults.json'
OWNED={'AllowW1':'Theme: MARVELOUS','AllowExtraStage':'Theme: DIY EXTRA','FastLoad':'Manager: content reload','FastLoadAdditionalSongs':'Manager: content reload'}

def catalog(root):
    d=describe(root)
    try:rows=json.loads(DATA.read_text(encoding='utf-8'))
    except FileNotFoundError:return {}
    row=next((r for r in rows if r['family']==d['family'] and r['version']==d['version']),None)
    return row['values'] if row else {}

def pref_type(root,key):
    d=describe(root)
    try:rows=json.loads(DATA.read_text(encoding='utf-8'))
    except FileNotFoundError:return None
    row=next((r for r in rows if r['family']==d['family'] and r['version']==d['version']),{})
    return row.get('types',{}).get(key)

def validate(root,key,value):
    d=describe(root);supported=catalog(root)
    if key not in supported or key not in d['options']:raise ValueError('このバージョンのゲーム本体で対応が確認されている設定項目のみ変更できます。')
    if key in OWNED:raise ValueError(f'この項目はテーマ側または本ツールが管理しています：{OWNED[key]}')
    if any(x in value for x in ('\n','\r','\0')):raise ValueError('設定値に改行は使用できません。')
    before=d['options'][key]
    if pref_type(root,key)=='boolean' and value not in ('0','1'):raise ValueError('ON／OFF項目には 0（OFF）または 1（ON）を入力してください。')
    if re.fullmatch(r'-?\d+',before):int(value)
    elif re.fullmatch(r'-?\d+\.\d+',before):
        import math
        if not math.isfinite(float(value)):raise ValueError('有効な数値を入力してください。')
    return value

def open_editor(app):
    import tkinter as tk
    from tkinter import ttk,simpledialog
    from setup_windows import attach
    import setup_messages as msg
    from preferences_setup import plan,apply
    root=app.path.get();d=describe(root);supported=catalog(root)
    window=tk.Toplevel(app.window);window.title('初期値・本体設定の詳細');window.geometry('890x570');attach(app,window)
    ttk.Label(window,text='ゲーム本体の設定ファイル（Preferences.ini）を直接編集する上級者向けの機能です。通常は推奨設定・プリセットをご利用ください。項目を選択して値を変更し、内容を確認して適用すると保存されます。テーマ側や本ツールが自動管理する項目、および動作未検証の項目は編集できません（変更前の設定は自動バックアップされます）。',wraplength=820,padding=10).pack(anchor='w')
    tree=app.table(window,('key','value','default','owner'),('設定キー','現在値','本体の初期値','管理・対応'),(260,210,210,180),12)
    for key in sorted(set(d['options'])|set(supported)):
        tree.insert('','end',iid=key,values=(key,d['options'].get(key,''),supported.get(key,''),OWNED.get(key,'本体管理' if key in supported else '未検証のキー')))
    def edit(_=None):
        key=tree.focus()
        if not key or app.busy:return
        if key in OWNED or key not in supported:return msg.showinfo('管理・対応',OWNED.get(key,'このバージョンのゲーム本体では対応が確認されていません。'),parent=window)
        value=simpledialog.askstring('本体設定の編集',key,initialvalue=d['options'].get(key,''),parent=window)
        if value is None:return
        try:validate(root,key,value)
        except (ValueError,TypeError) as e:return msg.showerror('設定値',str(e),parent=window)
        def ready(p):
            if not p['changes']:return
            lines='\n'.join(c['key']+'：'+str(c['before'])+' → '+str(c['after'])for c in p['changes'])
            if msg.askokcancel('本体設定の変更確認',lines,parent=window):app.work(lambda:apply(p),lambda _:(window.destroy(),app.path.set(root)))
        app.work(lambda:plan(root,{key:value},native=True),ready)
    tree.bind('<Double-1>',edit);tree.bind('<Return>',edit)
    ttk.Button(window,text='選択項目を編集…',command=edit).pack(pady=8)
