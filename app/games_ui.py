"""One selected engine for every page; paths are details, not editable targets."""
from pathlib import Path
import json
import hashlib
import subprocess
import tkinter as tk
from tkinter import ttk,filedialog
import setup_messages as msg
from games import HERE,registry,register,save_registry,describe,mounts
from setup_windows import attach

class GameSelector:
    def __init__(self,app,parent):
        self.app=app;self.images=[];self.pending=False
        self.frame=app.toolbar;self.frame.configure(padding=(12,7,12,7),style='Header.TFrame');self.frame.pack(fill='x')
        self.toolbar=self.frame
        self.buttons=ttk.Frame(self.frame,style='Header.TFrame');self.buttons.pack(side='left',fill='x',expand=True)
        self.frame.bind('<Configure>',lambda _:self.layout(),add='+')
        register(app.path.get())
        data=registry()
        for g in data['games']:
            try:g.update(describe(g['exe'],g.get('save_override')))
            except (OSError,ValueError):pass
        save_registry(data);self.make_icons();self.render()

    def make_icons(self):
        """Read executable resources, without starting any game or installing libraries."""
        folder=HERE/'reports/icons';folder.mkdir(parents=True,exist_ok=True);items=[]
        for g in registry()['games']:
            exe=Path(g['exe'])
            if exe.is_file():
                dest=folder/(hashlib.sha256((str(exe)+str(exe.stat().st_mtime_ns)).encode()).hexdigest()+'.png')
                if not dest.exists():items.append(dict(exe=str(exe),dest=str(dest)))
        if not items:return
        request=folder/'request.json';request.write_text(json.dumps(items,ensure_ascii=False),encoding='utf-8')
        script=folder/'extract.ps1';script.write_text("param([string]$Request)\nAdd-Type -AssemblyName System.Drawing\nforeach($x in (Get-Content -LiteralPath $Request -Raw -Encoding UTF8|ConvertFrom-Json)){ $i=[Drawing.Icon]::ExtractAssociatedIcon($x.exe); if($i){try{$b=$i.ToBitmap();try{$b.Save($x.dest,[Drawing.Imaging.ImageFormat]::Png)}finally{$b.Dispose()}}finally{$i.Dispose()}}}\n",encoding='utf-8-sig')
        subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','RemoteSigned','-File',str(script),str(request)],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)

    def render(self):
        # Reuse Astra's bounded game menu with the existing selection guards.
        from astra_workspace import TargetSelector
        from ui_theme import RAISED, TEXT, ACCENT
        ttk.Style(self.app.window).configure('Target.TMenubutton',background=RAISED,foreground=TEXT,arrowcolor=ACCENT,padding=(10,5))
        TargetSelector.render(self)
        self.buttons.winfo_children()[0].destroy()

    def layout(self):
        pass

    def select(self,g):
        if self.app.busy:return
        if Path(g['root'])==Path(self.app.path.get()):return self.details()
        if not msg.askokcancel('操作対象の切替',f'未適用の変更内容を破棄して詳細画面を閉じ、操作対象のゲームを切り替えますか？\n{g['label']}',parent=self.app.window):return
        self.app.launch.persist()
        data=registry();data['selected']=g['id'];save_registry(data)
        self.app.path.set(g['root']);self.app.launch.load_target();self.render()

    def add(self):
        if self.app.busy:return
        path=filedialog.askopenfilename(parent=self.app.window,title='ゲームの実行ファイル（.exe）を選択',initialdir='C:/Games',filetypes=[('対応ゲーム','OutFox.exe ITGmania.exe StepMania.exe')])
        if not path:return
        try:
            g=register(path);self.make_icons();self.select(g);self.render();self.app.launch.rebuild_sync()
        except (OSError,ValueError) as e:msg.showerror('ゲームの追加',str(e),parent=self.app.window)

    def details(self):
        if self.app.busy:return
        root=self.app.path.get();d=describe(root);w=tk.Toplevel(self.app.window);w.title('対象ゲームの詳細');attach(self.app,w)
        body=ttk.Frame(w,padding=16);body.pack(fill='both',expand=True)
        for name,key in [('ゲーム','label'),('EXE','exe'),('Save','save'),('Theme','themes'),('NoteSkin','noteskins')]:ttk.Label(body,text=name+'：'+str(d[key]),wraplength=780,style='TLabel'if key=='label'else'Mono.TLabel').pack(anchor='w',pady=3)
        for kind in ('Songs','Courses'):ttk.Label(body,text=kind+'：\n'+'\n'.join(map(str,mounts(root,kind))),wraplength=780,style='Mono.TLabel').pack(anchor='w',pady=3)
        def save_folder():
            if self.app.busy:return
            path=filedialog.askdirectory(parent=w,title='このゲームが使用するSaveフォルダを選択',initialdir=d['save'])
            if path and (Path(path)/'Preferences.ini').is_file():register(root,path);w.destroy();self.app.path.set(root);self.render()
        ttk.Button(body,text='Saveフォルダの場所を指定…',command=save_folder).pack(anchor='w',pady=8)
        def remove():
            if self.app.busy:return
            data=registry()
            if len(data['games'])<2:return
            if not msg.askokcancel('登録の解除',f'{d['label']} の登録を一覧から解除しますか？（ゲーム本体やセーブデータは削除されません）',parent=w,ok_text='OK',cancel_text='Cancel'):return
            data['games']=[g for g in data['games'] if Path(g['root'])!=Path(root)];data['selected']=data['games'][0]['id'];save_registry(data);w.destroy();self.app.path.set(data['games'][0]['root']);self.app.launch.load_target();self.render();self.app.launch.rebuild_sync()
        ttk.Button(body,text='一覧から登録を解除（本体は削除しません）',command=remove).pack(anchor='w',pady=4)
