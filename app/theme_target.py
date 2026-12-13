"""Manager work target; selecting a Theme never changes game preferences."""
from pathlib import Path
import json
from games import HERE,describe as actual
FILE=HERE/'theme-work-targets.json'
def data():
    try:return json.loads(FILE.read_text(encoding='utf-8'))
    except FileNotFoundError:return {}
def choices(root):
    d=actual(root);bases=[Path(d['themes'])]+[Path(p)/'Themes'for p in d['additional']]
    return sorted({p.name for b in bases if b.is_dir()for p in b.iterdir()if p.is_dir()and not p.name.startswith('_')and(p/'metrics.ini').is_file()})
def settings(root):return data().get(str(Path(root).resolve()).casefold(),{})
def name(root):
    saved=settings(root).get('theme');return saved if saved in choices(root)else actual(root)['theme']
def describe(root):
    d=actual(root);return dict(d,theme=name(root))
def save(root,theme,preset=None):
    if theme not in choices(root):raise ValueError('このゲームが参照しているThemesフォルダ内のテーマを選択してください。')
    d=data();key=str(Path(root).resolve()).casefold();entry=d.get(key,{})
    presets=dict(entry.get('presets',{}))
    if entry.get('theme')and entry.get('preset'):presets[entry['theme']]=entry['preset']
    if preset is not None:presets[theme]=preset
    d[key]=dict(theme=theme,preset=presets.get(theme),presets=presets)
    from material_transaction import replace
    replace(FILE,(json.dumps(d,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
