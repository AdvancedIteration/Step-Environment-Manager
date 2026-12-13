"""Remember an explicit choice before the Theme's one-time VSync migration."""
from games import game_path
from material_transaction import replace

THEME='DDR A3 - Advanced Iteration'
MARKER='VsyncInitialized.cfg'

def remember_choice(root):
    from theme_target import name
    if name(root)!=THEME:return
    path=game_path(root,'Save/UserPrefs')/THEME/MARKER
    if path.is_file() and path.read_bytes()==b'done':return
    path.parent.mkdir(parents=True,exist_ok=True)
    replace(path,b'done')
