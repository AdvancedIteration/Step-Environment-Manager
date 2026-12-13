"""Human-readable labels and summaries; internal keys stay unchanged."""
import re
NAMES={'Vsync':'垂直同期（VSync）','Theme':'使用テーマ','CurrentGame':'ゲームの種類','Announcer':'アナウンサー','CoinMode':'料金モード','SongsPerPlay':'1プレイの曲数','AutoPlay':'オートプレイ','GimmickMode':'OutFoxのテーマ拡張','EventMode':'イベントモード','MenuTimer':'メニュータイマー','OnlyDedicatedMenuButtons':'メニュー専用ボタンのみ使用','TimingWindowScale':'判定時間の倍率','TimingWindowAdd':'判定時間への加算','AllowExtraStage':'本体側のEXTRA STAGE','VideoRenderers':'描画方式','FastLoad':'高速起動','FastLoadAdditionalSongs':'追加曲の高速読込','BoomSync':'背景のBPM同期','CardLoginDefaultSide':'カード受付の初期プレイヤー','CharacterSync':'キャラクター同期','DiscoStars':'背景の星演出','ExtraStageType':'EXTRA STAGEの種類','HoldWindowOn':'フリーズアロー補助','HoldWindowSec':'フリーズアロー補助時間','LeagueAuto':'リーグ自動更新','LeaguePeriod':'リーグ開催期間','LevelConvertGroups':'グループ別レベル換算','Mate1':'RIVAL 1','Mate2':'RIVAL 2','Mate3':'RIVAL 3','NTOption':'矢印オプション','OptionRowBPM':'BPM表示','OptionRowComboUnderField':'コンボ表示位置','OptionRowCutIns':'カットイン','OptionRowEXScore':'EXスコア表示','OptionRowGameplayBackground':'プレイ背景','OptionRowGoldenLeague':'ゴールデンリーグ表示','OptionRowGrooveRadar':'グルーヴレーダー','OptionRowJudgementAnimation':'判定表示の演出','OptionRowLevelConvert':'レベル換算','OptionRowModel':'筐体スキン','OptionRowSkillAttack':'SkillAttack連携','OptionRowSpeedDisplay':'速度表示','OptionRowStreamMode':'配信モード','OptionSet':'使用できるオプション','RMStage':'ランダム背景の種類','SkillAttackArea':'SkillAttack地域','TimingMode':'判定方式','DDRSeriesOnly':'選曲・コースの表示対象'}
def label(key):
    from setup_i18n import language
    if key=='Vsync' and language()!='ja':return 'VSync'
    return NAMES.get(key,key) if language()=='ja' else re.sub(r'(?<=[a-z])(?=[A-Z])',' ',key.replace('OptionRow',''))
def value(key,raw):
    if raw is None:return '未設定'
    text=str(raw).strip()
    if key=='LevelConvertGroups':
        groups=[line.split('\t')for line in text.splitlines()if line.startswith('G\t')]
        return f'{len(groups)}グループ中、{sum(x[-1]=="1"for x in groups)}グループで換算'
    return text.replace('\n',' / ')[:180] or '未設定'
def reason(key):
    return {'Vsync':'画面の更新に描画を合わせます。通常はONを推奨します。OFFも選択できます。','TimingMode':'ENGINEはゲーム本体標準の判定、DDRはテーマ側のDDR近似判定を使用します。','DDRSeriesOnly':'全曲を表示するか、DDRシリーズ・段位のみを表示するかを切り替えます。','FastLoad':'本ツールでの曲更新後は一時的にOFFになり、読み込み完了後にONへ戻ります。','LevelConvertGroups':'指定した曲グループの表示レベルを換算します。','CoinMode':'家庭用（HOME）・フリープレイ（FREE PLAY）・クレジット制（PAY）の動作を切り替えます。'}.get(key,'選択したプリセットの推奨値です。現在の設定を維持する場合は、適用せずに閉じてください。')
