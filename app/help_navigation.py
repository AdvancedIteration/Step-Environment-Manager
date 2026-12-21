"""Help hierarchy follows the application's notebooks without rewriting approved prose."""
LABELS={
 'general':('はじめに','Getting started','시작하기'),
 'support':('問題の調べ方・ツール情報','Troubleshooting and app information','문제 해결 및 앱 정보'),
 'genre':('ジャンル','Genres','장르'),
 'duplicate':('重複曲','Duplicate songs','중복 곡'),
 'issues':('遊べない曲・参照不備','Unplayable songs and references','플레이 불가 곡·참조 문제'),
}
SECTIONS={
 'genre':('【ジャンルの設定】','GENRE','장르'),
 'duplicate':('【重複曲の比較と参照不備の確認】','DUPLICATE','중복'),
 'issues':('【重複曲の比較と参照不備の確認】','DUPLICATE','중복'),
}

def nodes(app,topics,lang):
 language=('ja','en','ko').index(lang);out=[];seen=set()
 def add(ident,parent='',topic=None,label=None,section=None):
  topic=topic or ident
  if topic not in topics or lang not in topics[topic]:return
  out.append(dict(id=ident,parent=parent,topic=topic,title=label or topics[topic][lang]['title'],section=section))
  seen.add(topic)
 def group(ident,label,topic):
  key='section:'+ident;add(key,topic=topic,label=label);return key
 general=group('general',LABELS['general'][language],'overview')
 for topic in ('overview','workspace'):add(topic,general)
 plans={'updates':['updates','user-simfiles','storage-policy'],
        'library':['library','course-repair','stage_movies'],
        'preferences':['preferences','materials','theme_author'],
        'controllers':['controllers','keypad_outputs','keypad_function_keys'],
        'skillattack':['skillattack'],'launch':['launch','sharing','course-cache']}
 ordered=[]
 try:
  for ident in app.tabs.tabs():
   topic=app.help_topics.get(str(ident))
   if topic in plans:ordered.append((topic,app.tabs.tab(ident,'text')))
 except (AttributeError,TypeError):pass
 if not ordered:ordered=[(k,topics[k][lang]['title'])for k in plans if k in topics and lang in topics[k]]
 for topic,label in ordered:
  parent=group(topic,label,topic);children=plans[topic]
  if topic=='preferences':
   try:
    mapped=[app.help_topics.get(str(i))for i in app.theme_notebook.tabs()]
    children=list(dict.fromkeys([i for i in mapped if i in children]+children))
   except AttributeError:pass
  for child in children:
   if child=='library':
    for section in ('genre','duplicate','issues'):
     add('library:'+section,parent,topic='library',label=LABELS[section][language],section=section)
   else:add(child,parent)
   if child=='materials':
    for extra in ('stage-installation','groups','random'):add(extra,child)
   if child=='theme_author':add('theme-definitions',child)
 support=group('support',LABELS['support'][language],'troubleshooting')
 for topic in ('troubleshooting','about'):add(topic,support)
 for topic in topics:
  if topic not in seen:add(topic,support)
 return out

def content(node,topics,lang):
 item=topics[node['topic']][lang]
 if not node['section']:return item['body']
 # Use the approved section verbatim. Do not paraphrase it in the navigation.
 section=node['section'];body=item['body'];markers=SECTIONS[section]
 if lang=='ja':
  start=body.find(markers[0]);end=body.find('\n\n【',start+1)if start>=0 else-1
  return body[start:end if end>=0 else len(body)]if start>=0 else body
 if lang=='en':
  import re
  start=body.find('GENRES\n'if section=='genre'else'DUPLICATES / ISSUES\n')
  if start>=0:
   end=re.search(r'\n\n(?=[A-Z][A-Z /-]+\n)',body[start+1:])
   return body[start:start+1+end.start()if end else len(body)]
 if lang=='ko':
  start=body.find('【장르】'if section=='genre'else'【중복·문제】')
  end=body.find('\n\n【',start+1)if start>=0 else-1
  if start>=0:return body[start:end if end>=0 else len(body)]
 return body
