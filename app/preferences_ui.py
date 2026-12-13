from games import game_path, describe
import setup_messages as messagebox
from setup_windows import attach
"""Automatically loaded current/recommended/staged preference editor."""
import configparser
import re
from pathlib import Path
import tkinter as tk
from tkinter import ttk
from settings_catalog import ROWS, display, equivalent, fail_type,noteskins,noteskin_type

VOLUMES=('SoundVolume','SongPreviewVolume','AttractVolume','EffectVolume')

def read_values(root):
    root=Path(root);ini=configparser.RawConfigParser(strict=False);ini.optionxform=str
    ini.read_string((game_path(root, 'Save/Preferences.ini')).read_text(encoding='utf-8-sig'))
    values={k:v for s in ini.sections() if s.startswith('Options') for k,v in ini.items(s)}
    if ini.has_section('Game-dance'):
        for key in ('Theme','Announcer','DefaultModifiers'):
            if ini.has_option('Game-dance',key):values[key]=ini.get('Game-dance',key)
    values['FailType']=fail_type(values.get('DefaultModifiers',''))
    values['NoteSkin']=noteskin_type(values.get('DefaultModifiers',''),noteskins(root))
    try:
        text=(game_path(root, 'Save/OutFoxPrefs.ini')).read_text(encoding='utf-8-sig')
        match=re.search(r'^SmartTimings=(.*)$',text,re.M)
        values['SmartTimings']=match[1].strip() if match else '未確認'
    except OSError:values['SmartTimings']='未確認'
    try:values['windows']='標準と一致' if all(equivalent(values[f'TimingWindowSecondsW{i}'],v) for i,v in enumerate((.0225,.045,.090,.135,.180),1)) else '変更あり'
    except KeyError:values['windows']='未対応'
    return values

def menu_ready(root):
    ini=configparser.RawConfigParser(strict=False);ini.read(game_path(Path(root), 'Save/Keymaps.ini'),encoding='utf-8-sig')
    return all(ini.get('dance','1_'+k,fallback='').strip(': ') for k in ('MenuLeft','MenuRight','MenuUp','MenuDown','Start'))

class PreferencePage:
    def __init__(self,app,page):
        self.app=app;self.page=page;self.values={};self.rows={};self.theme_rows={};self.theme_widgets=[];self.loading=False;self.timer=None;self.reviewed=None;self.volume_selected=False
        self.volume_mode=tk.BooleanVar(value=False)
        heading=ttk.Frame(page);heading.pack(fill='x',pady=(0,8))
        recommend=ttk.Button(heading,text='推奨値にする',style='Accent.TButton',command=self.recommend);recommend.pack(side='left')
        messagebox.tooltip(recommend,'選択中プリセットの推奨値を「変更後」欄へ一括入力します（ファイルへの保存は「変更を適用」で行います）')
        from ui_theme import color_legend,SUCCESS,WARNING,ACCENT
        self.legend=color_legend(heading,[(SUCCESS,'推奨値'),(WARNING,'任意設定'),(ACCENT,'変更予定')])
        self.legend.pack(side='left',fill='x',expand=True,padx=12)
        box=ttk.Frame(page);box.pack(fill='both',expand=True)
        self.fixed_header=ttk.Frame(box);self.fixed_header.pack(fill='x',padx=(0,12));self.fixed_header.columnconfigure(0,weight=0)
        for col,label in enumerate(('項目','現在値','推奨値','変更後')):ttk.Label(self.fixed_header,text=label,style='Heading.TLabel').grid(row=0,column=col,sticky='w',padx=8,pady=6)
        self.canvas=tk.Canvas(box,highlightthickness=0);scroll=ttk.Scrollbar(box,orient='vertical',command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.canvas.pack(side='left',fill='both',expand=True)
        self.content=ttk.Frame(self.canvas);self.item=self.canvas.create_window((0,0),window=self.content,anchor='nw')
        self.canvas.bind('<Configure>',lambda e:self.canvas.itemconfigure(self.item,width=e.width))
        self.content.bind('<Configure>',lambda e:self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        header_widths=[None]
        def align_header(_=None):
            widths=tuple(self.content.grid_bbox(column,0,column,self.content.grid_size()[1])[2]for column in range(4))
            if widths==header_widths[0]:return
            header_widths[0]=widths
            for column,width in enumerate(widths):self.fixed_header.columnconfigure(column,minsize=width)
        self.align_header=align_header
        self.content.bind('<Configure>',lambda _:app.window.after_idle(align_header),add='+')
        self.content.columnconfigure(0,weight=1)
        for column,caption in enumerate(self.fixed_header.winfo_children()):self.content.columnconfigure(column,minsize=caption.winfo_reqwidth()+16)
        for index,(key,label,rec,choices,note) in enumerate(ROWS,1):
            line=index*3-2;v=tk.StringVar();current=tk.StringVar(value='未確認');warning=tk.StringVar()
            title=ttk.Label(self.content,text=label,takefocus=True);title.grid(row=line,column=0,sticky='w',padx=8,pady=6)
            title.bind('<Double-1>',lambda e,k=key:self.details(k))
            title.bind('<Return>',lambda e,k=key:self.details(k))
            status=ttk.Label(self.content,textvariable=current,wraplength=175);status.grid(row=line,column=1,sticky='w',padx=8)
            recommended=tk.StringVar(value=display(key,rec))
            ttk.Label(self.content,textvariable=recommended,wraplength=175).grid(row=line,column=2,sticky='w',padx=8)
            reverse={display(key,c):c for c in choices} if choices else {}
            if key=='volume':
                editor=ttk.Frame(self.content)
                ttk.Checkbutton(editor,text='音量を統一',variable=self.volume_mode,command=self.volume_mode_changed).pack(side='left')
                self.volume_entry=ttk.Entry(editor,textvariable=v,width=5,style='SetupEditable.TEntry',state='disabled');self.volume_entry.pack(side='left')
                ttk.Label(editor,text='%').pack(side='left')
            elif key=='Theme':editor=ttk.Combobox(self.content,textvariable=v,state='disabled',width=27,style='SetupEditable.TCombobox')
            elif choices==():editor=ttk.Label(self.content,textvariable=v,width=29)
            elif choices:editor=ttk.Combobox(self.content,textvariable=v,values=list(reverse),state='readonly',width=27,style='SetupEditable.TCombobox')
            else:editor=ttk.Entry(self.content,textvariable=v,width=29,style='SetupEditable.TEntry')
            editor.grid(row=line,column=3,sticky='w',padx=8)
            message=ttk.Label(self.content,textvariable=warning,foreground='#F59E0B',wraplength=800)
            message.grid(row=line+1,column=0,columnspan=4,sticky='w',padx=8);message.grid_remove()
            ttk.Separator(self.content,orient='horizontal').grid(row=line+2,column=0,columnspan=4,sticky='ew',padx=8,pady=3)
            self.rows[key]=dict(var=v,current=current,status=status,editor=editor,warning=warning,message=message,rec=rec,choices=choices,reverse=reverse,note=note,recommended=recommended)
            v.trace_add('write',lambda *_,k=key:self.edited(k))
        # Scope wheel handling to this page; no global bindings that interfere with other tabs.
        self.native_widgets={key:[w for w in self.content.winfo_children()if int(w.grid_info().get('row',-10))in range(i*3+1,i*3+4)]for i,key in enumerate(self.rows)}
        def wheel(e):self.canvas.yview_scroll(-int(e.delta/120),'units');return 'break'
        def bind_wheel(w):
            w.bind('<MouseWheel>',wheel)
            for child in w.winfo_children():bind_wheel(child)
        bind_wheel(box)
        self.status=tk.StringVar(value='対象フォルダを確認しています。')
        ttk.Label(page,textvariable=self.status,wraplength=920).pack(anchor='w',pady=(8,4))
        bar=ttk.Frame(page);bar.pack(fill='x')
        reload_button=ttk.Button(bar,text='再読込',command=self.reload);reload_button.pack(side='left')
        messagebox.tooltip(reload_button,'未適用の変更を破棄して、現在の設定値を読み直します')
        restore_button=ttk.Button(bar,text='適用前へ復元',command=self.restore);restore_button.pack(side='right',padx=(8,0))
        messagebox.tooltip(restore_button,'前回適用する前のバックアップから設定を元に戻します')
        self.apply_button=ttk.Button(bar,text='変更を適用',style='Accent.TButton',command=self.apply,state='disabled');self.apply_button.pack(side='right')
        messagebox.tooltip(self.apply_button,'変更内容を確認し、バックアップを作成した上でゲームの設定へ反映します')
        app.path.trace_add('write',self.invalidate)
        page.bind('<Destroy>',self.destroy,add='+')
        app.window.after_idle(self.reload)

    def destroy(self,event):
        if event.widget==self.page and self.timer:
            self.app.window.after_cancel(self.timer);self.timer=None

    def invalidate(self,*_):
        self.values={};self.reviewed=None;self.apply_button.configure(state='disabled')
        self.status.set('対象フォルダを確認しています。')
        if self.timer:self.app.window.after_cancel(self.timer)
        self.timer=self.app.window.after(350,self.reload)

    def reload(self):
        self.timer=None
        if self.app.busy:
            self.timer=self.app.window.after(200,self.reload);return
        try:values=read_values(self.app.path.get())
        except (OSError,ValueError,configparser.Error):
            self.values={};self.apply_button.configure(state='disabled');self.status.set('上部のゲーム一覧から操作対象のゲームを選択してください。')
            for r in self.rows.values():r['current'].set('未確認')
            return
        self.values=values;self.loading=True;self.volume_selected=False;self.volume_mode.set(False);self.volume_entry.configure(state='disabled');self.reviewed=None
        if hasattr(self.app,'refresh_theme_status'):self.app.refresh_theme_status()
        from theme_profile import load as load_profile
        try:profile=load_profile(self.app.path.get())or{}
        except(ValueError,OSError,TypeError)as error:
            self.loading=False;self.values={};self.apply_button.configure(state='disabled');self.status.set(str(error));return
        from preset_store import default
        from theme_profile import settings_ui
        hidden=set(settings_ui(profile,default(self.app.path.get())).get('hide_native',[]))|{'Theme'}
        for key,widgets in self.native_widgets.items():
            for widget in widgets:widget.grid_remove()if key in hidden else widget.grid()
        skins=noteskins(self.app.path.get())
        r=self.rows['NoteSkin'];r['choices']=tuple(skins);r['reverse']={n:n for n in skins};r['editor'].configure(values=skins,state='readonly' if skins else 'disabled')
        r['rec']='SCH-NORMAL-RAINBOW' if 'SCH-NORMAL-RAINBOW' in skins else next((n for n in skins if n.casefold()=='default'),'未導入')
        r['recommended'].set(r['rec'])
        from preset_store import default
        from theme_profile import load
        try:preset=default(self.app.path.get());profile=load(self.app.path.get())or{}
        except (ValueError,OSError,TypeError):preset=None;profile={}
        for key,row in self.rows.items():
            row['rec']=preset['native'].get(key,preset.get('recommendations',{}).get(key,profile.get('recommendations',{}).get(key,'未指定')))if preset else'未指定'
            row['recommended'].set(display(key,row['rec']))
        self.build_theme_rows(preset)
        if hasattr(self.app,'reload_theme_presets'):self.app.reload_theme_presets()
        self.master=values.get('SoundVolume','0.5')
        try:self.volume_default=str(round(float(self.master)*100))
        except ValueError:self.volume_default='50'
        for key,r in self.rows.items():
            raw=values.get(key,'未対応')
            if key=='volume':
                parts=[values.get(k,'未対応') for k in VOLUMES]
                raw='統一' if len(set(parts))==1 else '個別設定'
                r['current'].set(raw);r['var'].set(self.volume_default)
            else:
                r['current'].set(display(key,raw))
                r['var'].set(display(key,raw))
                if key not in values:r['editor'].configure(state='disabled')
                elif r['choices']!=() and key!='Theme':r['editor'].configure(state='readonly' if r['choices'] else 'normal')
            r['status'].configure(foreground='#246747' if equivalent(raw,r['rec']) else '#996000')
        self.loading=False;self.refresh()

    def volume_mode_changed(self):
        self.volume_selected=self.volume_mode.get()
        self.volume_entry.configure(state='normal' if self.volume_selected else 'disabled')
        self.reviewed=None;self.refresh()

    def target(self,key):
        r=self.rows[key];v=r['var'].get().strip()
        if key=='AllowExtraStage':return {'OFF':'0','ON':'1'}.get(v,v)
        return r['reverse'].get(v,v)

    def edited(self,key):
        if self.loading:return
        if key=='volume':self.volume_selected=self.volume_mode.get()
        self.reviewed=None;self.refresh()

    def theme_unlocked(self):
        return describe(self.app.path.get())['family']!='outfox' or self.values.get('GimmickMode') in ('0','1') and self.target('GimmickMode')=='0'

    def theme_choices(self):
        base=game_path(self.app.path.get(),'Appearance/Themes')
        return sorted(p.name for p in base.iterdir() if p.is_dir() and not p.name.startswith('_') and (p/'metrics.ini').is_file()) if base.is_dir() else []

    def recommend(self):
        if self.app.busy or not self.values:return
        self.loading=True
        for key,r in self.rows.items():
            if not r['editor'].winfo_manager():continue
            if r['rec']=='未指定':continue
            if key in ('windows','SmartTimings','AllowW1'):continue
            if key=='volume' and not self.volume_mode.get():continue
            if key!='volume' and key not in self.values:continue
            if key=='OnlyDedicatedMenuButtons' and not menu_ready(self.app.path.get()):continue
            if key=='NoteSkin' and r['rec'] not in noteskins(self.app.path.get()):continue
            r['var'].set(self.volume_default if key=='volume' else display(key,r['rec']))
        for r in self.theme_rows.values():
            if r['choices']:r['var'].set(r['rec'].strip())
        self.volume_selected=self.volume_mode.get();self.loading=False;self.refresh()

    def updates(self):
        values={}
        for key,r in self.rows.items():
            if key=='Theme'or not r['editor'].winfo_manager():continue
            if key in ('windows','SmartTimings','AllowW1'):continue
            if key!='volume' and key not in self.values:continue
            if key=='NoteSkin' and not noteskins(self.app.path.get()):continue
            target=self.target(key)
            if key=='volume':
                if not self.volume_selected:continue
                n=float(target)
                if not 0<=n<=100:raise ValueError('音量は0～100%で指定してください。')
                for k in VOLUMES:
                    if k in self.values and not equivalent(self.values.get(k),n/100):values[k]=f'{n/100:.6f}'
                continue
            if equivalent(target,self.values.get(key)):continue
            if key=='Theme' and target!=self.rows[key]['rec'] and (not self.theme_unlocked() or target not in self.theme_choices()):raise ValueError('別のテーマへ切り替えるには、「CONSTANT対応の描画」をOFFにしてください。')
            if r['choices'] and target not in r['choices']:raise ValueError('選択肢から値を選んでください。')
            if key=='SongsPerPlay' and (not target.isdigit() or not 1<=int(target)<=99):raise ValueError('曲数は1～99で指定してください。')
            if key=='TimingWindowAdd' and not -.5<=float(target)<=.5:raise ValueError('判定の追加時間は-0.5～0.5秒で指定してください。')
            if key=='OnlyDedicatedMenuButtons' and target=='1' and not menu_ready(self.app.path.get()):raise ValueError('先に1Pの専用Menuボタンと決定ボタンを割り当ててください。')
            values[key]=target
        return values

    def build_theme_rows(self,preset):
        from settings_presentation import label,value
        from theme_target import name
        for widget in self.theme_widgets:widget.destroy()
        self.theme_widgets=[];self.theme_rows={}
        if not preset:return
        root=game_path(self.app.path.get(),'Save/UserPrefs')/name(self.app.path.get());start=len(ROWS)*3+3
        heading=ttk.Label(self.content,text='Theme独自設定',style='Heading.TLabel');heading.grid(row=start-1,column=0,columnspan=4,sticky='w',padx=8,pady=8);self.theme_widgets.append(heading)
        from theme_profile import load
        from theme_profile import settings_ui
        ui=settings_ui(load(self.app.path.get()),preset);options=ui.get('options',{})
        for index,(key,rec)in enumerate((k,v)for k,v in preset['theme_values'].items()if k not in ui.get('hide_theme',[])):
            current=(root/(key+'.cfg')).read_text(encoding='utf-8-sig')if(root/(key+'.cfg')).exists()else'';line=start+index*3;var=tk.StringVar(value=current.strip())
            choices=options.get(key,[])
            if choices:
                names=ui.get('labels',{}).get(key,{});shown=tk.StringVar(value=names.get(current.strip(),current.strip()));reverse={names.get(v,v):v for v in choices}
                editor=ttk.Combobox(self.content,textvariable=shown,values=list(reverse),state='readonly',width=27)
                editor.bind('<<ComboboxSelected>>',lambda _,v=var,s=shown,r=reverse:v.set(r[s.get()]))
                var.trace_add('write',lambda *_,v=var,s=shown,n=names:s.set(n.get(v.get(),v.get())))
            else:editor=ttk.Entry(self.content,textvariable=var,width=29,state='disabled')
            widgets=[ttk.Label(self.content,text=label(key),wraplength=220),ttk.Label(self.content,text=value(key,current)if current else'未設定',wraplength=175),ttk.Label(self.content,text=value(key,rec),wraplength=175),editor,ttk.Separator(self.content)]
            for col,w in enumerate(widgets[:4]):w.grid(row=line,column=col,sticky='w',padx=8,pady=6)
            widgets[4].grid(row=line+2,column=0,columnspan=4,sticky='ew',padx=8,pady=3)
            self.theme_widgets+=widgets;self.theme_rows[key]=dict(var=var,current=current,rec=str(rec),choices=choices,editor=editor);var.trace_add('write',lambda *_:None if self.loading else self.refresh())
    def theme_changes(self):
        changes={k:r['var'].get().strip()for k,r in self.theme_rows.items()if r['choices']and r['var'].get().strip()!=r['current'].strip()}
        if any(v not in self.theme_rows[k]['choices']for k,v in changes.items()):raise ValueError('選択肢から値を選んでください。')
        return changes

    def refresh(self):
        self.app.window.after_idle(self.align_header)
        if not self.values:return
        theme=self.rows['Theme'];unlocked=self.theme_unlocked()
        theme['editor'].configure(state='readonly' if unlocked and not hasattr(self.app,'theme_settings')else'disabled',values=self.theme_choices() if unlocked else ())
        if not unlocked and self.target('Theme') not in (self.values.get('Theme'),theme['rec']):
            self.loading=True;theme['var'].set(self.values.get('Theme','未確認'));self.loading=False
        for key,r in self.rows.items():
            if not r['editor'].winfo_manager():r['message'].grid_remove();continue
            target=self.target(key)
            if key=='volume':
                different=False
            else:different=not equivalent(target,r['rec'])
            note=('この環境では設定を確認できません。' if target in ('未確認','未対応') else r['note']) if different else ''
            if key=='NoteSkin' and r['rec']!='未指定'and r['rec']not in noteskins(self.app.path.get()):note='推奨NoteSkinが未導入です。「素材の確認・導入」タブから追加してください。'
            r['warning'].set(note)
            if note:r['message'].grid()
            else:r['message'].grid_remove()
            staged=key=='volume' and self.volume_selected or not equivalent(target,self.values.get(key)) and key not in ('windows','SmartTimings')
            (self.volume_entry if key=='volume' else r['editor']).configure(foreground='#006eaa' if staged and r['choices']!=() else '#222222')
        try:u=self.updates()
        except (ValueError,TypeError) as ex:self.status.set(str(ex));self.apply_button.configure(state='disabled');return
        total=len(u)+len(self.theme_changes());self.status.set(f'変更予定：{total}項目（「変更を適用」を押すまでファイルは書き換わりません）' if total else '現在の設定を表示しています。')
        from theme_target import name
        self.apply_button.configure(state='normal' if total or name(self.app.path.get())!=self.values.get('Theme')else 'disabled')

    def details(self,key):
        if self.app.busy:return
        r=self.rows[key];popup=tk.Toplevel(self.app.window);popup.title(next(label for k,label,*_ in ROWS if k==key));popup.geometry('650x300');attach(self.app,popup)
        frame=ttk.Frame(popup,padding=18);frame.pack(fill='both',expand=True)
        ttk.Label(frame,text='現在：'+r['current'].get()+'　／　推奨：'+display(key,r['rec']),wraplength=600).pack(anchor='w',pady=8)
        if key=='Theme':ttk.Combobox(frame,textvariable=r['var'],values=self.theme_choices(),state='readonly' if self.theme_unlocked() else 'disabled',width=40,style='SetupEditable.TCombobox').pack(anchor='w')
        elif r['choices']==():ttk.Entry(frame,textvariable=r['var'],state='disabled',width=45,style='SetupEditable.TEntry').pack(anchor='w')
        elif r['choices']:ttk.Combobox(frame,textvariable=r['var'],values=list(r['reverse']),state='readonly',width=40,style='SetupEditable.TCombobox').pack(anchor='w')
        else:ttk.Entry(frame,textvariable=r['var'],style='SetupEditable.TEntry').pack(anchor='w')
        ttk.Label(frame,textvariable=r['warning'],foreground='#F59E0B',wraplength=600).pack(anchor='w',pady=12)
        if key=='volume':ttk.Scale(frame,from_=0,to=100,command=lambda x:r['var'].set(str(round(float(x))))).pack(fill='x')
        if key=='GimmickMode':ttk.Label(frame,text='保存先：Preferences.ini。OFFへ変更すると、一覧のテーマ選択が有効になります。',wraplength=600).pack(anchor='w',pady=8)
        if key=='NoteSkin':ttk.Label(frame,text='保存先：Preferences.iniのDefaultModifiers。プロフィールやテーマの矢印設定がある場合はそちらが優先されます。',wraplength=600).pack(anchor='w',pady=8)
        if r['choices']!=() or key=='Theme' and self.theme_unlocked():ttk.Button(frame,text='この項目を適用',command=lambda:self.apply(key)).pack(anchor='w',pady=10)
        ttk.Button(frame,text='閉じる',command=lambda:None if self.app.busy else popup.destroy()).pack(side='right')
        popup.protocol('WM_DELETE_WINDOW',lambda:None if self.app.busy else popup.destroy())

    def apply(self,only=None):
        if self.app.busy:return
        from preferences_setup import plan,apply
        try:u=self.updates()
        except ValueError as ex:messagebox.showerror('設定値の確認',str(ex),parent=self.app.window);return
        if only:u={k:v for k,v in u.items() if k==only or only=='volume' and k in VOLUMES or only=='Theme' and k=='GimmickMode'}
        themed=self.theme_changes()if not only else{}
        root=str(Path(self.app.path.get()).resolve())
        from theme_target import name as target_name
        activate=False
        if not only and target_name(root)!=describe(root)['theme']:
            activate=messagebox.askokcancel('使用テーマの確認','ゲーム本体の使用テーマもこのテーマへ切り替えますか？\n'+target_name(root),parent=self.app.window,ok_text='はい',cancel_text='いいえ')
        if not u and not themed and not activate:return
        if getattr(self.app,'theme_settings',None)is not None and not only:
            from preset_store import default,prepare,apply as apply_preset
            preset=default(root)
            if preset:
                def ready(p):
                    from settings_presentation import label,value
                    lines=[label(c['key'])+'：'+value(c['key'],c['before'])+' → '+value(c['key'],c['after'])for c in p['details']]
                    for c in p['changes']:
                        if Path(c['path']).suffix=='.cfg':
                            key=Path(c['path']).stem;before=Path(c['path']).read_text(encoding='utf-8-sig')if c['before']else None
                            lines.append(label(key)+'：'+value(key,before)+' → '+value(key,Path(c['source']).read_text(encoding='utf-8-sig')))
                    if not lines:return
                    if messagebox.askokcancel('設定変更の確認','\n'.join(lines)+'\n\n変更前の設定はバックアップされます。',parent=self.app.window):self.app.work(lambda:apply_preset(p),lambda _:self.reload())
                return self.app.work(lambda:prepare(root,preset['id'],dict(native=u,theme_values=themed),activate_theme=activate,staged_only=True),ready)
        def review(p):
            if root!=str(Path(self.app.path.get()).resolve()):return
            text='\n'.join(i['section']+' / '+i['key']+': '+str(i['before'])+' → '+i['after'] for i in p['changes'])
            if not text:return
            if messagebox.askokcancel('設定変更の確認',text+'\n\n変更前の設定をバックアップして適用します。',parent=self.app.window.grab_current() or self.app.window):self.app.work(lambda:apply(p),lambda _:self.reload())
        if activate:u['Theme']=target_name(root)
        self.app.work(lambda:plan(root,u),review)

    def restore(self):
        if self.app.busy:return
        from preferences_setup import restore
        root=self.app.path.get()
        from preset_store import latest_backup
        from preferences_setup import BACKUPS
        import json
        newest=0
        for p in BACKUPS.glob('*/transaction.json'):
            try:
                if(p.parent/'complete').exists()and not(p.parent/'restored').exists()and json.loads(p.read_text(encoding='utf-8'))['root']==str(Path(root).resolve()):newest=max(newest,p.parent.stat().st_mtime)
            except(OSError,ValueError,KeyError):pass
        folder=latest_backup(root)
        if folder and folder.stat().st_mtime>=newest:
            from content_transaction import restore as restore_preset
            data=json.loads((folder/'plan.json').read_text(encoding='utf-8'));files=['/'.join(Path(c['path']).parts[-3:])for c in data['changes']]
            if messagebox.askokcancel('設定を復元','前回の適用前へ戻します。\n'+'\n'.join(files),parent=self.app.window):self.app.work(lambda:restore_preset(folder),lambda _:self.reload())
            return
        if messagebox.askokcancel('設定を復元','前回の適用前へ戻します。適用後に編集された設定は上書きしません。',parent=self.app.window):self.app.work(lambda:restore(root),lambda _:self.reload())
