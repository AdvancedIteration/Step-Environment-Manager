"""Read-only preview of the shipped SkillAttack Get-ThemeName conversion."""
import re,unicodedata
ALLOWED=re.compile(r'[^A-Z0-9.\-?!$&+ ]')

def upper(text):
    # .NET ToUpperInvariant uses simple casing, without expansions such as ß→SS.
    return ''.join(c.upper()if c!='ı'and len(c.upper())==1 else c for c in unicodedata.normalize('NFKC',str(text or'')))

def automatic(name,twitter,code):
    clean=ALLOWED.sub('',upper(name).replace('@','-').replace('_','-')).strip()
    if len(clean.replace(' ',''))>=2:return clean[:8],'登録名を変換'
    tw=ALLOWED.sub('',upper(twitter).lstrip('@').replace('_','-')).strip()
    if tw:return tw[:8],'Twitterアカウントから変換'
    if clean:return clean[:8],'登録名を変換'
    if re.fullmatch(r'[0-9]{8}',str(code)):return str(code),'ダンサーコード'
    return str(name or'')[:8],'登録名を使用'

def presentation(person,code,override=''):
    raw=str(person.get('name')or code);twitter=str(person.get('twitter')or'');auto,method=automatic(raw,twitter,code)
    unsupported=bool(ALLOWED.search(upper(raw).replace('@','-').replace('_','-')))
    manual_bad=bool(override and(ALLOWED.search(override)or len(override)>8))
    display=override or auto
    reason='手動設定（使用不可文字または文字数超過あり）'if manual_bad else'手動設定'if override else method
    known='@'+twitter.lstrip('@')if twitter else'保存データでは未登録'if 'twitter'in person else'未取得（登録の有無は不明）'
    text='登録名：'+raw+'\nゲーム内表示名（保存データからのプレビュー）：'+display+'\n表示元：'+reason+'\nTwitter：'+known
    if unsupported:text+='\n※登録名にゲーム内で表示できない文字が含まれています。'
    if override:text+='\n手動設定を解除した場合：'+auto+'（'+method+'）'
    text+='\n※自動変換では、英大文字化・一部記号の置換・未対応文字の除外を行った上で先頭8文字が使用されます。'
    return dict(raw=raw,automatic=auto,display=display,method=reason,unsupported=unsupported,needs_edit=manual_bad or unsupported and not override,tooltip=text)
