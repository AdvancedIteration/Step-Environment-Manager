"""Editable proposals; all writes require a separate reviewed plan."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog
from tkinter.scrolledtext import ScrolledText
import setup_messages as messagebox
from setup_windows import attach
import group_layout as backend

def open_dialog(app):
    if app.busy:return
    root=Path(app.path.get()).resolve();window=tk.Toplevel(app.window);window.title('グループ構成');window.geometry('1080x700');attach(app,window)
    frame=ttk.Frame(window,padding=14);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='候補を確認し、変更後の名前を自由に編集できます。対象外のフォルダはチェックを外してください。',wraplength=1000).pack(anchor='w')
    status=tk.StringVar(value='フォルダ構成を確認しています…');ttk.Label(frame,textvariable=status,wraplength=1000).pack(anchor='w',pady=5)
    state={'rows':[],'plan':None,'roots':backend.related_roots(root),'selected':None}
    related=tk.StringVar(value='\n'.join(map(str,state['roots'])))
    ttk.Label(frame,text='同じ曲・コースフォルダを共有しているゲーム（セーブ内のパス参照もあわせて更新します）').pack(anchor='w')
    ttk.Label(frame,textvariable=related,wraplength=1000).pack(anchor='w')
    def add_root():
        if app.busy:return
        selected=filedialog.askdirectory(parent=window,title='ゲームのルートフォルダを選択')
        if selected:
            path=Path(selected).resolve()
            if path not in state['roots']:state['roots'].append(path);related.set('\n'.join(map(str,state['roots'])));invalidate()
    ttk.Button(frame,text='共有データを参照するゲームを追加',command=add_root).pack(anchor='e')
    tree=app.table(frame,('check','kind','old','version','new','status'),('✓','対象','現在の名前','判定バージョン','変更後の名前','状態'),(35,75,240,130,340,100),8)
    for column in tree['columns']:tree.column(column,stretch=False)
    scroll=ttk.Scrollbar(tree.master,orient='horizontal',command=tree.xview);tree.configure(xscrollcommand=scroll.set);scroll.pack(side='bottom',fill='x',before=tree)
    tree.tag_configure('review',foreground='#996000')
    editor=ttk.Frame(frame);editor.pack(fill='x',pady=7)
    ttk.Label(editor,text='判定バージョン').grid(row=0,column=0,sticky='w')
    version=tk.StringVar();box=ttk.Combobox(editor,textvariable=version,values=['対象外','手動指定',*backend.VERSIONS],state='readonly',width=23);box.grid(row=1,column=0,padx=(0,8))
    ttk.Label(editor,text='変更後の名前（自由入力）').grid(row=0,column=1,sticky='w')
    name=tk.StringVar();ttk.Entry(editor,textvariable=name).grid(row=1,column=1,sticky='ew');editor.columnconfigure(1,weight=1)
    def invalidate():
        state['plan']=None;apply_button.configure(state='disabled',style='TButton')
    def render():
        tree.delete(*tree.get_children())
        for i,r in enumerate(state['rows']):tree.insert('','end',iid=str(i),values=('☑' if r['selected'] else '☐',r['kind'],r['old'],r['version'] or '対象外',r['new'],r['status']),tags=('review',) if r['status']=='要確認' else ())
        invalidate()
    def select(_=None):
        item=tree.focus()
        if item:
            state['selected']=int(item);row=state['rows'][int(item)];version.set(row['version'] or '対象外');name.set(row['new'])
    tree.bind('<<TreeviewSelect>>',select)
    def toggle(event):
        if app.busy:return 'break'
        row=tree.identify_row(event.y)
        if row and tree.identify_column(event.x)=='#1':
            r=state['rows'][int(row)];r['selected']=not r['selected'];render();tree.focus(row);tree.selection_set(row);select();return 'break'
    tree.bind('<Button-1>',toggle)
    from table_helpers import range_checks
    def check_range(keys):
        for key in keys:state['rows'][int(key)]['selected']=True
        render()
    range_checks(tree,check_range,lambda:app.busy)
    def use_version(_=None):
        if app.busy:return
        if state['selected'] is None:return
        v=version.get()
        if v in backend.VERSIONS:name.set(backend.CANONICAL[backend.VERSIONS.index(v)])
    box.bind('<<ComboboxSelected>>',use_version)
    def update():
        if app.busy:return
        if state['selected'] is None:return
        try:backend.valid_name(name.get())
        except ValueError as exc:messagebox.showerror('グループ構成',str(exc),parent=window);return
        i=state['selected'];row=state['rows'][i];row.update(new=name.get(),version='' if version.get()=='対象外' else version.get(),selected=version.get()!='対象外' and name.get()!=row['old'])
        render();tree.focus(str(i));tree.selection_set(str(i));select()
    ttk.Button(editor,text='この行へ反映',command=update).grid(row=1,column=2,padx=(8,0))
    report=ScrolledText(frame,height=6,wrap='word');report.pack(fill='both',expand=True)
    def show(text):report.configure(state='normal');report.delete('1.0','end');report.insert('end',text);report.configure(state='disabled')
    actions=ttk.Frame(frame);actions.pack(fill='x',pady=(8,0))
    def preview():
        if app.busy:return
        update()
        selected=[dict(r) for r in state['rows']]
        def finished(plan):
            state['plan']=plan
            show('\n'.join(m['source']+' → '+m['target'] for m in plan['moves'])+'\n\n'+f"参照更新ファイル数：{len(plan['patches'])}"+'\n'+'\n'.join(plan['roots']))
            apply_button.configure(state='normal' if plan['moves'] else 'disabled',style='Accent.TButton' if plan['moves'] else 'TButton');status.set('変更案を確認してから適用してください。')
        app.work(lambda:backend.plan(root,selected,state['roots']),finished)
    ttk.Button(actions,text='変更案を確認',command=preview,style='Accent.TButton').pack(side='left')
    def applied(folder):
        status.set('適用完了');show(str(folder));load()
    def apply():
        if app.busy or state['plan'] is None:return
        # A draft typed after preview must be reviewed again, not silently lost.
        i=state['selected']
        if i is not None and (name.get()!=state['rows'][i]['new'] or version.get()!=(state['rows'][i]['version'] or '対象外')):
            update();status.set('変更案を確認してから適用してください。');return
        if messagebox.askokcancel('グループ構成','フォルダ名と関連するパス参照を更新します（変更前のデータは自動バックアップされます）。',parent=window):app.work(lambda:backend.apply(state['plan']),applied)
    apply_button=ttk.Button(actions,text='変更を適用',command=apply,state='disabled');apply_button.pack(side='left',padx=6)
    def restore():
        if app.busy:return
        choices=backend.history(root)
        if not choices:messagebox.showinfo('グループ構成','復元できるバックアップはありません',parent=window);return
        popup=tk.Toplevel(window);popup.title('適用前へ復元');popup.geometry('650x250');attach(app,popup)
        selected=tk.StringVar(value=choices[0]);ttk.Combobox(popup,textvariable=selected,values=choices,state='readonly',width=80).pack(padx=12,pady=15)
        def confirm():
            if messagebox.askokcancel('適用前へ復元','適用後に変更されていないことを確認し、元の内容へ戻します。',parent=popup):
                folder=selected.get();app.work(lambda:backend.restore(folder),lambda result:(popup.destroy(),applied(result)))
        ttk.Button(popup,text='復元内容を確認',command=confirm).pack(pady=8)
    ttk.Button(actions,text='適用前へ復元',command=restore).pack(side='left')
    ttk.Button(actions,text='閉じる',command=lambda:None if app.busy else window.destroy()).pack(side='right')
    def loaded(rows):state['rows']=rows;state['selected']=None;render();status.set('候補を確認し、変更後の名前を自由に編集できます。対象外のフォルダはチェックを外してください。')
    def load():app.work(lambda:backend.scan(root),loaded)
    window.protocol('WM_DELETE_WINDOW',lambda:None if app.busy else window.destroy());load()
    return window
