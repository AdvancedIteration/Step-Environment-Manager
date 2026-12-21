Step Environment Manager

Getting started and choosing a game
--------------------------------------------------
PURPOSE
Manage A3 AI assets, settings, song/course references, supported B2L hardware, scores and game launch. Supported engines: OutFox 0.4.19/0.5.0, ITGMania and StepMania 5.1-new. Requires 64-bit Windows 10/11; Python is included. Game executables and commercial song data are not supplied.

FIRST USE
1. Extract the entire package, keeping app and docs together. Run Launch-Step-Environment-Manager.cmd.
2. Use + to select the executable. Multiple installations of the same engine are allowed.
3. Choose its icon/name at the top. Every tab edits that same selected game. Switching discards unapplied plans.
4. Open the active game icon to inspect EXE, Save, Theme and actual song locations. If your active Save is in Roaming or another location, explicitly choose the folder containing the active Preferences.ini.
5. Check assets, then review and apply only the required changes. Leave B2L OFF for normal launch; vJoy is unnecessary.

LANGUAGE AND COMMON CONTROLS
Change the language dropdown in the top toolbar. Confirm with OK to reopen, or Cancel to retain the current language. Unapplied edits are discarded. Translated captions do not rename songs, files, GENRE values or preference keys. Disabled buttons indicate ongoing work, missing prerequisites or unsupported settings. Close the game before applying or restoring files.

COMMON OPERATIONS
Use + beside the game icons to add a game. Click the active game again for details; ? opens Help. Asset inventory checks presence and locations without A3 AI patches; A3 AI compatibility checks the theme-specific configuration. Tohoku EVOLVED randomization is OutFox only.

UPDATES AND REPAIR
Song and course issues use parallel tabs. Numbered DDR groups can open Song updates from the context menu or details. The original list state is retained; use Return to issues. Missing source matches are never guessed. Batch updates hold ambiguous local matches and continue with resolved songs. Resolve held songs and run them again.

SAVE SHARING
Calculation shows its phase and elapsed time and can be cancelled without changing real saves. Review profile/machine record names and source/destination game counts. File paths are optional details. Review the summary before applying.

Manager opens Song updates first, followed by Songs & courses. Use Assets and Recommended settings for initial setup or rechecks.

Theme assets & installation
--------------------------------------------------
CHECK MODES
Selecting a game reads its active theme's Manager definition. A3 AI opens its compatibility checks; other themes with a definition open their asset requirements. Without a definition, generic Asset inventory is used. You may also change the mode manually.
• Asset inventory checks the presence and actual locations of NoteSkins, DanceStages, Announcers and Characters. Presence does not guarantee theme compatibility.
• Theme asset requirements checks the assets declared in the theme's Manager/theme.json.
• A3 AI compatibility compares known content and checks group layout and supported compatibility adjustments. The OutFox 0.5 executable patch requires its allowlisted build hash.
Press Check, then double-click an item for detected locations or repair instructions. Checking alone never writes assets or settings.

INSTALL ASSETS
1. Open an asset's details, then choose Source / asset ZIP. Generic mode omits the A3 AI-specific DDR SELECTION movies.
2. Open its source. For SCH, choose the non--Legacy files. DanceStages and Characters have source links.
3. Select a movie or SCH ZIP. Review destinations, overwrites and games sharing the assets, then apply. Movies go into the theme's DDRSe; SCH goes into the engine's actual NoteSkins. Unsafe or duplicate archive paths are rejected.
4. Only SCH installation from A3 AI compatibility applies the known A3 AI compatibility adjustments. Inventory/Theme requirement modes install without those adjustments.
5. Recheck refreshes the status. Restore selected asset installation undoes that asset's latest installation. Files edited since installation are not overwritten by restoration.

OPTIONAL SONG FEATURES
Tohoku EVOLVED final-step randomization is OutFox only. It cannot be applied to ITGMania or StepMania. GOLD RUSH selects matching audio/video sets. Check the required chart data and theme support in each details window before applying a plan.

ASSET DETAILS
Settings in this window appears first. Current status uses counts and a summary. Open Restore / technical information → Full check evidence for long file lists. Source / asset ZIP is inside the selected asset details, using sources in the active theme's Manager/theme.json. Assets without a source definition do not show this button.

Group layout / folder names
--------------------------------------------------
PURPOSE
Rename Songs/Courses groups as “number - DDR release” for release ordering, updating save/course references together. This does not merge songs or recalculate scores.

PROCEDURE
1. Open Group layout in Assets; scroll the list if needed.
2. Compare current name, release and new name, then select a row.
3. Correct the release or choose Manual for unrecognized names.
4. Edit the new name and click Update this row. Example: 03 - DDR 3rdMIX - Korean Version.
5. Check only groups to change; exclude custom groups to retain.
6. Add other installations sharing the same physical song/course folders. Automatic discovery does not search every drive.
7. Review the plan, reference-file count and target installations.
8. Close OutFox/reception and apply. Verify display and records in the game.

LIMITS / RESTORE
Regional variants remain separate. Existing folders are not overwritten or merged. Collisions, invalid names, linked layouts or signed saves can block changes. Record values and chart IDs are retained. Restore reverses the operation unless later gameplay/edits prevent it.

Additional song features
--------------------------------------------------
PURPOSE
Set up GOLD RUSH audio/video edition randomization and Tohoku EVOLVED final-jump randomization. Compatible charts/media must already exist.

PROCEDURE
1. Open the song under Additional song features on Assets. Check locations and missing content.
2. To repair an existing layout, review and apply Use recommended layout. GOLD RUSH references are aligned to existing media names.
3. For data split across folders, open Create a recommended copy.
4. Select the source group and normally keep originals. Enable Merge save data only when needed.
5. Review destination/changes, apply, then verify display, playback and records in OutFox.

SAVES / RESTORE
Without merging, no records transfer to the new song. With merging, verified identical charts are compared using DDR A3 scores derived from judgments. Unconvertible records are not guessed. Moving originals aside removes them from selection and requires reviewing precautions. Restore/test operations are in details; test profiles are unnecessary for normal installation.

Presets and initial values
--------------------------------------------------
RECOMMENDATIONS AND APPLY
Selecting a preset updates the recommendation column. Use recommended values copies editable, displayed recommendations into the staged values. Apply changes reviews before/after and saves.
Apply asks whether to activate the target Theme only when it differs from the game's active Theme. Yes includes Theme activation in the change plan; No keeps the active Theme and prepares only the target's settings. Identical Themes do not prompt. Column headings stay fixed while the settings body scrolls. Use the adjacent Assets & installation tab for assets.
Theme-specific dropdowns use choices declared by the Theme, keeping labels separate from saved values. Undeclared choices are read-only and excluded from Recommend and application. A3 AI RIVAL and level-conversion rows are excluded here without changing their saved values; configure them in-game.

CURRENT VALUES AND PLANS
The selected game's Preferences.ini and theme settings are used. Green means recommended, amber optional, blue staged. Choosing a value does not save it. Apply changes reviews and saves the difference. Unsupported keys are not invented. Resolution, sync offsets and device bindings are not uniformly changed. Dedicated-menu-only input is not recommended until P1's dedicated menu and Start bindings exist.

PRESETS
Presets are read from Theme/Manager/theme.json (and app/presets/*.json). A3 AI Standard uses TIMING MODE=ENGINE and all groups. DDR Fidelity uses DDR timing and DDR-only content. Selection alone writes nothing; JSON supplies data only and never executes scripts.

NEW AND MISSING VALUES
Initial values / support reports supported native keys and unset theme settings. Fill missing settings adds only absent theme values, preserving every existing value. A new RMStage defaults to Random Movies; an existing Jacket value remains intact. Read descriptions of theme-managed settings, which may override the engine equivalent.

UNDO
Restore previous state uses the matching settings backup (preset transactions are backed up under app/backups/content). Later independent edits block an overwriting restore.

NATIVE SETTINGS
Open Native settings to compare current values with defaults generated by this exact build. Double-click a supported key, edit its value, review and apply. Theme/Manager-owned keys show their owner. Unverified builds/keys cannot be edited here. Preferences.ini is backed up first.

MANAGER CONFIGURATION BACKUPS
Changes to registration/source settings leave content-hashed copies under app/backups/manager-settings. Close Manager and copy the matching backup to its original filename in app to restore configuration. Use each page's Restore control for installed assets, songs and saves.

FIRST ENGINE START
For a new installation, select dance and configure basic game inputs before using A3 AI. Existing playable configurations are retained.

Songs & courses
--------------------------------------------------
PURPOSE
List song metadata, assign genres in batches, compare duplicates and inspect unplayable songs/reference issues. Row focus here is separate from game song selection.

START
1. Open Songs & courses, confirm the first scan with OK, and wait for progress/counts to finish.
2. Choose Genre, Duplicate songs or Unplayable songs & references.
3. Filter by group, genre, status, candidate, origin or search text.
4. Check songs to process. Check all displayed selects only visible results; focus is not a check mark.

GENRES
For one value across the batch, select a preset or type text, then Apply entered genre. For per-song suggestions, Apply candidates. Review before/after in the plan window and Apply changes to save.
Save preset keeps a reusable choice; it does not edit songs. Switching A3/WORLD rules/subdivision does not save. Verify candidate accuracy. Update genre data uses the network; rescan to use the results.

DUPLICATES / ISSUES
Compare classifications and charts before moving duplicates aside. Issues initially show warnings: Warning means potentially unplayable; Attention means missing specified files/behavior differences; Check includes automatic selection. Change the status filter for lower-priority items.
Duplicates opens with Exact match. Use the status menu to find different audio, title-only matches and other differences. Open the song details to see each comparison. Song issues starts with warnings. Choose DanceStage video to see songs whose stage cannot load the expected video. Genre suggestions include NIJISANJI Dance Club and possible Variety covers that require source verification.

DETAILS / RESTORE
Right-click to open folders; double-click for details. Moving aside removes songs from selection. Restore edits/moved songs reverses operations unless later edits block safe restoration.

INITIAL SCAN
Opening Songs & courses asks to scan. OK starts the scan; Cancel returns to Assets. A completed scan is reused for the current game during this Manager session. Changing games or restarting Manager requires a new scan.

SONG DETAILS
Double-click a row in any Songs & courses list or Song updates, or choose Song details from its context menu. The course-reference search candidate list also provides it on right-click. Basic information prefers a jacket, falling back to a banner with its aspect ratio preserved. SINGLE/DOUBLE levels come from local charts. A dash means no chart; Not retrieved means chart metadata is not yet available.
Click the group name to open its group folder, the simfile name to open that file, or the song title in Song / artist to open the song directory.
Select a genre preset or enter text, then Save, review the changes, and OK to apply. No genre removes the tag. All SM/SSC files are updated with backups. Use restoration in Songs & courses to undo. Uninstalled songs and DWI-only songs cannot be edited here.
References & issues contains scan findings and duplicate comparisons. DanceStage movie provides movie inspection and placement controls. Unscanned songs are explicitly marked as not checked. Technical information contains raw data for diagnosis.

Controllers and B2L integration
--------------------------------------------------
NORMAL FOOT PANELS AND HAND CONTROLLERS
1. Select the game, then Controllers → Configure controllers / features.
2. Select the type and input method. Use directinput for supported USB gamepads/panels such as L-Tek; use keyboard for devices that emit keyboard input.
3. Choose the active P1/P2 devices, press Test input and press a physical button/panel. A four-panel device does not need a Start button.
4. Existing Joy is the number currently saved in that game's direction mappings. It is inferred when unambiguous. If blank, inspect the appropriate side in Save/Keymaps.ini or recreate the game mapping first. The current detected number is not blindly treated as the previous number.
5. Enable the pre-launch check and save. Saving the profile alone does not change the game's key mappings.
6. Check/correct Joy numbers performs a manual check. Manager launch also checks USB identities and corrects only known devices' numbers, preserving button numbers and keyboard bindings and backing up the previous files.
7. The first correction and corrections after independent keymap edits require reviewing the plan. Missing/ambiguous devices or collisions with unregistered bindings stop the operation. Keyboard mode performs no Joy correction. Changed USB identity requires registration again.

KEYPAD AND CARD EXTRAS
Select only the supported keypad/card features you need. The B2L preset initially selects both. Profiles are saved per game; without extras, the old B2L setup area is collapsed.
Extras use the currently supported B2L configuration, not arbitrary retail keypads/readers. Register the supported devices/configuration in the detailed B2L controls.
Keypad conversion requires vJoy. Card-only operation and normal panel Joy correction do not require it.
Keypad mode uses the existing B2L Joy path and disables the normal-panel correction to avoid double renumbering. Mixed automatic tracking of an unrelated panel and B2L keypad is outside this configuration.
The launch integration switch controls helper reception. Reception-start controls are hidden when no extras are selected. Initial physical input, unplug/reconnect and reboot behavior must be checked on the actual hardware.

Launch, B2L and save sharing
--------------------------------------------------
NORMAL LAUNCH
Choose a game at the top and open Launch & save sharing. With B2L OFF, press the button naming that game. Normal launch needs neither B2L nor vJoy. Existing launch profiles and shortcuts remain usable.

B2L
Enable B2L only when needed, then choose the expanded connection layout. For first use: diagnose on the B2L tab, review and apply. Review synchronization if Joy numbers/layout change. Reception-only start is available. Registration confirmation checks the selected executable, foreground window, session and 1P/2P registration owner. Test actual cards and keypad input on each side; a diagnostic alone does not prove input works.
Owned reception stops after game exit. Stop this manager's reception leaves the game running and does not stop someone else's session.

SAVE SHARING
1. Expand Configure save sharing and select at least two registered games. Duplicate physical Save folders cannot be selected.
2. Review the plan calculated on isolated copies, including created profiles and every destination, then apply.
3. Matching profile GUIDs, machine scores and theme records are shared. Initial counts use the larger value; later runs merge changes since the baseline. Best-score regressions stop the operation. Unconvertible information remains in original backups. Signed profiles are not rewritten.
4. Native Preferences, Keymaps, card assignments, coin history and PASELI usage totals are not shared.
5. Pre-launch sync is optional and initially OFF. ON backs up and synchronizes the selected group at each launch. Restore save sharing undoes a transaction unless later play/editing has changed its outputs.

FASTLOAD
Only Manager-owned song/course changes trigger invalidation. Before an unread game launches, FastLoad and its supported Additional equivalent are OFF. The theme restores ON after a post-load screen is reached. Interrupted startup is not acknowledged and retries loading next time. With no update, launch uses ON. Changes made outside Manager are not detected.

Save sharing and restoration
--------------------------------------------------
PURPOSE
Choose two or more registered engines to synchronize scores in each engine’s own format and song paths. Their Save folders remain separate. A matching GUID identifies a player; names alone do not.

PROCEDURE
1. Close all games and expand save sharing under Launch & save sharing.
2. Select the participants. The same physical Save cannot be selected twice.
3. Review the synchronization plan, including destinations and new profiles, then apply.
4. Check the records in each game. Enable optional synchronization before launch only after manual verification. It is OFF initially.

SHARED INFORMATION
Song/course bests, play counters, machine records and Theme flare clears are converted and merged. Counters use the largest initial value, followed by changes since the previous synchronization. A detected personal-best regression stops the operation.
Other DDR*.lua settings use the newest modification time for each file. GUID-specific settings such as screen filters also use the latest file; numeric MyGrooveRadar values retain the maximum. If the same setting was edited differently in two games, decide which version to keep before synchronization.
Each game retains its card assignments; newly created profiles receive no copied card number. Guest settings, Preferences, Keymaps, hardware configuration, coin history and PASELI bookkeeping are excluded. Signed profiles are rejected because signatures cannot be regenerated. Original data remains in backups.

RESTORE
Close the games and choose Restore before sharing. Select the operation after checking its games, time and destinations. Restoration stops if records changed through play or editing after synchronization. Backups remain under app/backups/save-sync.

Troubleshooting
--------------------------------------------------
GENERAL ORDER
Read the message → verify target and integration mode → follow the matching symptom → diagnose/retry. Avoid changing several unrelated settings at once.

■ No launch / only Python / init.tcl error
Check for ZIP-internal launch or missing app/python files. Extract the full current package and use Launch-Step-Environment-Manager.cmd. This Windows build does not run natively on macOS/Linux.

■ vJoy missing / insufficient buttons
Decide whether keypad conversion is needed. Normal launch uses B2L OFF. For integration, install official vJoy and Apply ID1=64 buttons, ID2>=24. Axes/POVs are separate.

■ Keypad fails / keypress disconnects USB
Compare hub and direct PC connections; lighting alone does not prove input works. Try direct PC USB and check hub power, cables and contacts.

■ Reader timeout / only one reader
Check for another reader app/browser. Close it and reception. If needed, unplug USB to remove power, reconnect and diagnose. Restarting the PC is not always equivalent to removing USB power.

■ Apply / Launch / Reception only disabled
Close registration and diagnose. Resolve missing prerequisites, conflicts or layout selection, then apply. Use B2L OFF for normal launch. Lists scroll; Diagnose/Apply stay at the bottom.

■ Joy numbers changed
Check for port changes, restart or added devices. Use registered-device tracking; review if mappings also changed. A high number alone is not an error.

■ Helper exits before ready
Check session.log under app/logs/session-… for the process and log path. Inspect keypad-helper.log and card-helper.stderr.log. Share the error and relevant logs if requesting support.

FILES
app/logs holds runtime/input logs, app/reports diagnostics/analysis, app/backups restore data. Histories retain five runs per type; detailed input logs overwrite at 4 MiB. Restore backups are not automatically deleted.

Keypad outputs and testing
--------------------------------------------------
PURPOSE
Map each physical keypad key and player side to vJoy device / button outputs. Assign game actions separately in OutFox KeyConfig.

USE
Open B2L controllers → Register devices → Keypad outputs and test. Select a key, choose its device and button, set the selected key, then Save. Additional output sends the same key to a second destination. Duplicate destinations across all keys and both sides are rejected.

LIVE TEST
Start reception first, then start / refresh vJoy monitoring in this window. Physical input and Windows vJoy reception are shown separately. Unconfirmed does not necessarily mean faulty hardware: check reception, unapplied settings and reconnection. OutFox reception must be tested in KeyConfig.

COMPATIBILITY AND RESTORE
The compatibility preset also sends P2 9 / decimal to vJoy 2 buttons 17 / 18. The standard preset omits these extra outputs. Loading a preset or previous settings only creates a draft: Save to apply it. Stop and restart reception after saving, then remap changed keys in OutFox.

STORAGE
app/keypad-output.json stores the configuration. Only one previous configuration is kept. This feature does not create unlimited diagnostic logs.

Song movies for DanceStage
--------------------------------------------------
PURPOSE
Inspect and place song movies for DanceStage monitors. A compatible theme and DanceStage assets are required.

PROCEDURE
1. Open Songs & courses and complete the scan.
2. Inspect DanceStage movie issues or open a song’s details.
3. Read the required filename and current result.
4. Use the recommended movie if available, or choose a movie yourself. Review source and destination before copying.
5. Recheck and verify playback in the game.

FILE NAMING
The movie belongs in the song folder and uses the same base name as the audio referenced by MUSIC: song.ogg → song.avi. This lookup is separate from BGCHANGES. Follow the required filename shown for custom audio names. Choose explicitly when multiple candidates exist.

RESTORE
Use the operation’s restore control. Files edited independently after installation are not overwritten by restoration.

Function keys from the keypad
--------------------------------------------------
In Register devices → Keypad outputs and test, select a key and Send function key to OutFox. Choose F1–F24 and optional Shift. Set selected key, Save, then stop and restart reception.
One chord is sent per press, only while OutFox is in the foreground. The configured key no longer emits vJoy or its theme keypad action, avoiding duplicate actions. Effects depend on the engine version and screen. Timing adjustments change actual engine settings. No function keys are assigned by default.

Held Shift: assign Shift to a spare key, save, and restart reception. Hold it while pressing another key assigned to F11/F12. Multiple Shift owners must all release before Shift is released.
Song deletion: Ctrl+Backspace requests native deletion confirmation in ScreenSelectMusic with AllowSongDeletion enabled. The custom ScreenSelectLevel screen does not implement this native feature. This tool does not enable deletion automatically.

SkillAttack: dancer list, settings and regeneration
--------------------------------------------------
The SkillAttack tab is available when Manager uses Japanese. It reads the selected game’s Save/SkillAttack. Caches are not automatically shared between games.

REGISTERED AND IN-GAME NAMES
Registered name is the original SkillAttack registration and is not renamed by Manager. In-game name is a preview from cached data, or a manual override. It is blank when identical to the registered name; only a different converted/overridden name is shown. Blank does not mean the game hides the name.

COLOR AND HOVER DETAILS
Orange marks unsupported characters or an unsupported/overlong manual name as a change candidate. A valid manual override appears teal. Hover over either name cell to see the actual preview, source and cached Twitter account. Missing Twitter information is explicitly unknown, not treated as proof of no account. This preview makes no server requests.

CONVERSION AND EDITING
The preview follows the existing ranking generator: normalization, uppercase, symbol replacement and unsupported-character removal, limited to eight characters. If too few characters remain, it tries the cached Twitter account, then the remaining characters or dancer code. Edit in-game name or double-click a name cell to edit the override while retaining the registration. Enter keeps the edit; Esc cancels it. Reset display override returns to automatic conversion. Save changes writes the draft.

RIVAL CANDIDATES
Tick a row or select several rows to add/remove rival candidates. A separate window is unnecessary.

BROWSE AND SEARCH
Choose up to three areas beside the name/code search field. These areas control both area ranking settings and the displayed roster. The view selector offers all selected areas, each individual selected area, rival candidates and all registered dancers. Area labels follow the source data. Search includes dancers outside the selected areas; in the rival-candidate view it searches only candidates. Clear search to restore the area filter. Click column headings to sort.

SAVE
Changes are drafts until Save changes. Review areas, overrides and candidates, then save them together with a backup. Search and view filters remain after saving. Drafts survive target switches during the current Manager session, but not exit. Profile-specific rival choices are not changed. Regenerate rankings, enable SkillAttack in the game and select Rival 1–3 in PLAYER SETTING.

REGENERATE AND RESTORE
Regenerate from local data uses saved scores without server requests; dancers.json, cache/master_music.txt and db are required. If an output already exists and no relevant settings/data changed, this button is not highlighted. Changes make it highlighted again. Unsaved edits are reviewed before regeneration. Busy status shows phase, elapsed seconds and an activity bar, followed by completion or failure. Open log shows details. Restore previous settings restores display settings and candidates together, including supported legacy backups. Successful generation keeps sa_top.previous.lua; failure preserves the existing output. Close the game before applying changes.

Song updates and groups
--------------------------------------------------
SCOPE AND WORKFLOW
Check every asset type, including charts, images, audio and movies, from selected ZIv categories. Checks are manual: configure sources → list → map local songs → download/review differences → apply.

SOURCES
Click the check column of categories to enable checking. Add a URL or categoryid and review/edit the proposed numbered group name. You choose insertion numbers/subnumbers, including future releases. Existing 12=X2 and 21=WORLD assignments stay unchanged. Initial destinations merge LINK/CLUB/PLUS into the main release and Solo into 4th. Merge/split changes future destinations; it does not immediately move installed songs. Subnumbers are integer pairs, not floating-point values.

CHECK AND APPLY
1. Fetch the list manually and check songs. History and titles suggest correspondences. Choose a folder for ambiguous candidates; equal names alone never merge folders.
2. Mark as new to install a song ZIP into the configured group. Existing songs are compared file by file. Shared physical Songs destinations are not applied twice.
3. Download/review selected songs. First comparison can download substantial audio/video. Unknown sizes are displayed as unknown. Completed cache downloads remain reusable after cancellation.
4. Review initial differences and independent edits by text diff/hash, choosing Keep current or Use upstream for every conflict before applying. Manager-owned GENRE and similar adjustments are reapplied. Theme level conversion recalculates from updated charts at the next engine load.
5. Effective SSC files are detected so an old SSC cannot silently override an updated SM. Conversion of an existing SSC requires individual review. Missing upstream songs/files are never automatically deleted.
6. Review size, destinations and games sharing the data, then apply. Concurrent changes invalidate the plan. Restore last song update restores files and correspondence history together.

MOVING GROUPS
Use a separate reviewed relocation plan for installed songs, including course/save reference updates. Existing destinations block a move. Changing a source destination alone never moves existing songs.

DOWNLOAD AND APPLY
Choose sources, check the left column of the required categories, and Save and fetch song list.
Fetch song list refreshes those categories. Click song rows to select; Ctrl/Shift supports multiple selection and the check marks mirror selection.
Download selected downloads all assets to Manager’s staging area and opens the differences. It does not yet write to Songs.
4. Review conflicts and destinations, then Apply changes. Completed downloads can be reused even if you close the review. New songs can be selected directly; ambiguous songs are held while resolved songs continue. Map held songs and run them again.

Open Other at the upper right of Song updates for restoration and group moves.

DESTINATIONS AND CORRESPONDENCE
Populated Songs libraries referenced by Additional settings take priority over an empty engine Songs. Other → New-song Songs destination changes the destination among this game’s libraries. Right-click a song to open its folder, select a different existing folder, or undo a correspondence change. Marking a song as new can be undone.

WORKING DOWNLOADS
New ZIPs, downloaded copies and extracted candidates are stored in session-owned app/cache/sessions areas and removed on normal exit. Original ZIPs selected by the user and installed Songs/Theme assets are preserved.
Errors retain the workspace for 7 days. A later startup removes expired inactive areas. Retained completed files can be checked/reused on retry. A small source/size/hash receipt history is limited to 500 entries.
Song updates → Other → Open download cache opens the current session's downloads. Previous app/cache/ziv data is not blindly removed on exit; review it through stored-data management.

BACKUP CLEANUP
Open Other → Manage stored data. Review date, operation, target, size and status, check cleanup candidates and confirm the count/size before removing them.
The latest 3 generations per kind/target and backups within 30 days are protected, along with incomplete/restoring records. Course edit history is included. Live saves, synchronization baselines and active device settings are not deleted.
Cleanup stops while another Manager/helper is running or when the reviewed storage state changes. Deleted backups cannot be restored; retain anything you may need to undo.

OPEN THE SOURCE PAGE
Right-click a song and choose Open on ZIv to open its Zenius -I- vanisher song page in your default browser. The source link in Song details opens the same page. Installed songs show local charts and genre editing; uninstalled songs show source/install status. Source images and levels that have not been retrieved are marked Not retrieved.

For an uninstalled song, Download this song opens the download confirmation for that song. Review differences and destinations before applying. Fetching the list alone does not verify content differences; file comparison requires downloading the assets.

METADATA-ONLY UPDATE CHECK
Choose Check updates to inspect enabled source categories for the selected game. Enable categories through Choose sources first. Only HTML pages and HTTP headers are requested: no ZIP, chart, image, audio or movie bodies. Requests are sequential, limited to two per second. The first check of a large library may take time.

Startup checking is OFF initially. Enable Check updates at startup to save this preference for the selected game at the next Manager startup. Other tabs and game launching remain available. Progress and cancellation appear at the top; View candidates opens the list. Switching games cancels the current check; start a check manually for the new target.

CANDIDATES
Notification candidates combines installed updates and recently updated uninstalled songs. File update candidate means a change to file headers or the source-file list; Possible update means page metadata changed. Neither proves a byte-content difference.
Uninstalled songs notify only when a source file was updated within 30 days. Old uninstalled songs alone do not notify. At the first installed-song check, newer source dates or updates within 30 days produce candidates. Otherwise the song remains Not compared, because copying/extracting can change local timestamps. Rounded relative dates overlapping the 30-day boundary may also produce candidates. Unsupported HEAD or unknown dates are marked as undetermined.
Scroll horizontally for reason, source date and baseline, or read References & issues in Song details. All songs includes unchanged entries.

DISMISS AND APPLY
SKIP AND EXCLUDE FROM FUTURE UPDATES
To dismiss only the current update, select the song and click Skip. That source version is hidden from Notification candidates and remains viewable under the Skip filter. If the source files are updated again later, the song may reappear as an update candidate.

For songs you do not plan to download in the future, select them in Song updates, right-click, and choose Exclude from future updates (you can also exclude multiple songs at once). Excluded source entries are omitted from song lists, update checks, and downloads for the currently selected game. Exclusions persist across Manager restarts and future upstream updates, while any already installed songs remain playable in the game.

To restore an excluded song, open Other → Manage excluded songs…, select the song, and click Remove exclusion for selected songs. Then run Check updates to evaluate the latest state from the source.
Download selected candidates, review differences, destinations and independent edits, then apply. Checking alone never advances the applied baseline. Application records the source metadata with the existing reversible update transaction.
Checks/dismissals live in app/song-update-checks.json; startup preference in app/song-update-check-settings.json. They survive download-cache cleanup.

Manual Check updates also refreshes HEAD information. Startup checks may reuse HEAD results less than 24 hours old only for old files whose page metadata is unchanged. Reuse does not extend the expiry.

LATEST UPDATES AND RESUME
The first check scans all songs in enabled categories and saves results per song. With the same target/source settings, Check updates resumes unfinished work after cancellation. Very recent updates may be rechecked to catch changes during the scan.
After completion, Latest Official Simfiles is checked first; only relevant changed songs/categories need inspection. Existing candidates remain until applied or skipped. If the latest list no longer covers the time since the last check, or cannot be loaded/parsed, the full scan is used. Other → Recheck all songs explicitly starts a full scan. Changing enabled categories/destination group settings starts a new initial check.
Check updates becomes Pause while running; click the same button to stop. The startup checkbox is beside it. View candidates appears only after completion with candidates, and opens the Notification candidates filter.
Source settings supports Select all, Clear all and the check-column heading. Choose sources is highlighted when unconfigured; Fetch song list is highlighted when configured with an empty list. Checks/skips survive cache cleanup. Startup checking remains initially OFF. Assets are not downloaded or applied automatically.
Source: https://zenius-i-vanisher.com/v5.2/simfiles.php?category=latest-official

PAUSE, RESUME AND REMAINING TIME
Pause keeps completed results and becomes Resume check. Progress survives closing Manager for the same game/source settings. An in-flight song or very recent update may be rechecked. Resume waits for the current request to finish.
Skip suppresses only the selected source version; it does not stop the check. Nothing selected means no pause.
Remaining time is estimated from measured individual checks and outstanding songs. Initial samples/preparation show estimation in progress. Network conditions and file counts affect accuracy; paused time is excluded on resume.
There is no separate cancel button. Leave the check paused and disable startup checking if unwanted. Other → Recheck all songs asks before replacing resumable progress.

Theme-owned definitions
--------------------------------------------------
HOW IT WORKS
Manager reads recommendations and required assets from Manager/theme.json inside the active theme. Installing the theme on another supported engine also supplies its definition. Only a theme with a definition receives theme-specific recommendations.

USE
1. Select the Target Theme at the top of Theme settings and confirm (changing the selected game reloads automatically).
2. Choose a preset on Recommended settings, then click Use recommended values or edit individual items.
3. Create and review the plan before applying. Selecting or loading alone never writes settings. Manager retains the pre-change backup.
4. Asset checks use the same definition. Without one, generic inventory is available and A3 AI recommendations are not shown.

MAINTENANCE
Normal users do not need to edit the file. Theme authors can consult docs/Theme-Integration.txt. JSON provides data only: Lua, Python and external commands are never executed. A3 AI compatibility adjustments use only known Manager handlers. Invalid definitions are not applied; generic inventory remains available.

Course repairs and list controls
--------------------------------------------------
REPAIR A COURSE REFERENCE
1. Open Songs & courses, scan if needed, then choose Unplayable courses & references.
2. Select a course in the upper list and a problem song slot below. Change reference is highlighted when available.
3. The input field searches song titles and groups; it does not require a file path. Leave it blank to show all candidates. Only songs with the specified difficulty and play style are offered.
4. Select a replacement song to enable Apply. Review old → new before saving. This changes the course reference, not the song or chart difficulty.
5. Restore course changes restores the previous course. Restoration stops if the course has been edited since the change.

LIST CONTROLS
Course files are displayed from Courses; local song destinations from Songs. This shortens the display without changing real paths or references.
Click a column heading to toggle ascending/descending order. Course groups and issue types can also be filtered.
Use the check column, Space or ✓ heading to select. Right-click or Open folder opens Explorer.
Retirement uses visible checked courses, or the active course if none are checked. Always review the target list.
After scanning, Duplicate songs initially shows Exact match sorted by title ascending.

The current reference name is filled automatically. Legacy difficulty names such as TRICK are supported. Completed searches show title-match and selectable counts, distinguishing no matches from difficulty/style exclusions. A single candidate is selected automatically. Enter or double-click opens change confirmation; nothing is saved before confirmation.

Downloads and backup retention
--------------------------------------------------
WORKING DOWNLOADS
New ZIPs, downloaded copies and extracted candidates are stored in session-owned app/cache/sessions areas and removed on normal exit. Original ZIPs selected by the user and installed Songs/Theme assets are preserved.
Errors retain the workspace for 7 days. A later startup removes expired inactive areas. Retained completed files can be checked/reused on retry. A small source/size/hash receipt history is limited to 500 entries.
Song updates → Other → Open download cache opens the current session's downloads. Previous app/cache/ziv data is not blindly removed on exit; review it through stored-data management.

BACKUP CLEANUP
Open Other → Manage stored data. Review date, operation, target, size and status, check cleanup candidates and confirm the count/size before removing them.
The latest 3 generations per kind/target and backups within 30 days are protected, along with incomplete/restoring records. Course edit history is included. Live saves, synchronization baselines and active device settings are not deleted.
Cleanup stops while another Manager/helper is running or when the reviewed storage state changes. Deleted backups cannot be restored; retain anything you may need to undo.

Editing Theme recommendations (authors)
--------------------------------------------------
Theme setup → Theme authors
Ordinary users do not need this page. Read the entry warning before proceeding. It edits recommendations and visible settings in Theme/Manager/theme.json, not current game values. Every registered game using the shared Theme sees the changed recommendations.

EDIT AND SAVE
Select a preset and a setting, then use Edit recommendation. Click the visibility column or Toggle visibility to choose which settings appear in the normal page. Duplicate preset keeps the original. Set as default selects the initial preset. Review and save validates the definition, shows changed values and backs up the original before writing. Concurrent external changes reject the save. Restore definition returns to the backup before the last save.

DRAFTS AND APPLICATION
Unsaved drafts survive game and work-Theme switches within this session. Closing or changing language asks before discarding drafts; they do not survive exit. Reload discards the current draft and reads the definition from disk. To apply recommendations to the game, use the normal Recommended settings page: select a preset → Use recommended values → Apply changes.

HINTS
Hover over buttons for explanations. The metadata check hint follows its check, pause or resume state. Select sources can be used at any time to change categories and destinations.


Workspace and pending edits
--------------------------------------------------
COMMON CONTROLS
The game icons at the top select the target for every page. Click the active icon again for details. Use + to add a game, the language dropdown to change the display language, and ? for help related to the current page.

NAVIGATION
Wide windows show pages in a left navigation panel. Narrow windows show the same pages as tabs at the top. Resizing does not discard page selections or input.

COLORS AND STATUS
Cyan marks a primary available action; disabled controls are dim. Green indicates success, amber indicates caution or unsaved changes, and red indicates an error. The bottom bar indicates whether a task is running. Look within the current page for detailed progress and results.

PENDING EDITS
The bottom bar shows Unsaved changes for pending edits in Recommended settings, Theme author settings and SkillAttack. This indicator does not write files. Review and save/apply on the page where you made the edits. Song updates and sharing retain their own review and apply steps.


=== Step Environment Manager 1.1.0 ===
Step Environment Manager 1.1.0

App updates
Choose Check for app updates at the bottom of Help to check the latest stable GitHub release. If a newer version exists, you can open its download page. The tool does not automatically download or overwrite itself and does not check at startup. This is separate from song-update checks.

Updating your installation
Exit the tool and its reception helpers, back up the tool folder, then extract the new portable package over the existing folder. Preserve settings, histories, and backups. Read the release notes for version-specific instructions.

GitHub and development support
The version link in the sidebar or Help opens GitHub. Support development opens PayPal in your browser. The current payment link is in USD: entering 5 means 5 US dollars. Support is optional and does not unlock features or priority support.

License
Original Manager code and documentation are licensed under MIT, allowing free use, modification, and redistribution with the required copyright and permission notices. Bundled components retain their own licenses. See LICENSE and THIRD-PARTY-NOTICES.md in the package.


=== 1.1.0 ===
Sources & groups
Switch between the "Official simfiles" and "User simfiles" tabs, then save to fetch the song list. User sources can fetch either the latest updates feed or entire specified packs. Favorite users are matched against ZIv's "Last Updated By" user IDs. Random sampling checks a set of distinct uninstalled songs without downloading them automatically.
Set retention days to 0 for permanent storage, or 1+ days to expire songs relative to their install date (subsequent updates do not extend the deadline). Expired songs are moved out while games are closed and permanently deleted 30 days later. Simply mapping an already-installed song never subjects it to expiration. Manually edited songs and songs referenced by courses are protected, and saved scores are untouched. Choose Other → Restore expired songs… to restore a retired song and keep it permanently.

Reorganizing installed songs
Changing destination group settings only affects future installs and does not move existing songs automatically. Confirm your song mappings in the list, then choose Other → Reorganize song folders… to select the scope and whether to rename song folders to match source titles. The preview plan lists shared games, folder moves, and reference files to update. Score, course, and saved mapping paths are updated to match the new locations, and any folder name collision aborts the move instead of merging. You can undo the operation using Restore previous group move.

Random audio and SM → SSC
Select two compatible songs with different audio tracks and review the random-audio plan. If the target song only has an .sm file, it is converted to .ssc while the original .sm is backed up and removed from the active song folder. Note positions, note types, and hold lengths are never altered.
If effective BPMs differ by less than 1 across all intervals, the target's timing is adopted as-is without averaging or integer rounding. Numeric formatting, redundant BPM events, and empty-row measure resolutions representing identical beat positions are normalized during comparison, while OFFSET and matching stop-duration differences must be within 1 ms. Any BPM difference of 1 or more, or any actual note difference, aborts the merge. Review the timing adjustments and estimated end-time difference in the plan, and verify actual audio sync. Restoring returns the original .sm file and folder state.

Saving controller registration
Select your connected controllers, configure their direction and confirm buttons, and then review and save the registration. Once saved, close the dialog and run diagnostics. Reopening the dialog displays your saved controllers—if a device is unplugged, its registration is preserved and shown as "Disconnected". The bottom action buttons remain pinned while the main content scrolls as needed. Registration data is stored in this tool's app folder.


Source order and preserved names
Known releases start in release order, newest first. Drag rows or use ▲/▼ to reorder; main and branch numbers increase from bottom to top. “Keep name”: Exclude from automatic renumbering. Choose existing group selects a group directly under Songs. Older saved settings open with names protected; clear Keep name for rows you want numbered. Order, numbering and protected names are saved. Saving this screen does not move installed songs; apply the reviewed folder-reorganization plan to move them.

Fonts
Japanese uses bundled static Noto Sans JP, English uses Verdana, and Korean uses bundled Pretendard. app/reports/font-status.json records requested and actual families, registration results and the running app path.


Applying saved changes in the game
Saving changes automatically rebuilds rankings offline when local data is available. Use Update from server if candidate scores have not been downloaded. Candidates without scores matching installed songs and charts do not appear in the game’s choices. A running game reads the changes at the start of the next play session.


Courses that reference the other song
When retiring or hiding the other song, the plan includes course-reference changes if the retained song has the required chart and can be identified uniquely. Review the affected course files before applying. Restoration also restores the original course references; later manual edits prevent overwriting them. References that cannot be resolved safely, including random selections whose scope would change, require manual repair or keeping the other song installed.

Scanning and difficulty conversion
--------------------------------------------------
Song and course scans can run while song downloads are in progress (updates can be applied once scanning finishes).
With StepMania selected, song and course checks flag file and folder names that cannot be represented in the Windows system code page under “Unplayable songs & references” and “Courses” in “Songs & courses”. Display titles are excluded from this check, and Manager does not rename files automatically.
In “Unplayable songs & references”, check songs with difficulty issues to display “Review difficulties”. In “Courses”, filter Issues by “Legacy difficulty”, check the target courses, and click “Convert difficulties”. Review the proposed changes before applying them.
To prevent misreading across engines, BASIC is saved as Easy, DIFFICULT as Medium, and EXPERT as Hard.

Automatic checks wait for unfinished song updates. In the pending tasks list, choose “Review downloaded songs first” to apply completed downloads. Resume the selected task to fetch the rest.
When you interrupt a download, Manager offers to apply any songs ready for installation. The last check time next to Check updates turns yellow after 14 days and red after 30 days.

For numbered DDR courses, Manager checks same-name songs from the same and earlier numbered DDR releases. Filter by “Unique match by series”, check the courses and choose “Pin song references”. Review and apply the changes to save group/folder paths without changing difficulties or modifiers.

When you switch games, Manager reuses scan results for shared Songs folders until you close Manager. Game-specific songs and unscanned courses are checked separately. If you edit or move files outside Manager, run a manual scan to refresh the results.
