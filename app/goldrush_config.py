"""Generate local GOLD RUSH references without replacing note data or media."""
import re
import tempfile
from pathlib import Path
from material_transaction import digest, snapshot

def generate(folder):
    folder=Path(folder)
    media={}
    for kind,extensions in [('audio',{'.ogg','.mp3','.wav','.flac'}),('video',{'.avi','.mp4','.mpg','.mpeg','.wmv'})]:
        found={v:[] for v in ('AC','CS','DX')}
        for p in folder.iterdir():
            if not p.is_file() or p.suffix.lower() not in extensions:continue
            stem=re.sub(r'[^a-z0-9]','',p.stem.lower())
            if not stem.startswith('goldrush'):continue
            suffix=stem[len('goldrush'):]
            variant=suffix.upper() if suffix else 'AC'
            if variant in found:found[variant].append(p.name)
        # An explicitly labelled AC file takes precedence over the unlabelled fallback.
        explicit=[n for n in found['AC'] if re.sub(r'[^a-z0-9]','',Path(n).stem.lower())=='goldrushac']
        if explicit:found['AC']=explicit
        for v,names in found.items():
            if len(names)!=1:raise ValueError(f'{kind} {v}の候補が{len(names)}件です。AC／CS／DXを識別できる名前で各1件用意してください。')
            if any(c in names[0] for c in ';=\n\r'):raise ValueError('ファイル名に使用できない区切り記号（; や =）が含まれています。')
            media[kind,v]=names[0]
    charts=list(folder.glob('*.ssc'))
    if len(charts)!=1:raise ValueError('.ssc ファイルを1つだけ配置してください（.sm のみの構成には対応していません）。')
    chart=charts[0];text=chart.read_text(encoding='utf-8-sig')
    parts=re.split(r'(?i)(?=#NOTEDATA:)',text)
    def tag(s,k,v):
        pattern=r'(?i)#'+k+r':[^;]*;'
        return re.sub(pattern,lambda _:f'#{k}:{v};',s) if re.search(pattern,s) else f'#{k}:{v};\n'+s
    parts[0]=tag(parts[0],'MUSIC',media['audio','DX'])
    parts[0]=tag(parts[0],'BGCHANGES','0.000=goldrushbg.lua=1.000=0=0=0=StretchNormal====')
    parts[0]=tag(parts[0],'FGCHANGES','0.000=randommusic.lua=1.000=1=0=1====')
    carriers={'dance-single':{'Beginner':'AC','Easy':'CS','Medium':'DX'},'dance-double':{'Easy':'AC','Medium':'CS','Hard':'DX'}}
    seen=set()
    for i in range(1,len(parts)):
        st=re.search(r'(?i)#STEPSTYPE:([^;]*);',parts[i]);diff=re.search(r'(?i)#DIFFICULTY:([^;]*);',parts[i])
        if not st or not diff:raise ValueError('譜面の種類・難易度を読み取れません。')
        st=st[1].strip();diff=diff[1].strip()
        if st not in carriers:raise ValueError('SINGLE／DOUBLE以外の譜面が含まれているため、適用を中止しました。')
        if (st,diff) in seen:raise ValueError('同じ種類・難易度の譜面が複数あります。')
        seen.add((st,diff));parts[i]=tag(parts[i],'MUSIC',media['audio',carriers[st].get(diff,'DX')])
    for st in {s for s,d in seen}:
        if not all((st,d) in seen for d in carriers[st]):raise ValueError('音源抽選に必要な難易度が不足しています。')
    if not seen:raise ValueError('譜面がありません。')
    result={chart.name:''.join(parts).encode('utf-8')}
    for name in ('randommusic.lua','goldrushbg.lua'):
        lua=(Path(__file__).parent/'runtime/goldrush'/name).read_text(encoding='utf-8')
        for v in ('AC','CS','DX'):
            filename=media['video',v].replace('\\','\\\\').replace('"','\\"')
            lua=lua.replace(f'file = "GOLD RUSH ({v}).avi"',f'file = "{filename}"')
        result[name]=lua.encode('utf-8')
    return result

def plan(folder):
    from material_transaction import plan as file_plan
    generated=generate(folder)
    source=Path(tempfile.mkdtemp(prefix='b2l-goldrush-'))
    for name,data in generated.items():(source/name).write_bytes(data)
    return file_plan(folder,source,'goldrush-config')
