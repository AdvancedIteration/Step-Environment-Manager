import tkinter as tk
from tkinter import ttk
from controller_config import BUTTON_ROLES

NAMES=('上','右','下','左','決定')
SYMBOLS=('↑','→','↓','←','■')
class LayoutDialog:
    def __init__(self,parent,side,monitor,on_done):
        self.window=tk.Toplevel(parent);self.window.title(side+' ボタン配列の設定');self.window.geometry('480x440');self.window.resizable(False,False)
        self.window.transient(parent);self.window.grab_set();self.monitor=monitor;self.on_done=on_done;self.index=0;self.buttons={};self.wait_release=True
        frame=ttk.Frame(self.window,padding=18);frame.pack(fill='both',expand=True)
        self.notice='';self.step=tk.StringVar();self.target=tk.StringVar();self.prompt=tk.StringVar()
        ttk.Label(frame,textvariable=self.step).pack(anchor='w')
        ttk.Label(frame,textvariable=self.target,font=('Yu Gothic UI',22,'bold')).pack(anchor='w',pady=(2,4))
        ttk.Label(frame,textvariable=self.prompt,wraplength=440).pack(anchor='w',pady=(0,12))
        self.table=ttk.Treeview(frame,columns=('role','button'),show='headings',height=5,selectmode='none')
        self.table.heading('role',text='操作');self.table.heading('button',text='ボタン番号');self.table.column('role',width=160);self.table.column('button',width=160);self.table.pack(fill='x')
        for role,name in zip(BUTTON_ROLES,NAMES):self.table.insert('','end',iid=role,values=(name,'未登録'))
        ttk.Label(frame,text='ここでの設定は仮登録です。元の画面に戻り「登録内容を確認」から保存してください。',wraplength=400).pack(anchor='w',pady=12)
        row=ttk.Frame(frame);row.pack(fill='x');ttk.Button(row,text='キャンセル',command=self.close).pack(side='right')
        self.done=ttk.Button(row,text='この配列を使う',command=self.accept,state='disabled');self.done.pack(side='right',padx=8)
        self.render();self.window.protocol('WM_DELETE_WINDOW',self.close);self.timer=self.window.after(35,self.poll)
    def render(self):
        complete=self.index==5
        self.step.set('5 / 5　入力完了' if complete else str(self.index+1)+' / 5　次に登録する操作')
        self.target.set('✓ 登録内容を確認' if complete else SYMBOLS[self.index]+'  '+NAMES[self.index])
        instruction='ボタンを離してください。' if self.wait_release else '登録した番号を確認し、「この配列を使う」を押してください。' if complete else NAMES[self.index]+'ボタンを押してください。'
        self.prompt.set((self.notice+' ' if self.notice else '')+instruction)
        for i,role in enumerate(BUTTON_ROLES):
            prefix='✓ ' if role in self.buttons else '▶ ' if i==self.index else '　 '
            value=self.buttons.get(role,'入力待ち' if i==self.index else '未登録')
            self.table.item(role,values=(prefix+NAMES[i],value))
        if complete:self.table.selection_remove(*self.table.selection())
        else:
            role=BUTTON_ROLES[self.index];self.table.selection_set(role);self.table.focus(role);self.table.see(role)
    def poll(self):
        try:pressed=self.monitor.read()
        except Exception:self.target.set('機器の接続を確認');self.prompt.set('キャンセルして再検出してください。');self.done.configure(state='disabled');return
        if not pressed:self.wait_release=False
        elif not self.wait_release and self.index<5:
            self.wait_release=True
            if len(pressed)!=1:self.notice='ボタンは1つずつ押してください。'
            elif pressed[0] in self.buttons.values():self.notice='そのボタンは別の操作に登録済みです。他のボタンを押してください。'
            else:
                role=BUTTON_ROLES[self.index];self.buttons[role]=pressed[0];self.index+=1;self.notice=''
        self.render()
        self.done.configure(state='normal' if self.index==5 and not pressed else 'disabled')
        self.timer=self.window.after(35,self.poll)
    def accept(self):
        if self.index!=5 or self.wait_release:return
        self.on_done(dict(self.buttons));self.close()
    def close(self):
        self.window.after_cancel(self.timer);parent=self.window.master;self.window.destroy()
        if parent.winfo_exists():parent.grab_set()
