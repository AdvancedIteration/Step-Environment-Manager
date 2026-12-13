"""Astra workspace for the existing Manager pages."""
from pathlib import Path
import hashlib
import tkinter as tk
from tkinter import ttk

from games import HERE, registry
from setup_messages import tooltip
from games_ui import GameSelector
from setup_i18n import language, ui_font
from ui_theme import BG, SURFACE, PANEL, RAISED, BORDER, TEXT, MUTED, ACCENT, SUCCESS, WARNING


def caption(ja, en, ko):
    return {'ja': ja, 'en': en, 'ko': ko}[language()]


class TargetSelector(GameSelector):
    """Keep game registration and selection guards behind a compact selector."""

    def layout(self):
        # The menu has a bounded width regardless of the number of installations.
        pass

    def render(self):
        for child in self.buttons.winfo_children():
            child.destroy()
        self.images.clear()
        self.buttons.configure(padding=(3, 0))
        brand = ttk.Button(self.buttons, text='Astra', style='Brand.TButton',
                           command=lambda: self.app.tabs.select(self.app.astra_home))
        tooltip(brand, caption('ホームへ戻る', 'Return to home', '홈으로 돌아가기'))
        brand.pack(side='left', padx=(0, 18))
        data = registry()['games']
        target = next((g for g in data if Path(g['root']) == Path(self.app.path.get())), None)
        label = target['label'] if target else caption('ゲームを選択', 'Select game', '게임 선택')
        self.picker = ttk.Menubutton(self.buttons, text=label, direction='below',
                                     style='Target.TMenubutton', takefocus=True)
        self.picker.pack(side='left')
        menu = tk.Menu(self.picker, tearoff=False)
        self.picker.configure(menu=menu)
        for game in data:
            title = game['label']
            if sum(item['label'] == title for item in data) > 1:
                title += ' · ' + game['root']
            exe = Path(game['exe'])
            icon = ''
            if exe.is_file():
                digest = hashlib.sha256((str(exe) + str(exe.stat().st_mtime_ns)).encode()).hexdigest()
                try:
                    icon = tk.PhotoImage(master=self.buttons, file=str(HERE/'reports/icons'/(digest+'.png')))
                    self.images.append(icon)
                except tk.TclError:
                    pass
            menu.add_command(label=title, image=icon, compound='left',
                             command=lambda item=game: self.select(item))
            if game is target and icon:
                self.picker.configure(image=icon, compound='left')
        menu.add_separator()
        menu.add_command(label='対象ゲームの詳細', command=self.details)
        menu.add_command(label='ゲームを追加', command=self.add)


class SelectionPanel:
    """Place the existing update actions next to the selected record on wide screens."""

    def __init__(self, updates):
        self.updates = updates
        self.page = updates.page
        self.bar = updates.download_button.master
        self.footer = self.bar.master
        self.table_frame = updates.tree.master
        self.actions = list(self.bar.pack_slaves())
        self.original = {button: button.pack_info() for button in self.actions}
        self.wide = None
        self.panel = ttk.Frame(self.page, padding=(14, 10), style='Inspector.TFrame', width=242)
        self.panel.pack_propagate(False)
        self.kicker = ttk.Label(self.panel, style='InspectorCaption.TLabel')
        self.kicker.pack(fill='x')
        self.title = ttk.Label(self.panel, style='InspectorTitle.TLabel', wraplength=206)
        self.title.pack(fill='x', pady=(8, 6))
        self.detail = ttk.Label(self.panel, style='Inspector.TLabel', wraplength=206)
        self.detail.pack(fill='x')
        ttk.Separator(self.panel).pack(fill='x', pady=(14, 8))
        updates.tree.bind('<<TreeviewSelect>>', self.refresh, add='+')
        updates.app.path.trace_add('write', lambda *_: self.page.after_idle(self.refresh))
        self.page.bind('<Configure>', self.resize, add='+')
        self.refresh()

    def refresh(self, event=None):
        if not self.page.winfo_exists():
            return
        tree = self.updates.tree
        selected = tree.selection()
        self.kicker.configure(text=caption('選択曲', 'SELECTION', '선택한 곡'))
        if len(selected) == 1:
            values = tree.item(selected[0], 'values')
            title = values[1]
            detail = '\n'.join(filter(None, (values[2], values[4], values[5])))
        elif selected:
            title = caption(f'{len(selected)} 曲を選択', f'{len(selected)} songs selected', f'{len(selected)}곡 선택')
            detail = ''
        else:
            title = caption('曲を選択してください', 'Select a song', '곡을 선택하세요')
            detail = ''
        # Song titles and group names are user data, even if they match a UI term.
        self.title.tk.call(self.title._w, 'configure', '-text', title)
        self.detail.configure(text=detail)

    def resize(self, event):
        if event.widget is not self.page:
            return
        wide = event.width >= 1150 and event.height >= 480
        if wide == self.wide:
            return
        self.wide = wide
        self.footer.pack_forget()
        for button in self.actions:
            button.pack_forget()
        if wide:
            self.panel.pack(before=self.table_frame, side='right', fill='y', pady=(6, 0), padx=(10, 0))
            self.footer.pack(in_=self.panel, side='bottom', fill='x')
            for button in self.actions:
                button.pack(fill='x', pady=(3, 0))
        else:
            self.panel.pack_forget()
            self.footer.pack(before=self.table_frame, side='bottom', fill='x')
            for button in self.actions:
                button.pack(**self.original[button])


def make_home(app):
    """Route work by purpose and show the active installation alongside it."""
    home = ttk.Frame(app.tabs, padding=(20, 16), style='Header.TFrame')
    app.tabs.insert(0, home, text=caption('ホーム', 'Home', '홈'))
    app.astra_home = home
    home.columnconfigure(0, weight=3)
    home.columnconfigure(1, weight=2)
    home.rowconfigure(1, weight=1)
    heading = ttk.Label(home, text=caption('ワークスペース', 'Workspace', '작업 공간'),
                        font=ui_font(21, 'bold'), background=BG)
    heading.grid(row=0, column=0, columnspan=2, sticky='w', pady=(0, 12))
    tasks = ttk.Frame(home, padding=(16, 14))
    tasks.grid(row=1, column=0, sticky='nsew', padx=(0, 10))
    tasks.columnconfigure(0, weight=1)
    names = {value: key for key, value in app.help_topics.items()
             if key in app.tabs.tabs()}

    def section(row, title):
        ttk.Label(tasks, text=title, foreground=ACCENT, font=ui_font(10, 'bold')).grid(
            row=row, column=0, sticky='w', pady=(5, 2))

    def destination(row, topic):
        ident = names.get(topic)
        if ident:
            ttk.Button(tasks, text=app.tabs.tab(ident, 'text') + '   ›',
                       command=lambda: app.tabs.select(ident),
                       style='Route.TButton').grid(row=row, column=0, sticky='ew', pady=1)

    section(0, caption('楽曲ライブラリ', 'Music library', '곡 라이브러리'))
    destination(1, 'updates')
    destination(2, 'library')
    ttk.Separator(tasks).grid(row=3, column=0, sticky='ew', pady=7)
    section(4, caption('環境・連携', 'Setup and services', '환경 및 연동'))
    destination(5, 'preferences')
    destination(6, 'controllers')
    destination(7, 'skillattack')

    target = ttk.Frame(home, padding=(18, 18), style='Inspector.TFrame')
    target.grid(row=1, column=1, sticky='nsew')
    ttk.Label(target, text=caption('操作対象', 'Active installation', '작업 대상'),
              style='InspectorCaption.TLabel').pack(anchor='w')
    game = ttk.Label(target, style='InspectorTitle.TLabel')
    game.pack(fill='x', pady=(8, 2))
    location = ttk.Label(target, style='Inspector.TLabel', font=('Consolas', 10))
    location.pack(fill='x')
    target.bind('<Configure>', lambda e: location.configure(wraplength=max(160, e.width-36)))
    ttk.Separator(target).pack(fill='x', pady=14)
    ttk.Button(target, text='対象ゲームの詳細', command=app.games.details).pack(anchor='w')
    ttk.Button(target, text=app.tabs.tab(names['launch'], 'text')+'   ›',
               style='Accent.TButton', command=lambda: app.tabs.select(names['launch'])).pack(
                   side='bottom', fill='x')

    def target_changed(*_):
        root = app.path.get()
        entry = next((g for g in registry()['games'] if Path(g['root']) == Path(root)), {})
        game.configure(text=entry.get('label', Path(root).name))
        location.configure(text=root)

    app.path.trace_add('write', target_changed)
    target_changed()
    app.help_topics[str(home)] = 'astra'
    return home


def workspace(app):
    window = app.window
    tabs = app.tabs
    style = ttk.Style(window)
    style.configure('Target.TMenubutton', background=RAISED, foreground=TEXT,
                    padding=(10, 3), arrowcolor=ACCENT)
    style.configure('Inspector.TFrame', background=SURFACE)
    for name, color, font in [('Inspector.TLabel', MUTED, ui_font(10)),
                              ('InspectorCaption.TLabel', ACCENT, ui_font(9, 'bold')),
                              ('InspectorTitle.TLabel', TEXT, ui_font(13, 'bold'))]:
        style.configure(name, background=SURFACE, foreground=color, font=font)
    style.configure('Brand.TButton', font=('Segoe UI Semibold', 17), anchor='center', padding=(10, 1))
    style.configure('Route.TButton', font=ui_font(11), anchor='w', padding=(12, 5))
    home = make_home(app)
    window.title('Step Environment Manager  /  Astra')
    app.toolbar.configure(padding=(14, 6))
    tabs.configure(style='Workspace.TNotebook')
    tabs.pack_configure(padx=10, pady=(0, 10))
    # A single horizontal navigation line leaves full width for dense data tables.
    nav = ttk.Frame(window, padding=(10, 0), style='Header.TFrame')
    nav.pack(fill='x', before=tabs)
    app.navigation = {}
    markers = {}
    for col, ident in enumerate(t for t in tabs.tabs() if t != str(home)):
        cell = ttk.Frame(nav, style='Header.TFrame')
        cell.grid(row=0, column=col, sticky='nsew')
        nav.columnconfigure(col, weight=1)
        button = ttk.Button(cell, text=tabs.tab(ident, 'text'), style='Nav.TButton',
                            command=lambda target=ident: tabs.select(target))
        button.pack(fill='x')
        line = tk.Frame(cell, height=2, background=BORDER)
        line.pack(fill='x')
        app.navigation[ident] = button
        markers[ident] = line

    def highlight(event=None):
        if tabs.select() == str(home):
            nav.pack_forget()
        elif not nav.winfo_manager():
            nav.pack(fill='x', before=tabs)
        for ident, marker in markers.items():
            active = ident == tabs.select()
            marker.configure(background=ACCENT if active else BORDER)
            app.navigation[ident].configure(style='NavActive.TButton' if active else 'Nav.TButton')

    tabs.select(home)
    tabs.bind('<<NotebookTabChanged>>', highlight, add='+')
    highlight()
    app.astra_inspector = SelectionPanel(app.song_updates)
    app.global_status = tk.StringVar(window)
    app.draft_indicator = tk.StringVar(window)
    strip = ttk.Frame(window, padding=(14, 3), style='Status.TFrame')
    strip.pack(side='bottom', fill='x', before=tabs)
    indicator = ttk.Label(strip, text='●', style='Status.TLabel')
    indicator.pack(side='left', padx=(0, 6))
    ttk.Label(strip, textvariable=app.global_status, style='Status.TLabel').pack(side='left')
    ttk.Label(strip, textvariable=app.draft_indicator, style='Status.TLabel',
              foreground=WARNING).pack(side='right')

    def status():
        running = app.busy or app.song_updates.metadata.running
        app.global_status.set('処理中…' if running else '準備完了')
        indicator.configure(foreground=SUCCESS if running else MUTED)
        edited = (not app.preferences.apply_button.instate(['disabled']) or app.theme_author.dirty()
                  or (hasattr(app, 'skillattack') and not app.skillattack.save_button.instate(['disabled'])))
        app.draft_indicator.set('未保存の変更あり' if edited else '')
        app._astra_timer = window.after(500, status)

    status()
    window.bind('<Destroy>', lambda e: window.after_cancel(app._astra_timer)
                if e.widget is window else None, add='+')
