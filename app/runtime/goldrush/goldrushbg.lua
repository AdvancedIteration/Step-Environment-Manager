-- =============================================================
-- GOLD RUSH: 背景動画と音源を同じ変種(AC / CS / DX)にそろえてランダムに選ぶ(2026-09-10)
--
-- このファイルは .ssc の
--   #BGCHANGES:0.000=goldrushbg.lua=1.000=0=0=0=StretchNormal====;
-- から読まれる。**抽選も音源の差し替えも、まずここが行う。**
--
-- 実行順は exe の逆アセンブルで確定済み(すべて ScreenGameplay::LoadNextSong の中):
--   0x881bce  SetupSong                          <- 遊ぶ譜面と記録がここで確定する
--   0x882a23  Background::LoadFromSong           <- **このファイル**
--   0x882aee.. LifeMeter/ScoreDisplay::OnLoadSong <- どれも ret だけのスタブ(何も読まない)
--   0x882b6f  Foreground::LoadFromSong           <- randommusic.lua(保険)
--   0x882bfd  AutoKeysounds::PopulateKeySounds   <- 音源のパスがここで確定する
--   0x882c8a  Broadcast("DoneLoadingNextSong")   <- ここで CurrentSteps を戻す
--
-- IMPORTANT: **音源の差し替えを #FGCHANGES(randommusic.lua)だけに頼ってはいけない。**
--   曲キャッシュ(Cache/Songs/*.ofcache)は **#BGCHANGES も #FGCHANGES も保存しない**
--   (実ファイルで確認: 該当タグ 0 件)。曲フォルダのファイルを 1 つも変更せずに
--   起動するとキャッシュがそのまま使われ、**曲ヘッダ由来の #FGCHANGES は消える**。
--   一方 #BGCHANGES は SSCLoader::LoadNoteDataFromSimfile が譜面を読むたびに
--   **実 .ssc から読み直す**ので生き残る(文字列 "BGCHANGES" を参照するコードは
--   この関数の 2 か所だけ。"FGCHANGES" は参照ゼロ)。→ docs/random-song.md F-15
--   → **こちらを本体、randommusic.lua を保険**にしてある。
--
-- IMPORTANT: **運び役は必ず「今遊んでいる譜面と同じ StepsType」から選ぶ。**
--   `GAMESTATE:SetCurrentSteps` の Lua バインディングは SetCompatibleStyleOrError を通り、
--   StepsType が現在の Style と違うと **luaL_error を投げる**
--   (metrics.ini の AutoSetStyle=false のため。rva 0x1dbfa0 / 0x1db4e0 で確認)。
--   DOUBLE で SINGLE の譜面を渡すと差し替えが必ず失敗し、**絵だけランダムになって音とズレる**。
--   → docs/random-song.md F-16
--
-- IMPORTANT: **必ず Def.* のテーブルを返すこと。** nil / テーブル以外 / Class 不正は
--            "must return a table" の LUA_ERROR で Abort/Retry/Ignore ダイアログになる。
--            これがこの実装で唯一「起動を止められる」経路。
-- IMPORTANT: **返すのは Sprite(= LoadActor の戻り値)。ActorFrame で包まないこと。**
--            engine は BackgroundEffects/StretchNormal.lua の
--            `LoadActor(Var "File1") .. { OnCommand=... }` としてこの戻り値を使う。
--            ActorFrame を返すと scale_or_crop_background() が幅 0 に当たり、
--            play() と effectclock("music") も子に伝播しない。
-- IMPORTANT: **LoadActor には拡張子まで書く。** 省くと "GOLD RUSH (AC)" が
--            .avi と .ogg の 2 件に当たり BROKEN_FILE_REFERENCE ダイアログになる。
-- IMPORTANT: **CurrentSteps は必ず戻す。** 戻す口はテーマ側
--            BGAnimations/ScreenGameplay decorations/RandomStep/default.lua の
--            DoneLoadingNextSongMessageCommand(実機で発火を確認済み)と
--            randommusic.lua の actor。どちらも冪等で、**成功したときだけ退避を捨てる**。
--            戻せなくてもハイスコアは無事(記録は SetupSong 時点で確定済み)。
-- IMPORTANT: **Scripts/03(09) StatsEngine.lua の MUSIC_SWAP_RESTORE ガードとセット。**
--            外すとスコアが壊れる(実績: EXPERT を Beginner のノーツ数で割って 4,948,710)。
-- IMPORTANT: 止めたいときは **.ssc の #BGCHANGES 行を消す**(または下の ENABLE を false)。
-- =============================================================

local ENABLE = true

-- 変種ごとの背景動画。**randommusic.lua の VARIANTS と名前・並びを揃えること。**
local VARIANTS = {
	{ name = "AC", file = "GOLD RUSH (AC).avi" },
	{ name = "CS", file = "GOLD RUSH (CS).avi" },
	{ name = "DX", file = "GOLD RUSH (DX).avi" },
}

-- 「音源の運び役」= その変種の .ogg を #MUSIC に持たせてあるチャート。
-- **.ssc の #NOTEDATA ごとの #MUSIC と 1 対 1 で対応させること。**
-- ここに無い StepsType では差し替えを行わず、絵も既定に倒す。
local CARRIER = {
	StepsType_Dance_Single = { AC = "Difficulty_Beginner", CS = "Difficulty_Easy",   DX = "Difficulty_Medium" },
	StepsType_Dance_Double = { AC = "Difficulty_Easy",     CS = "Difficulty_Medium", DX = "Difficulty_Hard"   },
}
-- 差し替えなかったときに実際に鳴る音源(= その譜面自身の #MUSIC)の変種。
local FALLBACK_VARIANT = "DX"

local function Say(s) Trace("[RandBG] " .. tostring(s)) end

-- 差し替えなかった場合に鳴る変種を、運び役の対応表から逆引きする。
local function DefaultVariantFor(st, diff)
	local map = CARRIER[st]
	if map then
		for name, d in pairs(map) do
			if d == diff then return name end
		end
	end
	return FALLBACK_VARIANT
end

local function VariantByName(name)
	for _, v in ipairs(VARIANTS) do if v.name == name then return v end end
	return nil
end

local actor = nil

local ok, err = pcall(function()
	if not ENABLE then Say("ENABLE=false。何もしません") return end

	local song = GAMESTATE:GetCurrentSong()
	if song == nil then Say("song が nil。何もしません") return end
	local dir = song:GetSongDir()          -- "/Songs/.../GOLD RUSH/" 末尾に / が付く

	local function Exists(v) return FILEMAN:DoesFileExist(dir .. v.file) end
	local function Video(v)
		if v and Exists(v) then return LoadActor(dir .. v.file) end
		return nil
	end

	-- ステージごとに変わる種。1 回のロードで複数回呼ばれたことの判定と、
	-- math.random が起動直後に seed されていない場合の保険を兼ねる。
	local seed = nil
	pcall(function() seed = GAMESTATE:GetStageSeed() end)
	local env = nil
	pcall(function() env = GAMESTATE:Env() end)

	-- ▼ 同じロードで 2 回目以降に呼ばれた場合(#BGCHANGES は譜面を読み直すたびに
	--   追記されるので、1 プレー中に複数回インスタンス化され得る)。
	--   **抽選も差し替えもやり直さず、同じ動画だけ返す。**
	if env ~= nil and seed ~= nil and env["GoldRushBGSeed"] == seed and env["GoldRushVariant"] ~= nil then
		local same = VariantByName(env["GoldRushVariant"])
		actor = Video(same)
		Say("同じロードでの 2 本目以降。抽選せず " .. tostring(env["GoldRushVariant"]) .. " を再利用")
		return
	end

	-- ▼ 今遊んでいる譜面
	local pn   = GAMESTATE:GetMasterPlayerNumber()
	local orig = GAMESTATE:GetCurrentSteps(pn)
	local st, diff = nil, nil
	if orig ~= nil then
		pcall(function() st = orig:GetStepsType() end)
		pcall(function() diff = orig:GetDifficulty() end)
	end
	local map = st and CARRIER[st] or nil

	-- ▼ 候補: 動画が実在し、かつ運び役のチャートも引けるもの
	local pool = {}
	if map ~= nil then
		for _, v in ipairs(VARIANTS) do
			if Exists(v) and song:GetOneSteps(st, map[v.name]) ~= nil then pool[#pool + 1] = v end
		end
	end

	if #pool == 0 then
		-- 差し替えができない。**鳴る音源に合わせた絵だけ**出して食い違いを防ぐ。
		local name = DefaultVariantFor(st, diff)
		actor = Video(VariantByName(name))
		Say(string.format("運び役が使えないので %s に固定(StepsType=%s 難易度=%s)",
			name, tostring(st), tostring(diff)))
		return
	end

	-- ▼ 抽選。StageSeed を混ぜて、起動直後の 1 曲目でも偏らないようにする。
	local n = math.random(1, #pool)
	if seed ~= nil and type(seed) == "number" then
		n = (((n - 1) + seed) % #pool) + 1
	end
	local pick = pool[n]

	-- ▼ 音源の差し替え
	local swapped, why = false, nil
	if MUSIC_SWAP_RESTORE ~= nil then
		why = "既に差し替え済み"
	else
		-- 安全装置: SetupSong が済んでいる(= 遊ぶ譜面と記録が確定している)ことを確かめる。
		-- 済んでいないのに差し替えると**選んだ難易度と違う譜面を遊ばされる**。
		local dp = -1
		local okdp, v = pcall(function()
			return STATSMAN:GetCurStageStats():GetPlayerStageStats(pn):GetPossibleDancePoints()
		end)
		if okdp and type(v) == "number" then dp = v end
		if dp <= 0 then
			why = "SetupSong より前(possibleDP=" .. dp .. ")"
		else
			local carrier = song:GetOneSteps(st, map[pick.name])
			local oks, errs = pcall(function() GAMESTATE:SetCurrentSteps(pn, carrier) end)
			if oks then
				MUSIC_SWAP_RESTORE = { pn = pn, steps = orig }
				swapped = true
				Say(string.format("%s を選択 -> %s / 音源も差し替え pn=%s 遊ぶ譜面=%s/%s 運び役=%s possibleDP=%d 候補=%d本 seed=%s",
					pick.name, pick.file, tostring(pn), tostring(st), tostring(diff),
					tostring(map[pick.name]), dp, #pool, tostring(seed)))
			else
				why = "SetCurrentSteps が例外: " .. tostring(errs)
			end
		end
	end

	if not swapped then
		-- 差し替えられなかった。**鳴る音源に合わせた絵**に倒す。
		pick = VariantByName(DefaultVariantFor(st, diff)) or pick
		Say(string.format("音源を差し替えられないので %s に固定(%s)", pick.name, tostring(why)))
	end

	actor = Video(pick)

	-- ▼ 保険側(randommusic.lua)へ選択を渡す。書き込みに失敗しても絵は出す。
	pcall(function()
		local e = GAMESTATE:Env()
		e["GoldRushVariant"]    = pick.name
		e["GoldRushVariantKey"] = dir
		e["GoldRushBGSeed"]     = seed
	end)
end)
if not ok then Say("例外: " .. tostring(err)) end

-- 何かあっても**必ずテーブルを返す**。engine が lua の実行時エラー時に
-- 差し込むのと同じ「空の Actor」に落とすだけ。
return actor or Def.Actor{}
