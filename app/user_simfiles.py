"""User simfile sources, repeat-free sampling and owned temporary installations."""
from pathlib import Path
from urllib.parse import urlparse,parse_qs,urljoin
import copy,hashlib,json,random,re,time,shutil
from games import HERE
from ziv_client import BASE,Links,Client
from update_metadata import Rows,age_interval

FEED=BASE+'/v5.2/simfiles.php?category=latest-user'
LEDGER=HERE/'user-simfile-installs.json'
DEFAULT={'categories':[],'users':[],'favorites_only':False,'all_pack_songs':False,'random_count':0,'days':0,'group':'User Simfiles'}

def settings(data):return dict(DEFAULT,**data.get('user',{}))

def validate(config):
    from song_sources import valid_name
    valid_name(config['group'])
    for name in ('categories','users'):
        if not isinstance(config[name],list)or any(type(i)is not int or i<=0 for i in config[name]):raise ValueError('お気に入りIDは正の整数で指定してください。')
    for name in ('random_count','days'):
        if type(config[name])is not int or not 0<=config[name]<=10000:raise ValueError('曲数・日数は0～10000で指定してください。')
    if config['favorites_only']and not(config['categories']or config['users']):raise ValueError('お気に入りのカテゴリまたはユーザーを指定してください。')
    if config['all_pack_songs']and not config['categories']:raise ValueError('カテゴリ全曲の取得にはカテゴリIDを指定してください。')
    return config

def ids(value,parameter):
    result=[]
    for token in re.split(r'[\s,;]+',value.strip()):
        if not token:continue
        if token.isdecimal():identifier=int(token)
        else:
            parsed=urlparse(token)
            if parsed.hostname not in ('zenius-i-vanisher.com','www.zenius-i-vanisher.com'):raise ValueError('ZIvのURLまたはIDを指定してください。')
            try:identifier=int(parse_qs(parsed.query)[parameter][0])
            except (ValueError,KeyError,IndexError):raise ValueError('URL内のIDを読み取れません。')
        if identifier<=0:raise ValueError('IDは正の整数で指定してください。')
        if identifier not in result:result.append(identifier)
    return result

def parse_feed(text,now=None):
    now=time.time()if now is None else now;parser=Rows();parser.feed(text);out={}
    for cells in parser.rows:
        if len(cells)<3:continue
        song=category=None
        for href in cells[0]['links']:
            q=parse_qs(urlparse(href).query)
            if q.get('simfileid',[''])[0].isdecimal():song=int(q['simfileid'][0])
        for href in cells[1]['links']:
            q=parse_qs(urlparse(href).query)
            if q.get('categoryid',[''])[0].isdecimal():category=int(q['categoryid'][0])
        if song and category:out[song]=dict(id=song,category=category,title=cells[0]['text'],pack=cells[1]['text'],url=BASE+'/v5.2/viewsimfile.php?simfileid='+str(song),interval=age_interval(cells[-1]['text'],now))
    if not out:raise ValueError('ユーザー譜面の最新更新一覧を解析できません。')
    return list(out.values())

def updated_by(text):
    """Never mistake an arbitrary profile/comment link for the file's author."""
    parser=Rows();parser.feed(text)
    for cells in parser.rows:
        if len(cells)>1 and cells[0]['text'].casefold()=='last updated by':
            for href in cells[1]['links']:
                value=parse_qs(urlparse(href).query).get('userid',[''])[0]
                if value.isdecimal():return {'id':int(value),'name':cells[1]['text']}
    return None

def catalog(config,client):
    validate(config);path,_=client.fetch(FEED);rows=parse_feed(path.read_text(encoding='utf-8'))
    if config['all_pack_songs']:
        rows=[]
        for identifier in config['categories']:
            pack=client.category(identifier)
            rows.extend(dict(r,category=identifier,pack=pack['title'])for r in pack['songs'])
    out=[]
    for row in rows:
        client.check();favorite=row['category']in config['categories']
        if config['favorites_only']and not favorite:
            if not config['users']:continue
            url=BASE+'/v5.2/viewsimfile.php?simfileid='+str(row['id']);path,_=client.fetch(url)
            user=updated_by(path.read_text(encoding='utf-8'));row['updated_by']=user
            if not user or user['id']not in config['users']:continue
        out.append(dict(row,group=config['group'],source_kind='user',retention_days=config['days']))
    return list({r['id']:r for r in out}.values())

def scope(config):
    # Sampling affects selection only, never hides already installed updates.
    config={k:v for k,v in config.items()if k!='random_count'}
    return [{'id':'user-'+hashlib.sha256(json.dumps(config,sort_keys=True).encode()).hexdigest()[:20],'group':config['group'],'enabled':True}]

def scan(root,config,client=None):
    import song_updates as updates
    client=client or Client();known=updates.history();out=[];installed=ledger()
    for row in catalog(config,client):
        # User charts only reuse explicit/installed correspondences. A matching
        # official title must never silently become a user-file overwrite target.
        row.update(updates.resolve_mapping(root,row,{},known))
        row.update(status='既存曲'if row['folder']else'未導入・対応先を確認',selected=False)
        decorate(row,installed)
        out.append(row)
    return out

def sample_indices(rows,count,rng=None):
    if not count:return set()
    candidates=[i for i,row in enumerate(rows)if not row.get('folder')]
    return set((rng or random.SystemRandom()).sample(candidates,min(count,len(candidates))))

def metadata_client(config,cancel):
    from update_metadata import MetadataClient
    identifier=scope(config)[0]['id']
    class UserMetadata(MetadataClient):
        user_sources=True
        def __init__(self):super().__init__(cancel);self.html=Client(cancel=cancel)
        def latest(self):
            path,_=self.html.fetch(FEED);now=time.time()
            return dict(observed=now,rows=[dict(r,category=identifier)for r in parse_feed(path.read_text(encoding='utf-8'),now)])
        def category(self,category):return {'title':'User Simfiles','songs':catalog(config,self.html)}
    return UserMetadata()

def ledger():
    try:return json.loads(LEDGER.read_text(encoding='utf-8'))
    except FileNotFoundError:return {'schema_version':1,'installs':{}}

def decorate(row,data=None):
    data=data if data is not None else ledger();record=data['installs'].get(str(Path(row['folder']).resolve()).casefold())if row.get('folder')else None
    if record:
        expires=record.get('expires');row['retention_until']=expires
        row['status']+=' ／ 保管期限：'+time.strftime('%Y-%m-%d',time.localtime(expires))if expires else' ／ 永続保管'
    elif not row.get('folder')and row.get('retention_days'):
        row['status']+=' ／ '+str(row['retention_days'])+'日保管'

def installation_record(previous,song,root,now):
    """Only own newly installed folders; updates never extend the expiry date."""
    key=str(Path(song['folder']).resolve()).casefold();old=previous['installs'].get(key)
    if old and old.get('purged'):old=None
    if song.get('source_kind')!='user'or(song.get('existed')and not old):return
    record=copy.deepcopy(old)if old else dict(root=str(Path(root).resolve()),folder=song['folder'],id=song['id'],installed=now,expires=now+song.get('retention_days',0)*86400 if song.get('retention_days')else None)
    if old and old.get('backup'):raise ValueError('退避中の曲は先に復元してください。')
    record['files']={name:value['installed']for name,value in song['files'].items()}
    previous['installs'][key]=record

def course_guard(root,folder):
    from course_references import course_paths,TAG,key
    from library_backend import decode
    from song_updates import metadata
    names={key(folder.name),key(folder.parent.name+'/'+folder.name),key(metadata(folder).get('TITLE',''))}
    for path in course_paths(root):
        for match in TAG.finditer(decode(path.read_bytes())[0]):
            value=key(match[1])
            if value in names or value in ('*','random')or value==key(folder.parent.name)+'/*':return True
    return False

def maintain(now=None):
    """Stopped games only. Quarantine first; remove owned unmodified backups at 30d."""
    from material_transaction import stopped,replace
    from library_backend import snapshot_folder,validate_song,plan_quarantine,apply,BACKUPS
    from group_layout import related_roots
    now=time.time()if now is None else now;data=ledger();results=[]
    if not any(r.get('expires')and r['expires']<=now for r in data['installs'].values()):return results
    stopped()
    def save():replace(LEDGER,json.dumps(data,ensure_ascii=False,indent=2).encode('utf-8'))
    for record in data['installs'].values():
        if not record.get('expires')or record['expires']>now:continue
        folder=Path(record['folder']);root=record['root']
        if record.get('backup'):
            backup=Path(record['backup'])
            if (backup/'restored').exists():record['expires']=None;record.pop('backup',None);save();continue
            if now-record['retired']<30*86400 or record.get('purged'):continue
            # Resolve and validate the exact owned immediate child before deletion.
            actual=backup.resolve();base=BACKUPS.resolve()
            if actual.parent!=base or backup.is_symlink()or backup.is_junction():continue
            expected={'plan.json','complete','song-0'}
            if not actual.is_dir()or{p.name for p in actual.iterdir()}!=expected:continue
            plan=json.loads((actual/'plan.json').read_text(encoding='utf-8'))
            if len(plan.get('moves',[]))!=1 or Path(plan['moves'][0]['source']).resolve()!=folder.resolve()or snapshot_folder(actual/'song-0')!=record['files']:continue
            if any(p.is_symlink()or p.is_junction()for p in actual.rglob('*')):continue
            shutil.rmtree(actual);record['purged']=now;results.append(('deleted',str(folder)));save();continue
        try:
            validate_song(root,folder)
            if any(p.is_symlink()or p.is_junction()for p in [folder,*folder.rglob('*')]):raise ValueError('linked files')
            if snapshot_folder(folder)!=record['files']:raise ValueError('手動編集あり')
            if any(course_guard(engine,folder)for engine in related_roots(root)):raise ValueError('コース参照あり')
            backup=apply(plan_quarantine(root,[{'Dir':str(folder)}]))
            record.update(backup=backup,retired=now);results.append(('retired',str(folder)));save()
        except (OSError,ValueError)as error:results.append(('kept',str(folder)+' / '+str(error)))
    return results
