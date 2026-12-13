"""Read-only target-engine contract for a future 0.4/0.5 B2L launcher.

No game launch, hardware acquisition, key injection, or settings writes occur here.
The existing helpers remain the sole owners of card/keypad IO.
"""
from __future__ import annotations
from games import game_path, describe

import argparse
import configparser
import hashlib
import json
from pathlib import Path
import sys

from material_check import engine_version


HERE = Path(__file__).resolve().parent
BRIDGE_FILES = {
    'card': 'BGAnimations/_B2LCardBridgeTest.lua',
    'keypad': 'BGAnimations/_B2LKeypadGateTest.lua',
    'system_layer': 'BGAnimations/ScreenSystemLayer overlay.lua',
    'registration': 'BGAnimations/_DDRRegister.lua',
    'routing': 'Scripts/07 Card.lua',
}
MAILBOXES = {
    'cards': 'Save/B2L-card-probe.txt',
    'native_confirm': 'Save/B2L-confirm-request.txt',
    'keypad': 'Save/B2L-keypad-active.txt',
    'keypad_stop': 'Save/B2L-keypad-stop.txt',
    'joy_roles': 'Save/B2L-joy-roles.json',
}


def selected_theme(root: Path) -> tuple[str | None, str | None]:
    """Read the same game-specific override order as the setup preference editor."""
    ini = configparser.RawConfigParser(strict=False)
    ini.optionxform = str
    try:
        ini.read_string((game_path(root, 'Save/Preferences.ini')).read_text(encoding='utf-8-sig'))
    except (OSError, ValueError, configparser.Error) as exc:
        return None, str(exc)
    theme = None
    for section in ini.sections():
        if section.startswith('Options') and ini.has_option(section, 'Theme'):
            theme = ini.get(section, 'Theme').strip()
    if ini.has_option('Game-dance', 'Theme'):
        theme = ini.get('Game-dance', 'Theme').strip()
    if not theme:
        return None, 'Preferences.ini から dance 用のテーマ設定を確認できません。'
    if theme in ('.', '..') or '/' in theme or '\\' in theme or ':' in theme:
        return None, 'テーマ設定にフォルダ名以外のパス文字が含まれています。'
    return theme, None


def launch_contract(root: str | Path, tool_root: str | Path = HERE) -> dict:
    """Return argv arrays, never shell strings or executable actions."""
    root = Path(root).resolve()
    tool_root = Path(tool_root).resolve()
    return {
        'schema_version': 1,
        'root': str(root),
        'game': {'argv': [str(Path(describe(root)["exe"]))], 'cwd': str(root)},
        'helpers': {
            'argv': ['powershell.exe', '-NoProfile', '-File',
                     str(tool_root / 'Start-B2L.ps1'), '-OutFoxRoot', str(root)],
            'cwd': str(tool_root),
            'lifecycle': 'separate_owned_process',
        },
        'initial_setup': {
            'module': 'plan_initial_setup.py',
            'root_argument': '--root',
            'requires': 'review_and_apply_before_first_start',
        },
        'mailboxes': {name: str(game_path(root,path)) for name, path in MAILBOXES.items()},
        'sequence': [
            'inspect_target', 'inspect_hardware', 'review_initial_setup_if_needed',
            'close_other_game_and_helpers', 'start_helpers',
            'wait_for_fresh_card_and_keypad_heartbeat', 'start_selected_game',
            'stop_owned_helpers_after_game_exit',
        ],
        'exclusive_target': True,
        'foreground_executable': str(Path(describe(root)["exe"])),
        'notes': [
            '起動するゲーム本体・補助処理のOutFoxRoot・終了監視対象には必ず同じルートフォルダを指定します。',
            'カード設定やプロフィールを別バージョンへコピーする処理はこの起動処理には含まれません。',
            'Start-B2L.ps1 は入力受付の補助プロセスを起動し、ゲーム本体の起動管理は管理ツール側で行います。',
        ],
    }


def validate_exclusive_target(root: str | Path, active_sessions: list[dict]) -> None:
    """Launcher-owned process inventory may be checked before switching versions.

    Callers must provide live process inventory, not only old heartbeat files.
    An active session is never automatically killed or repointed.
    """
    requested = Path(root).resolve()
    for session in active_sessions:
        if not session.get('alive'):
            continue
        if session.get('kind') not in ('outfox', 'game', 'b2l_helpers'):
            continue
        target = session.get('root')
        if not target or Path(target).resolve() != requested:
            raise ValueError('別のゲーム本体またはB2L入力受付が起動中です。終了してから対象を切り替えてください。')
        if session['kind'] == 'b2l_helpers':
            raise ValueError('このゲーム用のB2L入力受付がすでに動作しています。二重起動はできません。')
        raise ValueError('対象のゲームがすでに起動しているため、起動前のJoy番号同期を行えません。')


def inspect(root: str | Path, *, version_reader=engine_version,
            tool_root: str | Path = HERE) -> dict:
    root = Path(root).resolve()
    tool_root = Path(tool_root).resolve()
    checks = []

    def add(name, status, detail):
        checks.append({'name': name, 'status': status, 'detail': detail})

    for relative in ('Save/Preferences.ini', 'Save/Keymaps.ini'):
        add(relative, 'ok' if game_path(root,relative).is_file() else 'error', str(game_path(root,relative)))
    version = version_reader(root) if (Path(describe(root)["exe"])).is_file() else None
    supported = version is not None and (describe(root)['family'] in ('itgmania','stepmania') or version.startswith(('0.4.19','0.5.0')))
    add('engine_version', 'ok' if supported else 'error', version or 'ゲーム本体のバージョンを確認できません。')
    theme_name, error = selected_theme(root)
    theme = game_path(root, 'Appearance/Themes/'+theme_name) if theme_name else None
    if error:
        add('theme', 'error', error)
    else:
        add('theme', 'ok' if theme.is_dir() else 'error', str(theme))
    if theme and theme.is_dir():
        for name, relative in BRIDGE_FILES.items():
            path = theme / relative
            add('theme_' + name, 'ok' if path.is_file() else 'error', str(path))
        system = theme / BRIDGE_FILES['system_layer']
        text = system.read_text(encoding='utf-8-sig') if system.is_file() else ''
        wired = all(Path(BRIDGE_FILES[k]).name in text for k in ('card', 'keypad'))
        add('system_layer_hooks', 'ok' if wired else 'error',
            'SystemLayer からカード・テンキー連携スクリプトを読み込みます。' if wired else 'SystemLayerのB2Lロードを確認できません。')
    for relative in ('Start-B2L.ps1', 'Test-KeypadVJoy.ps1', 'spawn_keypad.py',
                     'sync_joy_numbers.py', 'runtime/card-probe.py', 'runtime/native_confirm.py'):
        add('helper_' + relative, 'ok' if (tool_root / relative).is_file() else 'error', str(tool_root / relative))

    keymap = game_path(root, 'Save/Keymaps.ini')
    rows = configparser.RawConfigParser(strict=False)
    rows.optionxform = str
    initialized = False
    if keymap.is_file():
        try:
            rows.read_string(keymap.read_text(encoding='utf-8-sig'))
            initialized = rows.has_section('dance') and all(rows.has_option('dance', f'{side}_{button}')
                for side in (1, 2) for button in ('MenuLeft', 'MenuRight', 'MenuUp', 'MenuDown', 'Start'))
        except (OSError, ValueError, configparser.Error):
            pass
    add('dance_keymap_rows', 'ok' if initialized else 'warning',
        'danceのメニュー操作行を確認しました。' if initialized else '先にゲーム本体で dance のキー設定を初期化してください。')

    state = root / MAILBOXES['joy_roles']
    registered = False
    if state.is_file():
        try:
            saved = json.loads(state.read_text(encoding='utf-8-sig'))
            roles = saved['roles']
            registered = (isinstance(roles, dict) and bool(roles)
                and set(roles).issubset({'p1', 'p2', 'vjoy1', 'vjoy2'})
                and any(k in roles for k in ('p1', 'p2'))
                and all(type(v) is int and 1 <= v <= 32 for v in roles.values())
                and len(set(roles.values())) == len(roles))
            if registered and saved.get('keymaps_sha256') != hashlib.sha256(keymap.read_bytes()).hexdigest():
                add('joy_keymap_change', 'warning', '前回の同期後に Keymaps.ini が変更されています。機器の接続順が変わった場合は再確認が必要です。')
        except (OSError, ValueError, KeyError, TypeError):
            registered = False
    add('target_joy_registration', 'ok' if registered else 'warning',
        'このバージョン用のJoy役割保存情報があります。' if registered
        else 'このバージョンはB2L初回設定が未登録です。別バージョンのKeymapsやstateをコピーせず、変更案を確認・適用してください。')
    add('native_registration', 'warning',
        '0.4.19は管理画面の公開setterを使えないため、同意時の本体行移動を含む旧経路の実機確認が必要です。'
        if version and version.startswith('0.4.') else
        '0.5.0の登録経路を使用します。今回の診断では登録・キー送信を実行していません。')
    add('hardware', 'not_checked', 'HID・vJoyのAcquireや列挙は行っていません。起動前に既存の機器診断を別途実行してください。')
    errors = sum(c['status'] == 'error' for c in checks)
    return {
        'schema_version': 1, 'root': str(root), 'engine_version': version,
        'read_only': True, 'hardware_io': False, 'theme': theme_name,
        'foundation_supported': supported and not errors,
        'requires_initial_setup': not registered or not initialized,
        'ready_for_hardware_preflight': supported and not errors and registered and initialized,
        'summary': {status: sum(c['status'] == status for c in checks)
                    for status in ('ok', 'warning', 'error', 'not_checked')},
        'checks': checks, 'launch_contract': launch_contract(root, tool_root),
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='対象のゲーム本体におけるB2L起動の前提条件を読み取り専用で確認します。')
    parser.add_argument('--root', required=True, type=Path)
    args = parser.parse_args()
    report = inspect(args.root)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    sys.exit(1 if report['summary']['error'] else 0)
