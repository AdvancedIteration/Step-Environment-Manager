"""Declarative Theme-owned recommendations and read-only asset requirements.

No Python/Lua, commands or patch payloads are loaded from a Theme definition.
Writes still use Manager's existing reviewed, backed-up transactions.
"""
import json
import re
from urllib.parse import urlsplit
from pathlib import Path, PurePosixPath
from games import game_path
from theme_target import describe

FILE = 'Manager/theme.json'
ENGINES = {'outfox', 'itgmania', 'stepmania'}
SCOPES = {'theme', 'noteskins', 'announcers', 'stages', 'characters'}


def location(root):
    d = describe(root)
    theme=game_path(root, 'Appearance/Themes/' + d['theme'])
    candidates=[theme/FILE,theme/'Step Environment Manager/theme.json',theme/'Manager/manager.json']
    return next((path for path in candidates if path.exists()), candidates[0])


def safe_key(value):
    return isinstance(value, str) and bool(re.fullmatch(r'[A-Za-z0-9_-]+', value))


def validate(data, theme):
    if not isinstance(data, dict) or data.get('schema_version') != 1:
        raise ValueError('このテーマのManager定義バージョンには対応していません。')
    if not safe_key(data.get('id')) or data.get('compatibility') not in (None, 'a3-ai-v1'):
        raise ValueError('テーマのManager定義（theme.json）の形式が正しくありません。')
    if data.get('compatibility') and theme != 'DDR A3 - Advanced Iteration':
        raise ValueError('A3 AIの専用互換処理は対応テーマでのみ指定できます。')
    reference=data.get('material_reference')
    if reference is not None:
        if not isinstance(reference,str)or not reference or PurePosixPath(reference).is_absolute()or'..'in PurePosixPath(reference).parts or any(c in reference for c in (':','\\','\0')):
            raise ValueError('テーマ素材の基準ファイルがテーマフォルダの範囲外にあります。')
    if not isinstance(data.get('presets', []), list) or not isinstance(data.get('assets', []), list):
        raise ValueError('テーマのManager定義（theme.json）の形式が正しくありません。')
    if not isinstance(data.get('recommendations',{}),dict) or any(not safe_key(k)or not isinstance(v,(str,int,float,bool))for k,v in data.get('recommendations',{}).items()):
        raise ValueError('テーマ定義の表示用推奨値が不正です。')
    sources=data.get('sources',{})
    if not isinstance(sources,dict):raise ValueError('テーマ素材の配布元定義が不正です。')
    for key,source in sources.items():
        if not safe_key(key)or not isinstance(source,dict)or not isinstance(source.get('name'),str)or not isinstance(source.get('url'),str):raise ValueError('テーマ素材の配布元定義が不正です。')
        url=urlsplit(source['url'])
        if url.scheme not in ('https','http')or not url.netloc or url.username or url.password or any(c in source['url']for c in '\r\n\x00'):raise ValueError('テーマ素材の配布元URLが不正です。')
        if source.get('installer')not in (None,'sch','selection'):raise ValueError('テーマ素材の導入方法が不正です。')
    preset_ids = set()
    for p in data.get('presets', []):
        if not isinstance(p, dict) or not safe_key(p.get('id')) or p['id'] in preset_ids:
            raise ValueError('テーマプリセットのIDが不正か、重複しています。')
        preset_ids.add(p['id'])
        if p.get('schema_version') != 1 or p.get('theme') != theme:
            raise ValueError('テーマプリセットの対象テーマ名が一致しません。')
        if not isinstance(p.get('name'), str) or not isinstance(p.get('description'), str):
            raise ValueError('テーマプリセットの名前または説明が設定されていません。')
        if not isinstance(p.get('engines'), list) or not p['engines'] or set(p['engines']) - ENGINES:
            raise ValueError('テーマプリセットの対応ゲーム本体（engines）の指定が不正です。')
        for field in ('native', 'theme_values'):
            if not isinstance(p.get(field), dict):raise ValueError('テーマプリセットの設定データの形式が不正です。')
            for key, value in p[field].items():
                if not safe_key(key) or not isinstance(value, (str, int, float, bool)) or '\0' in str(value):
                    raise ValueError('テーマプリセットの設定値が不正です。')
                if field == 'native' and any(c in str(value) for c in '\r\n'):
                    raise ValueError('本体設定に改行は使用できません。')
        if 'Theme' in p['native'] and p['native']['Theme'] != theme:
            raise ValueError('別のテーマを指定するプリセットは使用できません。')
    if data.get('default_preset') and data['default_preset'] not in preset_ids:
        raise ValueError('テーマ定義で指定された既定プリセットが見つかりません。')
    asset_ids = set()
    for a in data.get('assets', []):
        if not isinstance(a, dict) or not safe_key(a.get('id')) or a['id'] in asset_ids:
            raise ValueError('テーマ素材のIDが不正か、重複しています。')
        asset_ids.add(a['id'])
        path = a.get('path')
        if a.get('scope') not in SCOPES or not isinstance(path, str) or not path or '\\' in path:
            raise ValueError('テーマ素材の検索対象またはパスの指定が不正です。')
        relative = PurePosixPath(path)
        if relative.is_absolute() or '..' in relative.parts or ':' in path or '\0' in path:
            raise ValueError('テーマ素材のパスが許可範囲外を指しています。')
        if not isinstance(a.get('name'), str) or a.get('kind', 'directory') not in ('directory', 'file'):
            raise ValueError('テーマ素材の種別（file／directory）または名前の指定が不正です。')
        if a.get('source')is not None and a['source']not in sources:raise ValueError('テーマ素材の配布元が見つかりません。')
    ui=data.get('settings_ui',{})
    if not isinstance(ui,dict)or set(ui)-{'hide_native','hide_theme','options','labels'}:raise ValueError('テーマ設定画面の定義が不正です。')
    from settings_catalog import ROWS
    keys={k for p in data.get('presets',[])for k in p['theme_values']}
    for field,allowed in(('hide_native',{r[0]for r in ROWS}),('hide_theme',keys)):
        values=ui.get(field,[])
        if not isinstance(values,list)or any(not isinstance(k,str)or k not in allowed for k in values)or len(set(values))!=len(values):raise ValueError('テーマ設定画面の項目参照が不正です。')
    options=ui.get('options',{})
    if not isinstance(options,dict)or set(options)-keys:raise ValueError('テーマ設定の選択肢の参照が不正です。')
    for key,values in options.items():
        if not isinstance(values,list)or not values or any(not isinstance(v,str)or not v or any(c in v for c in '\r\n\0')for v in values)or len(set(values))!=len(values):raise ValueError('テーマ設定の選択肢が不正です。')
        if any(str(p['theme_values'][key]).strip()not in values for p in data.get('presets',[])if key in p['theme_values']):raise ValueError('プリセットの設定値が定義された選択肢に含まれていません。')
    labels=ui.get('labels',{})
    if not isinstance(labels,dict)or set(labels)-set(options):raise ValueError('選択肢の表示名が不正です。')
    for key,entries in labels.items():
        if not isinstance(entries,dict)or set(entries)-set(options[key])or any(not isinstance(v,str)or not v or any(c in v for c in '\r\n\0')for v in entries.values())or len(set(entries.get(v,v)for v in options[key]))!=len(options[key]):raise ValueError('選択肢の表示名が不正です。')
    for preset in data.get('presets',[]):
        recommendations=preset.get('recommendations',{})
        if not isinstance(recommendations,dict)or set(recommendations)-{r[0]for r in ROWS}or any(not isinstance(v,(str,int,float,bool))for v in recommendations.values()):raise ValueError('プリセットの表示用推奨値が不正です。')
        visibility=preset.get('visibility',{})
        if not isinstance(visibility,dict)or set(visibility)-{'hide_native','hide_theme'}:raise ValueError('プリセットの表示項目が不正です。')
        for field,allowed in(('hide_native',{r[0]for r in ROWS}),('hide_theme',keys)):
            values=visibility.get(field,[])
            if not isinstance(values,list)or any(not isinstance(k,str)or k not in allowed for k in values)or len(set(values))!=len(values):raise ValueError('プリセットの表示項目が不正です。')
    return data

def settings_ui(profile,preset=None):
    ui=dict((profile or{}).get('settings_ui',{}));ui.update((preset or{}).get('visibility',{}));return ui


def load(root):
    path = location(root)
    if not path.is_file():return None
    if path.stat().st_size > 2 * 1024 * 1024:raise ValueError('テーマのManager定義（theme.json）のファイルサイズが上限を超えています。')
    return validate(json.loads(path.read_text(encoding='utf-8-sig')), describe(root)['theme'])


def compatible(root):
    profile = load(root)
    return bool(profile and profile.get('compatibility') == 'a3-ai-v1')

def sources(root):
    try:return(load(root)or{}).get('sources',{})
    except(ValueError,OSError,TypeError):return{}

def asset_source(root,key):
    try:profile=load(root)or{}
    except(ValueError,OSError,TypeError):profile={}
    identifier=key.removeprefix('theme:')
    item=next((a for a in profile.get('assets',[])if a['id']==identifier),{})
    return item.get('source',{'selection-videos':'selection'}.get(key,key))


def default_mode(root):
    try:
        profile = load(root)
        return 'A3 AI互換性確認' if profile and profile.get('compatibility') == 'a3-ai-v1' else 'テーマ素材の確認' if profile and profile.get('assets') else '素材の存在確認'
    except (ValueError, OSError, TypeError):return '素材の存在確認'


def inspect(root):
    profile = load(root)
    if not profile:return {}
    d = describe(root)
    bases = [Path(root)] + [Path(p) for p in d['additional']]
    scopes = {'theme': [location(root).parent.parent], 'noteskins': [Path(d['noteskins'])] + [p/'NoteSkins' for p in bases[1:]],
              'announcers': [p/'Announcers' for p in bases], 'stages': [p/n for p in bases for n in ('DanceStages', 'DancingStages')], 'characters': [p/'Characters' for p in bases]}
    result = {}
    for a in profile.get('assets', []):
        entries = []
        for base in scopes[a['scope']]:
            if not base.is_dir():continue
            for item in base.glob(a['path']):
                # A nested junction must not turn a relative requirement into an arbitrary read.
                if not item.resolve().is_relative_to(base.resolve()):continue
                if item.is_file() if a.get('kind') == 'file' else item.is_dir():entries.append(str(item.resolve()))
        if a['scope']=='announcers':
            from announcer_support import definition,candidates
            rules=definition(root)
            if rules and a['path'] in {v['name'] for v in rules['versions']}:
                entries=[str(p) for p in candidates(root,rules)[a['path']]]
        result['theme:'+a['id']] = dict(name=a['name'],entries=list(dict.fromkeys(entries)),paths=[str(p/a['path'])for p in scopes[a['scope']]],description=a.get('description',''),label='導入あり'if entries else'不足')
    return result
