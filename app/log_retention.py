"""Bound diagnostic history; never remove transactions, settings or shortcuts."""
import json
from pathlib import Path
import shutil
import threading

KEEP = 5
MAX_BYTES = 4 * 1024 * 1024
HERE = Path(__file__).resolve().parent

def prune(folder, pattern, keep=KEEP, protected=()):
    folder=Path(folder).absolute()
    if not folder.is_dir() or folder.is_symlink() or folder.is_junction():return
    protected={Path(p).absolute() for p in protected}
    stamped=[]
    for path in folder.glob(pattern):
        try:stamped.append((path.stat().st_mtime_ns,path.name,path))
        except OSError:continue
    entries=[row[2] for row in sorted(stamped,reverse=True)]
    retained=set(entries)&protected
    for path in entries:
        if len(retained)>=keep:break
        retained.add(path)
    for path in entries:
        # Limit removal to immediate children of the explicit diagnostic folder.
        if path in retained or path.parent!=folder or path.is_symlink() or path.is_junction():continue
        if path.resolve().parent!=folder.resolve():continue
        try:
            if path.is_dir():shutil.rmtree(path)
            else:path.unlink()
        except OSError:pass  # A live Windows writer may still own this file.

def maintenance(base=None):
    base=Path(base or HERE)
    protected=[]
    try:
        record=json.loads((base/'owned-session.json').read_text(encoding='utf-8'))
        protected=[Path(record['log']).parent,Path(record['settings_audit'])]
    except (OSError,ValueError,KeyError,TypeError):pass
    for pattern in ('session-*','settings-audit-*','keypad-start-*.log','*-card-passive.jsonl','*-keypad-vjoy.jsonl'):
        prune(base/'logs',pattern,protected=protected)
    for pattern in ('bridge-*','save-plan-*','genre-refresh-*','[0-9]*'):
        prune(base/'reports',pattern)
    prune(base/'runtime/integrated/Tools_prod_share_logs','*.log')

class CappedTextLog:
    """Overwrite this session's text log at the limit; input forwarding is unaffected."""
    def __init__(self,path,limit=MAX_BYTES):
        self.file=Path(path).open('w',encoding='utf-8',newline='\n')
        self.limit=limit;self.lock=threading.RLock()
    def write(self,text):
        with self.lock:
            if self.file.tell()+len(text.encode('utf-8'))>self.limit:
                self.file.seek(0);self.file.truncate()
            return self.file.write(text)
    def flush(self):
        with self.lock:self.file.flush()
    def close(self):
        with self.lock:self.file.close()

if __name__=='__main__':
    import sys
    if '--before-keypad' in sys.argv:prune(HERE/'logs','*-keypad-vjoy.jsonl',keep=KEEP-1)
    else:maintenance()
