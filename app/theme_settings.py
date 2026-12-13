"""Shared Theme selector above recommendations and material setup."""
import tkinter as tk
from tkinter import ttk
import theme_target as target
import setup_messages as msg
def install(app,parent,tabs,assets,preferences):
    app.theme_notebook=tabs;app.theme_page=parent
    header=ttk.Frame(parent,padding=(0,0,0,6));header.pack(fill='x',before=tabs)
    app.theme_context=tk.StringVar();selected=tk.StringVar()
    header.columnconfigure(1,weight=1)
    ttk.Label(header,text='編集対象のテーマ').grid(row=0,column=0,sticky='w');box=ttk.Combobox(header,textvariable=selected,state='readonly',width=30);box.grid(row=0,column=1,sticky='ew',padx=8)
    info=tk.StringVar();ttk.Label(header,textvariable=info,wraplength=220).grid(row=0,column=3,sticky='e',padx=(12,0))
    app.theme_settings=object()
    def status():
        from games import describe
        info.set('使用中：'+describe(app.path.get())['theme'])
    app.refresh_theme_status=status
    def reload(*_):
        options=target.choices(app.path.get());box.configure(values=options);selected.set(target.name(app.path.get()))
        status()
    def choose():
        if app.busy:return
        previous=target.name(app.path.get())
        try:
            if app.preferences.updates()or app.preferences.theme_changes():
                if not msg.askokcancel('編集対象テーマの変更','未適用の変更内容を破棄して、編集対象のテーマを切り替えますか？',parent=app.window):selected.set(previous);return
            target.save(app.path.get(),selected.get());app.theme_context.set(selected.get());app.invalidate_assets();app.preferences.reload();reload()
        except Exception as e:selected.set(previous);msg.showerror('編集対象のテーマ',str(e),parent=app.window)
    confirm=ttk.Button(header,text='決定',command=choose);confirm.grid(row=0,column=2)
    msg.tooltip(confirm,'選択したテーマを本ツールの編集対象に設定します（ゲーム本体の使用テーマは変更されません）')
    msg.tooltip(box,'設定や素材を確認・編集するテーマを選択し、「決定」をクリックしてください')
    def open_assets():
        app.tabs.select(parent);tabs.select(assets);app.asset_mode.set('テーマ素材の確認'if __import__('theme_profile').load(app.path.get())else'素材の存在確認');app.asset_mode_changed();app.check_assets()
    app.select_assets=lambda:(app.tabs.select(parent),tabs.select(assets))
    app.open_theme_assets=open_assets
    app.path.trace_add('write',reload);reload()
    from theme_author import AuthorPage
    app.theme_author=AuthorPage(app,tabs)
