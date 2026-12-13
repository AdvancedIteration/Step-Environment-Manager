"""Compact virtual-library paths and stable, reversible column ordering."""
from pathlib import Path
from games import mounts

def range_checks(tree,apply=None,busy=lambda:False):
    """Shift-click checks an inclusive range in the currently displayed order.

    A private bindtag runs before domain click handlers and Tk class selection.
    Call again to supply a model adapter; ordinary clicks retain their behavior.
    """
    if hasattr(tree,'_range_checks'):
        tree._range_checks['apply']=apply;tree._range_checks['busy']=busy;return
    state={'anchor':None,'apply':apply,'busy':busy};tree._range_checks=state
    tag='RangeChecks'+str(tree)
    tree.bindtags((tag,*tree.bindtags()))
    def click(event):
        row=tree.identify_row(event.y)
        if not row or tree.identify_region(event.x,event.y)not in ('cell','tree'):return
        if state['busy']():return 'break'
        visible=list(tree.get_children())
        if event.state&1:
            anchor=state['anchor']if state['anchor']in visible else row
            a,b=sorted((visible.index(anchor),visible.index(row)));keys=visible[a:b+1]
            tree.focus(row)
            if state['apply']:state['apply'](keys)
            tree.selection_add([key for key in keys if tree.exists(key)])
            if tree.exists(row):tree.focus(row);tree.see(row)
            return 'break'
        state['anchor']=row
    tree.bind_class(tag,'<Button-1>',click)
    tree.bind('<Destroy>',lambda e:tree.unbind_class(tag,'<Button-1>')if e.widget is tree else None,add='+')

def library_path(root,value,kind,bases=None):
    path=Path(value).resolve()
    for base in sorted(mounts(root,kind)if bases is None else bases,key=lambda p:len(p.parts),reverse=True):
        if path.is_relative_to(base):return kind+'/'+path.relative_to(base).as_posix()
    parts=str(value).replace('\\','/').split('/')
    at=next((i for i in range(len(parts)-1,-1,-1)if parts[i].casefold()==kind.casefold()),None)
    return '/'.join(parts[at:])if at is not None else '/'.join(parts[-3:])

def sortable(tree,columns):
    state={'column':None,'reverse':False};labels={c:tree.heading(c,'text')for c in columns}
    def sort(column,reverse=None):
        backwards=(not state['reverse']if state['column']==column else False)if reverse is None else reverse
        state.update(column=column,reverse=backwards)
        def key(i):
            text=str(tree.set(i,column));return(0,int(text))if text.isdecimal()else(1,text.casefold())
        for n,i in enumerate(sorted(tree.get_children(),key=key,reverse=backwards)):tree.move(i,'',n)
        for c,label in labels.items():tree.heading(c,text=label+(' ▼'if backwards else' ▲')if c==column else label)
    for c in columns:tree.heading(c,command=lambda column=c:sort(column))
    return sort,state
