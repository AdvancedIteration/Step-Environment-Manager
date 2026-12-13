# SYSTEM SETTINGの初期配置

標準設定をまとめた固定の `.cfg` ファイル一式です。新規環境の導入時や未設定項目の補完に使用し、既存の `.cfg` ファイルは上書きせず不足しているファイルのみを追加します。

ゲーム終了中に、PowerShellで以下を実行します（管理ツールの「推奨設定」タブからも補完できます）。

```powershell
& "Tools/B2L/Install-SystemDefaults.ps1" -OutFoxRoot "対象OutFoxのルート"
```

Save/UserPrefs/DDR A3 - Advanced Iteration に.cfgが1つでもあれば配置しません。既存設定の上書き・不足ファイルの補完・プロフィールの変更は行いません。

## 初期値一覧

| ファイル | 初期値 |
|---|---|
| BoomSync.cfg | BPM Sync |
| CardLoginDefaultSide.cfg | P1 |
| CharacterSync.cfg | Normal |
| DiscoStars.cfg | Normal |
| ExtraStageType.cfg | NORMAL |
| HoldWindowOn.cfg | Off |
| HoldWindowSec.cfg | 0.45 |
| LeagueAuto.cfg | On |
| LeaguePeriod.cfg | 60S |
| LevelConvertGroups.cfg | 現在のグループ別レベル変換指定 |
| Mate1.cfg | None |
| Mate2.cfg | None |
| Mate3.cfg | None |
| NTOption.cfg | On |
| OptionRowBPM.cfg | Name |
| OptionRowComboUnderField.cfg | true |
| OptionRowCutIns.cfg | Off |
| OptionRowEXScore.cfg | Off |
| OptionRowGameplayBackground.cfg | DanceStages |
| OptionRowGoldenLeague.cfg | Bronze |
| OptionRowGrooveRadar.cfg | Wiki |
| OptionRowJudgementAnimation.cfg | Normal |
| OptionRowLevelConvert.cfg | On |
| OptionRowModel.cfg | Gold |
| OptionRowSkillAttack.cfg | Off |
| OptionRowSpeedDisplay.cfg | Off |
| OptionRowStreamMode.cfg | Off |
| OptionSet.cfg | A3 |
| RMStage.cfg | Jacket |
| SkillAttackArea.cfg | JP-40 |
