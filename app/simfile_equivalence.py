"""Conservative note equivalence and bounded timing corrections for RandomAudio.

Numeric representation and redundant BPM events are not chart differences.
Never rewrite the chosen target's timing or quantize its note positions.
"""
from collections import Counter
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
import re

TAGS=re.compile(r'#([A-Z0-9_]+)\s*:([^;]*);',re.I)
TIMING={'OFFSET','BPMS','STOPS','FREEZES','DELAYS','WARPS','TIMESIGNATURES','TICKCOUNTS','COMBOS','SPEEDS','SCROLLS','FAKES','ATTACKS'}
BEAT=Decimal('0.000001');SECOND=Decimal('0.001')
DIFFICULTIES={'beginner':'beginner','basic':'easy','light':'easy','easy':'easy','another':'medium','standard':'medium','trick':'medium','difficult':'medium','medium':'medium','maniac':'hard','heavy':'hard','expert':'hard','hard':'hard','smaniac':'challenge','s-maniac':'challenge','oni':'challenge','challenge':'challenge','edit':'edit'}

def number(value):
    try:n=Decimal(value.strip())
    except InvalidOperation:raise ValueError('タイミングに数値以外の値があります。')
    if not n.is_finite():raise ValueError('タイミングの数値が不正です。')
    return n

def notes(value):
    """Exact rational beats: 48 vs 192 rows is equal only with identical events."""
    value=re.sub(r'(?m)//[^\r\n]*','',value);out=[];width=None
    for measure,block in enumerate(value.split(',')):
        rows=[''.join(row.split())for row in block.strip().splitlines()if row.strip()]
        for index,row in enumerate(rows):
            if not re.fullmatch('[0-9A-Za-z]+',row):raise ValueError('未対応のノーツ表記です。')
            if width is None:width=len(row)
            if len(row)!=width:raise ValueError('ノーツの列数が一定ではありません。')
            beat=Fraction(measure*4)+Fraction(index*4,len(rows))
            for lane,kind in enumerate(row):
                if kind!='0':out.append((beat,lane,kind))
    return (width,tuple(out))

def parse(text):
    text=re.sub(r'(?m)//[^\r\n]*','',text)
    head={};charts=[];section=head
    for tag,value in TAGS.findall(text):
        tag=tag.upper()
        if tag=='NOTEDATA':section={};charts.append(section)
        elif tag=='NOTES' and section is head:
            parts=value.split(':',5)
            if len(parts)!=6:raise ValueError('SM譜面の構成が不正です。')
            charts.append(dict(zip(('STEPSTYPE','DESCRIPTION','DIFFICULTY','METER','RADARVALUES','NOTES'),parts)))
        else:section[tag]=value.strip()
    if not charts or any('NOTES'not in c for c in charts):raise ValueError('譜面を読み取れません。')
    for chart in charts:
        chart['_notes']=notes(chart['NOTES'])
        difficulty=chart.get('DIFFICULTY','').strip().casefold()
        chart['_key']=(chart.get('STEPSTYPE','').strip().casefold(),DIFFICULTIES.get(difficulty,difficulty),chart['_notes'])
        if not all(chart['_key'][:2]):raise ValueError('譜面の種類・難易度を読み取れません。')
    return head,charts

def read(path):
    from library_backend import decode
    return parse(decode(Path(path).read_bytes())[0])

def events(value):
    rows=[]
    for entry in value.split(','):
        if not entry.strip():continue
        parts=entry.split('=')
        if len(parts)<2:raise ValueError('タイミング指定が不正です。')
        rows.append(tuple(number(v)for v in parts))
    if rows!=sorted(rows,key=lambda r:r[0]):raise ValueError('タイミングの位置が昇順ではありません。')
    return rows

def bpm(value):
    out=[]
    for row in events(value):
        if len(row)!=2 or row[1]<=0:raise ValueError('BPMは正の数で指定する必要があります。')
        if out and row[0]==out[-1][0]:raise ValueError('同一拍のBPM指定が重複しています。')
        if not out or row[1]!=out[-1][1]:out.append(row)
    if not out or out[0][0]>0:raise ValueError('開始時のBPMがありません。')
    return out

def effective(head,chart):
    values={k:v for k,v in head.items()if k in TIMING}
    # SSC chart timing overrides only when a chart has its own BPMS.
    if chart.get('BPMS'):
        values={k:v for k,v in chart.items()if k in TIMING}
        if 'OFFSET'not in values:values['OFFSET']=head.get('OFFSET','0')
    if values.get('FREEZES'):
        if values.get('STOPS'):raise ValueError('STOPSとFREEZESの併用は手動確認が必要です。')
        values['STOPS']=values.pop('FREEZES')
    return values

def timeline_delta(a,b,last):
    points=sorted({Decimal(0),last,*[r[0]for r in a if 0<r[0]<last],*[r[0]for r in b if 0<r[0]<last]})
    def at(rows,beat):return next(v for p,v in reversed(rows)if p<=beat)
    return sum(((end-start)*60*(1/at(a,start)-1/at(b,start))for start,end in zip(points,points[1:])),Decimal(0))

def compare_parsed(left,right):
    ha,ca=left;hb,cb=right
    if Counter(c['_key']for c in ca)!=Counter(c['_key']for c in cb):raise ValueError('譜面構成・ノーツ位置・種類または長さが一致しません。')
    if len({c['_key']for c in ca})!=len(ca):raise ValueError('同じ難易度の重複譜面は自動比較できません。')
    bykey={c['_key']:c for c in cb};corrections=[];max_delta=Decimal(0)
    for chart in ca:
        a=effective(ha,chart);b=effective(hb,bykey[chart['_key']]);label='/'.join(chart['_key'][:2])
        ba,bb=bpm(a.get('BPMS','')),bpm(b.get('BPMS',''))
        # Snap only event positions within the floating-point representation tolerance.
        aligned=[]
        for pos,value in bb:
            candidates=[p for p,v in ba if abs(p-pos)<=BEAT]
            aligned.append((candidates[0]if len(candidates)==1 else pos,value))
        for pos in sorted({r[0]for r in ba+aligned}):
            va=next((v for p,v in reversed(ba)if p<=pos),ba[0][1]);vb=next((v for p,v in reversed(aligned)if p<=pos),aligned[0][1])
            if abs(va-vb)>=1:raise ValueError('BPM差が1以上の区間があります：'+label+' / '+str(pos))
        if ba!=bb or a.get('BPMS')!=b.get('BPMS'):corrections.append(label+'：BPM表記・微差・冗長な変更を統合先に統一')
        oa,ob=number(a.get('OFFSET','0')),number(b.get('OFFSET','0'))
        if abs(oa-ob)>SECOND:raise ValueError('OFFSET差が1msを超えています：'+label)
        if oa!=ob:corrections.append(label+'：OFFSET差 '+str(abs(oa-ob))+' 秒')
        pauses=Decimal(0)
        for tag in TIMING-{'OFFSET','BPMS','FREEZES'}:
            if tag=='ATTACKS':
                if re.sub(r'\s+','',a.get(tag,''))!=re.sub(r'\s+','',b.get(tag,'')):raise ValueError(tag+'の値が異なります：'+label)
                continue
            x,y=events(a.get(tag,'')),events(b.get(tag,''))
            if tag in ('STOPS','DELAYS'):
                x=[r for r in x if any(r[1:])];y=[r for r in y if any(r[1:])]
            if len(x)!=len(y):raise ValueError(tag+'の構成が異なります：'+label)
            for u,v in zip(x,y):
                if len(u)!=len(v)or abs(u[0]-v[0])>BEAT:raise ValueError(tag+'の位置が異なります：'+label)
                limit=SECOND if tag in ('STOPS','DELAYS')else Decimal(0)
                if any(abs(p-q)>limit for p,q in zip(u[1:],v[1:]))or(tag in ('STOPS','DELAYS')and any((p==0)!=(q==0)for p,q in zip(u[1:],v[1:]))):raise ValueError(tag+'の値が異なります：'+label)
                if tag in ('STOPS','DELAYS'):pauses+=sum((p-q for p,q in zip(u[1:],v[1:])),Decimal(0))
            if x!=y:corrections.append(label+'：'+tag+'の表記・許容微差を統合先に統一')
        last=max((Decimal(n[0].numerator)/Decimal(n[0].denominator)for n in chart['_notes'][1]),default=Decimal(0))
        delta=abs(timeline_delta(ba,bb,last)-oa+ob+pauses);max_delta=max(max_delta,delta)
    return {'corrections':list(dict.fromkeys(corrections)),'end_delta_seconds':float(max_delta),'charts':len(ca)}

def compare_files(a,b):return compare_parsed(read(a),read(b))
