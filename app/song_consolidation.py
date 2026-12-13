from games import game_path, describe
"""Conservative SM consolidation and reversible score migration."""
import copy
from datetime import datetime
from fractions import Fraction
import json
from pathlib import Path
import re
import shutil
import uuid
import xml.etree.ElementTree as ET
from material_transaction import digest, stopped, replace
from optional_songs import song_roots
from song_record_format import attributes

BASE=Path(__file__).parent
BACKUPS=BASE/'backups/song-consolidation'

def restore_candidates(root,key=None):
    """Only completed, unrestored song transactions; identity backups are internal."""
    root=str(Path(root).resolve());items=[]
    for manifest in BACKUPS.glob('*/manifest.json'):
        if (manifest.parent/'restored').exists():continue
        try:
            data=json.loads(manifest.read_text(encoding='utf-8'))
            if data.get('root')!=root or (key and data.get('key')!=key):continue
            if not all(k in data for k in ('target','mode','stats','output','folders')):continue
            items.append(dict(backup=str(manifest.parent),target=data['target'],mode=data['mode'],profiles=len(data['stats']),
                created=data.get('created',datetime.fromtimestamp(manifest.parent.stat().st_ctime).isoformat(timespec='seconds'))))
        except (OSError,ValueError,KeyError):continue
    return sorted(items,key=lambda i:i['created'],reverse=True)

def read_sm(folder):
    files=list(Path(folder).glob('*.sm'))
    if len(files)!=1 or list(Path(folder).glob('*.ssc')):raise ValueError('この統合処理は .sm ファイルが1つの曲フォルダのみ対応しています（.ssc が混在している場合は先に整理してください）。')
    text=re.sub(r'//[^\n]*','',files[0].read_text(encoding='utf-8-sig'))
    tags={k.upper():v.strip() for k,v in re.findall(r'#(\w+):([^;]*);',text) if k.upper()!='NOTES'}
    charts={}
    for content in re.findall(r'#NOTES:([^;]*);',text,re.I):
        st,description,diff,meter,radar,notes=content.split(':',5)
        key=(st.strip(),diff.strip());events=[]
        for m,measure in enumerate(notes.split(',')):
            rows=[r.strip() for r in measure.splitlines() if r.strip()]
            for n,row in enumerate(rows):
                if set(row)-set('01234MLF'):raise ValueError('未対応のノーツ表記があります。')
                if set(row)!={'0'}:events.append((str(Fraction(m*4)+Fraction(n*4,len(rows))),row))
        if key in charts:raise ValueError('同じ種類・難易度の譜面が重複しています。')
        charts[key]=dict(description=description.strip(),meter=meter.strip(),radar=radar.strip(),notes=notes,events=events)
    if not charts:raise ValueError('譜面がありません。')
    return tags,charts

def equivalent(a,b,tohoku=False):
    if a==b:return True
    if not tohoku or len(a)!=len(b) or a[:-1]!=b[:-1] or not a or a[-1][0]!=b[-1][0]:return False
    # Only the last adjacent two-panel jump may differ, within one player side.
    def adjacent(row):
        ix=[i for i,c in enumerate(row) if c=='1']
        return len(ix)==2 and all(c in '01' for c in row) and ix[0]//4==ix[1]//4 and {i%4 for i in ix} in ({0,1},{0,2},{1,3},{2,3})
    return adjacent(a[-1][1]) and adjacent(b[-1][1])

def score_a3(hs,chart):
    def num(path):
        text=hs.findtext(path)
        if text is None:raise ValueError('判定数不足')
        v=int(text)
        if v<0:raise ValueError('負の判定数')
        return v
    events=chart['events']
    if any(set(row)-set('0123') for _,row in events):raise ValueError('特殊ノーツの過去記録は換算保留')
    taps=sum(any(c in '12' for c in row) for _,row in events)
    holds=sum(row.count('2') for _,row in events)
    w=[num('TapNoteScores/'+k) for k in ('W1','W2','W3','W4','W5','Miss')]
    held=num('HoldNoteScores/Held');lost=num('HoldNoteScores/LetGo')
    if sum(w)!=taps or held+lost!=holds:raise ValueError('判定数と譜面が一致しないため換算保留')
    total=taps+holds
    return max(0,( (5*(w[0]+held)+5*w[1]+3*w[2]+w[3])*100000//(5*max(1,total)) )*10-10*sum(w[1:4]))

def song_dir(root,p):
    try:return Path(p).resolve().relative_to(Path(root).resolve()).as_posix()+'/'
    except ValueError:
        for base in song_roots(root):
            try:return 'AdditionalSongs/'+Path(p).resolve().relative_to(base).as_posix()+'/'
            except ValueError:pass
        raise ValueError('参照設定済みのSongsフォルダ内の曲のみ対象にできます。')

def plan(root,folders,target,mode='copy',allow_intro=False,merge_scores=True):
    root=Path(root).resolve();folders=[Path(p).resolve() for p in folders];target=Path(target).resolve()
    if not folders:raise ValueError('統合元の曲フォルダを選択してください。')
    allowed=song_roots(root);songs=next((b for b in allowed if folders[0].is_relative_to(b)),(root/'Songs').resolve())
    if mode not in ('copy','archive'):raise ValueError('方式が不正です。')
    if not folders or len(set(folders))!=len(folders):raise ValueError('統合元の曲フォルダを選択してください。')
    for p in folders+[target]:
        if not p.is_relative_to(songs) or p==songs:raise ValueError('Songsフォルダ内の曲フォルダを指定してください。')
    if target.exists():raise ValueError('作成先は未使用のフォルダ名を指定してください。')
    if any(target.is_relative_to(p) or p.is_relative_to(target) for p in folders):raise ValueError('作成先と統合元のフォルダを入れ子にすることはできません。')
    data=[read_sm(p) for p in folders];tags,charts=data[0]
    key='tohoku' if 'tohoku' in re.sub('[^a-z]','',tags.get('TITLE','').lower()) else 'goldrush'
    timing_notes=[]
    for other,cs in data[1:]:
        for field in ('BPMS','STOPS','OFFSET','DELAYS','WARPS','TIMESIGNATURES'):
            if tags.get(field,'')!=other.get(field,''):
                a=tags.get(field,'').split(',');b=other.get(field,'').split(',')
                intro_only=field=='BPMS' and len(a)==len(b) and len(a)>1 and a[1:]==b[1:] and a[0].startswith('0=') and b[0].startswith('0=')
                if key=='goldrush' and allow_intro and intro_only:timing_notes.append('先頭BPM差を基準フォルダへ統一：'+other.get(field,'' )+' → '+tags.get(field,''))
                else:raise ValueError('タイミングが一致しません：'+field+'（先頭BPM差の統一は明示選択が必要です）')
        if set(charts)!=set(cs):raise ValueError('難易度構成が異なります。')
        for k,c in charts.items():
            if not equivalent(c['events'],cs[k]['events'],key=='tohoku' and k[1]!='Beginner'):raise ValueError('別譜面のため統合できません：'+str(k))
    output={};outtags=dict(tags)
    # SM packs often omit #JACKET and rely on the engine's filename discovery.
    # Make the implicit reference explicit before moving/copying the song.
    if not outtags.get('JACKET'):
        jackets=[p for p in folders[0].iterdir() if p.is_file() and p.suffix.lower() in ('.png','.jpg','.jpeg','.bmp') and 'jacket' in p.stem.lower()]
        if len(jackets)>1:raise ValueError('ジャケット画像が複数見つかりました。元の .sm ファイルの #JACKET で使用する画像を指定してください。')
        if jackets:outtags['JACKET']=jackets[0].name
    for field in ('MUSIC','BANNER','BACKGROUND','JACKET','CDTITLE'):
        name=outtags.get(field,'')
        if not name:continue
        src=(folders[0]/name).resolve()
        if not src.is_file():outtags.pop(field,None);continue
        if not src.is_relative_to(songs):raise ValueError('Songs外の素材参照は保留します。')
        output[src.name]=src.read_bytes();outtags[field]=src.name
    if key=='goldrush':
        variants={}
        for folder,(t,_) in zip(folders,data):
            suffix=re.sub('[^a-z]','',folder.name.lower()).replace('goldrush','')
            v={'':'DX','ac':'AC','cs':'CS','dx':'DX'}.get(suffix)
            if v is None or v in variants:raise ValueError('GOLD RUSHは、無印（DX）・AC・CSの曲フォルダを各1つずつ選択してください。')
            variants[v]=folder
            for ext in ('ogg','avi'):
                media=list(folder.glob('*.'+ext))
                if len(media)!=1:raise ValueError(f'{v}の{ext}を1件用意してください。')
                output[f'GOLD RUSH ({v}).{ext}']=media[0].read_bytes()
        if set(variants)!={'AC','CS','DX'}:raise ValueError('AC/CS/DXの3種類が必要です。')
        outtags['MUSIC']='GOLD RUSH (DX).ogg'
        outtags['BGCHANGES']='0=goldrushbg.lua=1=0=0=0=StretchNormal===='
        outtags['FGCHANGES']='0=randommusic.lua=1=1=0=1===='
        for name in ('goldrushbg.lua','randommusic.lua'):output[name]=(BASE/'runtime/goldrush'/name).read_bytes()
        ssc=''.join(f'#{k}:{v};\n' for k,v in outtags.items());ssc='#VERSION:0.83;\n'+ssc
        maps={'dance-single':{'Beginner':'AC','Easy':'CS','Medium':'DX'},'dance-double':{'Easy':'AC','Medium':'CS','Hard':'DX'}}
        for (st,diff),c in charts.items():
            if st not in maps or not all((st,d) in charts for d in maps[st]):raise ValueError('音源のランダム切り替えに必要な難易度の譜面が不足しています。')
            ssc+=f'#NOTEDATA:;\n#STEPSTYPE:{st};\n#DESCRIPTION:{c["description"]};\n#DIFFICULTY:{diff};\n#METER:{c["meter"]};\n#RADARVALUES:{c["radar"]};\n#MUSIC:GOLD RUSH ({maps[st].get(diff,"DX")}).ogg;\n#NOTES:{c["notes"]};\n'
        output['GOLD RUSH.ssc']=ssc.encode('utf-8')
    else:
        text=''.join(f'#{k}:{v};\n' for k,v in outtags.items())
        for (st,diff),c in charts.items():text+=f'#NOTES:{st}:{c["description"]}:{diff}:{c["meter"]}:{c["radar"]}:{c["notes"]};\n'
        output['Tohoku EVOLVED.sm']=text.encode('utf-8')
    changes={};report=list(timing_notes)
    if not merge_scores:report.append('セーブデータは変更しません。新しい曲は記録なしで作成します。')
    report.append('譜面IDは対象ゲームの保存形式に合わせて適用時に自動設定されます（起動後のID同期は不要です）。')
    dirs={song_dir(root,p).lower() for p in folders};newdir=song_dir(root,target)
    for profile in (sorted((game_path(root, 'Save/LocalProfiles')).glob('*')) if merge_scores else []):
        path=profile/'Stats.xml'
        if not path.exists():continue
        tree=ET.fromstring(path.read_bytes());songsnode=tree.find('SongScores')
        if songsnode is None:continue
        matched=[s for s in songsnode if s.get('Dir','').lstrip('/').replace('\\','/').lower() in dirs]
        if not matched:continue
        # Custom Lua key rewriting requires its own parser; never silently lose lamps.
        for name in ('DDRProfileData.lua','DDRFlareClears.lua'):
            lua=profile/name
            if lua.exists() and any(d in lua.read_text(encoding='utf-8-sig').replace('\\','/').lower() for d in dirs):
                if mode=='archive':raise ValueError(f'{profile.name}：曲パスを含む独自保存データがあります。先に「元を残して新規作成」で動作を確認してください。')
                report.append(profile.name+'：独自保存情報は元の記録に保持（新曲へランプはコピーしません）')
        new=ET.Element('Song',Dir=newdir)
        for ck,c in charts.items():
            scores=[];plays=0;last=''
            for song in matched:
                for step in song.findall('Steps'):
                    if (step.get('StepsType','').replace('StepsType_Dance_','dance-').lower(),step.get('Difficulty'))!=ck:continue
                    lst=step.find('HighScoreList')
                    if lst is None:continue
                    plays+=int(lst.findtext('NumTimesPlayed','0'));last=max(last,lst.findtext('LastPlayed',''))
                    for hs in lst.findall('HighScore'):
                        if hs.findtext('Disqualified','0')!='0':continue
                        try:converted=score_a3(hs,c)
                        except ValueError as ex:
                            if mode=='archive':raise ValueError(profile.name+' '+str(ck)+'：'+str(ex))
                            report.append(profile.name+' '+str(ck)+'：'+str(ex)+'（元記録を保持しコピー対象外）');continue
                        scores.append((converted,hs))
            if not scores:continue
            best,hs=max(scores,key=lambda x:(x[0],x[1].findtext('DateTime','')))
            identity_chart=dict(c,_format='ssc' if key=='goldrush' else 'sm')
            step=ET.SubElement(new,'Steps',attributes(root,ck[0],ck[1],identity_chart))
            lst=ET.SubElement(step,'HighScoreList');ET.SubElement(lst,'NumTimesPlayed').text=str(plays);ET.SubElement(lst,'LastPlayed').text=last
            winner=copy.deepcopy(hs);old=winner.findtext('Score','0');winner.find('Score').text=str(best)
            thresholds=(990000,950000,900000,890000,850000,800000,790000,750000,700000,690000,650000,600000,590000,550000,0)
            grade='Tier01' if best>=990000 else 'Tier'+str(next((i+2 for i,t in enumerate(thresholds) if best>=t),16)).zfill(2)
            if winner.findtext('Grade')!='Failed':
                if winner.find('Grade') is None:ET.SubElement(winner,'Grade')
                winner.find('Grade').text=grade
            ET.SubElement(lst,'HighGrade').text=winner.findtext('Grade',grade);lst.append(winner)
            report.append(f'{profile.name} {ck[0]} {ck[1]}：保存値{old} → A3 {best}（{len(scores)}件を比較）')
        if mode=='archive':
            for song in matched:songsnode.remove(song)
        songsnode.append(new);changes[str(path)]=ET.tostring(tree,encoding='utf-8',xml_declaration=True)
    inputs={str(p):digest(p.read_bytes()) for folder in folders for p in folder.rglob('*') if p.is_file()}
    inputs.update({p:digest(Path(p).read_bytes()) for p in changes})
    return dict(root=str(root),folders=list(map(str,folders)),target=str(target),mode=mode,output=output,changes=changes,inputs=inputs,report=report,key=key)

def apply(p):
    stopped()
    for name,h in p['inputs'].items():
        if not Path(name).is_file() or digest(Path(name).read_bytes())!=h:raise ValueError('確認後に元データが変更されました。もう一度変更案を確認してください。')
    target=Path(p['target'])
    if target.exists():raise ValueError('作成先が既に存在します。')
    backup=BACKUPS/uuid.uuid4().hex;backup.mkdir(parents=True)
    info={k:p[k] for k in ('root','folders','target','mode','report','key')};info['created']=datetime.now().isoformat(timespec='seconds');info['stats']={};info['output']={n:digest(b) for n,b in p['output'].items()}
    for i,(name,data) in enumerate(p['changes'].items()):
        original=Path(name).read_bytes();(backup/f'stats-{i}.xml').write_bytes(original);info['stats'][name]=dict(file=f'stats-{i}.xml',before=digest(original),after=digest(data))
    from song_cache_refresh import invalidate
    invalidate(p['root'],target)
    moved=[];written=[];created=False
    try:
        target.mkdir(parents=True);created=True
        for n,b in p['output'].items():(target/n).write_bytes(b)
        for name,data in p['changes'].items():replace(Path(name),data);written.append(name)
        if p['mode']=='archive':
            for i,name in enumerate(p['folders']):
                src=Path(name).resolve()
                if not any(src.is_relative_to(b) for b in song_roots(p['root'])):raise ValueError('移動対象がSongsフォルダの範囲外にあります。')
                shutil.move(str(src),str(backup/f'source-{i}'));moved.append((src,backup/f'source-{i}'))
        info['inputs']=p['inputs'];(backup/'manifest.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf-8')
    except BaseException:
        for src,saved in reversed(moved):shutil.move(str(saved),str(src))
        for name in written:replace(Path(name),(backup/info['stats'][name]['file']).read_bytes())
        if created and target.is_dir() and any(target.resolve().is_relative_to(b) for b in song_roots(p['root'])):
            for n,b in p['output'].items():
                file=target/n
                if file.is_file() and digest(file.read_bytes())==digest(b):file.unlink()
            if not any(target.iterdir()):target.rmdir()
        raise
    return str(backup)

def scoped_restore(info,backup,path,item):
    """Accept engine serialization defaults only after validating each migrated score."""
    original=ET.fromstring((backup/item['file']).read_bytes());current=ET.fromstring(path.read_bytes())
    source_dirs={song_dir(info['root'],p).lower() for p in info['folders']};target_dir=song_dir(info['root'],info['target']).lower()
    old=original.find('SongScores');now=current.find('SongScores')
    targets=[s for s in now if s.get('Dir','').lstrip('/').lower()==target_dir]
    if len(targets)!=1:raise ValueError('統合先の記録構成が変わっています。')
    primary=backup/'source-0' if info['mode']=='archive' else Path(info['folders'][0])
    _,charts=read_sm(primary)
    expected={}
    for song in old:
        if song.get('Dir','').lstrip('/').lower() not in source_dirs:continue
        for step in song.findall('Steps'):
            ck=(step.get('StepsType','').replace('StepsType_Dance_','dance-').lower(),step.get('Difficulty'))
            if ck not in charts:continue
            for hs in step.findall('HighScoreList/HighScore'):
                if hs.findtext('Disqualified','0')!='0':continue
                try:score=score_a3(hs,charts[ck])
                except ValueError:continue
                candidate=(score,hs.findtext('DateTime',''),hs)
                if ck not in expected or candidate[:2]>expected[ck][:2]:expected[ck]=candidate
    actual={}
    for step in targets[0].findall('Steps'):
        ck=(step.get('StepsType','').replace('StepsType_Dance_','dance-').lower(),step.get('Difficulty'))
        scores=step.findall('HighScoreList/HighScore')
        if scores:
            if ck in actual or len(scores)!=1:raise ValueError('適用後に記録が追加されています。')
            actual[ck]=(step,scores[0])
    if set(actual)!=set(expected):raise ValueError('適用後に譜面別の記録が変わっています。')
    def same(a,b):
        if a==b:return True
        try:return abs(float(a)-float(b))<0.000001
        except (TypeError,ValueError):return False
    for ck,(score,_,before) in expected.items():
        step,after=actual[ck]
        if not same(str(score),after.findtext('Score')):raise ValueError('適用後にスコアが変わっています。')
        # Every original nonempty score field must survive; engine-added zero defaults are allowed.
        for node in before.iter():
            if len(node) or node is before or node.tag in ('Score','Grade'):continue
            if not (node.text or '').strip():continue
            route=next((parent.tag+'/'+node.tag for parent in before if node in list(parent)),node.tag)
            if not same(node.text,after.findtext(route)):raise ValueError('適用後に記録の内容が変わっています：'+route)
        for counter in ('NumTimesPlayed','LastPlayed'):
            values=[s.findtext('HighScoreList/'+counter,'0' if counter=='NumTimesPlayed' else '') for song in old if song.get('Dir','').lstrip('/').lower() in source_dirs for s in song.findall('Steps') if (s.get('StepsType','').replace('StepsType_Dance_','dance-').lower(),s.get('Difficulty'))==ck]
            wanted=str(sum(map(int,values))) if counter=='NumTimesPlayed' else max(values,default='')
            if not same(wanted,step.findtext('HighScoreList/'+counter)):raise ValueError('適用後にプレイ履歴が変わっています。')
    now.remove(targets[0])
    if info['mode']=='archive':
        if any(s.get('Dir','').lstrip('/').lower() in source_dirs for s in now):raise ValueError('元曲の記録が再作成されています。')
        for song in old:
            if song.get('Dir','').lstrip('/').lower() in source_dirs:now.append(copy.deepcopy(song))
    return ET.tostring(current,encoding='utf-8',xml_declaration=True)

def restore(backup):
    stopped();backup=Path(backup)
    if not (backup/'manifest.json').is_file():raise ValueError('曲統合の復元対象ではありません。復元一覧から曲の作成処理を選択してください。')
    info=json.loads((backup/'manifest.json').read_text(encoding='utf-8'));target=Path(info['target'])
    if (backup/'restored').exists():raise ValueError('復元済みです。')
    actual={p.relative_to(target).as_posix():digest(p.read_bytes()) for p in target.rglob('*') if p.is_file()}
    if actual!=info['output']:raise ValueError('作成先フォルダの内容が変更されているため、自動復元を中止しました。')
    restored_stats={}
    for name,item in info['stats'].items():
        if digest((backup/item['file']).read_bytes())!=item['before']:raise ValueError('バックアップデータの内容が変更されています。')
        restored_stats[name]=(backup/item['file']).read_bytes() if digest(Path(name).read_bytes())==item['after'] else scoped_restore(info,backup,Path(name),item)
    if info['mode']=='archive':
        for i,name in enumerate(info['folders']):
            if Path(name).exists():raise ValueError('元の場所に同名の曲フォルダがすでに存在します。')
            saved=backup/f'source-{i}'
            expected={str(Path(n).relative_to(name)):h for n,h in info['inputs'].items() if Path(n).is_relative_to(name)}
            current={str(n.relative_to(saved)):digest(n.read_bytes()) for n in saved.rglob('*') if n.is_file()}
            if current!=expected:raise ValueError('バックアップデータの内容が変更されています。')
    # Keep the generated folder in the backup too; restoration deletes no song data.
    if not any(target.resolve().is_relative_to(b) for b in song_roots(info['root'])):raise ValueError('復元先の範囲が不正です。')
    shutil.move(str(target),str(backup/'generated'))
    for i,(name,data) in enumerate(restored_stats.items()):
        (backup/f'before-restore-{i}.xml').write_bytes(Path(name).read_bytes())
        replace(Path(name),data)
    if info['mode']=='archive':
        for i,name in enumerate(info['folders']):shutil.move(str(backup/f'source-{i}'),name)
    (backup/'restored').write_text('restored',encoding='ascii')
