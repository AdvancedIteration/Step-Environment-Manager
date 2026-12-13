"""Source order is a saved draft; numbering never moves installed folders."""
import re
MAIN=[37,32,38,39,30,40,31,41,1,77,295,546,802,845,864,1148,1292,1293,1509,1709]
SLOTS=[1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,20,21]
BRANCH_RANK={353:2100,352:2200,354:2300,346:2400,345:3100,344:3200,303:4100}
MERGED={352:32,353:32,354:32,346:39,345:39,344:38,303:39}
def label(row):return re.sub(r'^\s*\d+(?:\.\d+)?\s*-\s*','',row['title']).strip()
def release_key(row):
 identifier=row['id']
 return BRANCH_RANK.get(identifier,SLOTS[MAIN.index(identifier)]*1000 if identifier in MAIN else 999999)
def initialize(data,preserve_existing=False):
 if data.get('ordering_version')!=1:
  data['categories'].sort(key=release_key)
  for row in data['categories']:
   row.setdefault('keep_name',preserve_existing or row['id']not in MAIN and row['id']not in BRANCH_RANK)
   if not preserve_existing and row['id']in BRANCH_RANK:row['separate']=True
  data['ordering_version']=1;data.setdefault('auto_number',True)
 renumber(data)
def renumber(data):
 if not data.get('auto_number',True):return
 major=0;branch=0;ordinal=0;names={};width=max(2,len(str(sum(r['id']not in MAIN for r in data['categories'])*10)))
 for row in data['categories']:
  if row['id']in MAIN:
   major=SLOTS[ordinal]if ordinal<len(SLOTS)else major+1;ordinal+=1;branch=0;prefix=f'{major:02}'
  else:
   branch+=1;prefix=f'{major:02}.{branch*10:0{width}}'
  row['separate_group']=prefix+' - '+label(row)
  if row['id']in MAIN and not row.get('keep_name'):row['group']=row['separate_group']
  names[row['id']]=row['group']
 for row in data['categories']:
  row['merged_group']=names.get(MERGED.get(row['id']),row['separate_group'])
  if not row.get('keep_name'):row['group']=row['separate_group']if row.get('separate')or row['id']in MAIN else row['merged_group']
def move(data,index,target):
 rows=data['categories'];row=rows.pop(index);rows.insert(max(0,min(target,len(rows))),row);renumber(data);return rows.index(row)
def existing_name(root,row):
 from games import mounts
 def norm(value):return re.sub(r'[^\w]','',re.sub(r'^\s*\d+(?:\.\d+)?\s*-\s*','',value).casefold())
 matches={p.name for base in mounts(root,'Songs')for p in base.iterdir()if p.is_dir()and norm(p.name)==norm(label(row))}
 return next(iter(matches))if len(matches)==1 else None
