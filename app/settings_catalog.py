from games import game_path, describe
"""Reviewed settings and consequences for the Advanced Iteration setup page."""
FAILS=('FailImmediate','FailImmediateContinue','FailEndOfSong','FailOff')
def fail_type(modifiers):
    return next((x for x in FAILS if any(t.strip().lower()==x.lower() for t in modifiers.split(','))),'未指定')
def replace_fail(modifiers,target):
    if target not in FAILS:raise ValueError('終了方式が不正です。')
    tokens=[t.strip() for t in modifiers.split(',') if t.strip()]
    if any(t.lower().startswith('fail') and t.lower() not in {x.lower() for x in FAILS} for t in tokens):raise ValueError('未対応のFail設定が含まれています。')
    return ', '.join([target]+[t for t in tokens if t.lower() not in {x.lower() for x in FAILS}])

def noteskins(root):
    from pathlib import Path
    folder=game_path(Path(root), 'Appearance/NoteSkins/dance')
    return sorted(p.name for p in folder.iterdir() if p.is_dir() and (p/'metrics.ini').is_file()) if folder.is_dir() else []

def noteskin_type(modifiers,names):
    known={n.casefold():n for n in names}
    tokens=[t.strip() for t in modifiers.split(',') if t.strip()]
    return next((known[t.casefold()] for t in tokens if t.casefold() in known),next((t for t in tokens if t.upper().startswith('SCH-')),'未指定'))

def replace_noteskin(modifiers,target,names):
    known={n.casefold():n for n in names}
    if target.casefold() not in known:raise ValueError('導入済みのNoteSkinを選択してください。')
    tokens=[t.strip() for t in modifiers.split(',') if t.strip()]
    return ', '.join([t for t in tokens if t.casefold() not in known and not t.upper().startswith('SCH-')]+[known[target.casefold()]])

# key, label, recommended value, choices (None=numeric, ()=locked), explanation when different
ROWS=[
 ('Theme','テーマ','DDR A3 - Advanced Iteration',(),'別のテーマが選択されているため、対象テーマの画面や機能は使用できません。'),
 ('CurrentGame','ゲームの種類','dance',(),'ゲームモードが「dance」以外になっているため、DDR用の譜面表示や入力設定になりません。'),
 ('NoteSkin','既定NoteSkin','SCH-NORMAL-RAINBOW',('SCH-NORMAL-RAINBOW',),'標準の矢印表示が変わります。プレイヤー別の設定がある場合は、そちらが優先されます。'),
 ('Announcer','アナウンサー','DDR A',('DDR A','DDR 1st Mix','DDR Extreme',''),'アナウンス音声が異なるか、再生されなくなります。'),
 ('CoinMode','開始方式','Home',('Home','Free','Pay'),'クレジット設定によって開始操作や必要枚数が変わります。'),
 ('SongsPerPlay','1プレイの曲数','3',None,'1回のプレイでFINAL STAGEになるまでの曲数が変わります。'),
 ('AutoPlay','オートプレイ','Human',('Human','Autoplay'),'自動プレイになるため、通常のスコア保存やEXTRA STAGEの進出判定が行われません。'),
 ('AllowW1','MARVELOUS（テーマ管理）','Everywhere',(),'プレイ中はテーマ側で常に有効化され、終了時に元の保存値へ戻ります。'),
 ('GimmickMode','CONSTANT対応の描画','1',('0','1'),'OutFox 0.5.0でこのテーマを読み込むと自動的にONへ戻ります。OFFを維持する場合は別のテーマを選択してください。'),
 ('EventMode','EVENT MODE','0',('0','1'),'ステージ制限なしの連続プレイになるため、通常の終了処理やEXTRA STAGEへの進行が行われません。'),
 ('MenuTimer','Menu Timer','1',('0','1'),'OFFにすると、選曲画面などの制限時間がなくなります。'),
 ('OnlyDedicatedMenuButtons','専用Menuボタンのみ使用','1',('0','1'),'OFFにすると、メニュー専用ボタンだけでなくフットパネルの矢印もメニュー操作に使われます。'),
 ('TimingWindowScale','判定範囲','0.840000',('1.000000','0.840000','0.660000'),'標準の判定難易度（5）とは異なる判定幅になります。'),
 ('TimingWindowAdd','判定幅の追加時間','0.000000',None,'すべての判定幅に指定秒数が加算されるため、本来の判定幅より広くなります。'),
 ('SmartTimings','判定テーブル','Original',(),'判定の基本幅が変わります。このテーマとの組み合わせでは動作の確認が必要です。'),
 ('windows','判定の基本幅','標準と一致',(),'判定の基本幅が変更されており、同じ判定難易度でも実際の判定幅が異なります。'),
 ('AllowExtraStage','本体側EXTRA（テーマ管理）','0',(),'DIY EXTRAと重複する可能性があるため、テーマ側で自動的にOFFへ補正されます。'),
 ('VideoRenderers','描画方式','opengl',('opengl',),'バージョンや描画方式によって表示機能の互換性が異なります。'),
 ('Vsync','垂直同期（VSync）','1',('0','1'),'画面の更新に描画を合わせます。通常はONを推奨します。'),
 ('FastLoad','曲キャッシュの利用','1',('0','1'),'OFFにすると起動時に曲データの再読み込みが行われ、起動時間が長くなる場合があります。'),
 ('FastLoadAdditionalSongs','追加曲キャッシュの利用','1',('0','1'),'OFFにすると起動時に追加曲データの再読み込みが行われ、起動時間が長くなる場合があります。'),
 ('volume','音量設定の統一','統一',None,'場面ごとの音量設定が異なります。')]
EDITABLE={k for k,*_ in ROWS if k not in ('SmartTimings','windows','volume','AllowW1')}
LABELS={'0':'OFF','1':'ON','Human':'OFF','Autoplay':'ON','CPU':'CPU',
 'Everywhere':'常に有効','CoursesOnly':'コースのみ','Never':'無効',
 'Home':'HOME','Free':'FREE PLAY','Pay':'PAY',
 'FailImmediate':'即時終了','FailImmediateContinue':'曲終了まで継続','FailEndOfSong':'曲終了時に判定','FailOff':'終了しない',
 '1.000000':'4','0.840000':'5','0.660000':'6'}
def equivalent(a,b):
    try:return abs(float(a)-float(b))<1e-8
    except (ValueError,TypeError):return a==b
def display(key,value):
    if key in ('SongsPerPlay','TimingWindowAdd'):return value
    return LABELS.get(value,value)

from pathlib import Path as _Path
import json as _json
_standard=_json.loads((_Path(__file__).parent/'presets/a3-standard.json').read_text(encoding='utf-8'))
ROWS=[(k,label,_standard['native'].get(k,rec),choices,note) for k,label,rec,choices,note in ROWS]
