# Step Environment Manager

A Windows desktop tool for managing OutFox, ITGMania, and StepMania environments.

**Version: 1.2.0** | [Downloads](https://github.com/AdvancedIteration/Step-Environment-Manager/releases) | [Support development (PayPal, USD)](https://www.paypal.com/ncp/payment/BTWDTLSNDNQBG)

## What’s new in 1.2.0

- Switching games reuses scan results for shared folders. Series numbers 19, 20 and 21 correspond to DDR GRAND PRIX, DDR A3 and DDR WORLD, respectively.

- For numbered DDR courses, Manager checks same-name songs from the same and earlier numbered DDR releases. Filter by “Unique match by series”, check the courses and choose “Pin song references”. Review and apply the changes to save group/folder paths without changing difficulties or modifiers.
- When you interrupt a download, Manager offers to apply any songs ready for installation. The last check time next to Check updates turns yellow after 14 days and red after 30 days.
- Automatic checks wait for unfinished song updates. In the pending tasks list, choose “Review downloaded songs first” to apply completed downloads. Resume the selected task to fetch the rest.
- Added checks for file and folder names that StepMania may be unable to read.
- Added batch conversion of legacy difficulty names in charts and courses. The preview shows DDR names alongside the values saved to disk.
- Song and course scans can now run during downloads. You can apply updates once scanning finishes.
- Expanded keypad assignments to F1–F24 and prevented the same key from also triggering a theme shortcut.
- Added **Exclude from future updates** to **Song updates**, keeping unwanted source entries out of song lists, update checks, and downloads on a per-game basis. Exclusions can be removed via **Other → Manage excluded songs…**.
- Newly installed songs prioritize the configured destination group. When a single matching series folder already exists, Manager reuses that folder even if its leading number differs.
- Song updates now pause automatically when disk space runs low. After freeing up space, resume from **Other → Unfinished updates…** to reuse completed downloads.
- Updated SCH-NOTESKIN verification and recommended layout handling to support compatibility fixes shared across OutFox, ITGMania, and StepMania.
- Added separate links for the DanceStages / Characters Initial Release and v1.1 Update in Help and asset details, along with status-specific installation steps.
- If a chart configured with randomization or its preview audio was modified afterward, Manager now defers preview migration and continues launching the game.

## Features

- Register multiple game installations and switch the active working target.
- Check Theme assets, install supported asset ZIPs, and review recommended settings.
- Check Zenius -I- vanisher song metadata, download selected updates, review differences, and apply or restore changes.
- Manage song genres, duplicates, and missing song/course references.
- Configure supported controllers and optional B2L keypad/card-reader integration.
- Synchronize selected profile and score data between registered games using reviewed plans and backups.
- Configure SkillAttack integration using supported local data and server workflows (Japanese UI).
- Launch games with optional controller reception and save synchronization.
- Use English, Japanese, or Korean interface text and offline help.

Theme-specific features depend on the selected Theme and its declarative `Manager/theme.json` definition. They are not available for every Theme or engine.

## Requirements

- Windows 10/11, 64-bit.
- An existing installation of OutFox 0.4.19, OutFox 0.5.0, ITGMania, or StepMania 5.1-new.
- The portable Windows package includes Python and Tcl/Tk. A separate Python installation is not required.
- Optional supported B2L integration requires the appropriate hardware and vJoy setup. Normal game launch does not require B2L hardware or vJoy.
- Internet access is required only for online features.

Game executables, songs, commercial audiovisual assets, Themes, and the vJoy driver installer are not included.

## Install and start

1. Download **Step-Environment-Manager-1.2.0-Windows.zip** from [Releases](https://github.com/AdvancedIteration/Step-Environment-Manager/releases). GitHub's automatically generated **Source code** archives are not the portable Windows package.
2. Extract the entire ZIP to a writable folder. Keep `app`, `docs`, and the launchers together.
3. Run `Launch-Step-Environment-Manager.cmd`.
4. Open the game selector and choose **Add game**. Select the game executable.
5. Inspect the registered game's details, especially its active Save, Songs, and Theme locations.
6. Use the in-app Help for each workflow. Review proposed changes before applying them.

To create a shortcut after choosing the installation folder, run `Create-App-Shortcut.cmd`.

## Updating

Open Help and select **Check for app updates**. The tool requests public GitHub release metadata and offers to open the latest stable release page. It does not automatically download or overwrite itself, send local configuration to GitHub, or check on startup.

For a manual update, exit the tool and its owned helper processes, back up the existing tool folder, then extract the new portable package over it. Preserve locally generated configuration, histories, and backups. Release notes describe any version-specific migration steps.

App updates and **Song updates** are separate functions. Song-update startup checks remain opt-in.

## Backups and privacy

Reviewed write operations retain backups according to the relevant workflow. Use that workflow's restore control when reverting game data. Replacing the tool folder alone does not undo previously applied game changes.

Keep game registrations, controller identities, card information, local settings, logs, caches, histories, and save data out of public uploads. A Python `.gitignore` template alone does not exclude all such records.

## Development

The public source tree does not include the portable Python runtime. Use Python 3.12 with Tkinter on Windows; install `hidapi==0.15.0` for the HID integration. Keep bundled font files and their license notices. Run the source with `python app/launch_setup.py`.

## License

The Manager's original code and documentation are provided under the [MIT License](LICENSE), permitting use, modification, and redistribution with the required notice. Bundled third-party components retain their own licenses; see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md). This license does not grant rights to external games, songs, Themes, logos, or other third-party materials.

## Optional support

The tool is free to use. [PayPal support](https://www.paypal.com/ncp/payment/BTWDTLSNDNQBG) is optional and currently denominated in **USD**. Entering `5` means **5 US dollars**, not five units of your local currency. Support does not provide extra features, priority support, or custom development.
