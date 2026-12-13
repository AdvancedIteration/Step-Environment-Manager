-- =============================================================
-- GOLD RUSH: 音源(AC / CS / DX)をプレーのたびにランダムに選ぶ(2026-09-09)
--
-- 仕組み(→ docs/random-song.md 案 D。実機ログで窓が開いていることを確認済み):
--   ゲームプレイ中の音源は ScreenGameplay::LoadNextSong の中で
--   `GAMESTATE->m_pCurSteps[マスター]->GetMusicPath()` から決まる。
--   その読み取りは **SetupSong(遊ぶ譜面と記録の確定)より後**なので、
--   その間に CurrentSteps を「別の #MUSIC を持つチャート」へ向けると
--   **譜面も記録も元のまま、音源だけ**差し替わる。
--   このファイルは #FGCHANGES 経由でちょうどその窓の中で実行される。
--
-- 音源の運び役(carrier)は GOLD RUSH 自身のチャート。.ssc の #NOTEDATA ごとの
-- #MUSIC を次のように振ってある。**片方だけ直さないこと。**
--   dance-single Beginner -> GOLD RUSH (AC).ogg
--   dance-single Easy     -> GOLD RUSH (CS).ogg
--   dance-single Medium   -> GOLD RUSH (DX).ogg
--   (残りのチャートは (DX)。このファイルが動かなくても DX が鳴るだけで済む)
--
-- IMPORTANT: **安全装置**。SetupSong が済んでいること(possibleDancePoints > 0)を
--            確かめてからでないと差し替えない。エンジンの実行順が将来変わって
--            この .lua が SetupSong より前に来た場合、差し替えると
--            **選んだ難易度と違う譜面を遊ばされる**ため。
--            窓より後に来た場合は差し替えても音に反映されないだけで無害。
-- IMPORTANT: **差し替えている間に CurrentSteps を読む消費者が 1 つある。**
--            `Scripts/03(09) StatsEngine.lua` の InitializeModule が
--            **同じ DoneLoadingNextSong で**走り、そこで読んだ譜面のノーツ数から
--            スコアの満点を計算する。メッセージの配達順は購読順(= アクターの生成順)で
--            決まり、StatsEngine のほうが先に生成されるので**こちらが戻すより前に読まれる**。
--            そのため StatsEngine 側に「MUSIC_SWAP_RESTORE があれば本来の譜面を使う」
--            ガードを入れてある。**この 2 つはセットで、片方だけ消してはいけない。**
--            (実測: EXPERT(386 ノーツ)を Beginner(78)で割ってスコアが 4,948,710 になった)
-- IMPORTANT: **必ず元の CurrentSteps に戻す。** 戻さないとリザルトの難易度表示が
--            ずれる(ハイスコアは SetupSong の時点で確定しているので影響しない)。
--            戻す口は 3 つ(この actor の DoneLoadingNextSong / Off、
--            それとテーマ側 RandomStep/default.lua の保険)。どれも冪等。
-- IMPORTANT: **このファイルは保険。本体は背景側の goldrushbg.lua(#BGCHANGES)。**
--   理由: 曲キャッシュ(Cache/Songs/*.ofcache)は **#FGCHANGES を保存しない**ので、
--   曲フォルダのファイルを 1 つも変更せずに起動するとキャッシュがそのまま使われ、
--   **このファイルは一度も実行されない**(実ファイルで確認: キャッシュに該当タグ 0 件)。
--   一方 #BGCHANGES は SSCLoader::LoadNoteDataFromSimfile が譜面を読むたびに
--   実 .ssc から読み直すので生き残る(文字列 "BGCHANGES" を参照するコードは
--   その関数の 2 か所だけ。"FGCHANGES" は参照ゼロ)。→ docs/random-song.md F-15
--   よって **抽選も差し替えも goldrushbg.lua が行い**、こちらは
--   「背景が走らなかった回」だけ本体として働く。両方走っても
--   MUSIC_SWAP_RESTORE を見て二重に差し替えない。
--   **goldrushbg.lua の VARIANTS と名前・並び・運び役の難易度を揃えること。**
-- IMPORTANT: `os` は使えない(SM の Lua サンドボックスに無い)。乱数は math.random。
-- IMPORTANT: **止めたいときは .ssc の #FGCHANGES 行を消す**(または下の ENABLE を false)。
-- =============================================================

local ENABLE = true

local VARIANTS = {
	{ name = "AC" },
	{ name = "CS" },
	{ name = "DX" },
}

-- 「音源の運び役」= その変種の .ogg を #MUSIC に持たせてあるチャート。
-- **goldrushbg.lua の CARRIER と .ssc の #NOTEDATA ごとの #MUSIC に必ず揃えること。**
-- IMPORTANT: **運び役は今遊んでいる譜面と同じ StepsType から選ぶ。**
--   GAMESTATE:SetCurrentSteps の Lua バインディングは SetCompatibleStyleOrError を通り、
--   StepsType が現在の Style と違うと luaL_error を投げる(AutoSetStyle=false のため)。
--   → docs/random-song.md F-16
local CARRIER = {
	StepsType_Dance_Single = { AC = "Difficulty_Beginner", CS = "Difficulty_Easy",   DX = "Difficulty_Medium" },
	StepsType_Dance_Double = { AC = "Difficulty_Easy",     CS = "Difficulty_Medium", DX = "Difficulty_Hard"   },
}

local function Say(s) Trace("[RandMusic] " .. tostring(s)) end

-- 戻す処理。どこから何回呼ばれてもよい。
-- IMPORTANT: **成功したときだけ退避を捨てる。** 先に捨てると、失敗したときに
--            残りの復帰口(この actor の On/Off、テーマ側 RandomStep の保険)と
--            StatsEngine のスコア満点ガードが**同時に全部無効になる**。
local function Restore(where)
	local r = MUSIC_SWAP_RESTORE
	if r == nil then return end
	local ok, err = pcall(function() GAMESTATE:SetCurrentSteps(r.pn, r.steps) end)
	if ok then MUSIC_SWAP_RESTORE = nil end
	Say(string.format("復帰(%s) %s", where, ok and "ok" or ("例外(退避は残す): " .. tostring(err))))
end

local ok, err = pcall(function()
	if not ENABLE then return end

	-- 背景側が置いた選択を**必ず読んで消す**(古い値を次のプレーへ持ち越さないため)。
	-- 差し替え済みで早期 return する経路でも消えるよう、いちばん先に行う。
	local want, wantKey = nil, nil
	pcall(function()
		local env = GAMESTATE:Env()
		want, wantKey = env["GoldRushVariant"], env["GoldRushVariantKey"]
		env["GoldRushVariant"], env["GoldRushVariantKey"] = nil, nil
	end)

	-- IMPORTANT: **本体は背景側(#BGCHANGES の goldrushbg.lua)。こちらは保険。**
	--   あちらが先に走って差し替え済みなら、ここは何もしない(二重差し替えの防止)。
	--   ここが本体として働くのは「背景が走らなかった回」だけ。
	if MUSIC_SWAP_RESTORE ~= nil then
		Say("背景側が既に差し替え済み(" .. tostring(want) .. ")。何もしません")
		return
	end

	local song = GAMESTATE:GetCurrentSong()
	if song == nil then Say("song が nil。何もしません") return end

	local pn = GAMESTATE:GetMasterPlayerNumber()

	-- 安全装置: SetupSong が済んでいるか
	local dp = -1
	local okdp, v = pcall(function()
		return STATSMAN:GetCurStageStats():GetPlayerStageStats(pn):GetPossibleDancePoints()
	end)
	if okdp and type(v) == "number" then dp = v end
	if dp <= 0 then
		Say("SetupSong より前(possibleDP=" .. dp .. ")。安全のため何もしません")
		return
	end

	local orig = GAMESTATE:GetCurrentSteps(pn)
	if orig == nil then Say("CurrentSteps が nil。何もしません") return end

	-- 運び役は**今遊んでいる譜面と同じ StepsType**から選ぶ(F-16)
	local st = nil
	pcall(function() st = orig:GetStepsType() end)
	local map = st and CARRIER[st] or nil
	if map == nil then
		Say("この StepsType には運び役がありません(" .. tostring(st) .. ")。何もしません")
		return
	end

	-- ▼ 変種の決定(ここに来るのは背景側が差し替えなかったときだけ)
	-- 背景の絵だけ出て音源の差し替えに失敗した場合は Env の値に合わせる。
	-- 背景そのものが走らなかった場合(BGBrightness=0 / StaticBackground /
	-- BeginnerHelper 等)は Env が空なので、音源だけこちらで抽選する
	-- (絵が出ていないので不整合は見えない)。
	local pick = nil
	if wantKey == song:GetSongDir() then
		for _, v in ipairs(VARIANTS) do if v.name == want then pick = v end end
	end
	if pick == nil then
		-- 運び役が実在する変種だけから引く
		local pool = {}
		for _, v in ipairs(VARIANTS) do
			if song:GetOneSteps(st, map[v.name]) ~= nil then pool[#pool + 1] = v end
		end
		if #pool == 0 then Say("運び役のチャートが 1 つも引けません。何もしません") return end
		pick = pool[math.random(1, #pool)]
		Say("背景側の選択が使えないので音源だけ独自に抽選(want=" .. tostring(want) .. ")")
	end

	local carrier = song:GetOneSteps(st, map[pick.name])
	if carrier == nil then
		Say("carrier のチャートが見つかりません(" .. tostring(st) .. "/" .. tostring(map[pick.name]) .. ")。何もしません")
		return
	end

	local oks, errs = pcall(function() GAMESTATE:SetCurrentSteps(pn, carrier) end)
	if not oks then
		Say("SetCurrentSteps が例外(差し替えません): " .. tostring(errs))
		return
	end
	MUSIC_SWAP_RESTORE = { pn = pn, steps = orig }

	Say(string.format("%s を選択。pn=%s  遊ぶ譜面=%s/%s  音源の運び役=%s  possibleDP=%d  背景から=%s",
		pick.name, tostring(pn), tostring(st), tostring(orig:GetDifficulty()),
		tostring(map[pick.name]), dp, tostring(want == pick.name)))
end)
if not ok then Say("例外: " .. tostring(err)) end

return Def.Actor{
	DoneLoadingNextSongMessageCommand = function(self) Restore("DoneLoadingNextSong") end,
	OnCommand  = function(self) Restore("OnCommand") end,
	OffCommand = function(self) Restore("OffCommand") end,
}
