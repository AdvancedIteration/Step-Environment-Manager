# Step Environment Manager 1.2.0

## 日本語

- ゲーム切り替え時に共有フォルダの解析結果を再利用し、再スキャンの時間を短縮しました。シリーズ番号は 19 を DDR GRAND PRIX、20 を DDR A3、21 を DDR WORLD として扱います。
- コース内の同名曲を収録シリーズで絞り込めるようにしました。「番号 - DDRシリーズ」形式のコースでは、同じシリーズおよびそれ以前の番号付きDDRフォルダから候補を絞り込みます。候補が1曲に絞れる場合は、「問題」フィルターで「参照先を固定可能」を選び、対象コースにチェックを付けて「参照先を一括固定」を押します。変更案を確認して適用すると、難易度やオプションを維持したまま曲指定のみが「グループ名/曲フォルダ名」へ更新されます。
- ダウンロードを中断した際、その時点で適用可能な曲があれば、ここまでの取得分を先に適用するか確認するようにしました。また、「更新情報確認」の横に前回の確認日時を表示します（14日以上経過で黄色、30日以上経過で赤色に変わります）。
- 未完了の楽曲更新が残っている場合は、起動時の自動更新確認を保留します。「その他」→「作業途中の更新…」で対象を選び、「取得済みの曲を先に確認」から完了分の差分確認・適用を行えます。残りの曲は「選択した作業を再開」から取得できます。
- StepManiaで読み込めない可能性のあるファイル名・フォルダ名を、「楽曲・コース管理」タブで確認できるようにしました。
- 譜面とコースの旧難易度表記を一括変換できるようにしました。変更案にはDDRの難易度名と実際にファイルへ保存される表記を併記します。
- 楽曲のダウンロード中も、曲・コースのスキャンを並行して実行できるようにしました（差分の適用はスキャン完了後に行えます）。
- テンキーから送信できるファンクションキーを F1～F24 に拡張し、テーマ側のショートカットと二重に動作しないようにしました。
- 「楽曲アップデート」に「今後の更新から除外」を追加しました。配布元で更新されても取得しない曲を、対象ゲームごとに曲一覧・更新確認・ダウンロードから除外できます。除外設定は「その他」→「除外した曲を管理…」から解除できます。
- 未導入曲の追加時は、指定済みの追加先グループを優先します。既存のシリーズフォルダを1つに特定できる場合は、先頭の番号が異なっていてもそのフォルダを使用します。
- 空き容量が不足した際は楽曲更新を一時停止するようにしました。空き容量を確保した後、「その他」→「作業途中の更新…」から取得済みデータを再利用して再開できます。
- SCH-NOTESKINの検査基準と推奨構成を更新し、OutFox・ITGMania・StepMania間で共有できる互換修正を反映しました。
- DanceStages／Charactersの初版とv1.1（更新版）へのリンクを分け、検査結果に応じた導入手順をヘルプと素材の詳細画面に追加しました。
- ランダム機能（ランダム音源等）を設定した譜面や試聴音源が後から編集されている場合は、試聴データの変換を保留してゲームの起動を続行するようにしました。

## English

- Switching games now reuses scan results for shared folders, shortening rescan times. Series numbers 19, 20, and 21 are recognized as DDR GRAND PRIX, DDR A3, and DDR WORLD, respectively.
- Added series-based filtering for same-name songs in courses. For numbered DDR courses, Manager narrows candidates to the same and earlier numbered DDR folders. When this narrows down to a single match, filter **Issues** by **Unique match by series**, check the target courses, and click **Pin song references**. Reviewing and applying the plan updates song entries to `group/song_folder` paths without changing difficulties or modifiers.
- When a download is interrupted, Manager now asks whether to apply any songs that are already ready to install. The last check timestamp next to **Check updates** turns yellow after 14 days and red after 30 days.
- Startup update checks are held while unfinished song updates remain. Open **Other → Unfinished updates…** and choose **Review downloaded songs first** to review and apply completed downloads, then click **Resume selected task** to fetch the rest.
- Added checks in **Songs & courses** for file and folder names that StepMania may be unable to read.
- Added batch conversion for legacy difficulty names in charts and courses. The change preview shows DDR difficulty names alongside the actual values saved to disk.
- Song and course scans can now run while downloads are in progress (updates can be applied once scanning finishes).
- Expanded keypad function-key assignments to F1–F24 and prevented assigned keys from simultaneously triggering theme shortcuts.
- Added **Exclude from future updates** to **Song updates**, keeping unwanted source entries out of song lists, update checks, and downloads on a per-game basis. Exclusions can be removed via **Other → Manage excluded songs…**.
- Newly installed songs prioritize the configured destination group. When a single matching series folder already exists, Manager reuses that folder even if its leading number differs.
- Song updates now pause automatically when disk space runs low. After freeing up space, resume from **Other → Unfinished updates…** to reuse completed downloads.
- Updated SCH-NOTESKIN verification and recommended layout handling to support compatibility fixes shared across OutFox, ITGMania, and StepMania.
- Added separate links for the DanceStages / Characters Initial Release and v1.1 Update in Help and asset details, along with status-specific installation steps.
- If a chart configured with randomization or its preview audio was modified afterward, Manager now defers preview migration and continues launching the game.

## 한국어

- 게임 전환 시 공유 폴더의 분석 결과를 재사용하여 재스캔 시간을 단축했습니다. 시리즈 번호 19, 20, 21은 각각 DDR GRAND PRIX, DDR A3, DDR WORLD로 인식합니다.
- 코스 내 동명 곡을 수록 시리즈 기준으로 좁혀 찾을 수 있도록 했습니다. 번호가 붙은 DDR 코스에서는 해당 시리즈 및 이전 번호의 DDR 폴더에서 후보를 좁힙니다. 후보가 한 곡으로 특정되면 ‘문제’ 필터에서 **시리즈 기준으로 참조 확정 가능**을 선택하고 대상 코스에 체크한 뒤 **참조 경로 일괄 지정**을 누르세요. 변경안을 확인하고 적용하면 난이도와 옵션은 그대로 유지되고 곡 지정만 `그룹명/곡 폴더명`으로 변경됩니다.
- 다운로드를 중단했을 때 바로 적용 가능한 곡이 있으면, 지금까지 받은 곡을 먼저 적용할지 확인합니다. 또한 **업데이트 정보 확인** 옆에 표시되는 마지막 확인 일시는 14일이 지나면 노란색, 30일이 지나면 빨간색으로 바뀝니다.
- 완료되지 않은 곡 업데이트가 남아 있으면 시작 시 자동 업데이트 확인을 보류합니다. **기타 → 진행 중인 업데이트…**에서 대상을 선택하고 **다운로드한 곡 먼저 확인**으로 완료된 곡의 차이를 확인·적용한 뒤, **선택한 작업 재개**로 나머지 곡을 받을 수 있습니다.
- StepMania에서 읽지 못할 수 있는 파일명과 폴더명을 **곡·코스 관리** 탭에서 확인할 수 있도록 했습니다.
- 채보와 코스의 이전 난이도 표기를 일괄 변환할 수 있도록 했습니다. 변경안에는 DDR 난이도명과 실제로 저장되는 표기를 함께 표시합니다.
- 곡을 다운로드하는 동안에도 곡과 코스를 스캔할 수 있도록 했습니다(업데이트 적용은 스캔이 끝난 뒤에 진행할 수 있습니다).
- 텐키(키패드)에 할당할 수 있는 기능 키를 F1~F24로 확대하고, 테마 단축키와 중복 작동하지 않도록 했습니다.
- **곡 업데이트**에 **이후 업데이트에서 제외** 기능을 추가했습니다. 다운로드할 계획이 없는 배포처의 곡을 게임별로 곡 목록, 업데이트 확인, 다운로드에서 제외할 수 있으며, **기타 → 제외한 곡 관리…**에서 해제할 수 있습니다.
- 미설치 곡을 추가할 때 지정된 추가 대상 그룹을 우선 사용합니다. 해당 시리즈의 기존 폴더가 하나로 특정되면 앞 번호가 달라도 그 폴더를 사용합니다.
- 디스크 여유 공간이 부족하면 곡 업데이트를 일시 중지합니다. 공간을 확보한 뒤 **기타 → 진행 중인 업데이트…**에서 재개하면 다운로드가 완료된 데이터를 재사용합니다.
- OutFox, ITGMania, StepMania에서 공통으로 사용할 수 있는 SCH-NOTESKIN 호환 수정 사항을 검사 기준과 권장 구성에 반영했습니다.
- 도움말과 소재 상세 창에 DanceStages / Characters 초판과 v1.1 업데이트판 링크를 구분해 제공하고, 검사 결과에 따른 설치 안내를 추가했습니다.
- 랜덤 기능(무작위 음원 등)을 설정한 채보나 미리 듣기 음원이 나중에 수정된 경우, 미리 듣기 변환을 보류하고 게임 실행을 계속하도록 개선했습니다.

