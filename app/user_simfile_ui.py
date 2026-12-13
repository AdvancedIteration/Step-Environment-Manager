"""Source options live inside the existing source dialog; shared results UI."""
import tkinter as tk
from tkinter import ttk
import setup_messages as msg
import user_simfiles as model

def source_fields(parent,data):
    config=model.settings(data);frame=ttk.Frame(parent,padding=12);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='最新ユーザー譜面・お気に入りから取得します。抽出後は通常の曲一覧で詳細・差分を確認できます。',wraplength=780).grid(row=0,column=0,columnspan=2,sticky='w',pady=(0,12))
    values={}
    labels={'categories':'お気に入りカテゴリ（ID／URL、空白区切り）','users':'お気に入りユーザー（userid／URL、空白区切り）','group':'追加先グループ','random_count':'ランダム抽出曲数（0＝自動選択しない）','days':'保管日数（0＝永続）'}
    for n,key in enumerate(labels,1):
        values[key]=tk.StringVar(master=parent,value=' '.join(map(str,config[key]))if isinstance(config[key],list)else str(config[key]))
        ttk.Label(frame,text=labels[key]).grid(row=n,column=0,sticky='w',pady=5)
        ttk.Entry(frame,textvariable=values[key]).grid(row=n,column=1,sticky='ew',padx=(12,0),pady=5)
    favorites=tk.BooleanVar(master=parent,value=config['favorites_only']);packs=tk.BooleanVar(master=parent,value=config['all_pack_songs'])
    ttk.Checkbutton(frame,text='お気に入りのみ（カテゴリまたはユーザーが一致）',variable=favorites).grid(row=6,column=0,columnspan=2,sticky='w',pady=5)
    ttk.Checkbutton(frame,text='指定カテゴリの全曲から取得する（OFF：最新更新一覧の範囲）',variable=packs).grid(row=7,column=0,columnspan=2,sticky='w',pady=5)
    ttk.Label(frame,text='ユーザーの判定はZIvの「Last Updated By（最終更新者）」を使用します。作者を保証する項目ではありません。',wraplength=780).grid(row=8,column=0,columnspan=2,sticky='w',pady=(8,3))
    ttk.Label(frame,text='期限は導入日から計算します。期限切れはゲーム終了中に退避し、30日後に削除します。既存曲・手動編集・コース参照のある曲は自動削除しません。スコアは残ります。',wraplength=780).grid(row=9,column=0,columnspan=2,sticky='w',pady=3)
    frame.columnconfigure(1,weight=1)
    def read():
        try:
            config=dict(categories=model.ids(values['categories'].get(),'categoryid'),users=model.ids(values['users'].get(),'userid'),group=values['group'].get().strip(),random_count=int(values['random_count'].get()),days=int(values['days'].get()),favorites_only=favorites.get(),all_pack_songs=packs.get())
        except ValueError as error:raise ValueError('ID・曲数・日数を確認してください。\n'+str(error))
        return model.validate(config)
    return read

def startup(app):
    if app.busy:app.window.after(1500,lambda:startup(app));return
    import time
    try:due=any(r.get('expires')and r['expires']<=time.time()for r in model.ledger()['installs'].values())
    except (OSError,ValueError,KeyError):return
    if not due:return
    def run():
        try:return model.maintain()
        except ValueError:return []  # Active games defer expiration until next run.
    def done(result):
        if result:app.song_updates.status.set('期間限定曲：退避 '+str(sum(r[0]=='retired'for r in result))+'曲 ／ 保持 '+str(sum(r[0]=='kept'for r in result))+'曲。「その他」から復元できます。')
    app.work(run,done)

def restore_dialog(app):
    from pathlib import Path
    from setup_windows import attach
    from material_transaction import replace
    import library_backend as library,json
    if app.busy:return
    entries=[r for r in model.ledger()['installs'].values()if r.get('backup')and not r.get('purged')and not(Path(r['backup'])/'restored').exists()]
    if not entries:return msg.showinfo('期限切れ曲','復元可能な退避曲はありません。',parent=app.window)
    window=attach(app,tk.Toplevel(app.window));window.title('期限切れ曲を復元');window.geometry('800x420')
    bar=ttk.Frame(window,padding=8);bar.pack(side='bottom',fill='x')
    tree=app.table(window,('name','path'),('曲フォルダ','元の配置先'),(220,540),10)
    for i,r in enumerate(entries):tree.insert('','end',iid=str(i),values=(Path(r['folder']).name,r['folder']))
    def restore():
        keys=tree.selection()
        if not keys:return
        records=[entries[int(i)]for i in keys]
        if not msg.askokcancel('期限切れ曲を復元','\n'.join(r['folder']for r in records)+'\n復元した曲は永続保管へ変更します。',parent=window):return
        def run():
            for r in records:
                library.restore(Path(r['backup']));data=model.ledger();item=data['installs'][str(Path(r['folder']).resolve()).casefold()];item['expires']=None;item.pop('backup',None)
                replace(model.LEDGER,json.dumps(data,ensure_ascii=False,indent=2).encode('utf-8'))
        window.destroy();app.work(run,lambda _:app.song_updates.clear())
    ttk.Button(bar,text='復元して永続保管',command=restore,style='Accent.TButton').pack(side='right')
