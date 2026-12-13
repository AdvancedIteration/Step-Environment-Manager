"""Recognize reviewed upstream variants without downgrading newer assets.

Only entries whose baseline is this theme's approved baseline are eligible.
Unknown edits still pass through the original mismatch/repair guards.
"""
import hashlib
import json
from pathlib import Path
from games import game_path

DATA = Path(__file__).parent / 'runtime/stage-versions.json'

def entries(root, items):
    known = json.loads(DATA.read_text(encoding='utf-8'))['files']
    result = []
    for entry in items:
        variants = known.get(entry['path'], {})
        if variants.get('baseline') == entry['sha256']:
            path = game_path(root, entry['path'])
            try:
                size = path.stat().st_size
                candidates = [v for v in variants['accepted'] if v['size'] == size]
                if candidates:
                    value = hashlib.sha256(path.read_bytes()).hexdigest()
                    match = next((v for v in candidates if v['sha256'] == value), None)
                    if match:
                        entry = dict(entry, **match)
            except OSError:
                pass
        result.append(entry)
    return result
