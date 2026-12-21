"""Offline presentation translation. Model values and files retain their original values.

Tk adapters deliberately return original values to Python callers. In particular,
translated combobox choices must never become GENRE values or preference keys.
"""
import json
from pathlib import Path
import re
import tkinter as tk
from tkinter import ttk, filedialog

HERE = Path(__file__).resolve().parent
LANGUAGES = {'日本語': 'ja', 'English': 'en', '한국어': 'ko'}
PREFERENCE = HERE / 'ui-language.json'
_language = 'en'
_installed = False
_catalog = json.loads((HERE / 'setup-translations.json').read_text(encoding='utf-8')) if (HERE / 'setup-translations.json').exists() else {}
_terms = []

def load_language():
    try:
        value = json.loads(PREFERENCE.read_text(encoding='utf-8'))['language']
        return value if value in LANGUAGES.values() else 'en'
    except (OSError, ValueError, KeyError, TypeError):
        return 'en'

def save_language(value):
    if value not in LANGUAGES.values():
        raise ValueError(value)
    temp = PREFERENCE.with_suffix('.tmp')
    temp.write_text(json.dumps({'language': value}) + '\n', encoding='utf-8')
    temp.replace(PREFERENCE)

def set_language(value):
    global _language, _terms, _ja_pattern
    if value not in LANGUAGES.values():
        raise ValueError(value)
    _language = value
    # Longest fragments first, one replacement pass: translated text is not
    # translated a second time. Single characters only match complete strings.
    _ja_pattern = None
    _terms = sorted((k for k in _catalog if len(k) >= 2 and k.strip()), key=len, reverse=True)

def language():
    return _language

_fonts_loaded=False
_font_registration=[]
_font_resources=[]

def prepare_fonts():
    """Register bundled faces before Tk creates and caches Windows fonts.

    Retain memory resources for the entire process. The memory route also
    handles deployments where GDI cannot load a font by its filesystem path.
    """
    global _fonts_loaded
    if _fonts_loaded:return
    import ctypes
    if hasattr(ctypes,'WinDLL'):
        gdi=ctypes.WinDLL('gdi32',use_last_error=True)
        gdi.AddFontResourceExW.argtypes=[ctypes.c_wchar_p,ctypes.c_uint,ctypes.c_void_p]
        gdi.AddFontResourceExW.restype=ctypes.c_int
        gdi.AddFontMemResourceEx.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_void_p,ctypes.POINTER(ctypes.c_uint32)]
        gdi.AddFontMemResourceEx.restype=ctypes.c_void_p
        for name in ('SEM-NotoSansJP-Regular.ttf','SEM-NotoSansJP-Bold.ttf','Pretendard-Regular.otf','Pretendard-Bold.otf'):
            path=HERE/'fonts'/name
            entry={'file':name,'registered_faces':0}
            try:
                raw=path.read_bytes();buffer=ctypes.create_string_buffer(raw);count=ctypes.c_uint32()
                ctypes.set_last_error(0)
                handle=gdi.AddFontMemResourceEx(buffer,len(raw),None,ctypes.byref(count))
                entry.update(memory_faces=count.value,memory_error=ctypes.get_last_error())
                if handle:
                    _font_resources.append((buffer,handle));entry['registered_faces']=count.value;entry['method']='memory'
                else:
                    ctypes.set_last_error(0)
                    entry['registered_faces']=gdi.AddFontResourceExW(str(path.resolve()),0x10,None)
                    entry.update(method='file',file_error=ctypes.get_last_error())
            except OSError as error:entry['error']=str(error)
            _font_registration.append(entry)
    _fonts_loaded=True

def ui_font(size=10,*style):
    prepare_fonts()
    return ({'ja':'SEM Noto Sans JP','en':'Verdana','ko':'Pretendard'}[_language],size,*style)

def localized_font(value):
    if isinstance(value,(tuple,list)) and value and value[0]=='Yu Gothic UI':return ui_font(*value[1:])
    return value

_ja_pattern = None

def translate(value):
    global _ja_pattern
    if not isinstance(value, str):
        return value
    if value in _catalog:
        return (_catalog[value][2] if len(_catalog[value])>2 else value) if _language=='ja' else _catalog[value][0 if _language == 'en' else 1]
    if _language=='ja':
        if _ja_pattern is None:
            keys=[k for k,v in _catalog.items() if len(v)>2 and v[2]!=k]
            _ja_pattern=re.compile('|'.join(re.escape(k)for k in sorted(keys,key=len,reverse=True))) if keys else False
        if not _ja_pattern:return value
        pattern=_ja_pattern
        protected=re.compile(r'https?://[^\s]+|[A-Za-z]:[\\/][^\n]*')
        parts=[];start=0
        for match in protected.finditer(value):
            parts.extend((pattern.sub(lambda m:_catalog[m.group()][2],value[start:match.start()]),match.group()));start=match.end()
        parts.append(pattern.sub(lambda m:_catalog[m.group()][2],value[start:]));return ''.join(parts)
    # Preserve paths/URLs, identifiers and user text embedded in status reports.
    protected = re.compile(r'https?://[^\s]+|[A-Za-z]:[\\/][^\n]*|(?:Songs|Save|Tools|Themes|Program)[\\/][^\n]*')
    def part(text):
        if not _terms:
            return text
        text=_pattern().sub(lambda m: _catalog[m.group()][0 if _language == 'en' else 1], text)
        # Counters and short direction lists are also emitted as f-string parts.
        text=re.sub(r'(?<=\d)(曲|件|項目|秒)',lambda m: {'曲':(' songs','곡'),'件':(' items','건'),'項目':(' items','개 항목'),'秒':(' sec','초')}[m.group()][0 if _language=='en' else 1],text)
        text=re.sub(r'(?<=P[12])側', ' side' if _language=='en' else '측',text)
        return text
    pieces=[]; start=0
    for match in protected.finditer(value):
        pieces.extend((part(value[start:match.start()]), match.group()))
        start=match.end()
    pieces.append(part(value[start:]))
    return ''.join(pieces)

_patterns = {}
def _pattern():
    key = tuple(_terms)
    if key not in _patterns:
        _patterns[key] = re.compile('|'.join(re.escape(s) for s in _terms) or r'(?!)')
    return _patterns[key]

def install(value=None):
    """Install once, before building windows; language changes reopen the GUI."""
    global _installed
    from setup_windows import install_geometry_scaling
    install_geometry_scaling()
    set_language(value or load_language())
    if _installed:
        return
    _installed = True
    original_options=tk.Misc._options
    original_cget=tk.Misc.cget
    def options(widget, cnf, kw=None):
        settings=tk._cnfmerge((cnf, kw)) if kw else tk._cnfmerge(cnf)
        settings=dict(settings or {})
        raw=widget.__dict__.setdefault('_i18n_options', {})
        for key in ('text','label'):
            if key in settings:
                raw[key]=settings[key];settings[key]=translate(settings[key])
        if 'font' in settings:settings['font']=localized_font(settings['font'])
        # A label has a display-only proxy. Its source StringVar remains raw.
        if 'textvariable' in settings and isinstance(widget,(ttk.Label,tk.Label,tk.Message)):
            source=str(settings['textvariable'])
            if source and raw.get('source') != source:
                proxy=tk.StringVar(master=widget.master)
                def refresh(*_):
                    try:proxy.set(translate(widget.getvar(source)))
                    except tk.TclError:pass
                command=widget.register(refresh)
                widget.tk.call('trace','add','variable',source,'write',command)
                widget.__dict__.setdefault('_i18n_traces',[]).append((source,command))
                raw.update(source=source,proxy=proxy);refresh()
            if source:settings['textvariable']=raw['proxy']
        from ui_theme import adapt_options
        return original_options(widget,adapt_options(settings))
    def cget(widget,key):
        raw=widget.__dict__.get('_i18n_options',{})
        if key in raw:return raw[key]
        if key=='textvariable' and 'source' in raw:return raw['source']
        return original_cget(widget,key)
    tk.Misc._options=options;tk.Misc.cget=tk.Misc.__getitem__=cget
    # _options also formats geometry-manager options. Supply default fonts only
    # at construction so pack/grid never receive an invalid -font option.
    for widget_type in (tk.Text,tk.Listbox):
        original_init=widget_type.__init__
        def init(widget,master=None,cnf=None,_original=original_init,**kw):
            settings=dict(cnf or {},**kw);settings.setdefault('font',ui_font())
            return _original(widget,master,settings)
        widget_type.__init__=init
    # Notebook tabs and Treeview headings bypass Misc._options and format
    # their Tcl options directly. Only presentation captions are translated;
    # option values, tab IDs and callbacks stay untouched.
    original_format=ttk._format_optdict
    def format_options(optdict,script=False,ignore=None):
        translated=dict(optdict)
        if 'font' in translated:translated['font']=localized_font(translated['font'])
        for key in ('text','label'):
            if key in translated and translated[key] is not None:
                translated[key]=translate(translated[key])
        from ui_theme import adapt_options
        return original_format(adapt_options(translated),script=script,ignore=ignore)
    ttk._format_optdict=format_options
    original_destroy=tk.BaseWidget.destroy
    def destroy(widget):
        for source,command in widget.__dict__.pop('_i18n_traces',[]):
            try:widget.tk.call('trace','remove','variable',source,'write',command)
            except tk.TclError:pass
        return original_destroy(widget)
    tk.BaseWidget.destroy=destroy
    old_title=tk.Wm.wm_title
    def title(widget,string=None):
        if string is None:return widget.__dict__.get('_i18n_title',old_title(widget))
        widget._i18n_title=string
        return old_title(widget,translate(string))
    tk.Wm.wm_title=tk.Wm.title=title
    old_insert=tk.Text.insert
    tk.Text.insert=lambda self,index,chars,*args:old_insert(self,index,translate(chars),*args)
    old_tag=tk.Text.tag_configure
    def tag_configure(widget,tagName,cnf=None,**kw):
        if 'font' in kw:kw['font']=localized_font(kw['font'])
        if isinstance(cnf,dict) and 'font' in cnf:cnf=dict(cnf,font=localized_font(cnf['font']))
        return old_tag(widget,tagName,cnf,**kw)
    tk.Text.tag_configure=tk.Text.tag_config=tag_configure
    list_insert=tk.Listbox.insert
    tk.Listbox.insert=lambda self,index,*elements:list_insert(self,index,*(translate(s) for s in elements))
    ttk.Combobox=LocalizedCombobox
    ttk.Treeview=LocalizedTreeview
    for name in ('askdirectory','askopenfilename','askopenfilenames','asksaveasfilename'):
        original=getattr(filedialog,name)
        def dialog(_original=original,**kwargs):
            for key in ('title',):
                if key in kwargs:kwargs[key]=translate(kwargs[key])
            return _original(**kwargs)
        setattr(filedialog,name,dialog)

_Combobox=ttk.Combobox
class LocalizedCombobox(_Combobox):
    def __init__(self,master=None,**kwargs):
        self._raw_values=tuple(kwargs.pop('values',()))
        self._raw_var=kwargs.pop('textvariable',None) or tk.StringVar(master=master)
        self._display_var=tk.StringVar(master=master)
        self._changing=False
        super().__init__(master,textvariable=self._display_var,values=self._display_values(),**kwargs)
        self._raw_command=self.register(self._from_raw)
        self.tk.call('trace','add','variable',str(self._raw_var),'write',self._raw_command)
        self._display_var.trace_add('write',self._from_display)
        self.bind('<<ComboboxSelected>>',self._selected,add='+')
        self.bind('<Destroy>',self._cleanup,add='+')
        self._from_raw()
    def _display_values(self):return tuple(translate(s) for s in self._raw_values)
    def _cleanup(self,event):
        if event.widget is self:
            self.tk.call('trace','remove','variable',str(self._raw_var),'write',self._raw_command)
    def _from_raw(self,*_):
        if self._changing:return
        self._changing=True
        try:self._display_var.set(translate(self.getvar(str(self._raw_var))))
        finally:self._changing=False
    def _from_display(self,*_):
        if self._changing:return
        text=self._display_var.get()
        if str(super().cget('state'))=='readonly' and text in self._display_values():
            text=self._raw_values[self._display_values().index(text)]
        self._changing=True
        try:self.setvar(str(self._raw_var),text)
        finally:self._changing=False
    def _selected(self,*_):
        index=super().current()
        if index>=0:self.set(self._raw_values[index])
    def get(self):return self.getvar(str(self._raw_var))
    def set(self,value):self.setvar(str(self._raw_var),value)
    def current(self,newindex=None):
        if newindex is None:return super().current()
        super().current(newindex);self.set(self._raw_values[newindex])
    def configure(self,cnf=None,**kwargs):
        if cnf and not isinstance(cnf,dict):return super().configure(cnf,**kwargs)
        opts=dict(cnf or {},**kwargs)
        if 'values' in opts:
            self._raw_values=tuple(opts['values']);opts['values']=self._display_values()
        result=super().configure(**opts)
        self._from_raw()
        return result
    config=configure
    def cget(self,key):
        if key=='values':return self._raw_values
        if key=='textvariable':return str(self._raw_var)
        return super().cget(key)
    __getitem__=cget

_Treeview=ttk.Treeview
class LocalizedTreeview(_Treeview):
    DATA_COLUMNS={'group','title','course','ref','artist','path','file','folder','destination','old','new','version'}
    def __init__(self,*args,**kwargs):
        self._raw_items={}
        super().__init__(*args,**kwargs)
    def _values(self,values):
        columns=super().cget('columns')
        return tuple(v if i<len(columns) and str(columns[i]) in self.DATA_COLUMNS else translate(v) for i,v in enumerate(values))
    def insert(self,parent,index,iid=None,**kwargs):
        original=dict(kwargs)
        if 'values' in kwargs:kwargs['values']=self._values(kwargs['values'])
        if 'text' in kwargs:kwargs['text']=translate(kwargs['text'])
        result=super().insert(parent,index,iid,**kwargs)
        self._raw_items[result]=original
        return result
    def item(self,item,option=None,**kwargs):
        raw=self._raw_items.setdefault(item,{})
        if kwargs:
            raw.update(kwargs)
            if 'values' in kwargs:kwargs['values']=self._values(kwargs['values'])
            if 'text' in kwargs:kwargs['text']=translate(kwargs['text'])
        result=super().item(item,option,**kwargs)
        if kwargs:return result
        if option in raw:return raw[option]
        if option is None:result.update(raw)
        return result
    def set(self,item,column=None,value=None):
        columns=tuple(super().cget('columns'))
        raw=list(self.item(item,'values'))
        if column is None:return dict(zip(columns,raw))
        index=int(column[1:])-1 if str(column).startswith('#') else columns.index(column)
        if value is None:return raw[index]
        raw[index]=value;return self.item(item,values=raw)
    def delete(self,*items):
        def forget(item):
            for child in self.get_children(item):forget(child)
            self._raw_items.pop(item,None)
        for item in items:forget(item)
        return super().delete(*items)


def font_status(window):
    from tkinter import font
    requested=ui_font()[0]
    import sys
    actual=font.Font(root=window,font=ui_font()).actual('family')
    return dict(language=language(),requested=requested,actual=actual,matched=actual.casefold()==requested.casefold(),app=str(HERE),python=sys.executable,registrations=_font_registration)
