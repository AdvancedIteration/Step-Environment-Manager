import setup_messages as messagebox
from games import game_path
from setup_windows import attach
"""Shared plain-language descriptions for the material check list."""
CATALOG={
 'sch':{
  'name':'SCH-NOTESKIN','summary':'テーマが想定するノーツ表示に必要',
  'purpose':'矢印やフリーズアローなど、プレイ中のノーツ表示に使われる素材です。A3 AI向けの互換修正版と一致するかを確認します。',
  'impact':'未導入やバージョンの違いがあると、対象のNoteSkinを選択できなかったり、表示が崩れたりする場合があります（フォルダがあるだけでは修正適用済みか判別できません）。',
  'action':'「推奨構成にする」を押すと、導入済みの未修正版素材へA3 AI向けの修正を適用します（未知のバージョン・独自編集済み・元素材不足のファイルは変更せず保留します）。変更前のファイルはバックアップされ、「適用前へ復元」で元に戻せます。',
  'location':'Appearance/NoteSkins'},
 'stage':{
  'name':'DanceStage','summary':'プレイ中のステージ表示に使用',
  'purpose':'テーマで選ぶダンスステージの表示に使用します。必要なステージ名と、その構成ファイルを確認対象にします。',
  'impact':'必要なステージがない場合、想定したステージを選択・表示できない場合があります。ノーツの入力判定とは別の素材です。',
  'action':'「パッチを適用」を押すと、導入済みの対応ステージへ修正を適用します（変更前はバックアップされ、復元可能です）。\nステージ内モニターの曲用動画は、音源と同じフォルダ内の「音源と同じベース名」の動画から検索されます（譜面のBGCHANGESでは指定できません）。必要な動画ファイル名は「楽曲・コース管理」→「曲の詳細」→「DanceStage動画」で確認・配置できます（X-Special等の既存動画コピー配置にも対応。元の動画・譜面・スコアは変更せず、既存ファイルの上書きも行いません）。',
  'location':'DanceStages'},
 'announcer':{
  'name':'Announcer（DDR SELECTIONを含む）','summary':'各場面のアナウンス音声に使用',
  'purpose':'ゲーム中の各場面で再生するアナウンス音声です。DDR SELECTIONで利用する音声も確認対象に含めます。',
  'impact':'必要な音声がない場合、その場面のアナウンスが鳴らない、または想定と異なる音声になる場合があります。フォルダ名だけで全音声の有無は確認できません。',
  'action':'「推奨構成にする」で各バージョンの使用先フォルダを選択し、対応表を保存します。WAV・OGG・MP3を用途単位で確認します。使用先の対応表は適用前へ復元できます。音声の再生はゲームで確認してください。',
  'location':'Announcers'},
 'patch':{
  'name':'0.5.0 本体パッチ','summary':'試聴切替時などの特定条件で起こるクラッシュを防止',
  'purpose':'試聴切替などで音声位置を取得するとき、音声の読取先がない状態を確認してから処理する修正です。対象はOutFox 0.5-git-71b3e5ec00（2025/09/07ビルド）用の、音声位置null参照防止パッチです。',
  'impact':'未適用の場合、選曲中の試聴切替や曲決定時など、特定の条件でクラッシュする可能性があります。すべての音声不具合やクラッシュを修正するものではありません。',
  'action':'対応ビルドであることが確認できた場合、「適用する」からパッチを適用できます（元の実行ファイルはバックアップされ、「元のEXEへ復元」で戻せます）。必ずOutFoxを終了した状態で実行してください。',
  'location':'Program/OutFox.exe'}
}

CHANGES={
 'sch': ['短いフリーズアローの末端が二重に縮小される表示を補正。',
         'CONSTANT使用時、始点の表示に合わせて帯・終端の透明度を同期。',
         '点滅のタイミングと、地雷が消える方向を調整。',
         'OutFox 0.4.19／0.5.0に合わせた描画処理と互換設定を収録。'],
 'stage':['コース途中終了時、消失した曲情報を参照して出るLuaエラーを防止。',
          'CAPTURE MEの動画シークによる停止を回避。',
          '退出時の不要な更新を省き、エラーログの発生を抑制。',
          '背景の表示・再生速度を保ちながら、終了処理を安定化。'],
 'announcer':['DDR SELECTIONで1st系／Extreme・SN2系の音声を切替。',
              '音声形式・ファイル名・フォルダの別名を吸収して、用途別の配置を確認。',
              '現在の割当：1st系＝DDR 1st Mix、Extreme・SN2系＝DDR Extreme。',
              '各スキンに対応する音声セットを、選択したフォルダから使用。'],
 'patch':['試聴切替などの音声位置取得で、読取先がない場合のクラッシュを防止。',
          '対象は既知の0.5.0ビルドのみ。他のクラッシュ全般を直すものではない。']}
PLAY_IMPACT={
 'sch':'他のノーツスキンを選べばプレイ可能です。旧版でもプレイできますが、上記の表示差が残る場合があります。SCH自体が不足すると、そのスキンは使えません。',
 'stage':'OutFox 0.4.19／0.5.0・StepMania・ITGManiaのCAPTURE MEに対応するパッチです。開始位置を調整した動画を先頭から再生し、モニター数による速度差を補正します。0.5.0で未適用の場合はランダム候補から除外し、直接選択時はシークせず既存動画を再生します。',
 'announcer':'対応する音声が不足すると、その場面のアナウンスが省略されるか、既定の音声で再生されます。',
 'patch':'未適用でも起動・プレイできますが、特定条件でクラッシュする可能性があるため適用を推奨します。'}

def current_explanation(key,result):
    if key!='patch':
        from material_check import explanation
        return explanation(result)
    if not result:return '未確認です。一覧の「チェックする」を押して、選択中のOutFoxのEXEを検査してください。'
    return {'applied':'適用済みです。EXE全体のSHA256が、既知の適用後EXEと一致しています。',
            'unapplied':'未適用です。EXE全体のSHA256が、このパッチに対応する原本と一致しています。',
            'unsupported':'対象外または未知のビルドです。実行ファイルのSHA-256が既知の原本・適用後のいずれとも一致しないため、安全のため変更を無効にしています。',
            'unavailable':'EXEを読み取れませんでした。対象フォルダとProgram/OutFox.exeの有無・アクセス権を確認してください。素材の検査結果は別に表示しています。'}[result['state']]

def open_details(app,key):
    import tkinter as tk
    from tkinter import ttk
    from tkinter.scrolledtext import ScrolledText
    from pathlib import Path
    import stage_installation
    if app.busy or key not in CATALOG:return
    item=CATALOG[key];root=Path(app.path.get()).resolve()
    popup=tk.Toplevel(app.window);popup.title(item['name']+' の詳細');popup.geometry('720x610');popup.minsize(560,460)
    attach(app,popup)
    footer=ttk.Frame(popup,padding=(16,10));footer.pack(side='bottom',fill='x')
    frame=ttk.Frame(popup,padding=16);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text=item['name'],style='Heading.TLabel').pack(anchor='w',pady=(0,8))
    body=ScrolledText(frame,wrap='word',font=('Yu Gothic UI',11),relief='flat',height=17,padx=10,pady=8)
    body.pack(fill='both',expand=True);body.tag_configure('heading',font=('Yu Gothic UI',11,'bold'),spacing1=12,spacing3=5)
    advanced_var=tk.BooleanVar();advanced=ttk.Frame(frame)
    toggle=ttk.Checkbutton(frame,text='復元・技術情報',variable=advanced_var)
    toggle.pack(anchor='w',pady=(10,0))
    technical=tk.StringVar();ttk.Label(advanced,textvariable=technical,wraplength=650).pack(anchor='w')
    close=ttk.Button(footer,text='閉じる',command=lambda:None if app.busy else popup.destroy());close.pack(side='right')
    apply=ttk.Button(footer,text='適用する',style='Accent.TButton')
    restore=ttk.Button(advanced,text='元のEXEへ復元')
    def recheck():
        if app.busy:return
        if key=='patch':
            from engine_patch import inspect
            def finished(value):app.show_asset_patch(value);render()
            app.work(lambda:inspect(root),finished)
        else:
            from material_check import inspect_materials
            def finished(values):
                app.asset_materials=values
                for k,v in values.items():app.asset_table.item(k,values=(CATALOG[k]['name'],v['label'],CATALOG[k]['summary']),tags=(app.asset_color(k,v),))
                render()
            app.work(lambda:inspect_materials(root),finished)
    ttk.Button(footer,text='状態を確認',command=recheck).pack(side='left')
    from theme_profile import sources
    definitions = sources(root)
    enciso = key == 'stage' and stage_installation.upstream(definitions.get(key, {}).get('url', ''))
    if enciso:
        stage_installation.link_buttons(frame).pack(side='bottom', anchor='w', pady=(8,0))
    if key in definitions:
        from archive_import import open_dialog
        ttk.Button(footer,text='配布元・素材ZIP…',command=lambda:open_dialog(app,key)).pack(side='left',padx=6)
    def evidence():
        result=app.asset_patch if key=='patch'else app.asset_materials.get(key)
        window=tk.Toplevel(popup);window.title('判定根拠の詳細');window.geometry('820x530');attach(app,window)
        text=ScrolledText(window,wrap='word');text.pack(fill='both',expand=True,padx=10,pady=10);text.insert('end',current_explanation(key,result));text.configure(state='disabled')
    ttk.Button(advanced,text='判定根拠の詳細…',command=evidence).pack(anchor='w',pady=5)
    def show_advanced():
        if advanced_var.get():advanced.pack(fill='x',pady=(8,0))
        else:advanced.pack_forget()
    toggle.configure(command=show_advanced)
    def render():
        result=app.asset_patch if key=='patch' else app.asset_materials.get(key)
        body.configure(state='normal');body.delete('1.0','end')
        summary=current_explanation(key,result)
        if key!='patch'and result:summary='\n'.join(summary.splitlines()[:3])+'\n不足ファイルの一覧は「復元・技術情報」→「判定根拠の詳細…」で確認できます。'
        if enciso:
            body.insert('end', stage_installation.guide(result.get('installation') if result else None) + '\n\n')
        for heading,text in (('このウィンドウでの操作',item['action']),('現在の状態と判定根拠',summary),('A3 AIでの修正点','\n'.join('・'+line for line in CHANGES[key])),('プレイへの影響',PLAY_IMPACT[key])):
            body.insert('end',heading+'\n','heading');body.insert('end',text+'\n\n')
        body.configure(state='disabled')
        apply.pack_forget();restore.pack_forget()
        if key=='patch' and result and result['state']=='unapplied':apply.pack(side='right',before=close,padx=8)
        if key=='patch' and result and result['state']=='applied':restore.pack(anchor='w',pady=(8,0))
        if key!='patch':
            from material_transaction import latest
            apply.configure(text=('パッチを適用' if key=='stage' and __import__('capture05').enabled(root) else '推奨構成にする'),state='normal' if result and (result['state'] in ('missing','different') or key=='announcer' and result.get('presence')) else 'disabled')
            restore.configure(text='適用前へ復元')
            apply.pack(side='right',before=close,padx=8)
            if latest(root,key+'-local') or latest(root,key):restore.pack(anchor='w',pady=(8,0))
        technical.set('配置先：'+str(game_path(root,item['location']))+(('\nSHA256：'+result['sha256']+'\n適用前バックアップ：Program/OutFox.exe.before-position-null-patch.bak') if key=='patch' and result else ''))
    def run(undo):
        if key!='patch':
            from material_local import plan as local_plan
            from material_transaction import apply as apply_materials,restore as restore_materials,latest
            if app.busy:return
            def refresh(_):
                from material_check import inspect_materials
                app.work(lambda:inspect_materials(root),finished_materials)
            def finished_materials(result):
                app.asset_materials=result
                for k,v in result.items():app.asset_table.item(k,values=(CATALOG[k]['name'],v['label'],CATALOG[k]['summary']),tags=(app.asset_color(k,v),))
                render()
            if undo:
                if messagebox.askokcancel('適用前へ復元','適用後にファイルが変更されていないことを確認した上で、適用前の状態へ戻します。',parent=popup):
                    app.work(lambda:restore_materials(root,key+'-local' if latest(root,key+'-local') else key),refresh)
                return
            choices={}
            if key=='announcer':
                from announcer_support import select_folders
                choices=select_folders(app,popup)
                if choices is None:return
            def review(p):
                blocked=p.get('blocked',[])
                text=f"修正・配置できるファイル：{len(p['changes'])}件\n保留：{len(blocked)}件\n\n"
                text+='\n'.join(i['path'] for i in p['changes'][:12])
                if blocked:text+='\n\n保留の理由：\n'+'\n'.join(i['path']+'：'+i['reason'] for i in blocked[:8])
                if not p['changes']:
                    messagebox.showinfo('自動修正の確認',text if blocked else '既に推奨構成と一致しています。',parent=popup);return
                text+='\n\n※保留ファイルは変更されません。対応可能な修正のみをバックアップ作成後に適用します（共有フォルダの素材は共有先のゲームにも反映されます）。'
                if messagebox.askokcancel('推奨構成の適用確認',text,parent=popup):app.work(lambda:apply_materials(p),refresh)
            app.work(lambda:local_plan(root,key,choices),review)
            return
        def finished(result):app.engine_patch_finished(result);render()
        app.confirm_engine_patch(undo,owner=popup,on_finished=finished)
    apply.configure(command=lambda:run(False));restore.configure(command=lambda:run(True))
    popup.protocol('WM_DELETE_WINDOW',lambda:None if app.busy else popup.destroy());render()
    return popup

def open_inventory_details(app,key,result):
    import tkinter as tk
    from tkinter import ttk
    from tkinter.scrolledtext import ScrolledText
    from theme_profile import sources,asset_source
    import stage_installation
    popup=attach(app,tk.Toplevel(app.window));popup.title('素材の詳細');popup.geometry('760x480')
    bar=ttk.Frame(popup,padding=10);bar.pack(side='bottom',fill='x')
    ttk.Button(bar,text='閉じる',command=popup.destroy).pack(side='right')
    identifier=asset_source(app.path.get(),key)
    definitions = sources(app.path.get())
    enciso = identifier in ('stage', 'characters') and stage_installation.upstream(definitions.get(identifier, {}).get('url', ''))
    if identifier in definitions:
        from archive_import import open_dialog
        ttk.Button(bar,text='配布元・素材ZIP…',command=lambda:open_dialog(app,identifier)).pack(side='left')
    text=ScrolledText(popup,wrap='word');text.pack(fill='both',expand=True,padx=10,pady=10)
    if enciso:
        stage_installation.link_buttons(bar).pack(side='left', padx=6)
        text.insert('end', stage_installation.guide(compatibility=False) + '\n\n')
    lines=(result['entries']or result['paths'])if result else[]
    text.insert('end',('先に一覧画面で「チェックする」を実行してください。'if not result else result.get('description','')+'\n'+result['label']+'\n\n'+'\n'.join(lines)));text.configure(state='disabled')
    return popup
