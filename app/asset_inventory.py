"""Theme-independent presence checks; never patches installed assets."""
from pathlib import Path
from games import describe,game_path
def inspect(root):
    d=describe(root);bases=[Path(root)]+[Path(p)for p in d['additional']]
    areas={'sch':[game_path(root,'Appearance/NoteSkins/dance')]+[b/'NoteSkins/dance'for b in bases[1:]],'stage':[b/n for b in bases for n in ('DanceStages','DancingStages')],'announcer':[b/'Announcers'for b in bases],'characters':[b/'Characters'for b in bases]}
    result={}
    for key,folders in areas.items():
        entries=list(dict.fromkeys(str(child.resolve())for folder in folders if folder.is_dir()for child in folder.iterdir()if child.is_dir()and any(child.iterdir())))
        result[key]=dict(entries=entries,paths=list(map(str,folders)),label=str(len(entries))+'種類'if entries else'未導入')
    return result
