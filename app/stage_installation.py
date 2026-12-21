"""Installation guidance for Enciso0720DDR and the Manager's A3 AI patch."""
import hashlib
import json
from pathlib import Path

REPOSITORY = 'https://github.com/Enciso0720/Enciso0720DDR'
INITIAL = 'https://codeload.github.com/Enciso0720/Enciso0720DDR/zip/refs/heads/main'
UPDATE = REPOSITORY + '/releases/tag/v1.1.SuperPhase'
LINKS = (
    ('配布元トップを開く', REPOSITORY),
    ('① 初版を入手…', INITIAL),
    ('② v1.1更新版を入手…', UPDATE),
)


def upstream(url):
    return url.rstrip('/').casefold() == REPOSITORY.casefold()


def link_buttons(parent):
    from tkinter import ttk
    from webbrowser import open as open_url

    frame = ttk.Frame(parent)
    for label, url in LINKS:
        ttk.Button(frame, text=label, command=lambda url=url: open_url(url)).pack(side='left', padx=(0, 6))
    return frame


def guide(state=None, *, installer=False, compatibility=True):
    from setup_i18n import language

    data = json.loads(Path(__file__).with_name('stage-installation-text.json').read_text(encoding='utf-8'))[language()]
    if not compatibility:
        return data['distribution']
    parts = [data['common'], data['distribution']]
    if state:
        parts.append(data[state])
    if installer and state != 'complete':
        parts.append(data['installer'])
    return '\n\n'.join(parts)


def is_update_file(path):
    return path.startswith('DanceStages/(SN) ')


def assess(root, issues, files):
    from character_materials import inspect
    from games import mounts, game_path
    from material_local import rules

    stage_paths = {entry['path'] for entry in files} - {'DanceStages/default/config.ini'}
    update_paths = {path for path in stage_paths if is_update_file(path)}
    # The initial GitHub package already contains the first PIZZA BOX stage.
    update_markers = {path for path in update_paths if not path.startswith('DanceStages/(SN) PIZZA BOX 1/')}
    if not update_markers:
        return 'unknown'
    base_paths = stage_paths - update_paths
    base_loaders = {path for path in base_paths if path.endswith('/LoaderA.lua')}
    issues = [issue for issue in issues if issue['path'] in stage_paths]
    characters = mounts(root, 'Characters')
    character_report = inspect(characters)
    # The update archives contain the motion repo and None, but not the base characters.
    try:
        has_base_character = any(
            (folder / 'model.txt').is_file() and (folder / 'character.ini').is_file()
            for base in characters for folder in base.iterdir()
            if folder.name.casefold() not in ('dancerepo', 'none')
        )
    except OSError:
        return 'unknown'
    update_layout = character_report['layout'] == 'super-phase-1.1'
    if any(issue['state'] == 'unreadable' for issue in issues):
        return 'unknown'
    missing = {issue['path'] for issue in issues if issue['state'] == 'missing'}
    update_missing = missing & update_paths
    base_missing = missing & base_paths
    has_update = update_layout or bool(update_markers - missing)
    if has_update and base_loaders and base_loaders <= base_missing:
        return 'update_without_base'
    if not has_base_character or base_missing or character_report['missing'] or character_report['different']:
        return 'unknown'
    if has_update and (update_missing or not update_layout):
        return 'unknown'

    try:
        patch_rules = rules(root, 'stage')
    except ValueError:
        return 'unknown'
    if not patch_rules.keys() & {entry['path'] for entry in files}:
        return 'unknown'
    unapplied = False
    unknown = False
    for issue in issues:
        relative = issue['path']
        if not has_update and is_update_file(relative):
            continue
        rule = patch_rules.get(relative)
        if rule is None or issue['state'] != 'different':
            unknown = True
            continue
        try:
            with game_path(root, relative).open('rb') as stream:
                actual = hashlib.file_digest(stream, 'sha256').hexdigest()
        except OSError:
            return 'unknown'
        if actual in rule['before']:
            unapplied = True
        else:
            unknown = True
    if unknown and not unapplied:
        return 'unknown'
    if has_update:
        return 'updated_unpatched' if unapplied else 'complete'
    return 'initial_unpatched' if unapplied else 'initial_patched'
