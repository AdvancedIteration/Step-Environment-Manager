"""Offline contextual help, with an explicit upstream driver download link."""
import json
from pathlib import Path
import tkinter as tk
from tkinter import ttk
from tkinter import font as tkfont
from tkinter.scrolledtext import ScrolledText
import webbrowser
from setup_windows import attach
from setup_i18n import language, ui_font
from stage_installation import LINKS as STAGE_LINKS

VJOY_URL='https://github.com/BrunnerInnovation/vJoy/releases/tag/v2.2.2.0'

def open_help(app):
    existing=getattr(app,'help_window',None)
    if existing is not None and existing.winfo_exists():existing.deiconify();existing.lift();return existing
    topics=json.loads(Path(__file__).with_name('help-content.json').read_text(encoding='utf-8'))
    import help_navigation
    lang=language();window=tk.Toplevel(app.window);app.help_window=window
    window.title('ヘルプ');window.geometry('1100x700');window.minsize(760,440);attach(app,window)
    frame=ttk.Frame(window,padding=14);frame.pack(fill='both',expand=True)
    bar=ttk.Frame(frame);bar.pack(side='bottom',fill='x',pady=(10,0))

    ttk.Button(bar,text='閉じる',command=window.destroy).pack(side='right')
    import release_info
    from release_ui import link,check_updates
    public=release_info.strings()
    version=link(bar,'v'+release_info.VERSION,release_info.REPOSITORY_URL)
    version.pack(side='left',padx=(0,12))
    link(bar,public['support'],release_info.SUPPORT_URL,public['support_hint']).pack(side='left',padx=(0,12))
    update_status=tk.StringVar(master=window)
    status_label=ttk.Label(frame,textvariable=update_status,wraplength=800)
    status_label.pack(side='bottom',fill='x')
    update_button=ttk.Button(bar,text=public['check'])
    update_button.configure(command=lambda:check_updates(app,update_button,update_status))
    update_button.pack(side='left')
    panes=ttk.Panedwindow(frame,orient='horizontal');panes.pack(fill='both',expand=True)
    left=ttk.Frame(panes);panes.add(left,weight=0)
    tree=ttk.Treeview(left,show='tree',height=12,selectmode='browse')
    title_font=tkfont.Font(root=window,font=ui_font())
    navigation=help_navigation.nodes(app,topics,lang)
    nav={node['id']:node for node in navigation}
    def depth(node):return 1+depth(nav[node['parent']])if node['parent']else 0
    title_width=max(title_font.measure(n['title'])+20*depth(n) for n in navigation)+48
    tree.column('#0',width=title_width,minwidth=title_width,stretch=True)
    tree.grid(row=0,column=0,sticky='nsew')
    vertical=ttk.Scrollbar(left,orient='vertical',command=tree.yview);vertical.grid(row=0,column=1,sticky='ns')
    horizontal=ttk.Scrollbar(left,orient='horizontal',command=tree.xview);horizontal.grid(row=1,column=0,sticky='ew')
    tree.configure(yscrollcommand=vertical.set,xscrollcommand=horizontal.set)
    left.rowconfigure(0,weight=1);left.columnconfigure(0,weight=1)
    body=ScrolledText(panes,wrap='char'if lang in('ja','ko')else'word',width=60,padx=10,pady=10);panes.add(body,weight=1)
    def fit_topics(_=None):
        available=panes.winfo_width()
        if available<=1:return
        panes.sashpos(0,min(title_width+vertical.winfo_reqwidth(),max(200,available-380)))
        panes.unbind('<Configure>',fit_binding)
    fit_binding=panes.bind('<Configure>',fit_topics)
    for node in navigation:
        tree.insert(node['parent'],'end',iid=node['id'],text=node['title'],open=False)
    tree.tag_configure('help-hover',background='#263E55')
    hovered=['']
    def hover(event=None):
        row=tree.identify_row(event.y)if event is not None else''
        if hovered[0]and tree.exists(hovered[0]):
            tree.item(hovered[0],tags=tuple(t for t in tree.item(hovered[0],'tags')if t!='help-hover'))
        if row:tree.item(row,tags=(*tree.item(row,'tags'),'help-hover'))
        hovered[0]=row;tree.configure(cursor='hand2'if row else'')
    tree.bind('<Motion>',hover);tree.bind('<Leave>',lambda _:hover())
    def expand(event):
        row=tree.identify_row(event.y)
        if row and tree.get_children(row)and 'indicator'not in tree.identify_element(event.x,event.y):
            tree.item(row,open=not tree.item(row,'open'))
    tree.bind('<Button-1>',expand)
    body.tag_configure('heading',font=ui_font(11,'bold'),spacing1=10,spacing3=5)
    links = [VJOY_URL, *(url for _, url in STAGE_LINKS)]
    for index, url in enumerate(links):
        tag = f'link-{index}'
        body.tag_configure(tag,foreground='#38BDF8',underline=True)
        body.tag_bind(tag,'<Button-1>',lambda _, url=url:webbrowser.open(url))
        body.tag_bind(tag,'<Enter>',lambda _:body.configure(cursor='hand2'))
        body.tag_bind(tag,'<Leave>',lambda _:body.configure(cursor=''))
    def select(_=None):
        key=tree.focus()
        if key not in nav:return
        node=nav[key];item=topics[node['topic']][lang]
        body.configure(state='normal');body.delete('1.0','end')
        body.insert('end',node['title']+'\n','heading')
        for paragraph in help_navigation.content(node,topics,lang).replace('{app_version}',release_info.VERSION).replace('{vjoy_url}',VJOY_URL).split('\n\n'):
            lines=paragraph.split('\n')
            heading=len(lines)>1 and len(lines[0])<75 and not lines[0].endswith(('。','.'))
            body.insert('end',lines[0]+'\n','heading' if heading else ())
            if len(lines)>1:body.insert('end','\n'.join(lines[1:])+'\n')
            body.insert('end','\n')
        for index, url in enumerate(links):
            position='1.0'
            while position := body.search(url,position,stopindex='end'):
                end=body.index(position+'+'+str(len(url))+'c')
                if url != links[1] or body.get(end, end+'+1c') != '/':
                    body.tag_add(f'link-{index}',position,end)
                position=end
        body.configure(state='disabled')
    tree.bind('<<TreeviewSelect>>',select)
    selected=app.tabs.select()
    if selected==str(getattr(app,'theme_page','')):selected=app.theme_notebook.select()
    key=getattr(app,'help_topics',{}).get(selected,'overview')
    if key=='library':
        try:key=['library:genre','library:duplicate','library:issues','course-repair'][app.library.subtabs.index('current')]
        except (AttributeError,IndexError):pass
    if key not in nav and 'section:'+key in nav:key='section:'+key
    if key not in nav:key='overview'
    tree.focus(key);tree.selection_set(key);tree.see(key);select()
    return window
