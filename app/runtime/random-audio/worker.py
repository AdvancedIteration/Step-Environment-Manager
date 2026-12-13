"""Exchange the fixed Ogg for the variant chosen by the OutFox theme."""
import argparse
import ctypes
from ctypes import wintypes
from contextlib import contextmanager
import hashlib
import msvcrt
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import tempfile
import time
import uuid
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from games import game_path,describe,mounts,song_mounts

LIMIT = 32 * 1024 * 1024
PREFIX = "DDRRandomAudio."


@contextmanager
def lock_libraries(kernel, roots):
    kernel.CreateMutexW.argtypes=[ctypes.c_void_p,wintypes.BOOL,wintypes.LPCWSTR]
    kernel.CreateMutexW.restype=wintypes.HANDLE
    kernel.ReleaseMutex.argtypes=[wintypes.HANDLE]
    owned=[]
    try:
        for path in sorted({os.path.normcase(str(p)) for p in roots.values()}):
            key=hashlib.sha256(path.encode('utf-8')).hexdigest()
            mutex=kernel.CreateMutexW(None,False,'Local\\DDRRandomAudio-'+key)
            if not mutex:raise OSError('Unable to lock a song library')
            if kernel.WaitForSingleObject(mutex,0) not in (0,128):
                kernel.CloseHandle(mutex)
                raise OSError('A RandomAudio session is using the same song library')
            owned.append(mutex)
        yield
    finally:
        for mutex in reversed(owned):
            kernel.ReleaseMutex(mutex)
            kernel.CloseHandle(mutex)


def atomic_write(path, data, can_commit=None):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".ddr-audio-", delete=False) as out:
            temporary = Path(out.name)
            out.write(data)
            if can_commit is not None:
                out.flush()
                os.fsync(out.fileno())
        if can_commit is not None:
            if temporary.read_bytes() != data:
                raise OSError("temporary audio differs from source")
            if not can_commit():
                raise TimeoutError("audio request expired")
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def read_ogg(path):
    with path.open("rb") as source:
        data = source.read(LIMIT + 1)
    if not 27 <= len(data) <= LIMIT or not data.startswith(b"OggS"):
        raise ValueError(f"invalid Ogg or size exceeds {LIMIT}: {path}")
    return data


def is_ogg_name(name):
    return (name.lower().endswith(".ogg") and not any(c in name for c in ':<>"/\\|?*')
            and all(ord(c) >= 32 for c in name))


def audio_paths(roots, virtual, name):
    parts = PurePosixPath(virtual).parts
    if len(parts) != 5 or parts[0] != "/" or parts[1] not in roots:
        raise ValueError("unexpected song path")
    if any(part in (".", "..") or part.endswith((".", " ")) or ":" in part
           or "\\" in part for part in parts[2:]):
        raise ValueError("unsafe song path")
    if not is_ogg_name(name) or not is_ogg_name(parts[4]):
        raise ValueError("expected a song-local Ogg filename")
    candidates=list(dict.fromkeys(p for key,p in roots.items() if key.split('#',1)[0]==parts[1]))
    matching=[p for p in candidates if (p.joinpath(*parts[2:4])/'Random'/name).is_file()]
    if not matching:raise FileNotFoundError('physical song or variant is missing')
    if len(matching)!=1:raise ValueError('ambiguous physical song path')
    root = matching[0]
    folder = root.joinpath(*parts[2:4])
    target = folder / parts[4]
    original = folder / "Random" / "original.ogg"
    variant = folder / "Random" / name
    for path in (target, original, variant):
        if path.resolve() != path or not path.is_relative_to(root):
            raise ValueError("song files cannot be redirected")
    return target, original, variant


def local_second():
    stamp = time.localtime()
    return stamp.tm_hour * 3600 + stamp.tm_min * 60 + stamp.tm_sec


def deadline_live(deadline):
    return 0 < (deadline - local_second()) % 86400 <= 3


def exchange(roots, virtual, name, deadline):
    target, original, variant = audio_paths(roots, virtual, name)
    old = read_ogg(target)
    read_ogg(original)
    new = read_ogg(variant)
    if not deadline_live(deadline):
        return "expired"
    if new != old:
        atomic_write(target, new, lambda: deadline_live(deadline))
    return "selected"


def songs_roots(root, additional):
    return song_mounts(root,additional)


def serve(root, roots, launch, game_handle=None):
    save = game_path(root,'Save')
    heartbeat, reply = (save / (PREFIX + name) for name in ("heartbeat", "reply"))
    worker = uuid.uuid4().hex
    last_beat = -1
    completed = {}
    dirty = {}
    atomic_write(reply, b"ready\n")
    atomic_write(heartbeat, f"{worker} {local_second()}\n".encode())
    game = None
    try:
        if launch:
            game = subprocess.Popen([describe(root)['exe']], cwd=root)
        print(f"[RandomAudio] {root}", flush=True)
        while (game is None or game.poll() is None) and (game_handle is None or ctypes.windll.kernel32.WaitForSingleObject(game_handle, 0)==258):
            stamp = local_second()
            if stamp != last_beat:
                try:
                    atomic_write(heartbeat, f"{worker} {stamp}\n".encode())
                    last_beat = stamp
                except PermissionError:
                    pass  # The theme may be reading the previous heartbeat.
            for request in save.glob(PREFIX + "request-" + worker + "-*"):
                if request in completed:
                    if time.monotonic() - completed[request] > 5:
                        try:
                            request.unlink(missing_ok=True)
                        except PermissionError:
                            continue
                        del completed[request]
                    continue
                try:
                    fields = request.read_text(encoding="utf-8").splitlines()
                except (OSError, UnicodeError):
                    continue
                if len(fields) != 4 or fields[0] != request.name.removeprefix(PREFIX + "request-"):
                    continue
                id_, deadline, virtual, choice = fields
                if not deadline.isdigit():
                    continue
                completed[request] = time.monotonic()
                try:
                    if virtual == "@restore":
                        status = "selected"
                        for target, original in list(dirty.items()):
                            if not deadline_live(int(deadline)):
                                status = "expired"
                                break
                            atomic_write(target, read_ogg(original), lambda: deadline_live(int(deadline)))
                            del dirty[target]
                    else:
                        target, original, _ = audio_paths(roots, virtual, choice)
                        dirty[target] = original
                        status = exchange(roots, virtual, choice, int(deadline))
                except (OSError, ValueError) as error:
                    status = "unchanged"
                    print(f"[RandomAudio] {choice}: {error}", flush=True)
                for _ in range(10):
                    try:
                        atomic_write(reply, f"{id_}\n{status}\n".encode())
                        break
                    except PermissionError:
                        time.sleep(0.03)
                print(f"[RandomAudio] {status} {choice} ({virtual})", flush=True)
            time.sleep(0.04)
    finally:
        for target, original in dirty.items():
            try:
                atomic_write(target, read_ogg(original))
            except OSError as error:
                print(f"[RandomAudio] restore {target}: {error}", flush=True)
        heartbeat.unlink(missing_ok=True)
        for request in completed:
            request.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="portable OutFox installation folder")
    parser.add_argument("--additional-songs", type=Path, help="physical folder mounted as /AdditionalSongs")
    parser.add_argument("--launch", action="store_true", help="start OutFox and stop the helper when OutFox exits")
    parser.add_argument("--attach-pid", type=int, help="stop when the existing OutFox process exits")
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    if not game_path(root,'Save').is_dir() or not Path(describe(root)['exe']).is_file():
        parser.error("expected an OutFox installation with Program/OutFox.exe and Save")
    # Both installations use the same helper and can mount the same song library.
    lock = Path(__file__).resolve().with_name(".worker.lock")
    with lock.open("a+b") as guard:
        try:
            msvcrt.locking(guard.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            parser.error("a RandomAudio helper is already running")
        try:
            kernel=ctypes.windll.kernel32
            kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
            kernel.OpenProcess.restype=wintypes.HANDLE
            kernel.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD]
            kernel.CloseHandle.argtypes=[wintypes.HANDLE]
            handle=kernel.OpenProcess(0x100000,False,args.attach_pid) if args.attach_pid else None
            if args.attach_pid and not handle:
                parser.error('the OutFox process has already exited')
            roots=songs_roots(root,args.additional_songs)
            try:
                with lock_libraries(kernel,roots):serve(root,roots,args.launch,handle)
            finally:
                if handle:kernel.CloseHandle(handle)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()

