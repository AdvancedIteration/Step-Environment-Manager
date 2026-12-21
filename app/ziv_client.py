"""Small ZIv HTML adapter and streaming conditional download cache."""
from html.parser import HTMLParser
import html
import hashlib
import json
from pathlib import Path
import re
import time
from urllib.parse import urljoin,urlparse,parse_qs,unquote
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from games import HERE
import disk_space

BASE='https://zenius-i-vanisher.com'
CACHE=HERE/'cache/ziv'

class Links(HTMLParser):
    def __init__(self):super().__init__();self.items=[];self.current=None;self.title='';self.h1=False
    def handle_starttag(self,tag,attrs):
        d=dict(attrs)
        if tag=='a' and d.get('href'):self.current=[d['href'],'',d]
        if tag=='h1':self.h1=True
    def handle_data(self,text):
        if self.current:self.current[1]+=text
        if self.h1:self.title+=text
    def handle_endtag(self,tag):
        if tag=='a' and self.current:self.items.append(self.current);self.current=None
        if tag=='h1':self.h1=False

def parse_category(text,url):
    p=Links();p.feed(text);songs={}
    for href,label,attrs in p.items:
        link=urljoin(url,html.unescape(href));parsed=urlparse(link)
        if not parsed.path.endswith('/viewsimfile.php'):continue
        ids=parse_qs(parsed.query).get('simfileid',[])
        if ids and ids[0].isdecimal():songs[int(ids[0])]=dict(id=int(ids[0]),title=label.strip(),url=link)
    if not p.title or not songs:raise ValueError('ZIvカテゴリの曲一覧を解析できませんでした。サイトの表示状態や通信環境を確認してください。')
    return {'title':p.title.strip(),'songs':list(songs.values())}

def parse_detail(text,url):
    p=Links();p.feed(text)
    downloads=text
    start=text.find('Simfile File Download');end=text.find('Simfile Progress Information',start)
    if start>=0:downloads=text[start:end if end>=0 else len(text)]
    links=Links();links.feed(downloads)
    labels={'ZIP','SM','SSC','DWI','OGG','MP3','WAV','FLAC','BANNER','JACKET','BACKGROUND','CDTITLE','AVI','MP4','MPG','WEBM','LUA'}
    files=[];seen=set()
    for href,label,attrs in links.items:
        kind=label.strip().upper();link=urljoin(url,html.unescape(href))
        if kind not in labels or link in seen:continue
        if urlparse(link).scheme not in ('https','http'):continue
        seen.add(link);files.append(dict(kind=kind,url=link,name=unquote(Path(urlparse(link).path).name)))
    if not files or not p.title:raise ValueError('ZIvの配布ファイル一覧を解析できませんでした。')
    # Absolute dates are useful hints; relative display labels never prove equality.
    dates=re.findall(r'\b\d{4}-\d{2}-\d{2}(?:[ T]\d{1,2}:\d{2}(?:am|pm)?)?',html.unescape(text),re.I)
    result=dict(title=p.title.strip(),files=files,dates=dates)
    from update_metadata import parse_page
    try:result['update_page']=parse_page(text,url)
    except ValueError:pass
    return result

class Client:
    def __init__(self,cache=None,opener=urlopen,cancel=None,progress=None,reuse_downloads=False,cache_lookup=None):
        self.owned_cache=cache is None;self.cache=Path(cache)if cache is not None else __import__('storage_policy').cache();self.cache.mkdir(parents=True,exist_ok=True);self.opener=opener;self.cancel=cancel;self.progress=progress;self.last=0;self.reuse_downloads=reuse_downloads;self.cache_lookup=cache_lookup
    def check(self):
        if self.cancel and self.cancel.is_set():raise InterruptedError('通信をキャンセルしました（ゲーム側のファイルは変更されていません）。')
    def metadata_snapshot(self,detail):
        from update_metadata import MetadataClient
        page=detail.get('update_page')
        return MetadataClient(cancel=self.cancel,opener=self.opener).snapshot(page)if page else None
    def fetch(self,url):
        self.check();key=hashlib.sha256(url.encode()).hexdigest();path=self.cache/key;metaPath=self.cache/(key+'.json')
        if not path.exists() and self.cache_lookup:self.cache_lookup(key,self.cache)
        if self.owned_cache and not path.exists():__import__('storage_policy').restore_cached(key,self.cache)
        try:meta=json.loads(metaPath.read_text(encoding='utf-8'))
        except (OSError,ValueError):meta={}
        headers={'User-Agent':'Step-Environment-Manager/2 (+manual simfile update)'}
        if path.exists():
            h=hashlib.sha256();done=0
            with path.open('rb') as cached:
                for block in iter(lambda:cached.read(4*1024*1024),b''):
                    self.check();h.update(block);done+=len(block)
                    if self.reuse_downloads and self.progress:self.progress('取得済みファイルを照合中：'+str(meta.get('name',key))+' / '+str(round(done/1024**2,1))+' MiB',0,-1)
            valid=meta.get('sha256')==h.hexdigest()
            if not valid or meta.get('url')!=url:meta={}
        if self.reuse_downloads and path.exists() and meta:return path,meta
        if path.exists() and meta:
            if meta.get('etag'):headers['If-None-Match']=meta['etag']
            if meta.get('modified'):headers['If-Modified-Since']=meta['modified']
        wait=.25-(time.monotonic()-self.last)
        if wait>0:time.sleep(wait)
        self.last=time.monotonic();temp=path.with_suffix('.part')
        try:
            try:response=self.opener(Request(url,headers=headers),timeout=40)
            except HTTPError as exc:
                if exc.code==304 and path.exists():return path,meta
                raise
            with response as incoming:
                total=int(incoming.headers.get('Content-Length','0') or 0);done=0;h=hashlib.sha256()
                disk_space.require([(self.cache,total+64*1024)])
                next_check=0
                with temp.open('wb') as out:
                    for block in iter(lambda:incoming.read(256*1024),b''):
                        self.check()
                        if done>=next_check:
                            disk_space.require([(self.cache,max(total-done,len(block))+64*1024)])
                            next_check=done+4*1024**2
                        out.write(block);h.update(block);done+=len(block)
                        if self.progress:self.progress(url,done,total)
                disposition=incoming.headers.get('Content-Disposition','');m=re.search(r'filename\*?=(?:UTF-8\x27\x27)?["\x27]?([^"\x27;]+)',disposition,re.I)
                name=unquote(m[1]) if m else unquote(Path(urlparse(incoming.geturl()).path).name)
                if '/' in name or '\\' in name or ':' in name:name=Path(urlparse(url).path).name
                meta=dict(url=url,etag=incoming.headers.get('ETag'),modified=incoming.headers.get('Last-Modified'),sha256=h.hexdigest(),size=done,name=name)
            temp.replace(path);disk_space.atomic_write(metaPath,json.dumps(meta).encode('utf-8'))
            if self.owned_cache:__import__('storage_policy').download_receipt(meta)
            return path,meta
        finally:
            if temp.exists():temp.unlink()
    def category(self,identifier):
        url=BASE+'/v5.2/viewsimfilecategory.php?categoryid='+str(identifier);p,_=self.fetch(url);return parse_category(p.read_text(encoding='utf-8',errors='replace'),url)
    def detail(self,identifier):
        url=BASE+'/v5.2/viewsimfile.php?simfileid='+str(identifier);p,_=self.fetch(url);return parse_detail(p.read_text(encoding='utf-8',errors='replace'),url)
