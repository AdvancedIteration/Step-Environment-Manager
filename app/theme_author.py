"""Reviewed editor for Theme-owned recommendation data, never live game settings."""
from pathlib import Path
import copy,json,uuid
import tkinter as tk
from tkinter import ttk,simpledialog
import setup_messages as msg
from theme_profile import load,location,validate,settings_ui
from content_transaction import plan,apply,restore,digest_file
from setup_windows import attach
from settings_catalog import ROWS
from settings_presentation import label,value

WARNING='テーマ作者向けの設定画面です（通常の利用では変更不要です）。保存すると、このテーマの定義ファイル（theme.json）内のプリセット推奨値や表示項目が更新されます。ゲームの現在の設定値には直接反映されません。'

def prepare(root,data,expected):
    target=location(root).resolve();original=load(root)
    if original is None:raise ValueError('編集可能なテーマ定義（theme.json）がありません。')
    if digest_file(target)!=expected:raise ValueError('テーマ定義ファイルが変更されています。「再読込」を押して確認してください。')
    from theme_target import name
    validate(data,name(root));stage=__import__('storage_policy').workspace('theme-author-')/'theme.json'
    stage.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    result=plan([(stage,target)],[target.parent],'テーマ作者設定');result.update(author_theme=str(target),author_before=expected);return result

class AuthorPage:
    def __init__(self,app,tabs):
        self.app=app;self.tabs=tabs;self.page=ttk.Frame(tabs,padding=10);tabs.add(self.page,text='テーマ作者向け');self.data=None;self.original=None;self.path=None;self.sha=None;self.drafts={};self.entered=False;self.previous=tabs.tabs()[0]
        ttk.Label(self.page,text='テーマ作者向け：テーマに同梱するプリセット推奨値・表示項目の編集（通常利用では変更不要）',wraplength=900,foreground='#995b00').pack(anchor='w',pady=(0,8))
        top=ttk.Frame(self.page);top.pack(fill='x');self.preset=tk.StringVar();self.box=ttk.Combobox(top,textvariable=self.preset,state='readonly',width=35);self.box.pack(side='left')
        actions=[('プリセットを複製…',self.duplicate,'選択したプリセットを複製して、別名の推奨設定を作成します'),('既定にする',self.make_default,'このテーマで最初に選択される既定プリセットに設定します'),('再読込',self.reload_confirm,'未保存の編集内容を破棄してテーマ定義を再読み込みします')]
        for text,command,hint in actions:self.button(top,text,command,hint).pack(side='left',padx=5)
        self.tree=app.table(self.page,('area','key','name','rec','visible'),('分類','保存キー','項目','推奨値','通常画面に表示'),(75,185,240,230,130),14);self.tree.bind('<Double-1>',self.edit);self.tree.bind('<Return>',self.edit)
        self.tree.bind('<Button-1>',self.click)
        footer=ttk.Frame(self.page);footer.pack(side='bottom',fill='x',pady=(6,0),before=self.tree.master);self.status=tk.StringVar();ttk.Label(self.page,textvariable=self.status,wraplength=900).pack(side='bottom',fill='x',before=self.tree.master)
        self.button(footer,'推奨値を編集…',self.edit,'選択した項目の推奨値を編集します（この時点ではファイルに保存されません）').pack(side='left')
        self.button(footer,'表示／非表示を切替',self.toggle,'このプリセットで通常画面に表示する項目を切り替えます').pack(side='left',padx=5)
        self.button(footer,'定義を復元…',self.undo,'保存前のバックアップからテーマ定義を復元します').pack(side='right')
        self.save_button=self.button(footer,'変更を確認して保存',self.save,'編集内容を検証し、元のテーマ定義をバックアップした上で保存します');self.save_button.pack(side='right',padx=5)
        self.preset.trace_add('write',lambda *_:self.page.after_idle(self.render))
        tabs.bind('<<NotebookTabChanged>>',self.entry,add='+');app.tabs.bind('<<NotebookTabChanged>>',self.entry,add='+');app.path.trace_add('write',self.reload);app.theme_context.trace_add('write',self.reload);self.reload()
    def button(self,parent,text,command,hint):
        b=ttk.Button(parent,text=text,command=command);msg.tooltip(b,hint);return b
    def dirty(self):return self.data is not None and self.data!=self.original
    def stash(self):
        if self.path:self.drafts[str(self.path)]=(copy.deepcopy(self.data),copy.deepcopy(self.original),self.sha)
    def confirm_exit(self):
        self.stash()
        return not any(d!=o for d,o,_ in self.drafts.values())or msg.askokcancel('未保存の作者設定','未保存の作者設定があります。破棄して閉じてもよろしいですか？',parent=self.app.window)
    def entry(self,_=None):
        active=self.app.tabs.select()==str(self.app.theme_page)and self.tabs.select()==str(self.page)
        if not active:self.entered=False;return
        if self.entered:return
        self.entered=True
        if self.app.busy or not msg.askokcancel('テーマ作者向け',WARNING,parent=self.app.window):self.tabs.select(self.previous);self.entered=False
    def reload(self,*_):
        self.stash();self.path=location(self.app.path.get()).resolve()
        try:
            if str(self.path)in self.drafts:self.data,self.original,self.sha=copy.deepcopy(self.drafts[str(self.path)])
            else:self.data=load(self.app.path.get());self.original=copy.deepcopy(self.data);self.sha=digest_file(self.path)
            names=[p['name']for p in(self.data or{}).get('presets',[])];self.box.configure(values=names);self.preset.set(names[0]if names else'');self.render()
        except Exception as e:self.data=None;self.tree.delete(*self.tree.get_children());self.status.set(str(e));self.save_button.configure(state='disabled')
    def current(self):return next((p for p in(self.data or{}).get('presets',[])if p['name']==self.preset.get()),None)
    def render(self):
        self.tree.delete(*self.tree.get_children());p=self.current();self.items={}
        if p:
            ui=settings_ui(self.data,p)
            for area,values in [('native',{**self.data.get('recommendations',{}),**p.get('recommendations',{}),**p['native']}),('theme',p['theme_values'])]:
                for key,rec in values.items():
                    ident=str(len(self.items));self.items[ident]=(area,key);visible=key not in ui.get('hide_'+area,[])and key!='Theme'
                    self.tree.insert('','end',iid=ident,values=('本体'if area=='native'else'Theme',key,label(key),value(key,rec),'専用入口'if key=='Theme'else'表示'if visible else'非表示'))
            self.status.set(('未保存の変更あり ／ 'if self.dirty()else'保存済み ／ ')+'既定：'+str(self.data.get('default_preset',''))+' ／ '+str(self.path))
        else:self.status.set('編集可能なテーマ定義またはプリセットがありません。')
        self.save_button.configure(state='normal'if self.dirty()and not self.app.busy else'disabled',style='Accent.TButton'if self.dirty()else'TButton')
    def click(self,event):
        if self.tree.identify_column(event.x)=='#5':
            key=self.tree.identify_row(event.y)
            if key:self.tree.focus(key);self.toggle();return 'break'
    def toggle(self):
        if self.app.busy:return
        item=self.items.get(self.tree.focus());p=self.current()
        if not item or item[1]=='Theme':return
        area,key=item;hidden=set(settings_ui(self.data,p).get('hide_'+area,[]));hidden.symmetric_difference_update({key});p.setdefault('visibility',{})['hide_'+area]=sorted(hidden);self.render()
    def edit(self,_=None):
        if self.app.busy:return
        item=self.items.get(self.tree.focus());p=self.current()
        if not item or item[1]=='Theme':return
        area,key=item;field='theme_values'if area=='theme'else'native'if key in p['native']else'recommendations';old=p.get(field,{}).get(key,self.data.get('recommendations',{}).get(key,''));choices=self.data.get('settings_ui',{}).get('options',{}).get(key,[])if area=='theme'else next((list(r[3])for r in ROWS if r[0]==key and r[3]),[])
        if '\n'in str(old).strip():return msg.showinfo('推奨値の編集','複数行の設定値はこの画面では編集できません（表示／非表示の切り替えは可能です）。',parent=self.app.window)
        pop=attach(self.app,tk.Toplevel(self.app.window));pop.title('推奨値の編集');body=ttk.Frame(pop,padding=14);body.pack(fill='both',expand=True);ttk.Label(body,text=label(key)+' / '+key).pack(anchor='w');var=tk.StringVar(value=str(old).strip())
        editor=ttk.Combobox(body,textvariable=var,values=choices,state='readonly',width=45)if choices else ttk.Entry(body,textvariable=var,width=45);editor.pack(fill='x',pady=10)
        def keep():
            candidate=copy.deepcopy(self.data);selected=next(x for x in candidate['presets']if x['id']==p['id']);selected.setdefault(field,{})[key]=var.get()
            try:validate(candidate,p['theme'])
            except ValueError as e:return msg.showerror('定義の検証',str(e),parent=pop)
            self.data=candidate;pop.destroy();self.render()
        self.button(body,'変更を仮反映',keep,'編集内容を一覧に仮反映します。ファイルへ保存するには元の画面で「変更を確認して保存」を押してください').pack(side='right')
    def duplicate(self):
        if self.app.busy or not self.current():return
        name=simpledialog.askstring('プリセットを複製','新しいプリセット名',parent=self.app.window)
        if not name:return
        if any(p['name']==name for p in self.data['presets']):return msg.showerror('プリセット名','同じ名前のプリセットがすでに存在します。',parent=self.app.window)
        p=copy.deepcopy(self.current());p.update(id='custom-'+uuid.uuid4().hex[:10],name=name);self.data['presets'].append(p);self.box.configure(values=[p['name']for p in self.data['presets']]);self.preset.set(name);self.render()
    def make_default(self):
        if not self.app.busy and self.current():self.data['default_preset']=self.current()['id'];self.render()
    def reload_confirm(self):
        if self.app.busy:return
        if self.dirty()and not msg.askokcancel('再読込','未保存の編集内容を破棄しますか？',parent=self.app.window):return
        self.data=copy.deepcopy(self.original);self.drafts.pop(str(self.path),None);self.path=None;self.reload()
    def save(self):
        if self.app.busy or not self.dirty():return
        root=self.app.path.get();draft=copy.deepcopy(self.data);expected=self.sha
        def review(p):
            if not p['changes']:return
            changed=[]
            for preset in draft['presets']:
                old=next((x for x in self.original['presets']if x['id']==preset['id']),{})
                if old!=preset:
                    changed.append(preset['name'])
                    for field in ('native','recommendations','theme_values','visibility'):
                        for key,v in preset.get(field,{}).items():
                            before=old.get(field,{}).get(key)
                            if before!=v:changed.append('  '+key+' : '+str(before)+' → '+str(v))
            if draft.get('default_preset')!=self.original.get('default_preset'):changed.append('既定プリセットの変更')
            if msg.askokcancel('テーマ作者設定の保存',f'{'\n'.join(changed)}\n\n{str(self.path)}\n元のテーマ定義をバックアップして保存します（ゲームの現在の設定値は変更されません）。',parent=self.app.window):self.app.work(lambda:apply(p),self.saved)
        self.app.work(lambda:prepare(root,draft,expected),review)
    def saved(self,backup):
        self.drafts.pop(str(self.path),None);self.path=None;self.reload();self.app.preferences.reload();self.status.set(f'保存しました。バックアップ先：{str(backup)}')
    def undo(self):
        if self.app.busy:return
        from content_transaction import BACKUPS
        choices=[]
        for file in BACKUPS.glob('*/plan.json'):
            try:
                p=json.loads(file.read_text(encoding='utf-8'))
                if p.get('author_theme')==str(self.path)and(file.parent/'complete').exists()and not(file.parent/'restored').exists():choices.append(file.parent)
            except(ValueError,OSError):pass
        if not choices:return msg.showinfo('定義の復元','復元できる作者設定のバックアップがありません。',parent=self.app.window)
        folder=max(choices,key=lambda p:p.stat().st_mtime)
        if msg.askokcancel('定義の復元','未保存の編集内容を破棄し、前回保存する前のテーマ定義に戻しますか？',parent=self.app.window):self.app.work(lambda:restore(folder),self.saved)
