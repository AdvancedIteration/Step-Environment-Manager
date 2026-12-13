"""Metadata-only ZIv checks. Only HTML GETs and file HEADs are permitted here."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.parse import urljoin,urlparse,parse_qs
from email.utils import parsedate_to_datetime
from datetime import datetime,timezone
import json,re,time,threading,hashlib,uuid
from games import HERE
from operation_lock import exclusive

STATE=HERE/'song-update-checks.json'
SETTINGS=HERE/'song-update-check-settings.json'
_lock=threading.RLock();_network=threading.Lock();_next=0.
BASE='https://zenius-i-vanisher.com/v5.2/'

def read(path,default):
    try:return json.loads(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError:return default

def write(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');tmp.replace(path)
    finally:tmp.unlink(missing_ok=True)

def automatic():
    try:return read(SETTINGS,{}).get('startup',False)is True
    except(ValueError,OSError,AttributeError):return False
def set_automatic(value):
    from material_transaction import replace
    replace(SETTINGS,(json.dumps(dict(schema_version=1,startup=bool(value)))+'\n').encode())

def entry_key(row):return str(row['id'])+'|'+str(Path(row['folder']).resolve()).casefold()if row.get('folder')else str(row['id'])+'|uninstalled'
@exclusive('UpdateMetadata')
def remember(row,snapshot,pass_key=None,pass_started=None):
    with _lock:
        data=read(STATE,dict(schema_version=1,observations={},dismissed={}))
        data.setdefault('observations',{})[entry_key(row)]=snapshot
        scope=data.get('scopes',{}).get(pass_key)
        if scope and scope.get('started')==pass_started:
            scope.setdefault('completed',{})[entry_key(row)]=True
        write(STATE,data)
@exclusive('UpdateMetadata')
def dismiss(rows):
    with _lock:
        data=read(STATE,dict(schema_version=1,observations={},dismissed={}))
        for row in rows:
            if row.get('update_snapshot'):data.setdefault('dismissed',{})[entry_key(row)]=signature(row['update_snapshot'])
        write(STATE,data)

def epoch(value):
    if not value:return None
    try:return parsedate_to_datetime(value).timestamp()
    except(ValueError,TypeError,OverflowError):pass
    for fmt in('%Y-%m-%d %I:%M%p','%Y-%m-%d %H:%M:%S','%Y-%m-%d %H:%M','%Y-%m-%d'):
        try:return datetime.strptime(value.strip(),fmt).replace(tzinfo=timezone.utc).timestamp()
        except ValueError:pass
    return None

def age_interval(text,now):
    m=re.search(r'(\d+(?:\.\d+)?)\s*(second|minute|hour|day|week|month|year)s?\s+ago',text,re.I)
    if not m:return None
    number=float(m[1]);unit={'second':1,'minute':60,'hour':3600,'day':86400,'week':604800,'month':31*86400,'year':366*86400}[m[2].lower()]
    # Covers both rounding and truncation, including fractional month/year labels.
    precision=10**(-len(m[1].split('.')[1]))if'.'in m[1]else 1
    return now-(number+precision)*unit,now-max(0,number-precision)*unit

class Rows(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.rows=[];self.row=None;self.cell=None
    def handle_starttag(self,tag,attrs):
        if tag=='tr':self.row=[]
        elif tag in('td','th')and self.row is not None:self.cell=dict(text='',links=[])
        elif tag=='a'and self.cell is not None:
            href=dict(attrs).get('href')
            if href:self.cell['links'].append(href)
    def handle_data(self,data):
        if self.cell is not None:self.cell['text']+=data
    def handle_endtag(self,tag):
        if tag in('td','th')and self.cell is not None:
            self.cell['text']=' '.join(self.cell['text'].split());self.row.append(self.cell);self.cell=None
        elif tag=='tr'and self.row is not None:self.rows.append(self.row);self.row=None

def parse_page(text,url,now=None):
    now=time.time()if now is None else now;p=Rows();p.feed(text);files=[];activity='';section=''
    kinds={'SM','SSC','DWI','OGG','MP3','WAV','FLAC','BANNER','JACKET','BACKGROUND','CDTITLE','AVI','MP4','MPG','WEBM','LUA'}
    for row in p.rows:
        if not row:continue
        label=row[0]['text'];upper=label.upper()
        if len(row)==1 and 'Simfile'in label:section=label
        if label.casefold()in('last activity','last update','last updated')and len(row)>1:
            match=re.search(r'\((\d{4}-\d\d-\d\d[^)]*)\)',row[1]['text']);activity=match[1]if match else row[1]['text']
        if section=='Simfile File Download'and upper in kinds and len(row)>1 and row[1]['links']:
            cell=row[1];size=re.search(r'\(([\d.,]+\s*[KMGT]?i?B)\)',cell['text'],re.I)
            files.append(dict(kind=upper,url=urljoin(url,cell['links'][0]),size=size[1]if size else'',age=cell['text'],interval=age_interval(cell['text'],now)))
    if not files:raise ValueError('配布ファイルの更新情報を解析できませんでした。')
    return dict(activity=activity,files=files,observed=now)

def parse_latest(text,now):
    p=Rows();p.feed(text);result=[]
    for row in p.rows:
        if len(row)<3:continue
        ids=[];categories=[]
        for cell in row[:2]:
            for link in cell['links']:
                url=urlparse(link);q=parse_qs(url.query)
                if url.path.endswith('viewsimfile.php')and q.get('simfileid',[''])[0].isdecimal():ids.append(int(q['simfileid'][0]))
                if url.path.endswith('viewsimfilecategory.php')and q.get('categoryid',[''])[0].isdecimal():categories.append(int(q['categoryid'][0]))
        if ids and categories:
            interval=age_interval(row[-1]['text'],now)
            result.append(dict(id=ids[0],category=categories[0],interval=interval))
    if not result:raise ValueError('最新の更新一覧を解析できませんでした。')
    return dict(observed=now,rows=result)

class MetadataClient:
    def __init__(self,cancel=None,opener=urlopen):self.cancel=cancel or threading.Event();self.opener=opener;self.force=False
    def check(self):
        if self.cancel.is_set():raise InterruptedError('更新確認を取り消しました。')
    def request(self,url,method):
        global _next
        self.check();p=urlparse(url)
        if p.scheme not in('https','http')or p.hostname not in('zenius-i-vanisher.com','www.zenius-i-vanisher.com'):raise ValueError('配布元URLを確認してください。')
        if method=='GET'and not(p.path in('/v5.2/viewsimfile.php','/v5.2/viewsimfilecategory.php','/v5.2/simfiles.php')):raise ValueError('更新情報の確認処理ではファイル本体のダウンロードは行えません。')
        with _network:
            while time.monotonic()<_next:
                if self.cancel.wait(min(.1,_next-time.monotonic())):self.check()
            self.check();_next=time.monotonic()+.5
            response=self.opener(Request(url,method=method,headers={'User-Agent':'Step-Environment-Manager/3 metadata-check','Accept-Encoding':'identity'}),timeout=15)
            with response as r:
                final=urlparse(r.geturl())
                if final.hostname not in('zenius-i-vanisher.com','www.zenius-i-vanisher.com')or method=='GET'and final.path not in('/v5.2/viewsimfile.php','/v5.2/viewsimfilecategory.php','/v5.2/simfiles.php'):raise ValueError('配布元URLのリダイレクト先を確認してください。')
                headers={k.lower():v for k,v in r.headers.items()}
                if method=='HEAD':self.check();return headers,None
                data=bytearray()
                while True:
                    self.check();block=r.read(65536)
                    if not block:break
                    data.extend(block)
                    if len(data)>4*1024*1024:raise ValueError('ページの情報量が上限を超えています。')
                return headers,data.decode('utf-8',errors='replace')
    def category(self,identifier):
        from ziv_client import parse_category
        url=BASE+'viewsimfilecategory.php?categoryid='+str(int(identifier));_,text=self.request(url,'GET');return parse_category(text,url)
    def latest(self):
        headers,text=self.request(BASE+'simfiles.php?category=latest-official','GET');return parse_latest(text,epoch(headers.get('date'))or time.time())
    def detail(self,identifier):
        url=BASE+'viewsimfile.php?simfileid='+str(int(identifier));headers,text=self.request(url,'GET');return parse_page(text,url,epoch(headers.get('date'))or time.time())
    def snapshot(self,page,previous=None):
        result=json.loads(json.dumps(page));old={f['url']:f for f in(previous or{}).get('files',[])}
        for f in result['files']:
            self.check();prior=old.get(f['url']);interval=f.get('interval')
            # Old files with unchanged page metadata can reuse a known exact stamp.
            reuse=not self.force and prior and prior.get('head')and not prior.get('error')and 0<=page['observed']-prior.get('head_checked',0)<86400 and previous.get('activity')==page['activity']and prior.get('size')==f['size']and interval and interval[1]<page['observed']-30*86400
            if reuse:f['head']=prior['head'];f['head_checked']=prior['head_checked'];continue
            try:
                headers,_=self.request(f['url'],'HEAD')
                f['head']={k:headers[k]for k in('last-modified','etag','content-length')if headers.get(k)}
                f['head_checked']=page['observed']
                if not f['head']:f['error']='更新日時・識別情報なし'
            except InterruptedError:raise
            except Exception as e:f['head']={};f['error']=str(e)
        self.check();return result

def signature(snapshot):
    data=[(f['kind'],f['url'],f.get('size',''),f.get('head',{}))for f in snapshot['files']]
    return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()

def page_signature(s):return (epoch(s.get('activity')),sorted((f['kind'],f['url'],f.get('size',''))for f in s['files']))
def remote_stamp(snapshot):
    stamps=[epoch(f.get('head',{}).get('last-modified'))for f in snapshot['files']];stamps=[s for s in stamps if s is not None]
    return datetime.fromtimestamp(max(stamps),timezone.utc).strftime('%Y-%m-%d %H:%M UTC')if stamps else snapshot.get('activity','')

def classify(row,snapshot,applied=None,dismissed=None):
    now=snapshot['observed'];recent=False;newer=False;errors=False
    folder=Path(row['folder']).resolve()if row.get('folder')else None
    for f in snapshot['files']:
        stamp=epoch(f.get('head',{}).get('last-modified'));interval=f.get('interval');errors|=bool(f.get('error'))
        if stamp is not None:recent|=now-30*86400<=stamp<=now+300
        elif interval and not f.get('error'):recent|=interval[1]>=now-30*86400
        if folder and stamp is not None:
            name=__import__('urllib.parse',fromlist=['unquote']).unquote(Path(urlparse(f['url']).path).name)
            local=folder/name
            if not local.exists()or local.is_file()and stamp>local.stat().st_mtime+2:newer=True
    baseline='前回適用時'if applied else'初回・ローカル日時と直近30日'
    category='unmatched';reason='内容未照合'
    if not folder:
        category='new'if recent else'pending'if errors else'unmatched';reason='直近30日以内の配布ファイル更新'if recent else'更新日時を判定できません'if errors else'最近の更新なし・未導入'
    elif applied:
        old={f['url']:f for f in applied['files']};current={f['url']:f for f in snapshot['files']}
        changed=set(old)!=set(current)or any(old[url].get('head')and current[url].get('head')and not old[url].get('error')and not current[url].get('error')and old[url]['head']!=current[url]['head']for url in set(old)&set(current))
        if changed or signature(applied)!=signature(snapshot)and not errors:category='candidate';reason='ファイル更新候補'
        elif page_signature(applied)!=page_signature(snapshot):category='candidate';reason='更新の可能性あり（ページ情報の変更）'
        elif errors:category='pending';reason='更新日時を判定できません'
        else:category='none';reason='前回適用時から更新情報に変化なし'
    elif newer or recent:category='candidate';reason='配布元が新しい、または直近30日の更新'
    elif errors:category='pending';reason='更新日時を判定できません'
    if category!='none'and dismissed==signature(snapshot):category='skipped';reason='スキップ'
    return dict(update_kind=category,update_reason=reason,update_basis=baseline,update_remote=remote_stamp(snapshot),update_snapshot=snapshot)

def check_rows(rows,client,progress=lambda *a:None,cached=None,pass_key=None,pass_started=None):
    from song_updates import history
    data=read(STATE,{});seen={};result=[]
    rows=list({(str(r['id']),str(Path(r['folder']).resolve()).casefold()if r.get('folder')else r['group']):r for r in rows}.values())
    for n,row in enumerate(sorted(rows,key=lambda r:not bool(r.get('folder')))):
        client.check();key=str(row['id']);copy=dict(row)
        copy['_metadata_network']=key not in seen and not(cached or{}).get(entry_key(row))
        try:
            if len(row.get('candidates',[]))>1 and not row.get('folder'):raise ValueError('対応先フォルダの候補が複数あります。対応付けを行ってから再確認してください。')
            if key not in seen:
                prior=(cached or{}).get(entry_key(row))
                if prior:seen[key]=prior
                else:
                    page=client.detail(row['id']);prior=next((v for k,v in data.get('observations',{}).items()if k.startswith(key+'|')),None)
                    seen[key]=client.snapshot(page,prior)
            snap=seen[key];old=history()['songs'].get(key,{})
            applied=old.get('metadata_locations',{}).get(str(Path(row['folder']).resolve()).casefold())if row.get('folder')else None
            client.check();copy.update(classify(row,snap,applied,read(STATE,{}).get('dismissed',{}).get(entry_key(row))));remember(row,snap,pass_key,pass_started)
        except InterruptedError:raise
        except Exception as e:copy.update(update_kind='pending',update_reason='更新日時を判定できません',update_basis=str(e),update_remote='')
        result.append(copy);progress(n+1,len(rows),copy)
    return result

@exclusive('UpdateMetadata')
def save_scope(key,scope):
    with _lock:
        data=read(STATE,dict(schema_version=1,observations={},dismissed={}));data.setdefault('scopes',{})[key]=scope;write(STATE,data)

def refresh(root,categories,client,progress=lambda *a:None,full=False,phase=lambda text:None):
    from song_updates import scan,local_index,local_lookup,history,norm,resolve_mapping
    from games import mounts
    key=scope_key(root,categories)
    state=read(STATE,{});scope=state.get('scopes',{}).get(key,{});now=time.time();feed=None
    phase('最新更新一覧を確認中…')
    try:feed=client.latest()
    except InterruptedError:raise
    except Exception:pass
    resuming=not full and bool(scope.get('started'))
    if not resuming:scope['completed']={}
    last=scope.get('last',0);covered=bool(feed and last and all(r['interval']for r in feed['rows'])and min(r['interval'][1]for r in feed['rows'])<last)
    initial=full or bool(scope.get('started')and scope.get('mode')!='incremental')or not last or not covered
    resume=False
    if initial:
        resume=not full and scope.get('started')and scope.get('catalog')
        phase('全曲確認を再開します。'if resume else'全曲の更新情報を確認します。')
        rows=scope['catalog']if resume else scan(root,categories,client)
        if resume and feed:
            known_ids={r['id']for r in rows};new_categories={r['category']for r in feed['rows']if r['id']not in known_ids}
            selected=[c for c in categories if c['id']in new_categories]
            if getattr(client,'user_sources',False)and new_categories:selected=categories
            if selected:rows=scan(root,selected,client)if getattr(client,'user_sources',False)else[r for r in rows if r['category']not in new_categories]+scan(root,selected,client)
        started=scope['started']if resume else now
        scope.update(started=started,catalog=rows,mode='full')
    else:
        phase('最新更新一覧から差分を確認します。');started=scope.get('started')or now;rows=scope['catalog'];scope.update(started=started,mode='incremental')
        changed_categories={r['category']for r in feed['rows']if r['interval'][1]>=last-3600}
        selected=[c for c in categories if c['id']in changed_categories]
        if selected:
            renewed=scan(root,selected,client);rows=renewed if getattr(client,'user_sources',False)else[r for r in rows if r['category']not in changed_categories]+renewed
        scope['catalog']=rows
    # Resolve installed/uninstalled transitions even when the catalog is reused.
    local=local_lookup(local_index(root));known=history();bases=mounts(root,'Songs')
    rows=list({(r['id'],r['group']):dict(r)for r in rows}.values())
    for row in rows:
        row.update(resolve_mapping(root,row,{}if row.get('source_kind')=='user'else local,known))
    client.check();scope['catalog']=rows;save_scope(key,scope)
    changed={r['id']for r in(feed or{}).get('rows',[])if not r['interval']or r['interval'][1]>=(scope.get('started',now)if initial else last)-3600}
    observations=read(STATE,{}).get('observations',{});cached={}
    for row in rows:
        prior=observations.get(entry_key(row))
        completed_in_pass=entry_key(row) in scope['completed'] if 'completed' in scope else bool(scope.get('started') and prior and prior.get('observed',0)>=scope['started'])
        if prior and not any(f.get('error')for f in prior['files'])and (resuming and completed_in_pass or (not initial and row['id']not in changed)):
            cached[entry_key(row)]=dict(prior,observed=now)
    ordered=sorted(rows,key=lambda r:(r['id']not in changed,not bool(r.get('folder'))))
    completed_rows={(entry_key(r),r['group']) for r in rows if entry_key(r) in cached}
    if resuming:phase('確認済み '+str(len(completed_rows))+' / '+str(len(rows))+' 曲の続きから再開します。')
    remaining={str(r['id'])for r in rows if entry_key(r)not in cached};began=time.monotonic();samples=[0]
    def report(done,total,row):
        if row.get('_metadata_network'):remaining.discard(str(row['id']));samples[0]+=1
        row['_eta_seconds']=(time.monotonic()-began)/samples[0]*len(remaining)if samples[0]>=2 else None
        completed_rows.add((entry_key(row),row['group']))
        progress(min(total,len(completed_rows)),total,row)
    result=check_rows(ordered,client,report,cached,pass_key=key,pass_started=scope['started'])
    client.check()
    scope['completed']=read(STATE,{}).get('scopes',{}).get(key,{}).get('completed',{})
    if all(r['update_kind']!='pending'for r in result):scope.update(last=started,started=0)
    save_scope(key,scope);return result

def scope_key(root,categories):return hashlib.sha256(json.dumps([str(Path(root).resolve()).casefold(),sorted((c['id'],c['group'])for c in categories)],sort_keys=True).encode()).hexdigest()
def has_pending(root):
    import song_sources
    try:
        categories=song_sources.active_categories(root)
        return bool(read(STATE,{}).get('scopes',{}).get(scope_key(root,categories),{}).get('started'))
    except(ValueError,OSError,KeyError):return False
