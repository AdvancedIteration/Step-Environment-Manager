"""Optional physical-device tracking for ordinary pads, independent of vJoy."""
from pathlib import Path
import json,re,tempfile
from games import HERE,game_path
from material_transaction import replace
from content_transaction import plan as transaction,apply as apply_files,digest_file
from directinput_inventory import inventory
from controller_config import ancestor_ids

FILE=HERE/'controller-profiles.json'

def database():
    if not FILE.exists():return dict(schema_version=1,games={})
    data=json.loads(FILE.read_text(encoding='utf-8'))
    if data.get('schema_version')!=1:raise ValueError('機器設定の形式が不正です。')
    return data

def load(root):return database()['games'].get(str(Path(root).resolve()))

def features(root):return(load(root)or{}).get('features',dict(keypad=True,card_reader=True))

def validate(value):
    if value.get('kind')not in ('pad','hand','b2l')or value.get('input')not in ('directinput','keyboard'):raise ValueError('機器の種類・入力方式を選択してください。')
    if set(value.get('features',{}))!={'keypad','card_reader'}or any(type(v)is not bool for v in value['features'].values()):raise ValueError('使用する追加機能を選択してください。')
    bindings=value.get('bindings',{})
    if not set(bindings)<={'P1','P2'}or len({b['identity'].upper()for b in bindings.values()})!=len(bindings):raise ValueError('1Pと2Pには異なる機器を選択してください。')
    if len({b['joy']for b in bindings.values()})!=len(bindings):raise ValueError('既存Joy番号が重複しています。ゲームのキー設定を確認してください。')
    for b in bindings.values():
        if not re.fullmatch(r'USB\\[^\\]+\\[^\\]+',b['identity'],re.I)or type(b['joy'])is not int or not 1<=b['joy']<=128:raise ValueError('USB機器と既存のJoy番号を確認してください。')
    if value.get('auto_check')and value['input']=='directinput'and not bindings:raise ValueError('確認するコントローラーを選択してください。')
    return value

def keymap_joy(root,side):
    text=game_path(root,'Save/Keymaps.ini').read_text(encoding='utf-8-sig')
    values=[]
    for button in ('Left','Down','Up','Right'):
        m=re.search(r'^'+side[-1]+'_'+button+r'=(.*)$',text,re.M)
        if m:values+=re.findall(r'Joy(\d+)_',m[1])
    return int(values[0])if values and len(set(values))==1 else None

def save(root,value):
    validate(value);before=digest_file(FILE);data=database();data['games'][str(Path(root).resolve())]=value
    stage=__import__('storage_policy').workspace('manager-controller-');source=stage/'profiles.json';source.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    if digest_file(FILE)!=before:raise ValueError('別の場所で機器設定が変更されました。この画面を閉じて開き直してください。')
    return apply_files(transaction([(source,FILE)],[FILE.parent],'コントローラー構成の保存'))

def resolve(bindings):
    devices=inventory();result={}
    for side,b in bindings.items():
        matches=[d for d in devices if b['identity'].upper()in {x.upper()for x in ancestor_ids(d['path'])}]
        if len(matches)!=1:raise ValueError(f'{side}側のコントローラーを1台に特定できません。USB接続を確認し、「入力確認」をやり直してください。')
        result[side]=matches[0]['joy']
    if len(set(result.values()))!=len(result):raise ValueError('同じJoy番号が複数の機器に割り当てられています。')
    return result

def plan(root):
    profile=load(root)
    if not profile or not profile.get('auto_check')or profile['input']=='keyboard'or profile['features']['keypad']:return None
    validate(profile);new=resolve(profile['bindings']);old={s:b['joy']for s,b in profile['bindings'].items()};keymap=game_path(root,'Save/Keymaps.ini');raw=keymap.read_bytes();text=raw.decode('utf-8-sig')
    occupied={int(x)for x in re.findall(r'\bJoy(\d+)_',text)}
    if (set(new.values())-set(old.values()))&occupied:raise ValueError('補正先のJoy番号に未登録機器のキー割り当てが含まれています。使用中のすべてのコントローラーを登録してから再確認してください。')
    mapping={str(old[s]):str(new[s])for s in old};after=re.sub(r'\bJoy(\d+)_',lambda m:'Joy'+mapping.get(m[1],m[1])+'_',text)
    data=after.encode('utf-8');data=(b'\xef\xbb\xbf'+data)if raw.startswith(b'\xef\xbb\xbf')else data
    changed=old!=new
    return dict(root=str(Path(root).resolve()),profile=profile,profile_sha=digest_file(FILE),before=digest_file(keymap),content=data.hex(),old=old,new=new,changed=changed,review=changed and (not profile.get('synchronized')or profile.get('keymaps_sha256')!=digest_file(keymap)))

def apply(p):
    if plan(p['root'])!=p:raise ValueError('機器またはキー設定が変わりました。再確認してください。')
    if not p['changed']:return None
    keymap=game_path(p['root'],'Save/Keymaps.ini');stage=__import__('storage_policy').workspace('manager-controller-');out=stage/'Keymaps.ini';out.write_bytes(bytes.fromhex(p['content']))
    profile=dict(p['profile']);profile['bindings']={s:dict(b,joy=p['new'][s])for s,b in profile['bindings'].items()};profile.update(synchronized=True,keymaps_sha256=digest_file(out))
    data=database();data['games'][p['root']]=profile;source=stage/'profiles.json';source.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    if digest_file(FILE)!=p['profile_sha']:raise ValueError('機器設定が変わりました。再確認してください。')
    return apply_files(transaction([(out,keymap),(source,FILE)],[game_path(p['root'],'Save'),FILE.parent],'コントローラーJoy番号補正'))

def summary(root):
    p=load(root)
    if not p:return 'コントローラー構成は未設定です（従来のB2L連携設定は引き続き利用できます）。'
    return {'pad':'フットパネル','hand':'ハンドコントローラー','b2l':'B2L'}[p['kind']]+' / '+p['input']+' / '+('テンキー 'if p['features']['keypad']else'')+('カード 'if p['features']['card_reader']else'')+('起動前確認ON'if p.get('auto_check')else'起動前確認OFF')

def configure(app):
    if app.busy:return
    import tkinter as tk
    from tkinter import ttk
    import setup_messages as msg
    from setup_windows import attach
    from discover_devices import discover
    from button_monitor import ButtonMonitor
    root=app.path.get();old=load(root)or{};window=attach(app,tk.Toplevel(app.window));window.title('使用機器・機能の設定');window.geometry('850x570')
    body=ttk.Frame(window,padding=14);body.pack(fill='both',expand=True)
    kind=tk.StringVar(value=old.get('kind','pad'));input_mode=tk.StringVar(value=old.get('input','directinput'));keypad=tk.BooleanVar(value=old.get('features',{}).get('keypad',False));card=tk.BooleanVar(value=old.get('features',{}).get('card_reader',False));auto=tk.BooleanVar(value=old.get('auto_check',True))
    ttk.Label(body,text='コントローラーの種類を選び、使用する追加機能のみチェックしてください。通常のコントローラーのJoy番号補正にvJoyは不要です。',wraplength=800).pack(anchor='w')
    row=ttk.Frame(body);row.pack(fill='x',pady=8)
    for label,value in(('フットパネル','pad'),('ハンドコントローラー','hand'),('B2L','b2l')):ttk.Radiobutton(row,text=label,variable=kind,value=value).pack(side='left',padx=6)
    ttk.Combobox(row,textvariable=input_mode,values=['directinput','keyboard'],state='readonly',width=15).pack(side='right')
    row=ttk.Frame(body);row.pack(fill='x')
    ttk.Checkbutton(row,text='対応テンキーを使用',variable=keypad).pack(side='left');ttk.Checkbutton(row,text='対応カードリーダーを使用',variable=card).pack(side='left',padx=10)
    ttk.Label(body,text='追加機能には登録済みのB2L機器構成を使用します。テンキー連携時のJoy番号同期はB2L側の設定で行われます。',wraplength=800).pack(anchor='w',pady=6)
    devices=discover()['candidates'];byname={c['name']+' ['+c['instance_id'].split('\\')[-1]+']':c for c in devices};variables={};numbers={};verified={};monitors={};seen={};status=tk.StringVar(value='使用する側のコントローラーを選択し、「入力確認」を押してから実機のボタンを押してください。')
    def stop():
        for identity,m in monitors.values():m.close()
        monitors.clear()
    def test(side):
        stop();c=byname.get(variables[side].get())
        if not c or len(c['interfaces'])!=1:return
        monitors[side]=(c['instance_id'],ButtonMonitor(c['interfaces'][0]['instance_guid'],window.winfo_id()));status.set(f'{side}側の実機のボタンを押してください。')
    for side in('P1','P2'):
        row=ttk.LabelFrame(body,text=side,padding=8);row.pack(fill='x',pady=8);variables[side]=tk.StringVar();numbers[side]=tk.StringVar()
        selected=old.get('bindings',{}).get(side)
        if selected:
            name=next((n for n,c in byname.items()if c['instance_id'].upper()==selected['identity'].upper()),'');variables[side].set(name);numbers[side].set(str(selected['joy']));verified[side]=selected['identity']
        else:
            n=keymap_joy(root,side);numbers[side].set(str(n)if n else'')
        ttk.Combobox(row,textvariable=variables[side],values=['',*byname],state='readonly',width=58).pack(side='left',fill='x',expand=True)
        ttk.Label(row,text='既存Joy').pack(side='left',padx=5);ttk.Entry(row,textvariable=numbers[side],width=4).pack(side='left')
        ttk.Button(row,text='入力確認',command=lambda s=side:test(s)).pack(side='right',padx=6)
        def chosen(*_,s=side):
            stop();c=byname.get(variables[s].get())
            if c and not numbers[s].get():
                value=keymap_joy(root,s)
                if value:numbers[s].set(str(value))
                else:status.set('以前のJoy番号を自動判別できませんでした。ゲームのキー設定で使用していたJoy番号を指定してください。')
        variables[side].trace_add('write',chosen)
    auto_button=ttk.Checkbutton(body,text='起動前にJoy番号を確認・補正する',variable=auto);auto_button.pack(anchor='w',pady=8)
    def preset(*_):
        keypad.set(kind.get()=='b2l');card.set(kind.get()=='b2l');auto.set(kind.get()!='b2l')
    def extra_changed(*_):
        if keypad.get():auto.set(False)
        auto_button.configure(state='disabled'if keypad.get()else'normal')
    kind.trace_add('write',preset);keypad.trace_add('write',extra_changed);extra_changed()
    ttk.Label(body,textvariable=status,wraplength=800).pack(anchor='w')
    def poll():
        if not window.winfo_exists():stop();return
        try:
            for side,(identity,m)in list(monitors.items()):
                c=byname.get(variables[side].get())
                if not c or c['instance_id']!=identity:stop();break
                pressed=m.read()
                if pressed:
                    verified[side]=identity;seen[side]=pressed;status.set(side+' 入力確認済み：'+str(pressed)+' / 現在Joy'+str(c['interfaces'][0]['joy']))
        except Exception as e:status.set(str(e));stop()
        window.after(60,poll)
    def save_ui():
        if app.busy:return
        bindings={}
        try:
            if input_mode.get()=='directinput':
                for side,var in variables.items():
                    c=byname.get(var.get())
                    if not c:continue
                    if verified.get(side)!=c['instance_id']:raise ValueError(side+'の入力確認を行ってください。')
                    bindings[side]=dict(identity=c['instance_id'],name=c['name'],joy=int(numbers[side].get()))
            value=dict(kind=kind.get(),input=input_mode.get(),features=dict(keypad=keypad.get(),card_reader=card.get()),auto_check=auto.get()and input_mode.get()=='directinput'and not keypad.get(),bindings=bindings,keymaps_sha256=digest_file(game_path(root,'Save/Keymaps.ini')),synchronized=False)
            validate(value)
        except(ValueError,KeyError)as e:return msg.showerror('機器設定',str(e),parent=window)
        if msg.askokcancel('機器設定の保存','選択したコントローラーと機能の設定を保存します（ゲームのキー割り当てはまだ変更されません）。',parent=window):
            stop()
            def done(_):
                window.destroy();app.refresh_controller_view()
                if hasattr(app,'launch'):app.launch.b2l.set(any(value['features'].values()));app.launch.persist();app.launch.load_target()
            app.work(lambda:save(root,value),done)
    bar=ttk.Frame(body);bar.pack(side='bottom',fill='x');ttk.Button(bar,text='設定を保存',command=save_ui).pack(side='right');ttk.Button(bar,text='閉じる',command=lambda:(stop(),window.destroy())).pack(side='right',padx=6)
    window.protocol('WM_DELETE_WINDOW',lambda:(stop(),window.destroy()));window.bind('<Destroy>',lambda e:stop()if e.widget==window else None,add='+');poll()
    return window

def install(app,parent,legacy,footer):
    from tkinter import ttk
    import tkinter as tk
    import setup_messages as msg
    box=ttk.Frame(parent);box.pack(fill='x',before=legacy,pady=(0,10));status=tk.StringVar()
    ttk.Label(box,textvariable=status,wraplength=900).pack(anchor='w')
    bar=ttk.Frame(box);bar.pack(fill='x',pady=6);ttk.Button(bar,text='使用機器・機能を設定…',command=lambda:configure(app)).pack(side='left')
    def check():
        if app.busy:return
        root=app.path.get()
        def ready(p):
            if not p:return msg.showinfo('コントローラー','使用機器を設定し、起動前確認を有効にしてください。',parent=app.window)
            text='\n'.join(s+f'：Joy{p["old"][s]} → Joy{p["new"][s]}'for s in p['old'])
            if not p['changed']:return msg.showinfo('コントローラー','Joy番号は登録内容と一致しています。\n'+text,parent=app.window)
            if msg.askokcancel('Joy番号補正',f'{text}\nボタン番号やキーボードの割り当てはそのまま保持されます。',parent=app.window):app.work(lambda:apply(p),lambda _:msg.showinfo('補正完了','変更前の設定をバックアップし、Joy番号を補正しました。',parent=app.window))
        app.work(lambda:plan(root),ready)
    ttk.Button(bar,text='Joy番号を確認・補正…',command=check).pack(side='left',padx=8)
    def refresh(*_):
        p=load(app.path.get());status.set(summary(app.path.get()));show=not p or any(p['features'].values())
        if show:legacy.pack(fill='both',expand=True);footer.pack(side='bottom',fill='x',pady=(8,0))
        else:legacy.pack_forget();footer.pack_forget()
    app.refresh_controller_view=refresh;app.path.trace_add('write',refresh);refresh()
