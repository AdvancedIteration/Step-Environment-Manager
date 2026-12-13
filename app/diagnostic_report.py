from games import game_path, describe
"""One bounded, read-only-input troubleshooting report; no hardware IO."""
from pathlib import Path
import hashlib
import json
from datetime import datetime,timezone

HERE=Path(__file__).parent
def collect(root=None):
    if root is None:
        data=json.loads((HERE/'ui-last-target.json').read_text(encoding='utf-8-sig'));root=data['root']
    root=Path(root).resolve();theme=game_path(root, 'Appearance/Themes/DDR A3 - Advanced Iteration')
    result={'created_utc':datetime.now(timezone.utc).isoformat(),'manager':str(HERE.resolve()),'root':str(root),'files':{},'shortcuts':{},'logs':{}}
    paths=[HERE/'Test-KeypadVJoy.ps1',HERE/'keypad_output.py',HERE/'library_scan.py',HERE/'keypad-output.json',
           theme/'Scripts/05 Shortcut.lua',theme/'BGAnimations/ScreenSelectMusic decorations/InputHandler.lua',
           theme/'BGAnimations/ScreenSelectMusic overlay/TwoPartDiff/default.lua',theme/'BGAnimations/_CourseWheel.lua',
           theme/'BGAnimations/ScreenSelectLevel overlay.lua',
           theme/'Scripts/07 StagesManager.lua',theme/'metrics.ini']
    for path in paths:
        if not path.exists():result['files'][str(path)]={'missing':True};continue
        data=path.read_bytes();text=data.decode('utf-8-sig',errors='replace')
        result['files'][str(path)]={'sha256':hashlib.sha256(data).hexdigest(),
            'has_difficulty_easier':'DifficultyEasier' in text,'has_difficulty_harder':'DifficultyHarder' in text,
            'has_scan_code_send':'flags=8u|' in text}
    config=HERE/'keypad-output.json'
    if config.exists():result['keypad_outputs']=json.loads(config.read_text(encoding='utf-8-sig'))
    for p in (game_path(root, 'Save/UserPrefs')).glob('*/Shortcut_Difficulty*.cfg'):
        result['shortcuts'][str(p)]=p.read_text(encoding='utf-8-sig')
    log=next(iter(sorted((HERE/'logs').glob('*-keypad-vjoy.jsonl'),key=lambda p:p.stat().st_mtime_ns,reverse=True)),None)
    if log:result['logs']['keypad']={'path':str(log),'last_lines':log.read_text(encoding='utf-8-sig',errors='replace').splitlines()[-300:]}
    stage=HERE/'reports/stage-movie-latest.json'
    if stage.exists():result['stage_movies']=json.loads(stage.read_text(encoding='utf-8-sig'))
    theme_logs=sorted((root/'Logs').rglob('*ThemeLua*.log'),key=lambda p:p.stat().st_mtime_ns,reverse=True)
    if theme_logs:
        from collections import deque
        with theme_logs[0].open(encoding='utf-8-sig',errors='replace') as stream:
            lines=list(deque((line.rstrip() for line in stream if '[Shortcut]' in line or '[DifficultyShortcut]' in line or '[B2LKeypadAction]' in line),maxlen=150))
        result['logs']['theme']={'path':str(theme_logs[0]),'shortcut_lines':lines}
    out=HERE/'reports/b2l-diagnostic-latest.json';out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return out

if __name__=='__main__':
    import sys
    sys.stdout.reconfigure(encoding='utf-8');print(collect(sys.argv[1] if len(sys.argv)>1 else None))
