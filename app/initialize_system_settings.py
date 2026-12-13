from games import game_path, describe
"""Install a fixed .cfg preset once; never merge into an existing theme setup."""
import argparse,hashlib,json,os
from pathlib import Path
from material_transaction import stopped

PRESET=Path(__file__).parent/'runtime/system-defaults'
THEME='DDR A3 - Advanced Iteration'

def inspect(root,preset=PRESET):
    root=Path(root).resolve();target=game_path(root, 'Save/UserPrefs')/THEME
    manifest_bytes=(Path(preset)/'manifest.json').read_bytes()
    manifest=json.loads(manifest_bytes.decode('utf-8'))
    entries=[]
    for item in manifest['files']:
        name=item['name']
        if Path(name).name!=name or not name.endswith('.cfg') or ':' in name or '/' in name or '\\' in name:raise ValueError('初期設定ファイル名が不正です。')
        data=(Path(preset)/name).read_bytes()
        if hashlib.sha256(data).hexdigest()!=item['sha256']:raise ValueError('初期設定ファイルの照合に失敗しました。')
        entries.append(name)
    existing=sorted(p.name for p in target.glob('*.cfg'))
    return dict(root=str(root),target=str(target),state='existing' if existing else 'new',files=entries,existing=existing,preset_sha256=hashlib.sha256(manifest_bytes).hexdigest(),
                label='現在の設定を保持し、未設定の項目のみ補完できます' if existing else '初期設定を配置できます')

def initialize(root,preset=PRESET):
    report=inspect(root,preset)
    
    manifest_bytes=(Path(preset)/'manifest.json').read_bytes()
    if hashlib.sha256(manifest_bytes).hexdigest()!=report['preset_sha256']:raise ValueError('初期設定の基準が変更されました。')
    payload={}
    for item in json.loads(manifest_bytes.decode('utf-8'))['files']:
        data=(Path(preset)/item['name']).read_bytes()
        if hashlib.sha256(data).hexdigest()!=item['sha256']:raise ValueError('初期設定ファイルが変更されました。')
        payload[item['name']]=data
    stopped()
    root=Path(root).resolve()
    if not (Path(describe(root)["exe"])).is_file() or not (game_path(root, 'Appearance/Themes')/THEME/'metrics.ini').is_file():raise ValueError('対象のゲーム本体とテーマを確認してください。')
    target=Path(report['target']);target.mkdir(parents=True,exist_ok=True)
    # Exclusive lock for two installers; it is not a theme configuration file.
    lock=target/'.setup-system-defaults.lock'
    handle=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    created=[]
    try:
        existing_names={p.name for p in target.glob('*.cfg')}
        for name in report['files']:
            if name in existing_names:continue
            if any(p.name not in existing_names|{n for n,_,_ in created} for p in target.glob('*.cfg')):raise FileExistsError('初期配置中に別の設定が作成されました。')
            data=payload[name];path=target/name
            with path.open('xb') as stream:stream.write(data)
            created.append((name,data,path.stat().st_ino))
    except BaseException:
        for name,data,identity in reversed(created):
            path=target/name
            if path.exists() and path.stat().st_ino==identity and path.read_bytes()==data:path.unlink()
        raise
    finally:
        os.close(handle);lock.unlink()
    return dict(report,state='installed',label='初期設定を配置しました')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description='既存の .cfg は上書きせず、不足している初期設定（.cfg）のみを補完します。')
    parser.add_argument('--root',required=True);parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    print(json.dumps(initialize(args.root) if args.apply else inspect(args.root),ensure_ascii=False,indent=2))
