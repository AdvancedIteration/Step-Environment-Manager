from games import game_path, describe
import setup_messages as messagebox
from setup_windows import attach
"""Song consolidation review and apply dialog."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog
from tkinter.scrolledtext import ScrolledText
import song_consolidation as backend

def open_dialog(app,key,parent):
    popup=tk.Toplevel(parent);popup.title('推奨構成の新規作成');popup.geometry('940x690');attach(app,popup)
    popup.minsize(900,620)
    footer=ttk.Frame(popup,padding=(12,8));footer.pack(side='bottom',fill='x')
    frame=ttk.Frame(popup,padding=12);frame.pack(fill='both',expand=True)
    root=Path(app.path.get()).resolve();group=tk.StringVar(value=str(root/'Songs/_Content Notice Test'));name=tk.StringVar(value='GOLD RUSH (Random)' if key=='goldrush' else 'Tohoku EVOLVED (Random)');mode=tk.StringVar(value='copy');selected={};state={};intro=tk.BooleanVar(value=False);merge_scores=tk.BooleanVar(value=False)
    def invalidate(*_):
        state.pop('plan',None);apply_button.configure(state='disabled',style='TButton');review_button.configure(style='Accent.TButton');close_button.configure(style='TButton');step_text.set('次の操作：元フォルダと作成方式を選び、「変更案を確認」を押してください。');update_fixture_hint()
    from optional_songs import song_roots
    prefix='GOLD RUSH' if key=='goldrush' else 'Tohoku EVOLVED'
    groups=[]
    for songs in song_roots(root):
        if songs.is_dir():
            for candidate in songs.iterdir():
                if candidate.is_dir() and any(p.is_dir() and p.name.casefold().startswith(prefix.casefold()) for p in candidate.iterdir()):groups.append(candidate.resolve())
    groups=sorted(set(groups),key=lambda p:('_content notice test' in p.name.casefold(),str(p).casefold()))
    group.set(str(groups[0]) if groups else str(root/'Songs'))
    from material_check import engine_version
    ttk.Label(frame,text=f'保存先ゲーム {str(engine_version(root))}：{str(root)}',foreground='#007c86',wraplength=880).pack(anchor='w',pady=(0,6))
    step_text=tk.StringVar(value='')
    ttk.Label(frame,textvariable=step_text,foreground='#007c86',wraplength=880).pack(anchor='w',pady=(0,8))
    line=ttk.Frame(frame);line.pack(fill='x');ttk.Label(line,text='作成元グループ').pack(side='left')
    group_box=ttk.Combobox(line,textvariable=group,values=[str(p) for p in groups],state='readonly');group_box.pack(side='left',fill='x',expand=True,padx=6)
    ttk.Label(frame,text='作成元と作成先は選択中のグループ内です。ほかのグループの曲・記録は変更しません。',wraplength=880).pack(anchor='w')
    candidates=ttk.Frame(frame);candidates.pack(fill='x',pady=8)
    def load():
        invalidate();selected.clear()
        for child in candidates.winfo_children():child.destroy()
        base=Path(group.get());prefix='GOLD RUSH' if key=='goldrush' else 'Tohoku EVOLVED'
        if not base.is_dir():return
        generated={Path(item['target']).resolve() for item in backend.restore_candidates(root,key)}
        for p in sorted(base.iterdir()):
            if p.is_dir() and p.name.startswith(prefix):
                v=tk.BooleanVar(value=p.resolve() not in generated and 'Merged' not in p.name and not list(p.glob('*.ssc')));selected[p]=v
                ttk.Checkbutton(candidates,text=p.name+('（無印＝DX）' if key=='goldrush' and p.name=='GOLD RUSH' else ''),variable=v,command=invalidate).pack(anchor='w')
        invalidate()
    group_box.bind('<<ComboboxSelected>>',lambda _:load())
    def browse():
        p=filedialog.askdirectory(parent=popup,title='元曲のあるグループを選択')
        if p:
            if p not in group_box.cget('values'):group_box.configure(values=tuple(group_box.cget('values'))+(p,))
            group.set(p);load()
    ttk.Button(line,text='選択',command=browse).pack(side='right');ttk.Button(line,text='再読込',command=load).pack(side='right')
    from setup_messages import tooltip
    tooltip(group_box,'検出した曲のグループを選択します。通常のバージョン別グループを初期表示し、検証用グループへも切り替えられます。')
    ttk.Label(frame,text='元の曲を残し、ランダム機能に対応した曲フォルダを新しく作成します。').pack(anchor='w',pady=4)
    create_radio=ttk.Radiobutton(frame,text='元を残して新規作成（推奨）',variable=mode,value='copy',command=invalidate);create_radio.pack(anchor='w')
    tooltip(create_radio,'元の曲と記録を残します。作成先には音源・画像・譜面をまとめ、ランダム機能を設定します。')
    def choose_archive():
        if not messagebox.askokcancel('元フォルダを退避する前に','選択した元の曲フォルダは選曲画面から外れ、新しく作成する曲へ統合されます。\n\nスコアを引き継ぐ場合は「セーブデータを統合する」にチェックを入れてください（換算できない記録がある場合は安全のため処理を中止します）。\n\nチェックを入れない場合、元の記録は変更されませんが、元フォルダの退避中はゲーム内に表示されなくなります（「適用前へ復元」で元に戻せます）。',parent=popup):mode.set('copy')
        invalidate()
    archive_radio=ttk.Radiobutton(frame,text='既存フォルダを統合し、元を退避する…',variable=mode,value='archive',command=choose_archive);archive_radio.pack(anchor='w')
    tooltip(archive_radio,'注意事項の確認後に選択できます。元曲を選曲画面から外す操作です。セーブ統合は別のチェックで指定します。')
    save_check=ttk.Checkbutton(frame,text='セーブデータを統合する',variable=merge_scores,command=invalidate);save_check.pack(anchor='w',pady=(4,0))
    tooltip(save_check,'プロフィールごとに判定数からDDR A3スコアを計算し、最も高い記録を新しい曲へ引き継ぎます。オフならセーブデータを変更しません。')
    timing_hint=tk.StringVar()
    if key=='goldrush':
        timing_check=ttk.Checkbutton(frame,text='先頭BPMだけの差を、一覧の先頭フォルダのタイミングへ統一する',variable=intro,command=invalidate);timing_check.pack(anchor='w')
        tooltip(timing_check,'先頭BPMが異なる音源を一つのタイミングに合わせます。音源との同期が変わるため、自動チェックは行いません。')
        ttk.Label(frame,textvariable=timing_hint,foreground='#996000',wraplength=880).pack(anchor='w')
    row=ttk.Frame(frame);row.pack(fill='x',pady=6);ttk.Label(row,text='作成先フォルダ名').pack(side='left');ttk.Entry(row,textvariable=name).pack(side='left',fill='x',expand=True,padx=6)
    ttk.Label(frame,text='セーブデータの統合は任意です。換算できない記録がある場合、「元を残して新規作成」では元の曲にそのまま残り、「元を退避して統合」では安全のため処理を中止します。',wraplength=880).pack(anchor='w')
    report=ScrolledText(frame,wrap='word',height=12);report.pack(fill='both',expand=True,pady=8)
    def show(text):report.configure(state='normal');report.delete('1.0','end');report.insert('1.0',text);report.configure(state='disabled')
    bar=ttk.Frame(frame);bar.pack(fill='x')
    def review():
        if app.busy:return
        leaf=name.get().strip()
        if not leaf or leaf in ('.','..') or any(c in leaf for c in '/\\:'):messagebox.showerror('作成先','フォルダ名だけを入力してください。',parent=popup);return
        invalidate()
        def done(p):
            state['plan']=p;show('方式：'+('元を残して新規作成' if p['mode']=='copy' else '元を退避して統合')+'\n作成先：'+p['target']+'\n元：\n'+'\n'.join(p['folders'])+'\n\n作成ファイル：\n'+'\n'.join(p['output'])+'\n\n記録の引継ぎ：\n'+'\n'.join(p['report']));apply_button.configure(state='normal',style='Accent.TButton');review_button.configure(style='TButton');step_text.set('次の操作：変更内容を確認して「変更を適用」を押してください。')
        folders=[p for p,v in selected.items() if v.get()];target=Path(group.get())/leaf;chosen_mode=mode.get();allow_intro=intro.get();include_scores=merge_scores.get()
        app.work(lambda:backend.plan(root,folders,target,chosen_mode,allow_intro,merge_scores=include_scores),done)
    def refresh_overview():
        from optional_songs import inspect_optional
        def finished(results):
            if Path(app.path.get()).resolve()!=root:return
            app.optional_results=results
            for k,value in results.items():
                row=list(app.optional_table.item(k,'values'));row[1]=value['label']
                app.optional_table.item(k,values=row,tags=('ok' if value['state']=='matched' else 'warning',))
        app.work(lambda:inspect_optional(root),finished)
    def apply():
        p=state.get('plan')
        if app.busy or not p:return
        if not messagebox.askokcancel('変更を適用',f'保存先：{str(root)}\n\n表示されている曲・プロフィールの変更を適用します（変更前のデータは自動バックアップされます）。',parent=popup):return
        def done(path):
            state['backup']=path;invalidate();review_button.configure(style='TButton');close_button.configure(style='Accent.TButton');step_text.set('適用完了：記録IDも設定済みです。この画面を閉じて、ゲーム内でジャケット表示とスコアを確認してください。');show('完了。記録ID同期は不要です。\n復元先：'+path+'\n\n'+'\n'.join(p['report']));refresh_overview()
        app.work(lambda:backend.apply(p),done)
    def restore():
        if app.busy:return
        choices=backend.restore_candidates(root,key)
        if not choices:
            messagebox.showinfo('適用前へ復元','この曲の復元可能な処理はありません。',parent=popup);return
        chooser=tk.Toplevel(popup);chooser.title('復元する曲の作成処理');chooser.geometry('900x330');attach(app,chooser)
        ttk.Label(chooser,text='曲の作成処理のみを表示しています（内部の記録ID同期用バックアップは選択不要です）。').pack(anchor='w',padx=12,pady=10)
        table=ttk.Treeview(chooser,columns=('date','target','mode','profiles'),show='headings',selectmode='browse',height=6)
        for col,title,width in (('date','適用日時',170),('target','作成先フォルダ',400),('mode','方式',150),('profiles','プロフィール数',100)):
            table.heading(col,text=title);table.column(col,width=width)
        table.pack(fill='both',expand=True,padx=12)
        for i,item in enumerate(choices):table.insert('','end',iid=str(i),values=(item['created'].replace('T',' '),item['target'],'別名で新規作成' if item['mode']=='copy' else '元を退避して統合',item['profiles']))
        table.selection_set('0');table.focus('0')
        def close_choice():chooser.destroy()
        def chosen():
            selection=table.selection()
            if not selection:return
            item=choices[int(selection[0])]
            if not messagebox.askokcancel('適用前へ復元',item['target']+'\n\nこの作成処理を取り消します。後から曲や記録が変更されていれば中止します。',parent=chooser):return
            close_choice()
            app.work(lambda:backend.restore(item['backup']),lambda _: (invalidate(),show('復元しました。作成した曲もバックアップ内に保持しています。'),refresh_overview()))
        row=ttk.Frame(chooser);row.pack(fill='x',padx=12,pady=10)
        ttk.Button(row,text='選択した処理を復元',command=chosen).pack(side='right')
        ttk.Button(row,text='キャンセル',command=close_choice).pack(side='right',padx=8)
        table.bind('<Double-1>',lambda _:chosen());chooser.protocol('WM_DELETE_WINDOW',close_choice)
    def seed():
        from song_merge_fixtures import seed as create
        if app.busy:return
        chosen_group=group.get()
        if messagebox.askokcancel('疑似記録の作成','検証用プロフィール3件（A3／別方式／判定数不足）を新規作成します。既存プロフィールには書き込みません。',parent=popup):app.work(lambda:create(root,chosen_group),lambda result:(invalidate(),show('作成しました：\n'+result)))
    test_window=tk.Toplevel(popup);test_window.title('検証・復旧用の操作');test_window.geometry('760x235');attach(app,test_window);test_window.withdraw()
    tests=ttk.Frame(test_window,padding=12);tests.pack(fill='both',expand=True)
    diagnostic=tk.BooleanVar(value=False)
    def toggle_diagnostic():
        if diagnostic.get():test_window.deiconify();test_window.lift()
        else:test_window.withdraw()
    def close_diagnostic():diagnostic.set(False);test_window.withdraw()
    test_window.protocol('WM_DELETE_WINDOW',close_diagnostic)
    diagnostic_toggle=ttk.Checkbutton(footer,text='検証・復旧用の操作を表示',variable=diagnostic,command=toggle_diagnostic);diagnostic_toggle.pack(side='left')
    tooltip(diagnostic_toggle,'通常は使わない疑似プロフィール作成や旧形式の修復を、別ウィンドウで開きます。')
    def sync_scores():
        from song_score_identity import sync
        if not app.busy:app.work(lambda:sync(root),lambda result:(invalidate(),show(result)))
    ttk.Button(tests,text='旧方式で作成した記録のIDを修復',command=sync_scores).grid(row=1,column=0,sticky='w',pady=4)
    ttk.Button(tests,text='検証用プロフィール作成',command=seed).grid(row=0,column=0,sticky='w')
    def toggle_unknown():
        from song_merge_fixtures import toggle_unknown as toggle
        if not app.busy:app.work(lambda:toggle(root),lambda result:(invalidate(),show(result)))
    fixture_button=ttk.Button(tests,text='判定数不足の疑似プロフィールを退避／戻す',command=toggle_unknown);fixture_button.grid(row=0,column=1,sticky='w',padx=6)
    fixture_status=tk.StringVar()
    ttk.Label(tests,textvariable=fixture_status).grid(row=2,column=0,columnspan=2,sticky='w',pady=4)
    def update_fixture_hint():
        if key=='goldrush':
            values=[]
            for path,choice in selected.items():
                if choice.get():
                    try:values.append(backend.read_sm(path)[0].get('BPMS',''))
                    except (ValueError,OSError):pass
            timing_hint.set('選択曲のBPMが異なります。統一すると音源との同期が変わるため、内容を確認して手動で選択してください。' if len(set(values))>1 else '')
        active=(game_path(root, 'Save/LocalProfiles/FFF00003/MERGE-TEST.txt')).is_file()
        needed=active and mode.get()=='archive' and merge_scores.get()
        fixture_status.set('判定数不足の検証プロフィール：'+('有効' if active else '無効・退避済み')+'（通常利用では操作不要）')
        fixture_button.configure(style='Accent.TButton' if needed else 'TButton')
        if needed:
            diagnostic.set(True);toggle_diagnostic();review_button.configure(style='TButton');step_text.set('次の操作：判定数不足の検証プロフィールを退避してください。退避統合ではこの記録を引き継げません。')
    review_button=ttk.Button(bar,text='変更案を確認',command=review,style='Accent.TButton');review_button.pack(side='left',padx=6)
    apply_button=ttk.Button(bar,text='変更を適用',command=apply,state='disabled');apply_button.pack(side='left')
    ttk.Button(bar,text='適用前へ復元',command=restore).pack(side='left',padx=6)
    def refresh_song():
        from song_cache_refresh import invalidate as refresh_cache
        if app.busy:return
        targets=[item['target'] for item in backend.restore_candidates(root,key) if Path(item['target']).is_dir()]
        def action():
            if not targets:raise ValueError('再読込みする作成曲がありません。')
            return '\n'.join(refresh_cache(root,t) for t in targets)
        app.work(action,show)
    ttk.Button(tests,text='作成曲の情報を再読込',command=refresh_song).grid(row=1,column=1,sticky='w',padx=6)
    close_button=ttk.Button(footer,text='閉じる',command=lambda:None if app.busy else popup.destroy());close_button.pack(side='right')
    explanations={
        '変更案を確認':'まだ書き込みません。作成するファイルと、セーブ統合を選んだ場合の換算結果を表示します。',
        '変更を適用':'確認した内容で曲を作成します（変更前のファイルと記録は復元用にバックアップされます）。',
        '適用前へ復元':'作成処理を一覧から選び、適用前へ戻します。プレイ等で記録が変わっていれば停止します。',
        '検証用プロフィール作成':'検証グループ専用の疑似記録を持つ3プロフィールを新規作成します。通常の導入には不要です。',
        '判定数不足の疑似プロフィールを退避／戻す':'換算不能記録を含む検証プロフィールを切り替えます。セーブ統合付きで元を退避する試験の前は、退避が必要です。',
        '旧方式で作成した記録のIDを修復':'以前の2段階方式で作成した曲の記録IDを、ゲーム読み込み後のキャッシュから修復します（現在の新規作成では不要です）。',
        '作成曲の情報を再読込':'作成曲だけの古いキャッシュを破棄し、次回起動時に画像等を読み直します。スコアは変更しません。',
        '閉じる':'この画面を閉じます。まだ適用していない変更は保存されません。'}
    def explain_buttons(container):
        for child in container.winfo_children():
            if isinstance(child,ttk.Button) and child.cget('text') in explanations:tooltip(child,explanations[child.cget('text')])
            explain_buttons(child)
    ttk.Button(tests,text='閉じる',command=close_diagnostic).grid(row=3,column=1,sticky='e',pady=12)
    explain_buttons(popup)
    name.trace_add('write',invalidate);group.trace_add('write',invalidate)
    popup.protocol('WM_DELETE_WINDOW',lambda:None if app.busy else popup.destroy());load()
