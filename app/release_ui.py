"""Compact identity panel and an explicitly requested, non-blocking app update check."""
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import ttk
import webbrowser
import release_info as info


def link(parent, text, url, hint=None, **kwargs):
    from setup_messages import tooltip
    from tkinter.font import Font
    label = ttk.Label(parent, text=text, cursor='hand2', takefocus=True,
                      foreground='#38BDF8', **kwargs)
    normal = Font(root=label, font=label.cget('font') or
                  ttk.Style(label).lookup(label.cget('style') or 'TLabel', 'font') or 'TkDefaultFont')
    hover = Font(root=label, **normal.actual())
    hover.configure(underline=True)
    label._link_fonts = (normal, hover)
    label.configure(font=normal)
    label.bind('<Button-1>', lambda _: webbrowser.open(url))
    label.bind('<Return>', lambda _: webbrowser.open(url))
    label.bind('<space>', lambda _: webbrowser.open(url))
    label.bind('<Enter>', lambda _: label.configure(font=hover))
    label.bind('<Leave>', lambda _: label.configure(font=normal))
    tooltip(label, hint or url)
    return label


def identity_panel(app, parent):
    from setup_i18n import ui_font
    from tkinter.font import Font
    s = info.strings()
    panel = ttk.Frame(parent, style='Header.TFrame', padding=(0, 8, 0, 0))
    panel.pack(side='bottom', fill='x')
    icon = Path(__file__).with_name('assets') / 'app-icon.png'
    if icon.is_file():
        image = tk.PhotoImage(master=panel, file=str(icon))
        factor = max(1, (max(image.width(), image.height()) + 39) // 40)
        panel.icon = image.subsample(factor)
        ttk.Label(panel, image=panel.icon, background='#0B0E14').pack(pady=(0, 5))
    name = ttk.Label(panel, text=info.APP_NAME, font=ui_font(8), background='#0B0E14')
    name.pack()
    version = link(panel, 'v' + info.VERSION, info.REPOSITORY_URL,
                   background='#0B0E14', font=ui_font(9))
    version.pack(pady=(4, 0))
    support = link(panel, s['support'], info.SUPPORT_URL, s['support_hint'],
                   background='#0B0E14', font=ui_font(9))
    support.pack(pady=(4, 0))
    def fit(_=None):
        font = Font(panel, font=name.cget('font'))
        name.configure(text=info.APP_NAME if font.measure(info.APP_NAME) <= panel.winfo_width() else '')
    panel.bind('<Configure>', fit, add='+')
    app.release_panel = panel
    app.release_version = version
    app.release_support = support
    return panel


def check_updates(app, button, status):
    """Keep all Tk work on the UI thread, including error reporting."""
    if button.instate(['disabled']):
        return
    s = info.strings()
    button.configure(state='disabled')
    status.set(s['checking'])
    results = queue.Queue()
    timer = [None]
    def closed(_):
        if timer[0] is not None:
            button.after_cancel(timer[0])
            timer[0] = None
    destroy_binding = button.bind('<Destroy>', closed, add='+')
    def worker():
        try:
            results.put(info.latest())
        except Exception:
            results.put({'state': 'failed'})
    threading.Thread(target=worker, daemon=True, name='app-release-check').start()
    def poll():
        timer[0] = None
        if not button.winfo_exists():
            return
        try:
            result = results.get_nowait()
        except queue.Empty:
            timer[0] = button.after(100, poll)
            return
        button.unbind('<Destroy>', destroy_binding)
        button.configure(state='normal')
        if result['state'] == 'available':
            from setup_messages import askokcancel
            status.set('v' + result['version'])
            if askokcancel(s['check'], s['available'].format(version=result['version']), parent=button.winfo_toplevel()):
                webbrowser.open(result['url'])
        else:
            status.set(s[result['state']])
    timer[0] = button.after(100, poll)
