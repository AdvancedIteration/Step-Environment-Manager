"""Shared, read-only engine discovery and persistent target registry."""
from pathlib import Path
import configparser
import ctypes
from ctypes import wintypes as w
import json
import os
import uuid

HERE=Path(__file__).resolve().parent
REGISTRY=HERE/'games.json'
EXECUTABLES={'outfox':'OutFox.exe','itgmania':'ITGmania.exe','stepmania':'StepMania.exe'}

def read_version(exe):
    try:
        dll=ctypes.WinDLL('version');dll.GetFileVersionInfoSizeW.argtypes=[w.LPCWSTR,ctypes.POINTER(w.DWORD)]
        dll.GetFileVersionInfoW.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD,ctypes.c_void_p]
        dll.VerQueryValueW.argtypes=[ctypes.c_void_p,w.LPCWSTR,ctypes.POINTER(ctypes.c_void_p),ctypes.POINTER(w.UINT)]
        size=dll.GetFileVersionInfoSizeW(str(exe),None)
        if not size:return None
        buf=ctypes.create_string_buffer(size);dll.GetFileVersionInfoW(str(exe),0,size,buf)
        pointer=ctypes.c_void_p();length=w.UINT()
        if not dll.VerQueryValueW(buf,'\\',ctypes.byref(pointer),ctypes.byref(length)):return None
        data=ctypes.cast(pointer,ctypes.POINTER(w.DWORD))
        return f'{data[4]>>16}.{data[4]&65535}.{data[5]>>16}'
    except (OSError,AttributeError):return None

def ini(path):
    result=configparser.RawConfigParser(strict=False);result.optionxform=str
    if Path(path).is_file():result.read(path,encoding='utf-8-sig')
    return result

def locate(value):
    value=Path(value).resolve()
    if value.is_file() and value.suffix.lower()=='.exe':
        exe=value;root=value.parent.parent if value.parent.name.lower()=='program' else value.parent
    else:
        root=value
        choices=[p for folder in (root/'Program',root) for name in EXECUTABLES.values() for p in [folder/name] if p.is_file()]
        if len(choices)!=1:raise ValueError('対応するゲームの実行ファイル（.exe）を1つ指定してください。')
        exe=choices[0]
    family=next((k for k,v in EXECUTABLES.items() if v.lower()==exe.name.lower()),None)
    if not family:raise ValueError('非対応の実行ファイルです。OutFox / ITGMania / StepMania の .exe を指定してください。')
    return root,exe,family

def registry(path=REGISTRY):
    try:
        data=json.loads(Path(path).read_text(encoding='utf-8-sig'))
        if data.get('schema_version')!=1:raise ValueError('ゲーム登録データの形式が正しくありません。')
        return data
    except FileNotFoundError:return {'schema_version':1,'selected':None,'games':[],'sync_groups':[]}

def save_registry(data,path=REGISTRY):
    from material_transaction import replace
    replace(Path(path),(json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))

def describe(value,save_override=None):
    root,exe,family=locate(value)
    saved=next((g for g in registry()['games'] if Path(g['exe']).resolve()==exe.resolve()),{})
    explicit=save_override or saved.get('save_override')
    portable=any((folder/n).exists() for folder in (root,root/'Program') for n in ('Portable.ini','portable.ini'))
    roaming=Path(os.environ.get('APPDATA',str(root)))
    names={'outfox':('Project OutFox','OutFox'),'itgmania':('ITGmania',),'stepmania':('StepMania 5.1','StepMania 5')}[family]
    candidates=[p for p in [root/'Save',*[roaming/n/'Save' for n in names]] if (p/'Preferences.ini').is_file()]
    if explicit:save=Path(explicit).resolve()
    elif portable or (root/'Save/Preferences.ini').is_file():save=(root/'Save').resolve()
    elif len(candidates)==1:save=candidates[0].resolve()
    elif len(candidates)>1:raise ValueError('Saveフォルダを特定できません。対象ゲームの詳細画面からSaveフォルダを指定してください。')
    else:save=(root/'Save').resolve()
    pref=ini(save/'Preferences.ini')
    options={k:v for s in pref.sections() if s.startswith('Options') for k,v in pref.items(s)}
    if pref.has_section('Game-dance'):options.update(dict(pref.items('Game-dance')))
    additional=[]
    for key in ('AdditionalFolders','AdditionalFoldersReadOnly','AdditionalFoldersWritable'):
        for part in options.get(key,'').split(','):
            if part.strip():additional.append((root/part.strip()).resolve())
    additional=list(dict.fromkeys(additional))
    def base(kind):
        dirs=[root/'Appearance'/kind,root/kind] if family=='outfox' else [root/kind,root/'Appearance'/kind]
        dirs += [p/kind for p in additional]
        return next((p.resolve() for p in dirs if p.is_dir()),dirs[0].resolve())
    version=read_version(exe)
    # Some SM 5.1 builds retain a 5.0 PE product version. Read the engine's own
    # startup banner as a display version, keeping the PE version for patch gates.
    display_version=version
    if family=='stepmania':
        try:
            import re
            with (root/'Logs/log.txt').open(encoding='utf-8-sig',errors='replace') as f:line=f.readline()
            found=re.search(r'StepMania\s*(5\.1[^\s]*)',line)
            if found:display_version=found[1]
        except OSError:pass
    title={'outfox':'OutFox','itgmania':'ITGMania','stepmania':'StepMania'}[family]
    return {'root':str(root),'exe':str(exe),'family':family,'version':version,
            'label':title+' '+(display_version or root.name),'save':str(save),'themes':str(base('Themes')),
            'noteskins':str(base('NoteSkins')),'options':options,'additional':list(map(str,additional)),
            'theme':options.get('Theme','DDR A3 - Advanced Iteration'),'portable':portable}

def game_path(root,relative):
    """Map the old OutFox virtual layout onto the selected engine's actual folders."""
    root=Path(root).resolve();relative=str(relative).replace('\\','/')
    try:d=describe(root)
    except ValueError:return root/relative
    for prefix,key in [('Save','save'),('Appearance/Themes','themes'),('Appearance/NoteSkins','noteskins')]:
        if relative==prefix or relative.startswith(prefix+'/'):
            tail=relative[len(prefix):].lstrip('/');candidate=Path(d[key])/tail
            if prefix=='Appearance/Themes' and tail and not candidate.exists():
                for add in d['additional']:
                    other=Path(add)/'Themes'/tail
                    if other.exists():return other.resolve()
            return candidate
    return root/relative

def mounts(root,kind):
    d=describe(root);paths=[Path(d['root'])/kind]+[Path(p)/kind for p in d['additional']]
    key={'Songs':'AdditionalSongFolders','Courses':'AdditionalCourseFolders'}.get(kind)
    if key:
        for setting in (key,key+'ReadOnly',key+'Writable'):
            paths += [(Path(d['root'])/p.strip()) for p in d['options'].get(setting,'').split(',') if p.strip()]
    return list(dict.fromkeys(p.resolve() for p in paths if p.is_dir()))

def song_mounts(root,additional=None):
    """Physical roots keyed by their engine-visible virtual Songs mount."""
    d=describe(root);root=Path(root)
    main=[root/'Songs',*[(Path(p)/'Songs') for p in d['additional']]]
    # ITGmania mounts both split preferences at /Songs (not /AdditionalSongs).
    for key in ('AdditionalSongFoldersReadOnly','AdditionalSongFoldersWritable'):
        main += [root/p.strip() for p in d['options'].get(key,'').split(',') if p.strip()]
    configured=[root/additional] if additional is not None else [root/p.strip() for p in d['options'].get('AdditionalSongFolders','').split(',') if p.strip()]
    result={}
    for label,paths in [('Songs',main),('AdditionalSongs',configured)]:
        for i,path in enumerate(dict.fromkeys(p.resolve() for p in paths)):
            result[label+('#'+str(i+1) if i else '')]=path
    return result

def register(value,save_override=None,path=REGISTRY):
    d=describe(value,save_override);data=registry(path)
    if 'legacy_sync_roots' not in data:
        try:
            old=json.loads((HERE/'ui-launch-settings.json').read_text(encoding='utf-8'));data['legacy_sync_roots']=[str(Path(old[k]).resolve()) for k in ('root04','root05')]
        except (OSError,ValueError,KeyError):data['legacy_sync_roots']=[]
    old=next((g for g in data['games'] if Path(g['exe']).resolve()==Path(d['exe']).resolve()),None)
    if old:old.update(d)
    else:old=dict(d,id=uuid.uuid4().hex);data['games'].append(old)
    if save_override:old['save_override']=str(Path(save_override).resolve())
    data['selected']=old['id'];save_registry(data,path);return old

def related(root):
    wanted=set(mounts(root,'Songs')+mounts(root,'Courses'));result=[Path(root).resolve()]
    candidates=[Path(g['root']) for g in registry()['games']]+list(Path(root).resolve().parent.glob('*'))
    for p in candidates:
        try:
            if wanted.intersection(mounts(p,'Songs')+mounts(p,'Courses')):result.append(p.resolve())
        except (OSError,ValueError):continue
    return list(dict.fromkeys(result))

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--describe',required=True);args=p.parse_args()
    # This stdout is a machine protocol consumed by Windows PowerShell 5.1.
    # Its native-command decoder may still use CP932 despite Python -X utf8.
    # ASCII JSON keeps paths and device names lossless under either decoder;
    # ConvertFrom-Json restores the escaped Unicode without changing settings.
    print(json.dumps(describe(args.describe),ensure_ascii=True))
