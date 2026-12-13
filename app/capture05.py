"""Allowlisted CAPTURE ME phase movies and shared-clock correction."""
import json,hashlib
from pathlib import Path
DATA=Path(__file__).parent/'runtime/capture05.json'
PREFIX='DanceStages/(X) CAPTURE ME/'
def enabled(root):
 from games import describe
 d=describe(root);version=d.get('version')or''
 return d['family'] in ('stepmania','itgmania') or d['family']=='outfox' and version.startswith(('0.4.19','0.4-git','0.5.0','0.5-git'))
def config():return json.loads(DATA.read_text(encoding='utf-8'))
def entries(root,items):
 if not enabled(root):return [i for i in items if i['path']!=PREFIX+'LoaderA.lua']
 targets={e['path']for e in config()['files']}|set(config().get('legacy_files',{}))
 items=[i for i in items if i['path']not in targets]
 return items+config()['files']
def rules(root,items):
 if enabled(root):
  data=config()
  for e in data['files']:items[e['path']]=dict(path=e['path'],after=e['sha256'],before=data['loader_before'] if e['path'].endswith('.lua') else data.get('movie_before',{}).get(e['path'],[]))
 return items
def source_valid(root):
 from material_transaction import resolve
 data=config();p=resolve(root,PREFIX+'Movie1.mp4')
 loader=resolve(root,PREFIX+'LoaderA.lua');known=data['loader_before']+[e['sha256']for e in data['files']if e['path'].endswith('.lua')]
 movies={data['source_sha256']}|{e['sha256']for e in data['files']if e['path']==PREFIX+'Movie1.mp4'}
 return p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() in movies and loader.is_file() and hashlib.sha256(loader.read_bytes()).hexdigest() in known
def legacy_removals(root):
 from material_transaction import resolve
 return [path for path,hashes in config().get('legacy_files',{}).items() if resolve(root,path).is_file() and hashlib.sha256(resolve(root,path).read_bytes()).hexdigest() in hashes]
def validate_legacy_removal(root,path):
 from material_transaction import resolve
 if path not in legacy_removals(root):raise ValueError('CAPTURE MEの旧補正動画が変更されました。')
 return resolve(root,path)
