from games import game_path, describe
"""Reviewed portable preferences; leave device paths, resolution and offset alone."""
import hashlib,json,re
from pathlib import Path
from datetime import datetime
import uuid
from material_transaction import stopped,replace
from settings_catalog import EDITABLE, replace_fail,replace_noteskin,noteskins

HERE=Path(__file__).parent
REFERENCE=HERE/'runtime/preferences-reference.json'
BACKUPS=HERE/'backups/preferences'
def digest(b):return hashlib.sha256(b).hexdigest()
def plan(root,updates=None,native=False):
    path=game_path(root,'Save/Preferences.ini');original=path.read_bytes()
    text=original.decode('utf-8-sig');lines=text.splitlines(keepends=True)
    nl='\r\n' if b'\r\n' in original else '\n'
    expected=json.loads(REFERENCE.read_text(encoding='utf-8'))['values']
    if updates is not None:
        # Keep legacy Fail-only transactions available internally; A3's UI manages it itself.
        allowed={i['key'] for i in expected}|EDITABLE|{'FailType','SoundVolume','SongPreviewVolume','AttractVolume','EffectVolume'}
        if native:
            from native_settings import catalog,validate
            allowed.update(catalog(root))
            for key,value in updates.items():validate(root,key,str(value))
        if set(updates)-allowed:raise ValueError('対応していない設定項目が含まれています。')
        if 'AllowW1' in updates:raise ValueError('MARVELOUS判定はテーマ側で自動管理されます。')
        if 'Theme' in updates and updates['Theme']!='DDR A3 - Advanced Iteration':
            current_mode=re.search(r'^GimmickMode=(.*)$',text,re.M)
            if describe(root)['family']=='outfox' and (not current_mode or updates.get('GimmickMode',current_mode[1].strip())!='0'):
                raise ValueError('別のテーマへの変更は、GimmickMode（CONSTANT対応の描画）をOFFにした場合のみ可能です。')
            name=updates['Theme']
            if '/' in name or '\\' in name or name in ('.','..') or not game_path(Path(root),'Appearance/Themes/'+name+'/metrics.ini').is_file():raise ValueError('導入済みのテーマを選択してください。')
        expected=[]
        section_name=''
        for line in lines:
            m=re.match(r'^\s*\[([^]]+)\]',line)
            if m:section_name=m[1]
            m=re.match(r'^([^=;#\s][^=]*)=(.*?)(?:\r?\n)?$',line)
            if not m:continue
            global_section=section_name.startswith('Options')
            dance_override=section_name=='Game-dance' and m[1] in ('Theme','Announcer')
            modifier_override=(global_section or section_name=='Game-dance') and m[1]=='DefaultModifiers' and ('FailType' in updates or 'NoteSkin' in updates)
            if modifier_override:
                value=m[2]
                if 'FailType' in updates:value=replace_fail(value,updates['FailType'])
                if 'NoteSkin' in updates:value=replace_noteskin(value,updates['NoteSkin'],noteskins(root))
                expected.append(dict(section=section_name,key=m[1],value=value))
            elif m[1] in updates and (global_section or dance_override):
                value=str(updates[m[1]])
                if any(ch in value for ch in '\r\n\x00'):raise ValueError('設定値が不正です。')
                expected.append(dict(section=section_name,key=m[1],value=value))
        covered={i['key'] for i in expected}
        if ('FailType' in updates or 'NoteSkin' in updates) and 'DefaultModifiers' in covered:
            covered.remove('DefaultModifiers');covered.update(k for k in ('FailType','NoteSkin') if k in updates)
        if covered!=set(updates):raise ValueError('この環境の Preferences.ini には対象の設定項目がありません。')
    remaining={(i['section'],i['key']):i['value'] for i in expected}
    section='';changes=[];seen=set();out=[]
    for line in lines:
        m=re.match(r'^\s*\[([^]]+)\]',line)
        if m:section=m[1]
        m=re.match(r'^([^=;#\s][^=]*)=(.*?)(?:\r?\n)?$',line)
        key=(section,m[1].strip()) if m else None
        if key in remaining:
            if key in seen:raise ValueError(f'Preferences.ini 内で対象の設定項目が重複しています：{str(key)}')
            seen.add(key);value=remaining[key]
            if m[2]!=value:
                changes.append(dict(section=section,key=key[1],before=m[2],after=value))
                line=m[1]+'='+value+nl
        out.append(line)
    for key,value in remaining.items():
        if key not in seen:
            changes.append(dict(section=key[0],key=key[1],before=None,after=value))
            raise ValueError(f'この Preferences.ini の構成には対応していません。対象キーが見つかりません：{key[1]}')
    after=(''.join(out)).encode('utf-8')
    if original.startswith(b'\xef\xbb\xbf'):after=b'\xef\xbb\xbf'+after
    return dict(root=str(Path(root).resolve()),before_sha=digest(original),after_sha=digest(after),changes=changes,content=after.hex(),updates=updates,native=native)
def apply(reviewed,backups=BACKUPS):
    stopped();p=plan(reviewed['root'],reviewed.get('updates'),native=reviewed.get('native',False))
    if p!=reviewed:raise ValueError('確認後に Preferences.ini が変更されました。もう一度確認してください。')
    if not p['changes']:
        if 'Vsync' in (p.get('updates') or {}):
            from vsync_settings import remember_choice
            remember_choice(p['root'])
        return
    path=game_path(p['root'],'Save/Preferences.ini');old=path.read_bytes()
    if digest(old)!=p['before_sha']:raise ValueError('設定が変更されました。')
    folder=Path(backups)/(datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]);folder.mkdir(parents=True)
    (folder/'before.ini').write_bytes(old)
    (folder/'transaction.json').write_text(json.dumps(p,ensure_ascii=False),encoding='utf-8')
    try:
        replace(path,bytes.fromhex(p['content']))
        if digest(path.read_bytes())!=p['after_sha']:raise RuntimeError('適用後の照合に失敗しました。')
        if 'Vsync' in (p.get('updates') or {}):
            from vsync_settings import remember_choice
            remember_choice(p['root'])
    except Exception:
        if digest(path.read_bytes())==p['after_sha']:replace(path,old)
        raise
    (folder/'complete').write_text('applied',encoding='ascii')
def restore(root,backups=BACKUPS):
    stopped();root=Path(root).resolve();path=game_path(root, 'Save/Preferences.ini')
    for folder in sorted(Path(backups).glob('*'),reverse=True):
        if not (folder/'complete').exists() or (folder/'restored').exists():continue
        p=json.loads((folder/'transaction.json').read_text(encoding='utf-8'))
        if p['root']!=str(root):continue
        old=(folder/'before.ini').read_bytes()
        if digest(old)!=p['before_sha'] or digest(path.read_bytes())!=p['after_sha']:raise ValueError('適用後に設定が変わっているため、上書き復元を中止しました。')
        replace(path,old);(folder/'restored').write_text('restored',encoding='ascii');return
    raise ValueError('この環境の復元用バックアップがありません。')

def build_page(app,page):
    from preferences_ui import PreferencePage
    app.preferences=PreferencePage(app,page)
