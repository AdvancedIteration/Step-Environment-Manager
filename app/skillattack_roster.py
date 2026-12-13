"""Single-page cached dancer browser; editing is staged until reviewed save."""
import copy,json,re
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import ttk
import setup_messages as msg
import content_transaction as tx
from skillattack_names import presentation

def needs_rebuild(folder):
    folder=Path(folder);output=folder/'sa_top.lua'
    if not output.is_file():return True
    stamp=output.stat().st_mtime_ns
    return any(p.is_file()and p.stat().st_mtime_ns>stamp for p in [folder/n for n in ('manager-display.tsv','manager-rivals.tsv','dancers.json','db_state.json','cache/master_music.txt')])

def prepare(root,areas,aliases,codes):
    from skillattack_manager import directory,AREAS
    if len(areas)>3 or len(set(areas))!=len(areas)or any(a not in AREAS for a in areas):raise ValueError('エリアは重複せず最大3件で選択してください。')
    if any(not re.fullmatch(r'[0-9]{8}',c)for c in codes):raise ValueError('ダンサーコードは8桁で指定してください。')
    for code,pair in aliases.items():
        if not re.fullmatch(r'[0-9]{8}',code)or len(pair)!=2 or len(pair[0])>32 or any(ord(c)<32 for c in pair[0])or pair[1]not in ('',*AREAS):raise ValueError('表示名・所属の設定が不正です。')
    folder=directory(root);stage=__import__('storage_policy').workspace('skillattack-settings-')
    display=['version\t1',*['area\t'+a for a in areas],*['\t'.join(('alias',c,*v))for c,v in sorted(aliases.items())]]
    (stage/'manager-display.tsv').write_text('\n'.join(display)+'\n',encoding='utf-8')
    (stage/'manager-rivals.tsv').write_text('version\t1\n'+''.join('rival\t'+c+'\n'for c in sorted(codes)),encoding='utf-8')
    plan=tx.plan([(stage/n,folder/n)for n in ('manager-display.tsv','manager-rivals.tsv')],[folder],'SkillAttack表示設定・RIVAL候補')
    plan['skillattack_settings']=str(folder.resolve());return plan

def latest_backup(folder):
    choices=[]
    for p in tx.BACKUPS.glob('*/plan.json'):
        try:
            if json.loads(p.read_text(encoding='utf-8')).get('skillattack_settings')==str(Path(folder).resolve())and(p.parent/'complete').exists()and not(p.parent/'restored').exists():choices.append(p.parent)
        except(OSError,ValueError):pass
    return max(choices,key=lambda p:p.stat().st_mtime)if choices else None

class Roster:
    def __init__(self,app,pane,changed):
        from skillattack_manager import AREAS
        self.app=app;self.pane=pane;self.changed=changed;self.people={};self.aliases={};self.candidates=set();self.baseline=None;self.folder=None;self.drafts={};self.loading=False;self.editor=None;self.sort=('name',False);self.timer=None;self.raw_areas=AREAS
        self.area_values={name:code for code,name in AREAS.items()};self.area_labels={v:k for k,v in self.area_values.items()}
        top=ttk.Frame(pane);top.pack(fill='x',pady=(2,6));self.area_fields=[tk.StringVar()for _ in range(3)]
        ttk.Label(top,text='対象エリア').pack(side='left')
        for var in self.area_fields:
            box=ttk.Combobox(top,textvariable=var,values=['',*self.area_values],state='readonly',width=12);box.pack(side='left',padx=(4,0));var.trace_add('write',self.area_changed);msg.tooltip(box,'エリア1位の対象地域（最大3件）。選んだエリアの登録者を下に表示します。')
        ttk.Label(top,text='名前・コード検索').pack(side='left',padx=(10,4));self.query=tk.StringVar();self.search=ttk.Entry(top,textvariable=self.query,width=20);self.search.pack(side='left',fill='x',expand=True)
        msg.tooltip(self.search,'検索は設定エリア外も含む全登録者が対象です。RIVAL候補の絞り込み中は候補内を検索します。')
        self.query.trace_add('write',self.search_changed)
        bar=ttk.Frame(pane);bar.pack(fill='x');ttk.Label(bar,text='表示').pack(side='left');self.scope=tk.StringVar(value='選択エリア');self.filter=ttk.Combobox(bar,textvariable=self.scope,state='readonly',width=25);self.filter.pack(side='left',padx=5);self.scope.trace_add('write',lambda *_:self.render())
        self.info=tk.StringVar();ttk.Label(bar,textvariable=self.info).pack(side='left',padx=8)
        self.tree=app.table(pane,('candidate','code','name','game','area','status'),('RIVAL候補','ダンサーコード','登録名','ゲーム内表示名','所属エリア','取得状況'),(80,115,180,145,135,155),14)
        for col in ('candidate','code','name','game','area','status'):self.tree.heading(col,command=lambda k=col:self.order(k))
        from table_helpers import range_checks
        range_checks(self.tree,lambda keys:(self.candidates.update(keys),self.render(),self.changed()),lambda:self.app.busy)
        self.tree.bind('<Double-1>',self.double);self.tree.bind('<Return>',lambda _:self.edit('name'));self.tree.bind('<Button-1>',self.click)
        self.tree.tag_configure('edited',foreground='#087f91')
        self.tree.tag_configure('needs-name',foreground='#b45b00')
        from ui_theme import color_legend,WARNING,ACCENT
        self.legend=color_legend(pane,[(WARNING,'要確認・変換候補'),(ACCENT,'手動設定あり')],prefix='ゲーム内表示名の空欄：登録名と同じ')
        self.legend.pack(side='bottom',fill='x',pady=(3,0),before=self.tree.master)
        self.tip=None;self.tip_timer=None;self.tip_key=None
        self.tree.bind('<Motion>',self.hover);self.tree.bind('<Leave>',self.hide_tip);self.tree.bind('<ButtonPress>',self.hide_tip,add='+');self.tree.bind('<MouseWheel>',self.hide_tip,add='+');self.tree.bind('<Destroy>',self.hide_tip,add='+')
        self.tree.bind('<Button-3>',self.menu)
    def snapshot(self):return self.areas(),copy.deepcopy(self.aliases),set(self.candidates)
    def areas(self):return [self.area_values[v.get()]for v in self.area_fields if v.get()in self.area_values]
    def dirty(self):return self.baseline is not None and self.snapshot()!=self.baseline
    def load(self,root,reset=False):
        from skillattack_manager import directory,config,dancers,rival_candidates
        previous_folder=self.folder;query=self.query.get();scope=self.scope.get()
        if self.folder:self.drafts[str(self.folder)]=(self.snapshot(),copy.deepcopy(self.baseline))
        folder=directory(root).resolve();self.folder=folder;self.db=folder/'db';self.people=dancers(root)
        if reset:self.drafts.pop(str(folder),None)
        saved=config(root);initial=(saved[0],saved[1],set(rival_candidates(root)))
        current,self.baseline=self.drafts.get(str(folder),(copy.deepcopy(initial),copy.deepcopy(initial)))
        self.loading=True;self.aliases=copy.deepcopy(current[1]);self.candidates=set(current[2])
        for i,var in enumerate(self.area_fields):var.set(self.area_labels.get(current[0][i],'')if i<len(current[0])else'')
        self.query.set(query if previous_folder==folder else'');self.scope.set(scope if previous_folder==folder else'選択エリア');self.loading=False;self.area_changed()
    def area_changed(self,*_):
        if self.loading:return
        values=['選択エリア',*[self.area_labels[a]for a in dict.fromkeys(self.areas())],'RIVAL候補','全登録者'];self.filter.configure(values=values)
        if self.scope.get()not in values:self.scope.set('選択エリア')
        self.render();self.changed()
    def search_changed(self,*_):
        if self.loading:return
        if self.timer:self.pane.after_cancel(self.timer)
        self.info.set('検索中…');self.timer=self.pane.after(150,self.render)
    def record(self,code):
        person=self.people.get(code,{});name=str(person.get('name')or code);area=person.get('area','');alias=self.aliases.get(code,['',''])
        return code,name,self.raw_areas.get(alias[1],alias[1])or self.raw_areas.get(area,area)
    def name_info(self,code):return presentation(self.people.get(code,{}),code,self.aliases.get(code,['',''])[0])
    def render(self):
        if self.loading:return
        self.hide_tip()
        if self.timer:self.pane.after_cancel(self.timer);self.timer=None
        if self.editor:self.editor.destroy();self.editor=None
        selected=set(self.tree.selection());y=self.tree.yview()[0];self.tree.delete(*self.tree.get_children());query=self.query.get().strip().casefold().replace('-','');scope=self.scope.get();areas=self.areas();rows=[]
        for code in set(self.people)|self.candidates|set(self.aliases):
            row=self.record(code)
            if query and query not in ' '.join((*row,self.name_info(code)['display'])).casefold().replace('-',''):continue
            if scope=='RIVAL候補':
                if code not in self.candidates:continue
            elif not query and scope!='全登録者':
                wanted=areas if scope=='選択エリア'else[self.area_values.get(scope,'')]
                if row[2]not in [self.raw_areas.get(a,a)for a in wanted]:continue
            rows.append(row)
        key,reverse=self.sort;index={'code':0,'name':1,'area':2}.get(key)
        rows.sort(key=lambda row:((row[index].casefold()if index is not None else self.name_info(row[0])['display'].casefold()if key=='game'else row[0]in self.candidates if key=='candidate'else(self.db/('score_'+row[0]+'.txt')).is_file()),row[0]),reverse=reverse)
        for code,name,area in rows:
            path=self.db/('score_'+code+'.txt');cached='手元データ '+datetime.fromtimestamp(path.stat().st_mtime).strftime('%Y-%m-%d')if path.is_file()else'未取得'
            info=self.name_info(code)
            self.tree.insert('','end',iid=code,values=('☑'if code in self.candidates else'☐',code,name,info['display']if info['display']!=name else'',area,cached),tags=('needs-name',)if info['needs_edit']else('edited',)if code in self.aliases else())
        keep=selected&set(self.tree.get_children())
        if keep:self.tree.selection_set(*keep)
        self.tree.yview_moveto(y);self.info.set(f'{len(rows)}人表示 ／ RIVAL候補 {len(self.candidates)}人'+(' ／ 検索は全エリア対象'if query and scope!='RIVAL候補'else' ／ エリア選択・全登録者・検索から表示できます'if not areas and scope=='選択エリア'else''))
    def order(self,key):self.sort=(key,not self.sort[1]if self.sort[0]==key else False);self.render()
    def set_candidate(self,enabled):
        if self.app.busy:return
        selected=set(self.tree.selection());self.candidates.update(selected)if enabled else self.candidates.difference_update(selected);self.render();self.changed()
    def click(self,event):
        code=self.tree.identify_row(event.y)
        if code and self.tree.identify_column(event.x)=='#1'and not self.app.busy:
            self.tree.selection_set(code);self.set_candidate(code not in self.candidates);return 'break'
    def double(self,event):
        code=self.tree.identify_row(event.y);column=self.tree.identify_column(event.x)
        if code and column in ('#3','#4','#5'):self.tree.selection_set(code);self.edit('area'if column=='#5'else'name');return 'break'
    def edit(self,field):
        if self.app.busy or len(self.tree.selection())!=1:return
        code=self.tree.selection()[0];column='game'if field=='name'else'area';self.tree.see(code);bbox=self.tree.bbox(code,column)
        if not bbox:return
        if self.editor:self.editor.destroy()
        name,area=self.record(code)[1:];var=tk.StringVar(value=self.name_info(code)['display']if field=='name'else self.area_labels.get(self.aliases.get(code,['',''])[1],next((k for k,v in self.area_values.items()if self.raw_areas[v]==area),'')))
        style=ttk.Style(self.tree)
        style.configure('Inline.TEntry',padding=(4,0))
        style.configure('Inline.TCombobox',padding=(4,0))
        widget=ttk.Entry(self.tree,textvariable=var,style='Inline.TEntry')if field=='name'else ttk.Combobox(self.tree,textvariable=var,values=['',*self.area_values],state='readonly',style='Inline.TCombobox')
        self.editor=widget;widget.place(x=bbox[0],y=bbox[1],width=bbox[2],height=bbox[3]);widget.focus_set()
        if field=='name':widget.selection_range(0,'end')
        def commit(_=None):
            if self.editor is not widget:return
            text=var.get().strip();pair=list(self.aliases.get(code,['','']))
            if field=='name':
                if len(text)>32 or any(ord(c)<32 for c in text):msg.showerror('SkillAttack','表示名は32文字以内で入力してください。',parent=self.pane);return 'break'
                pair[0]=''if text==self.name_info(code)['automatic']else text
            else:pair[1]=self.area_values.get(text,'')
            if any(pair):self.aliases[code]=pair
            else:self.aliases.pop(code,None)
            self.editor=None;widget.destroy();self.render();self.changed();return 'break'
        def cancel(_=None):self.editor=None;widget.destroy();return 'break'
        widget.bind('<Return>',commit);widget.bind('<Escape>',cancel)
        if field=='area':widget.bind('<<ComboboxSelected>>',commit)
        else:widget.bind('<FocusOut>',commit)
    def reset_alias(self):
        if self.app.busy:return
        for code in self.tree.selection():self.aliases.pop(code,None)
        self.render();self.changed()
    def menu(self,event):
        code=self.tree.identify_row(event.y)
        if not code or self.app.busy:return
        if code not in self.tree.selection():self.tree.selection_set(code)
        menu=tk.Menu(self.tree,tearoff=False);menu.add_command(label='ゲーム内名を編集',command=lambda:self.edit('name'));menu.add_command(label='所属を編集',command=lambda:self.edit('area'));menu.add_command(label='RIVAL候補へ追加',command=lambda:self.set_candidate(True));menu.add_command(label='候補から外す',command=lambda:self.set_candidate(False));menu.add_command(label='表示の上書きを解除',command=self.reset_alias);menu.tk_popup(event.x_root,event.y_root)
    def hide_tip(self,_=None):
        if self.tip_timer:self.tree.after_cancel(self.tip_timer);self.tip_timer=None
        if self.tip:self.tip.destroy();self.tip=None
        self.tip_key=None
    def hover(self,event):
        code=self.tree.identify_row(event.y);column=self.tree.identify_column(event.x);key=(code,column)
        if key==self.tip_key:return
        self.hide_tip()
        if not code or column not in ('#3','#4'):return
        self.tip_key=key
        def show():
            self.tip_timer=None
            if self.tip_key!=key or not self.tree.winfo_exists():return
            self.tip=tk.Toplevel(self.tree);self.tip.overrideredirect(True);self.tip.attributes('-disabled',True)
            ttk.Label(self.tip,text=self.name_info(code)['tooltip'],wraplength=480,padding=8,background='#fff9d9',foreground='#222222',relief='solid').pack()
            self.tip.update_idletasks();x=min(event.x_root+12,self.tree.winfo_screenwidth()-self.tip.winfo_reqwidth()-12);y=min(event.y_root+18,self.tree.winfo_screenheight()-self.tip.winfo_reqheight()-45);self.tip.geometry(f'+{max(0,x)}+{max(0,y)}')
        self.tip_timer=self.tree.after(450,show)
