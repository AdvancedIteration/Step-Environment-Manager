"""Check the actual destination volume before allocating update data."""
import errno
import os
from pathlib import Path
import shutil

MARGIN = 64 * 1024**2
PAUSED = '空き容量不足のため一時停止しました。容量を確保して「その他 → 作業途中の更新…」から再開してください。'


class SpacePaused(OSError):
    def __init__(self, path, required=0, free=0):
        self.path, self.required, self.free = str(path), required, free
        super().__init__(errno.ENOSPC, PAUSED, str(path))

    def __str__(self):
        detail=PAUSED+'\n'+self.path
        if self.required:
            detail+='\n必要な空き容量：'+f'{self.required/1024**2:.1f} MiB'+' / 現在の空き容量：'+f'{self.free/1024**2:.1f} MiB'
        return detail


def exhausted(error):
    return isinstance(error, OSError) and (error.errno in (errno.ENOSPC, errno.EDQUOT) or getattr(error, 'winerror', None) in (39, 112))


def existing(path):
    path = Path(path).resolve()
    while not path.exists():
        path = path.parent
    return path


def require(requests):
    """Sum allocations on shared volumes; paths may not exist yet."""
    volumes = {}
    for path, size in requests:
        parent = existing(path)
        key = os.stat(parent).st_dev
        entry = volumes.setdefault(key, [parent, 0])
        entry[1] += max(0, int(size))
    for parent, size in volumes.values():
        free = shutil.disk_usage(parent).free
        if free < size + MARGIN:
            raise SpacePaused(parent, size + MARGIN, free)


def copy_file(source, target):
    require([(target, Path(source).stat().st_size)])
    return shutil.copyfile(source, target)


def atomic_write(path, data):
    """A failed/full write must leave the last committed record intact."""
    import uuid
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name('.checkpoint-' + uuid.uuid4().hex)
    try:
        with temp.open('wb') as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
