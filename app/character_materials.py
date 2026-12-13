"""Read-only checks of both published DanceRepo layouts; no code execution."""
import hashlib
import json
from pathlib import Path

DATA = Path(__file__).parent / 'runtime/character-versions.json'

def inspect(folders):
    folders = [Path(p) for p in folders]
    repos = [p/'DanceRepo' for p in folders if (p/'DanceRepo').is_dir()]
    missing, different = [], []
    if not repos:
        return dict(missing=['Characters/DanceRepo'], different=[], label='不足', layout=None)
    # Engine mount precedence is preserved, including partial repositories.
    new = any((p/g).is_dir() for p in repos for g in ('F','M','R'))
    layout = 'super-phase-1.1' if new else 'flat'
    data = json.loads(DATA.read_text(encoding='utf-8'))[layout]
    for name, variants in data.items():
        path = next((p/name for p in repos if (p/name).is_file()), None)
        relative = 'Characters/DanceRepo/' + name
        if path is None:
            missing.append(relative)
        else:
            try:
                value = hashlib.sha256(path.read_bytes()).hexdigest()
                if value not in variants:
                    different.append(relative)
            except OSError:
                different.append(relative)
    label = '不足 '+str(len(missing)) if missing else '基準と相違あり' if different else '導入あり'
    return dict(missing=missing, different=different, label=label, layout=layout)
