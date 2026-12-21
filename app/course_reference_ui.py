"""Course reference check and repair dialog for the song library."""
from pathlib import Path
import json
import os
import tkinter as tk
from tkinter import ttk

import course_references as courses
import setup_messages as messages
from setup_windows import attach, center_on_workarea
from table_helpers import library_path,sortable
from games import mounts


def open_courses(library, container=None):
    app = library.app
    root = Path(app.path.get()).resolve()
    path_bases=mounts(root,'Courses')
    def label(path):return library_path(root,path,'Courses',path_bases)
    catalog = courses.Catalog(library.rows)
    if app.busy and app.jobs!={'transfer'}:return
    if not catalog.songs:
        if container is not None:
            if not container.winfo_children():ttk.Label(container,text='先に「楽曲・コース管理」で曲スキャンを実行してください。').pack(anchor='w',padx=8,pady=8)
            return
        messages.showinfo('コース参照', '先に「楽曲・コース管理」で曲スキャンを実行してください。', parent=app.window)
        return
    win = container if container is not None else attach(app, tk.Toplevel(app.window))
    for child in win.winfo_children():child.destroy()
    if container is None:
        win.title('コース参照')
        win.after_idle(lambda: center_on_workarea(win) if win.winfo_exists() else None)
    footer = ttk.Frame(win, padding=8)
    footer.pack(side='bottom', fill='x')
    status = tk.StringVar(master=win)
    filters=ttk.Frame(win);filters.pack(fill='x')
    group=tk.StringVar(master=win,value='全グループ');problem=tk.StringVar(master=win,value='すべて')
    ttk.Label(filters,text='グループ').pack(side='left')
    groupbox=ttk.Combobox(filters,textvariable=group,state='readonly',width=25);groupbox.pack(side='left',padx=5)
    ttk.Label(filters,text='問題').pack(side='left')
    problembox=ttk.Combobox(filters,textvariable=problem,state='readonly',width=25);problembox.pack(side='left',padx=5)
    ttk.Label(filters, textvariable=status).pack(side='right')
    ttk.Label(win,text='1. 上の一覧からコースを選び、下の一覧で編集する曲順（スロット）を選択してください。').pack(anchor='w',pady=4)
    listing = app.table(win, ('check','group','course', 'file', 'issues'), ('✓','グループ','コース', 'ファイル', '問題'), (35,150,200,260,220), 6)
    listing.configure(selectmode='browse')
    ttk.Label(win,text='2. 「曲・難易度を変更」で、対応曲と難易度を編集できます。').pack(anchor='w',pady=4)
    slots = app.table(win, ('index', 'ref', 'difficulty', 'issues'), ('曲順', '参照先', '難易度', '問題'), (52, 300, 100, 220), 8)
    slots.configure(selectmode='browse')
    order,sort_state=sortable(listing,('group','course','file','issues'))
    sortable(slots,('index','ref','difficulty','issues'))
    rows = [];checked=set();loading=[False]

    def selected():
        selection = listing.selection()
        return rows[int(selection[0])] if selection else None

    def fill_slots(_=None):
        slots.delete(*slots.get_children())
        course = selected()
        if course:
            for i, slot in enumerate(course['slots']):
                slots.insert('', 'end', iid=str(i), values=(i + 1, slot['reference'], slot['difficulty'], slot['state']))
        refresh_actions()

    def refresh_actions():
        if not win.winfo_exists()or not repair_button.winfo_exists():return
        course=selected();selection=slots.selection()
        if problem.get() in ('旧難易度表記','未登録の難易度表記') or any(
                int(i) in checked and any(courses.course_level(s['difficulty']) for s in rows[int(i)]['slots'])
                for i in listing.get_children()):
            batch_button.pack(side='left',padx=4)
            batch_button.configure(state='disabled' if app.busy else 'normal')
        else:batch_button.pack_forget()
        if any(int(i) in checked and any(s.get('proposed') for s in rows[int(i)]['slots']) for i in listing.get_children()):
            fix_button.pack(side='left',padx=4)
            fix_button.configure(state='disabled' if app.busy else 'normal')
        else:fix_button.pack_forget()
        ready=bool(course and selection)and not app.busy
        repair_button.configure(state='normal'if ready else'disabled',style='Accent.TButton'if ready else'TButton')
        retire_button.configure(state='normal'if(checked or course)and not app.busy else'disabled')

    def group_name(course):
        parts=label(course['path']).split('/')
        return parts[1]if len(parts)>2 else'（直下）'

    def render(*_):
        if loading[0]or not win.winfo_exists():return
        focus=listing.focus();listing.delete(*listing.get_children())
        for i,course in enumerate(rows):
            issues=course['error']or' ／ '.join(dict.fromkeys(s['state']for s in course['slots']if s['state']))
            if group.get()!='全グループ'and group_name(course)!=group.get():continue
            if problem.get()=='問題なし'and issues:continue
            if problem.get()=='問題あり'and not issues:continue
            if problem.get()not in ('すべて','問題あり','問題なし')and problem.get()not in issues:continue
            listing.insert('','end',iid=str(i),values=('☑'if i in checked else'☐',group_name(course),course['title'],label(course['path']),issues))
        if focus and listing.exists(focus):listing.focus(focus);listing.selection_set(focus)
        order(sort_state['column']or'group',sort_state['reverse']);fill_slots()
        status.set(f'{len(listing.get_children())} / {len(rows)}  ✓ {len(checked)}')

    def loaded(value):
        if not listing.winfo_exists():
            return
        rows[:] = value
        checked.clear();loading[0]=True
        groups=['全グループ']+sorted({group_name(c)for c in rows})
        issues=['すべて','問題あり','問題なし']+sorted({s['state']for c in rows for s in c['slots']if s['state']}|{c['error']for c in rows if c['error']})
        groupbox.configure(values=groups);problembox.configure(values=issues)
        if group.get()not in groups:group.set('全グループ')
        if problem.get()not in issues:problem.set('すべて')
        loading[0]=False;render()

    def scan(_=None,reuse=False):
        if win.winfo_exists() and (not app.busy or app.jobs=={'transfer'}):
            if not reuse:library.course_cache.clear()
            app.work(lambda: courses.scan(root,catalog,library.course_cache),loaded,job='inspection')

    def retire():
        if app.busy:return
        visible=[int(i)for i in listing.get_children()if int(i)in checked]
        targets=[rows[i]for i in visible]if visible else([selected()]if selected()else[])
        if targets and messages.askokcancel('コースを退避','\n'.join(library_path(root,c['path'],'Courses')for c in targets),parent=win):
            app.work(lambda:courses.retire_many(root,targets),scan)

    def repair():
        if app.busy:return
        course, selection = selected(), slots.selection()
        if not course or not selection:
            return
        index = int(selection[0]); slot = course['slots'][index]
        popup = attach(app, tk.Toplevel(win));popup.title('曲・難易度を変更');popup.geometry('960x600')
        ttk.Label(popup,text=f"{course['title']}  #{index+1}  {slot['reference']} / {slot['difficulty']}",wraplength=780,padding=8).pack(anchor='w')
        ttk.Label(popup,text='曲名やグループ名の一部を入力して検索できます（空欄で全候補を表示。ファイルパスの入力は不要です）。',wraplength=780,padding=8).pack(anchor='w')
        query = tk.StringVar(master=popup,value=courses.reference_query(slot['reference']))
        entry=ttk.Entry(popup,textvariable=query);entry.pack(fill='x',padx=8,pady=8)
        diffbar=ttk.Frame(popup);diffbar.pack(fill='x',padx=8,pady=4)
        ttk.Label(diffbar,text='難易度').pack(side='left')
        difficulty=tk.StringVar(master=popup,value='現在の指定を維持')
        difficulty_values={'現在の指定を維持':None,'BEGINNER':'Beginner','BASIC':'Easy','DIFFICULT':'Medium','EXPERT':'Hard','CHALLENGE':'Challenge','EDIT':'Edit'}
        suggested=courses.course_level(slot['difficulty'])
        if suggested and suggested!='?' and not slot.get('dynamic'):
            difficulty.set(next(label for label,v in difficulty_values.items() if v and v.lower()==suggested))
        ttk.Combobox(diffbar,textvariable=difficulty,values=list(difficulty_values),state='readonly',width=24).pack(side='left',padx=8)
        search_status=tk.StringVar(master=popup,value='検索中…')
        ttk.Label(popup,textvariable=search_status,wraplength=780).pack(anchor='w',padx=8,pady=4)
        bar = ttk.Frame(popup);bar.pack(side='bottom', fill='x', padx=8, pady=8)
        tree = app.table(popup, ('group', 'title', 'file','charts'), ('グループ', '曲名', '曲フォルダ','対応譜面'), (150, 220, 230,220), 10)
        reorder,_=sortable(tree,('group','title','file','charts'))
        eligible = []
        ttk.Label(bar,text='選択した難易度とコースのプレイスタイルに対応する曲を表示します。').pack(side='left')

        def available(_=None):
            ready=bool(tree.selection())and not app.busy
            apply_button.configure(state='normal'if ready else'disabled',style='Accent.TButton'if ready else'TButton')

        initial=bool(slot.get('preferred')) and len(slot['matches'])>1 and not slot['dynamic']
        narrow=tk.BooleanVar(master=popup,value=initial)
        if initial:
            ttk.Checkbutton(diffbar,text='参照先候補に絞る',variable=narrow).pack(side='left')

        def populate(*_):
            tree.delete(*tree.get_children())
            chosen=difficulty_values[difficulty.get()]
            matches,found=courses.search(catalog,query.get(),slot['difficulty']if chosen is None else chosen,slot['style'])
            if narrow.get() and query.get()==courses.reference_query(slot['reference']):
                matches=slot['preferred']
                level=slot['difficulty'] if chosen is None else chosen
                found=[s for s in matches if courses.Catalog.eligible(s,level,slot['style'])]
            eligible[:]=found
            for i, song in enumerate(eligible):
                names={'beginner':'BEGINNER','easy':'BASIC','medium':'DIFFICULT','hard':'EXPERT','challenge':'CHALLENGE','edit':'EDIT'}
                charts=[]
                for chart in song['Charts']:
                    if courses.Catalog.eligible(dict(Charts=[chart]),slot['difficulty']if chosen is None else chosen,slot['style']):
                        charts.append(chart['Style'].removeprefix('dance-').upper()+' '+names.get(chart['Difficulty'].lower(),chart['Difficulty'])+' '+str(chart['Meter']))
                values = (song['Group'], song['Title'], song['FolderName'],' / '.join(charts))
                tree.insert('', 'end', iid=str(i), values=values)
            search_status.set(f'検索完了：曲名一致 {len(matches)}曲 ／ 選択可能 {len(eligible)}曲'+('。難易度・スタイルの条件に合う譜面がありません。'if matches and not eligible else'。一致する曲がありません。'if not matches else''))
            reorder('title',False);available()
            if len(eligible)==1:tree.selection_set('0');tree.focus('0');available()

        def confirm():
            if app.busy:return
            choice = tree.selection()
            if not choice:
                return
            target = eligible[int(choice[0])]
            chosen=difficulty_values[difficulty.get()]
            try: after = courses.repair(course, index, target, catalog,chosen)
            except (ValueError, UnicodeError) as error:
                messages.showerror('参照先を変更', str(error), parent=popup);return
            detail = f"{course['title']}  #{index+1}\n{slot['reference']} → {catalog.token(target)}"
            detail+=f"\n{slot['difficulty']} → {slot['difficulty']if chosen is None else difficulty.get()}"
            if after==course['raw']:return
            if messages.askokcancel('参照先を変更', detail, parent=popup):
                popup.destroy()
                app.work(lambda: courses.apply(root, course, after), scan)

        apply_button=ttk.Button(bar,text='変更を適用',command=confirm,state='disabled');apply_button.pack(side='right')
        tree.bind('<<TreeviewSelect>>',available)
        tree.bind('<Double-1>',lambda _:confirm());tree.bind('<Return>',lambda _:confirm())
        def candidate_menu(event):
            key=tree.identify_row(event.y)
            if not key:return
            tree.focus(key);tree.selection_set(key);available();menu=tk.Menu(popup,tearoff=False)
            def details():
                from song_details import open_details
                open_details(app,eligible[int(key)],library=library)
            menu.add_command(label='曲の詳細',command=details)
            try:menu.tk_popup(event.x_root,event.y_root)
            finally:menu.grab_release()
        tree.bind('<Button-3>',candidate_menu)
        entry.bind('<Return>',lambda _:confirm()if len(eligible)==1 else tree.focus_set())
        narrow.trace_add('write',populate)
        query.trace_add('write', populate);difficulty.trace_add('write',populate);populate()
        entry.focus_set();entry.selection_range(0,'end')

    def fix_references():
        if app.busy:return
        targets=[rows[int(i)] for i in listing.get_children() if int(i) in checked]
        try:changes=courses.reference_changes(targets)
        except ValueError as error:
            messages.showerror('参照先を一括固定',str(error),parent=win);return
        if not changes:return
        popup=attach(app,tk.Toplevel(win));popup.title('参照先を一括固定');popup.geometry('1000x530')
        footer=ttk.Frame(popup,padding=8);footer.pack(side='bottom',fill='x')
        table=app.table(popup,('file','index','ref','path'),('ファイル','曲順','変更前','変更後'),(335,55,210,370),14)
        library.horizontal_scroll(table)
        for course,_,edits in changes:
            for _,_,new,index,old in edits:
                table.insert('','end',values=(label(course['path']),index,old,new))
        summary=f'{len(changes)}ファイル ／ {len(table.get_children())}か所'
        ttk.Label(footer,text=summary).pack(side='left')
        def confirm():
            if app.busy:return
            if not messages.askokcancel('参照先を一括固定',summary+'\n一覧にある変更を適用しますか？',parent=popup):return
            popup.destroy()
            app.work(lambda:courses.apply_difficulties(root,changes,kind='references'),scan)
        ttk.Button(footer,text='変更を適用',command=confirm,style='Accent.TButton').pack(side='right')

    def batch_difficulties():
        if app.busy:return
        targets=[rows[int(i)] for i in listing.get_children() if int(i) in checked]
        if not targets:
            messages.showinfo('難易度を一括変換','一覧で対象のコースにチェックを付けてください。',parent=win)
            return
        names={}
        for course in targets:
            for slot in course['slots']:
                old=slot['difficulty']
                if courses.course_level(old):names.setdefault(courses.key(old),old)
        if not names:
            messages.showinfo('難易度を一括変換','選択範囲に旧表記・未登録の表記はありません。',parent=win)
            return
        popup=attach(app,tk.Toplevel(win))
        popup.title('難易度を一括変換')
        popup.geometry('910x570')
        bar=ttk.Frame(popup,padding=8);bar.pack(fill='x')
        ttk.Label(bar,text='検索').pack(side='left')
        all_names='すべての旧表記'
        source=tk.StringVar(master=popup,value=all_names)
        dest=tk.StringVar(master=popup)
        box=ttk.Combobox(bar,textvariable=source,values=[all_names,*sorted(names.values())],state='readonly',width=21)
        box.pack(side='left',padx=6)
        ttk.Label(bar,text='置換後').pack(side='left')
        default='対応表に従う'
        skip='変更しない'
        target=ttk.Combobox(bar,textvariable=dest,width=21,state='readonly')
        target.pack(side='left',padx=6)
        ttk.Label(popup,text='未登録の表記は「検索」で個別に選択し、置換後の難易度を指定できます。').pack(anchor='w',padx=10)
        bottom=ttk.Frame(popup,padding=8);bottom.pack(side='bottom',fill='x')
        summary=tk.StringVar(master=popup)
        ttk.Label(bottom,textvariable=summary).pack(side='left')
        table=app.table(popup,('file','index','ref','before','after'),('ファイル','曲順','参照先','変更前','変更後'),(320,55,225,105,105),15)
        plan=[]
        def preview(*_):
            table.delete(*table.get_children())
            mapping={k:courses.course_level(v).title() for k,v in names.items() if courses.course_level(v)!='?'}
            if source.get()!=all_names:
                mapping={courses.key(source.get()):courses.SAVE_LEVEL[dest.get()]} if dest.get()!=skip else {}
            plan.clear()
            try:plan.extend(courses.difficulty_changes(targets,mapping))
            except ValueError as error:
                summary.set(str(error));apply_button.configure(state='disabled');return
            count=0
            for course,_,edits in plan:
                path=label(course['path'])
                for _,_,new,index,ref,old in edits:
                    table.insert('','end',values=(path,index,ref,old,courses.DDR_LABELS[new]))
                    count+=1
            summary.set(f'チェック {len(targets)}件 ／ 変更 {len(plan)}ファイル・{count}か所')
            apply_button.configure(state='normal' if plan else 'disabled')
        def select(*_):
            if source.get()==all_names:
                target.configure(values=[default],state='disabled');dest.set(default)
            else:
                target.configure(values=[skip,*courses.SAVE_LEVEL],state='readonly')
                candidate=courses.course_level(source.get())
                dest.set(skip if candidate=='?' else courses.DDR_LABELS[candidate.title()])
            preview()
        def confirm():
            if app.busy or not plan:return
            if not messages.askokcancel('難易度を一括変換',summary.get()+'\n一覧にある変更を適用しますか？',parent=popup):return
            changes=list(plan)
            popup.destroy()
            app.work(lambda:courses.apply_difficulties(root,changes),scan)
        apply_button=ttk.Button(bottom,text='変更を適用',command=confirm,style='Accent.TButton')
        apply_button.pack(side='right')
        box.bind('<<ComboboxSelected>>',select,add='+')
        target.bind('<<ComboboxSelected>>',preview,add='+')
        select()

    def restore():
        if app.busy:return
        entries = sorted(courses.history(root).glob('*/applied'), key=lambda p:p.stat().st_mtime, reverse=True)
        popup = attach(app, tk.Toplevel(win));popup.title('コース変更を復元');popup.geometry('740x430')
        bar = ttk.Frame(popup);bar.pack(side='bottom', fill='x')
        tree = app.table(popup, ('file', 'action'), ('ファイル', '変更'), (560, 120), 10)
        for i, marker in enumerate(entries):
            record = json.loads((marker.parent / 'plan.json').read_text(encoding='utf-8'))
            if 'batch' in record:
                first=record['batch'][0]['path']
                tree.insert('', 'end', iid=str(i), values=(f"{len(record['batch'])}件 ／ {library_path(root,first,'Courses')}",'参照先を一括固定' if record.get('kind')=='references' else '難易度一括変換'))
                continue
            tree.insert('', 'end', iid=str(i), values=(library_path(root,record['path'],'Courses'), '変更' if record['after'] else '退避'))
        sortable(tree,('file','action'))

        def confirm():
            choice = tree.selection()
            if choice and messages.askokcancel('コース変更を復元', tree.set(choice[0], 'file'), parent=popup):
                directory = entries[int(choice[0])].parent
                popup.destroy();app.work(lambda: courses.restore(root, directory), scan)

        ttk.Button(bar, text='復元', command=confirm).pack(side='right')

    def set_checks(enabled):
        for i in listing.get_children():
            if enabled:checked.add(int(i))
            else:checked.discard(int(i))
        render()
    def toggle(event=None):
        if app.busy:return'break'
        if event and event.type==tk.EventType.ButtonPress:
            if listing.identify_column(event.x)!='#1':return
            key=listing.identify_row(event.y)
        else:key=listing.focus()
        if key:
            i=int(key)
            if i in checked:checked.remove(i)
            else:checked.add(i)
            listing.focus(key);listing.selection_set(key);render()
        return'break'
    def open_folder():
        course=selected()
        if course:os.startfile(course['path'].parent)
    def context(event):
        key=listing.identify_row(event.y)
        if not key:return
        listing.focus(key);listing.selection_set(key);fill_slots();menu=tk.Menu(win,tearoff=False)
        menu.add_command(label='チェックを切替',command=toggle);menu.add_command(label='フォルダを開く',command=open_folder)
        try:menu.tk_popup(event.x_root,event.y_root)
        finally:menu.grab_release()
    listing.bind('<<TreeviewSelect>>',fill_slots);listing.bind('<Button-1>',toggle);listing.bind('<space>',toggle);listing.bind('<Button-3>',context)
    from table_helpers import range_checks
    range_checks(listing,lambda keys:(checked.update(map(int,keys)),render()),lambda:app.busy)
    listing.heading('check',command=lambda:set_checks(any(int(i)not in checked for i in listing.get_children())))
    slots.bind('<<TreeviewSelect>>',lambda _:refresh_actions())
    for title,command in (('全チェック',lambda:set_checks(True)),('全解除',lambda:set_checks(False)),('再チェック',scan)):
        ttk.Button(footer,text=title,command=command).pack(side='left',padx=3)
    repair_button=ttk.Button(footer,text='曲・難易度を変更',command=repair);repair_button.pack(side='left',padx=3)
    fix_button=ttk.Button(filters,text='参照先を一括固定',command=fix_references)
    batch_button=ttk.Button(filters,text='難易度を一括変換',command=batch_difficulties)
    retire_button=ttk.Button(footer,text='コースを退避',command=retire);retire_button.pack(side='left',padx=3)
    ttk.Button(footer,text='フォルダを開く',command=open_folder).pack(side='left',padx=3)
    ttk.Button(footer,text='コース変更を復元',command=restore).pack(side='right',padx=3)
    group.trace_add('write',render);problem.trace_add('write',render);library.course_actions=refresh_actions
    if container is None:ttk.Button(footer, text='閉じる', command=win.destroy).pack(side='right')
    refresh_actions();scan(reuse=True)
    return dict(listing=listing,slots=slots,checked=checked,loaded=loaded,group=group,problem=problem,repair=repair,repair_button=repair_button)
