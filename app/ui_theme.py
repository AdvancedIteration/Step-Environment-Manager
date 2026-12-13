"""Starlight presentation layer. No game settings, handlers or records live here."""
import tkinter as tk
from tkinter import ttk

BG='#0B0E14';SURFACE='#111622';PANEL='#171E2E';RAISED='#1E273B';INPUT='#090C10'
BORDER='#2A354D';TEXT='#F1F5F9';MUTED='#94A3B8';ACCENT='#38BDF8';PRIMARY='#00A8FF'
SUCCESS='#10B981';WARNING='#F59E0B';ERROR='#EF4444';DISABLED='#526078';SELECT='#183E56'
_enabled=False
LEGACY={
 '#007c86':PRIMARY,'#006b73':ACCENT,'#087f91':ACCENT,'#087da4':ACCENT,'#1768a0':ACCENT,'#006eaa':ACCENT,'#24678d':ACCENT,
 '#246747':SUCCESS,'#167347':SUCCESS,'#14765d':SUCCESS,'#12544e':SUCCESS,
 '#996000':WARNING,'#995b00':WARNING,'#965400':WARNING,'#805300':WARNING,'#b45b00':WARNING,
 '#b42318':ERROR,'#ae3932':ERROR,'#a23531':ERROR,'#b02d24':ERROR,
 '#888888':DISABLED,'#737a80':DISABLED,'#50565d':MUTED,'#e7e9ec':RAISED,'#e4e7ea':RAISED,'#e5e5e5':RAISED,
 '#ceeae5':SELECT,'#f3f6f8':SURFACE,'#fff9d9':RAISED,'#075477':RAISED,'#263b49':TEXT,'#243b4a':TEXT,
}

def color(value,background=False):
    if not _enabled or not isinstance(value,str):return value
    lower=value.lower()
    if lower in ('white','#ffffff','#fff'):return PANEL if background else TEXT
    if lower in ('black','#000000','#000','#222222','#333333'):return INPUT if background else TEXT
    difficulty={'#def9ff':'#245e73','#fffbd6':'#685e27','#ffe3f5':'#713d60','#e4f8e8':'#2d654b','#eee2ff':'#58437d'}
    if background and lower in difficulty:return difficulty[lower]
    if lower in LEGACY:return LEGACY[lower]
    if lower in {BG.lower(),SURFACE.lower(),PANEL.lower(),RAISED.lower(),INPUT.lower(),BORDER.lower(),TEXT.lower(),MUTED.lower(),ACCENT.lower(),PRIMARY.lower(),SUCCESS.lower(),WARNING.lower(),ERROR.lower(),DISABLED.lower(),SELECT.lower()}:return value
    if len(lower)==7 and lower.startswith('#'):
        try:
            rgb=[int(lower[i:i+2],16)for i in (1,3,5)];lum=sum(rgb)/765
            if background and lum>.52:
                base=[23,30,46];return '#'+''.join(f'{round(a*.82+b*.18):02x}'for a,b in zip(base,rgb))
            if not background and lum<.34:return TEXT
        except ValueError:pass
    return value

def adapt_options(settings):
    """Adapt existing explicit colors, including late-created popups and states."""
    if not _enabled:return settings
    result=dict(settings)
    for key,v in result.items():
        k=key.lstrip('-')
        if k not in ('background','bg','foreground','fg','fieldbackground','selectbackground','selectforeground','insertbackground','bordercolor','lightcolor','darkcolor','focuscolor','troughcolor','arrowcolor','indicatorbackground','indicatorforeground'):continue
        background=k in ('background','bg','fieldbackground','selectbackground','indicatorbackground')
        if isinstance(v,str):result[key]=color(v,background)
        elif isinstance(v,(list,tuple)):
            result[key]=[tuple((*s[:-1],color(s[-1],background)))if isinstance(s,(list,tuple))and s else s for s in v]
    return result

def _rounded(master,fill,edge):
    """Native 9-slice image, 5px corner radius and a single pixel border."""
    size=18;radius=5;image=tk.PhotoImage(master=master,width=size,height=size)
    def inside(x,y,inset):
        lo=inset;hi=size-1-inset;r=radius-inset
        if not lo<=x<=hi or not lo<=y<=hi:return False
        cx=min(max(x,lo+r),hi-r);cy=min(max(y,lo+r),hi-r)
        return (x-cx)**2+(y-cy)**2<=r*r
    for y in range(size):
        for x in range(size):
            if inside(x,y,0):image.put(fill if inside(x,y,1)else edge,(x,y))
    return image

def install(window):
    global _enabled
    _enabled=True
    import setup_i18n
    from tkinter import font as tkfont
    from pathlib import Path
    icon=Path(__file__).with_name('assets')/'app-icon.ico'
    if icon.is_file():
        window.iconbitmap(default=str(icon))
        from desktop_presentation import apply_icon
        apply_icon(window)
    family=setup_i18n.ui_font()[0];window.configure(background=BG)
    try:
        import json
        report=Path(__file__).with_name('reports')/'font-status.json';report.parent.mkdir(exist_ok=True)
        report.write_text(json.dumps(setup_i18n.font_status(window),ensure_ascii=False,indent=2),encoding='utf-8')
    except OSError:pass
    style=ttk.Style(window);style.theme_use('clam')
    for name in ('TkDefaultFont','TkTextFont','TkMenuFont','TkHeadingFont','TkCaptionFont','TkSmallCaptionFont'):tkfont.nametofont(name).configure(family=family,size=10)
    window.option_add('*Font',(family,10))
    for cls in ('Text','Listbox','Canvas','Frame','Toplevel','Label','Message','Menu'):
        window.option_add('*'+cls+'.background',PANEL)
    for cls in ('Text','Listbox','Label','Message','Menu'):window.option_add('*'+cls+'.foreground',TEXT)
    for cls in ('Text','Listbox'):
        for key,val in (('background',INPUT),('selectBackground',SELECT),('selectForeground',TEXT),('insertBackground',ACCENT),('highlightBackground',BORDER),('highlightColor',ACCENT),('highlightThickness',1),('borderWidth',0),('relief','flat')):window.option_add('*'+cls+'.'+key,val)
    for key,val in (('background',BORDER),('troughColor',SURFACE),('activeBackground',DISABLED),('relief','flat'),('borderWidth',0),('elementBorderWidth',0),('highlightThickness',0),('width',11)):window.option_add('*Scrollbar.'+key,val)
    window.option_add('*Menu.disabledForeground',DISABLED);window.option_add('*Menu.activeBorderWidth',0)
    window.option_add('*Menu.activeBackground',SELECT);window.option_add('*Menu.activeForeground',TEXT);window.option_add('*Menu.borderWidth',0);window.option_add('*Menu.relief','flat')
    window.option_add('*TCombobox*Listbox.background',INPUT);window.option_add('*TCombobox*Listbox.foreground',TEXT);window.option_add('*TCombobox*Listbox.selectBackground',SELECT);window.option_add('*TCombobox*Listbox.selectForeground',TEXT)
    style.configure('.',font=(family,10),background=PANEL,foreground=TEXT,bordercolor=BORDER,lightcolor=BORDER,darkcolor=BORDER,troughcolor=INPUT,selectbackground=SELECT,selectforeground=TEXT,focuscolor=ACCENT)
    for name in ('TFrame','TLabel','TCheckbutton','TRadiobutton'):style.configure(name,background=PANEL,foreground=TEXT)
    style.configure('Heading.TLabel',font=(family,11,'bold'),foreground=TEXT)
    style.configure('Muted.TLabel',foreground=MUTED);style.configure('Mono.TLabel',font=('Consolas',10));style.configure('Mono.TEntry',font=('Consolas',10));style.configure('Header.TFrame',background=BG)
    style.configure('Status.TFrame',background=SURFACE);style.configure('Status.TLabel',background=SURFACE,foreground=MUTED,font=(family,9))
    style.configure('TLabelframe',borderwidth=1,relief='solid',background=PANEL,bordercolor=BORDER)
    style.configure('TLabelframe.Label',font=(family,10,'bold'),background=PANEL,foreground=MUTED)
    style.configure('TSeparator',background=BORDER)
    images=[];hover_images={}
    def button_element(name,fill,edge,hover,fore):
        imgs=[_rounded(window,*pair)for pair in ((fill,edge),(hover,ACCENT),(SELECT,ACCENT),(RAISED,BORDER),(fill,ACCENT))];images.extend(imgs)
        def blend(a,b,t):return '#'+''.join(f'{round(int(a[i:i+2],16)*(1-t)+int(b[i:i+2],16)*t):02x}'for i in (1,3,5))
        frames=[_rounded(window,blend(fill,hover,i/5),ACCENT)for i in range(6)];images.extend(frames);hover_images[name]=(imgs[1],frames)
        if name not in style.element_names():style.element_create(name,'image',imgs[0],('disabled',imgs[3]),('pressed',imgs[2]),('active',imgs[1]),('focus',imgs[4]),border=6,sticky='nsew')
        return name
    base=button_element('Starlight.Button',RAISED,BORDER,'#304966',TEXT);accent=button_element('Starlight.Primary',PRIMARY,PRIMARY,'#66D5FF',INPUT);nav=button_element('Starlight.Nav',BG,BG,SURFACE,TEXT);active=button_element('Starlight.NavActive',SELECT,SELECT,'#204D68',ACCENT)
    for name,element,fore,padding in [('TButton',base,TEXT,(11,6)),('Accent.TButton',accent,INPUT,(12,6)),('Toolbar.TButton',base,TEXT,(8,3)),('Nav.TButton',nav,MUTED,(10,9)),('NavActive.TButton',active,ACCENT,(10,9))]:
        style.layout(name,[(element,{'sticky':'nswe','children':[('Button.padding',{'sticky':'nswe','children':[('Button.label',{'sticky':'nswe'})]})]})])
        style.configure(name,foreground=fore,padding=padding,borderwidth=0,relief='flat',anchor='w'if name.startswith('Nav')else'center')
        style.map(name,foreground=[('disabled',DISABLED),('pressed',TEXT),('active',ACCENT if name in ('TButton','Toolbar.TButton') else fore)],background=[('disabled',RAISED)],relief=[('!disabled','flat')])
    for cls in ('TMenubutton','Target.TMenubutton'):
        style.configure(cls,background=RAISED,foreground=TEXT,arrowcolor=ACCENT,bordercolor=BORDER,lightcolor=BORDER,darkcolor=BORDER)
        style.map(cls,background=[('disabled',SURFACE),('pressed',SELECT),('active',SELECT)],
                  foreground=[('disabled',DISABLED),('active',TEXT)],arrowcolor=[('active',ACCENT)],
                  bordercolor=[('active',ACCENT)],lightcolor=[('active',ACCENT)],darkcolor=[('active',ACCENT)])
    for cls in ('TEntry','TCombobox','TSpinbox','SetupEditable.TEntry','SetupEditable.TCombobox'):
        style.configure(cls,fieldbackground=INPUT,foreground=TEXT,insertcolor=ACCENT,bordercolor=BORDER,lightcolor=BORDER,darkcolor=BORDER,borderwidth=1,padding=5,arrowsize=13,arrowcolor=MUTED)
        style.map(cls,fieldbackground=[('disabled',SURFACE),('readonly',INPUT)],foreground=[('disabled',DISABLED),('readonly',TEXT)],bordercolor=[('focus',ACCENT),('active',ACCENT)],selectbackground=[('!disabled',SELECT)],selectforeground=[('!disabled',TEXT)])
    panel_image=_rounded(window,PANEL,BORDER);images.append(panel_image)
    if 'Starlight.Panel'not in style.element_names():style.element_create('Starlight.Panel','image',panel_image,border=6,sticky='nsew')
    style.layout('TLabelframe',[('Starlight.Panel',{'sticky':'nswe'})])
    line=tk.PhotoImage(master=window,width=1,height=1);line.put(BORDER,(0,0));images.append(line)
    if 'Starlight.Separator'not in style.element_names():style.element_create('Starlight.Separator','image',line,sticky='nswe')
    for name in ('Horizontal.TSeparator','Vertical.TSeparator'):style.layout(name,[('Starlight.Separator',{'sticky':'nswe'})])
    entry_images=[_rounded(window,INPUT,BORDER),_rounded(window,INPUT,ACCENT),_rounded(window,SURFACE,BORDER)];images.extend(entry_images)
    if 'Starlight.Entry'not in style.element_names():style.element_create('Starlight.Entry','image',entry_images[0],('disabled',entry_images[2]),('focus',entry_images[1]),('active',entry_images[1]),border=6,sticky='nsew')
    style.layout('TEntry',[('Starlight.Entry',{'sticky':'nswe','children':[('Entry.padding',{'sticky':'nswe','children':[('Entry.textarea',{'sticky':'nswe'})]})]})])
    style.layout('TCombobox',[('Starlight.Entry',{'sticky':'nswe','children':[('Combobox.downarrow',{'side':'right','sticky':'ns'}),('Combobox.padding',{'sticky':'nswe','children':[('Combobox.textarea',{'sticky':'nswe'})]})]})])
    for cls in ('TCheckbutton','TRadiobutton'):
        style.configure(cls,padding=(0,3),indicatorbackground=INPUT,indicatorforeground=TEXT,bordercolor=BORDER)
        style.map(cls,background=[('active',PANEL)],foreground=[('disabled',DISABLED)],indicatorbackground=[('selected',PRIMARY),('disabled',SURFACE)],bordercolor=[('active',ACCENT)])
    style.configure('TNotebook',background=PANEL,borderwidth=0,tabmargins=(0,0,0,6),lightcolor=BORDER,darkcolor=BORDER,bordercolor=BORDER)
    style.configure('TNotebook.Tab',padding=(12,7),background=SURFACE,foreground=MUTED,borderwidth=1,font=(family,10),lightcolor=BORDER,darkcolor=BORDER,bordercolor=BORDER)
    style.map('TNotebook.Tab',expand=[('selected',(0,0,0,0)),('!selected',(0,0,0,0))],background=[('selected',RAISED),('active',RAISED)],foreground=[('selected',ACCENT),('active',TEXT)])
    style.layout('Workspace.TNotebook.Tab',[])
    style.layout('Workspace.TNotebook',[('Notebook.client',{'sticky':'nswe'})])
    style.configure('Workspace.TNotebook',tabmargins=(0,0,0,0),padding=0)
    style.configure('Compact.TNotebook.Tab',padding=(7,6),font=(family,9))
    style.configure('Treeview',background=SURFACE,fieldbackground=SURFACE,foreground=TEXT,rowheight=29,borderwidth=0,relief='flat',font=(family,10))
    style.configure('Treeview.Heading',background=RAISED,foreground=MUTED,padding=(8,7),borderwidth=0,relief='flat',font=(family,10,'bold'))
    style.map('Treeview',background=[('selected',SELECT)],foreground=[('selected',TEXT)]);style.map('Treeview.Heading',background=[('active','#273753')],foreground=[('active',TEXT)])
    for cls in ('Vertical.TScrollbar','Horizontal.TScrollbar'):
        style.configure(cls,background=BORDER,troughcolor=SURFACE,borderwidth=0,arrowsize=12,arrowcolor=MUTED,relief='flat',width=11)
        style.map(cls,background=[('active',DISABLED),('pressed',MUTED)])
    for cls in ('Horizontal.TProgressbar','Vertical.TProgressbar'):style.configure(cls,background=SUCCESS,troughcolor=INPUT,borderwidth=0,lightcolor=SUCCESS,darkcolor=SUCCESS,thickness=4)
    style.configure('TScale',background=PANEL,troughcolor=INPUT,borderwidth=0)
    window._starlight_images=images
    animation={'timer':None,'hover_timer':None,'button':None}
    elements={'Accent.TButton':accent,'Nav.TButton':nav,'NavActive.TButton':active}
    def hover_enter(event):
        b=event.widget
        if b.instate(['disabled']):return
        previous=animation['button']
        if previous is not None and previous!=b and previous.winfo_exists():previous.state(['!active'])
        animation['button']=b
        b.state(['active'])
        if animation['hover_timer']:window.after_cancel(animation['hover_timer'])
        def maintain():
            animation['hover_timer']=None
            if not b.winfo_exists():return
            x,y=b.winfo_pointerxy()
            inside=b.winfo_ismapped() and b.winfo_rootx()<=x<b.winfo_rootx()+b.winfo_width() and b.winfo_rooty()<=y<b.winfo_rooty()+b.winfo_height()
            hit=b.winfo_containing(x,y) if inside else None
            inside=inside and hit is not None and (hit==b or str(hit).startswith(str(b)+'.'))
            if inside and not b.instate(['disabled']):
                b.state(['active'])
                animation['hover_timer']=window.after(60,maintain)
            else:
                b.state(['!active']);animation['button']=None
        animation['hover_timer']=window.after(60,maintain)
        if animation['timer']:window.after_cancel(animation['timer'])
        image,frames=hover_images[elements.get(str(b.cget('style')),base)]
        def step(i=0):
            if not b.winfo_exists():return
            image.tk.call(str(image),'copy',str(frames[i]))
            animation['timer']=window.after(16,lambda:step(i+1))if i<5 else None
        step()
    window.bind_class('TButton','<Enter>',hover_enter,add='+')
    def cancel_animation(event):
        if event.widget==window:
            for key in ('timer','hover_timer'):
                if animation[key]:window.after_cancel(animation[key])
    window.bind('<Destroy>',cancel_animation,add='+')
    dark_titlebar(window)
    def mapped_titlebar(event):
        if isinstance(event.widget,(tk.Tk,tk.Toplevel)):
            if icon.is_file():
                from desktop_presentation import apply_icon
                apply_icon(event.widget)
            dark_titlebar(event.widget)
    window.bind_all('<Map>',mapped_titlebar,add='+')

def dark_titlebar(window):
    def apply():
        if not window.winfo_exists():return
        try:
            import ctypes as c
            from ctypes import wintypes as w
            user=c.WinDLL('user32')
            user.GetAncestor.argtypes=[w.HWND,w.UINT]
            user.GetAncestor.restype=w.HWND
            hwnd=user.GetAncestor(window.winfo_id(),2)
            if not hwnd:return
            dwm=c.WinDLL('dwmapi')
            dwm.DwmSetWindowAttribute.argtypes=[w.HWND,w.DWORD,c.c_void_p,w.DWORD]
            dwm.DwmSetWindowAttribute.restype=c.c_long
            value=c.c_int(1)
            if dwm.DwmSetWindowAttribute(hwnd,20,c.byref(value),c.sizeof(value))<0:
                dwm.DwmSetWindowAttribute(hwnd,19,c.byref(value),c.sizeof(value))
            # COLORREF uses BGR byte order. Older systems ignore unsupported colors.
            for attribute,color in ((35,0x140E0B),(36,0xF9F5F1)):
                value=c.c_uint(color)
                dwm.DwmSetWindowAttribute(hwnd,attribute,c.byref(value),c.sizeof(value))
        except(OSError,AttributeError):pass
    window.after_idle(apply)
    # Tk may recreate its native wrapper while mapping the window.
    window.after(100,apply)

def color_legend(parent, entries, prefix=None):
    """Wrap complete legend items, coloring only the square swatches."""
    from setup_i18n import translate, language
    frame=ttk.Frame(parent)
    items=[]
    prefix_label=None
    if prefix:
        item=ttk.Frame(frame)
        prefix_label=ttk.Label(item,text=translate(prefix))
        prefix_label.pack()
        items.append(item)
    for color_value,caption in entries:
        item=ttk.Frame(frame)
        ttk.Label(item,text='■',foreground=color_value).pack(side='left')
        ttk.Label(item,text=(': ' if language()=='en' else '：')+translate(caption)).pack(side='left')
        items.append(item)
    def layout(event=None):
        width=max(1,event.width if event else frame.winfo_width())
        if prefix_label is not None:prefix_label.configure(wraplength=max(150,width-12))
        used=y=row_height=0
        for item in items:
            needed=item.winfo_reqwidth()+12
            if used and used+needed>width:
                y+=row_height+2;used=row_height=0
            item.place(x=used,y=y)
            row_height=max(row_height,item.winfo_reqheight())
            used+=needed
        frame.configure(height=y+row_height+2)
    frame.bind('<Configure>',layout)
    frame.after_idle(layout)
    return frame


def workspace(app):
    """Navigation mirrors the existing notebook; all original tab events survive."""
    from setup_windows import display_scale
    window=app.window;scale=display_scale(window);tabs=app.tabs;sidebar=ttk.Frame(window,style='Header.TFrame',width=round(216*scale),padding=(10,6,8,8));sidebar.pack_propagate(False)
    statusbar=ttk.Frame(window,style='Status.TFrame',padding=(14,5));statusbar.pack(side='bottom',fill='x',before=tabs)
    ready=tk.StringVar();draft=tk.StringVar();ttk.Label(statusbar,textvariable=ready,style='Status.TLabel').pack(side='left');draft_label=ttk.Label(statusbar,textvariable=draft,style='Status.TLabel');draft_label.pack(side='right')
    app.toolbar.configure(padding=(0,0))
    from release_ui import identity_panel
    identity_panel(app,sidebar)
    controls={}
    for ident in tabs.tabs():
        b=ttk.Button(sidebar,text=tabs.tab(ident,'text'),style='Nav.TButton',command=lambda i=ident:tabs.select(i));b.pack(fill='x',pady=(0,4));controls[ident]=b
    app.header_controls.pack_forget()
    app.header_controls.pack(in_=sidebar,side='top',fill='x',pady=(20,0))
    for child in app.header_controls.winfo_children():
        child.pack_configure(side='top',fill='x',padx=0,pady=(0,8))
    def selected(_=None):
        for ident,b in controls.items():b.configure(style='NavActive.TButton'if tabs.select()==ident else'Nav.TButton')
    tabs.bind('<<NotebookTabChanged>>',selected,add='+')
    pending=[None];layout_mode=[None]
    def layout():
        pending[0]=None
        if not window.winfo_exists():return
        wide=window.winfo_width()>=round(1120*scale)
        # Repacking the same compact layout can itself emit Configure events.
        # Only change parent/order when crossing the layout breakpoint.
        if layout_mode[0]==wide:return
        layout_mode[0]=wide
        if wide:
            if not sidebar.winfo_manager():
                sidebar.pack(side='left',fill='y',before=tabs)
                app.toolbar.pack(in_=sidebar,side='top',fill='x',pady=(0,12),before=next(iter(controls.values())))
                app.header_controls.pack(in_=sidebar,side='top',fill='x',pady=(20,0))
                for child in app.header_controls.winfo_children():child.pack_configure(side='top',fill='x',padx=0,pady=(0,8))
                app.toolbar.lift();app.header_controls.lift()
            tabs.configure(style='Workspace.TNotebook');tabs.pack_configure(side='left',padx=(0,14),pady=(0,8))
        else:
            for child in app.header_controls.winfo_children():child.pack_configure(side='left',fill='none',pady=0,padx=(6,0))
            app.toolbar.pack(in_=window,side='top',fill='x',pady=0,before=tabs);sidebar.pack_forget();app.header_controls.pack(in_=app.toolbar,side='right');app.toolbar.lift();app.header_controls.lift();tabs.configure(style='Compact.TNotebook');tabs.pack_configure(side='top',padx=12,pady=(0,8))
    def resized(event):
        if event.widget==window and pending[0]is None:pending[0]=window.after_idle(layout)
    window.bind('<Configure>',resized,add='+')
    def status():
        if not window.winfo_exists():return
        ready.set('処理中…'if app.busy else'準備完了')
        changed=(hasattr(app,'preferences')and not app.preferences.apply_button.instate(['disabled']))or(hasattr(app,'theme_author')and app.theme_author.dirty())or(hasattr(app,'skillattack')and app.skillattack.roster.dirty())
        draft.set('未保存の変更あり'if changed else'');draft_label.configure(foreground=WARNING)
        app._workspace_status_timer=window.after(500,status)
    def cleanup(event):
        if event.widget==window:
            if pending[0]:window.after_cancel(pending[0])
            if getattr(app,'_workspace_status_timer',None):window.after_cancel(app._workspace_status_timer)
    window.bind('<Destroy>',cleanup,add='+');app.navigation=controls;app.sidebar=sidebar;app.global_status=ready;app.draft_indicator=draft;selected();layout();status()
