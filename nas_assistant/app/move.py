"""Move the NAS to another disk, a bigger one: everything goes, every person's space, Family,
Recently deleted, the collections and Immich's photos, and NAS Assistant goes on from there.

1. On a free disk, "Move the NAS here": the disk is given to the add-on (option move_device,
   mounted on /move; a blank one is initialized first, on request), and it restarts.
2. Everything is copied while the NAS keeps working (rsync).
3. For a minute the NAS pauses (the page answers "not available", the network drive and the TV
   server stop, Immich stops), the last changes are copied, and every file is checked: there,
   with the same size. Anything wrong: the NAS goes on from the old disk as before.
4. The switch: Immich keeps the paths of its photos in its database, with the old disk's name
   in them (/mnt/<name>/.immich/…). The new disk takes that name (its serial or UUID when the
   filesystem allows, else its label), the old one gets a new random serial, so Immich finds
   its photos on the new disk without changing anything. NAS Assistant's own disk option moves
   to the new disk, and it restarts from there.

The old disk's files are never changed or deleted: only its serial (UUID) is new. It stays
as a copy until the person decides, and may then be erased to be used for backups or as extra
storage: it is mounted on /move again (never as a backup or extra disk with the old files on it),
checked to be the same as when everything was copied from it, erased, and given its new role.
"""

import asyncio
import json
import logging
import os
import re
import secrets
import shutil
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from fastapi import HTTPException

from . import backup, disks, dlna, grants, shares, storage

log = logging.getLogger("uvicorn.error")

STATE_FILE = Path(os.environ.get("NAS_MOVE_FILE", "/data/move.json"))
# The disks the NAS moved away from, still with all its files: never extra storage as they are.
MOVED_FROM_FILE = STATE_FILE.with_name("moved_from.json")
ROOT = Path(os.environ.get("NAS_MOVE_ROOT", "/move"))
MOVE_STATE = os.environ.get("NAS_MOVE_STATE", "none")
MOVE_DEVICE = os.environ.get("NAS_MOVE_DEVICE", "")   # the new disk's device node, once mounted
NAS_DEVICE = os.environ.get("NAS_DEVICE", "")
# Not copied: thumbnails and half-finished uploads are made again; the rest is the disk's own.
EXCLUDE = [".nas_assistant/thumbs/", ".nas_assistant/tmp/", "/.immich_photos/", ".nas_assistant_write_test",
           ".nas_assistant_xattr_test", "/lost+found/", "/System Volume Information/", "/$RECYCLE.BIN/",
           "/.Trashes/", "/.Spotlight-V100/", "/.fseventsd/"]
MARGIN = 1.03        # the new disk must hold everything, and a little more
BUSY = ("waiting", "copying", "final", "switching")
ERASE_ROLES = {"backup": "backup_device", "storage": "storage_device"}

_job: Dict[str, object] = {"percent": 0, "copied": 0, "speed": "", "running": False}
_proc: Optional[asyncio.subprocess.Process] = None


# --- The state, kept across restarts ---------------------------------------------------------

def load() -> dict:
    try:
        data = json.loads(STATE_FILE.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(data: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1))
    os.replace(tmp, STATE_FILE)


def _update(**changes) -> dict:
    data = {**load(), **changes}
    save(data)
    return data


def status() -> dict:
    data = load()
    if not data:
        return {"phase": None}
    return {"phase": data.get("phase"), "device": data.get("device", ""), "name": data.get("name", ""),
            "old": data.get("old", ""), "old_name": data.get("old_name", ""), "error": data.get("error", ""),
            "total": data.get("total", 0), "percent": _job["percent"] if _job["running"] else data.get("percent", 0),
            "speed": _job["speed"] if _job["running"] else "", "disk_state": MOVE_STATE,
            "files": data.get("files", 0), "erase": data.get("erase", ""), "erased": bool(data.get("erased"))}


def moved_from() -> List[str]:
    try:
        data = json.loads(MOVED_FROM_FILE.read_text())
        return [str(d) for d in data] if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _name(device_id: str) -> str:
    return re.sub(r"-part\d+$", "", os.path.basename(device_id or ""))


def mark_moved_from(device_id: str, erased: bool = False) -> None:
    names = [d for d in moved_from() if d != _name(device_id)]
    if not erased and device_id:
        names.append(_name(device_id))
    try:
        MOVED_FROM_FILE.write_text(json.dumps(names))
    except OSError as err:
        log.warning("Can't note the old NAS disk: %s", err)


def is_moved_from(device_id: str) -> bool:
    return _name(device_id) in moved_from()


# --- Immich's name for the disk ----------------------------------------------------------------

EXFAT_SERIAL = re.compile(r"^[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}$")
EXT4_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
LABEL_MAX = {"exfat": 11, "ext4": 16}


def key_plan(key: str, fstype: str) -> Optional[str]:
    """How the new disk can carry Immich's name for the disk: "uuid" (its serial or UUID made
    the same), "label", or None when its filesystem can't (then: initialize it as ext4)."""
    if not key:
        return "none"
    if fstype == "exfat" and EXFAT_SERIAL.match(key):
        return "uuid"
    if fstype == "ext4" and EXT4_UUID.match(key):
        return "uuid"
    if fstype in LABEL_MAX and len(key.encode()) <= LABEL_MAX[fstype]:
        return "label"
    return None


def _fstype(device: str) -> str:
    return subprocess.run(["blkid", "-p", "-s", "TYPE", "-o", "value", device],
                          capture_output=True, text=True).stdout.strip()


def _run(*cmd: str) -> None:
    result = subprocess.run(list(cmd), capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"{cmd[0]}: {(result.stderr or result.stdout).strip()[:300]}")


def set_key(device: str, key: str, plan: str) -> None:
    """Give the new disk Immich's name for the disk."""
    fstype = _fstype(device)
    if plan == "uuid" and fstype == "exfat":
        _run("tune.exfat", "-I", "0x" + key.replace("-", "").lower(), device)
    elif plan == "uuid" and fstype == "ext4":
        _run("e2fsck", "-fp", device)
        _run("tune2fs", "-U", key.lower(), device)
    elif plan == "label" and fstype == "exfat":
        _run("tune.exfat", "-L", key, device)
    elif plan == "label" and fstype == "ext4":
        _run("tune2fs", "-L", key, device)


def new_serial(device: str) -> str:
    """A new random serial (UUID) for the old disk, so the name is only the new disk's.
    Returns what it was, to put it back if something goes wrong."""
    fstype = _fstype(device)
    was = subprocess.run(["blkid", "-p", "-s", "UUID", "-o", "value", device], capture_output=True, text=True).stdout.strip()
    if fstype == "exfat":
        _run("tune.exfat", "-I", "0x" + secrets.token_hex(4), device)
    elif fstype == "ext4":
        _run("e2fsck", "-fp", device)
        _run("tune2fs", "-U", "random", device)
    return was


def put_back_serial(device: str, was: str) -> None:
    fstype = _fstype(device)
    if fstype == "exfat" and EXFAT_SERIAL.match(was):
        _run("tune.exfat", "-I", "0x" + was.replace("-", "").lower(), device)
    elif fstype == "ext4" and EXT4_UUID.match(was):
        _run("tune2fs", "-U", was.lower(), device)


# --- Starting ------------------------------------------------------------------------------------

def _immich_key() -> str:
    """Immich's name for the NAS disk, if Immich keeps its photos there; "" otherwise."""
    from . import immich
    config = immich._load()
    if not config.get("addon"):
        return ""
    return immich.disk_key()


def _used() -> int:
    return shutil.disk_usage(disks.NAS_ROOT).used


async def start(device_id: str) -> dict:
    """Begin moving the NAS to this free disk: it is given to the add-on, which restarts."""
    from . import diskadmin
    data = load()
    if data.get("phase") in BUSY and data.get("device") != device_id:
        raise HTTPException(409, "The NAS is already moving to another disk")
    if disks.state() != "mounted":
        raise HTTPException(503, "NAS disk not available")
    if backup._lock.locked():
        raise HTTPException(409, "A backup is running: wait for it to finish")
    part = diskadmin.free_partition(device_id)
    if part is None:
        raise HTTPException(400, "Disk not selectable")
    needed = int(_used() * MARGIN)
    if part.get("size") and part["size"] < needed:
        raise HTTPException(400, "This disk is too small for everything on the NAS")
    key = _immich_key()
    # Trying again on the same disk goes on from the copy made so far.
    again = data.get("device") == device_id and bool(data.get("copying_started"))
    save({"phase": "waiting", "device": device_id, "name": part.get("name", ""), "at": int(time.time()),
          "old": grants.chosen().get("device") or NAS_DEVICE, "old_name": diskadmin.nas_name(),
          "key": key, "total": _used(), "copying_started": again})
    info = await diskadmin._supervisor("GET", "/addons/self/info")
    options = dict(info.get("options") or {})
    options["move_device"] = device_id
    await grants.save_options(options)
    asyncio.get_running_loop().create_task(diskadmin._restart_soon())
    return status()


async def cancel() -> dict:
    """Stop moving (while copying or after a failure): the copy stays on the new disk, unused,
    and NAS Assistant goes on from the old disk, which was never changed."""
    from . import diskadmin
    data = load()
    if data.get("phase") in ("final", "switching", "switched"):
        raise HTTPException(409, "Almost done: wait a moment")
    if data.get("erase"):
        _update(erase="")  # the old disk stays as it was
    else:
        if _proc and _proc.returncode is None:
            _proc.terminate()
        save({})
    info = await diskadmin._supervisor("GET", "/addons/self/info")
    options = dict(info.get("options") or {})
    if options.pop("move_device", None):
        await grants.save_options(options)
        asyncio.get_running_loop().create_task(diskadmin._restart_soon())
    return status()


def forget() -> dict:
    """Close the "done" or "failed" message; the old disk stays as it is, a copy."""
    if load().get("phase") in BUSY or load().get("erase"):
        raise HTTPException(409, "The NAS is moving")
    save({})
    return status()


async def erase_old(role: str, confirm: str) -> dict:
    """After the move: erase the old disk and use it for backups or as extra storage. It is
    erased only once checked to be the same as when everything was copied from it."""
    from . import diskadmin
    if confirm != disks.FORMAT_CONFIRM:
        raise HTTPException(400, "Formatting not confirmed")
    if role not in ERASE_ROLES:
        raise HTTPException(400, "Unknown role")
    data = load()
    if data.get("phase") != "done" or not data.get("old") or data.get("erase"):
        raise HTTPException(400, "Disk not selectable")
    if disks.state() != "mounted":
        raise HTTPException(503, "NAS disk not available")
    info = await diskadmin._supervisor("GET", "/addons/self/info")
    options = dict(info.get("options") or {})
    if options.get(ERASE_ROLES[role]):
        raise HTTPException(409, "Another disk already has this role")
    _update(erase=role, error="")
    options["move_device"] = data["old"]
    await grants.save_options(options)
    asyncio.get_running_loop().create_task(diskadmin._restart_soon())
    return status()


def _same_as_copied(data: dict) -> Optional[str]:
    """The old disk, mounted on /move, holds exactly what was copied from it: None, or why not."""
    found = _files(ROOT, EXCLUDE)
    if len(found) != data.get("files") or sum(found.values()) != data.get("bytes"):
        return (f"The old disk changed since the move ({len(found)} files, {data.get('files')} copied): "
                "it was not erased")
    return None


async def _erase() -> None:
    """Part two of erase_old, after the restart that mounted the old disk on /move."""
    from . import diskadmin
    data = load()
    role = data.get("erase")
    try:
        if MOVE_STATE != "mounted" or os.path.realpath(MOVE_DEVICE) != os.path.realpath(data.get("old", "")):
            raise RuntimeError("The old disk is not here")
        if os.path.realpath(MOVE_DEVICE) == os.path.realpath(NAS_DEVICE) or \
                diskadmin._parent(MOVE_DEVICE) == diskadmin._parent(NAS_DEVICE):
            raise RuntimeError("Disk not selectable")
        why = await asyncio.get_running_loop().run_in_executor(None, _same_as_copied, data)
        if why:
            raise RuntimeError(why)
        if not diskadmin._unmount(ROOT):
            raise RuntimeError("The old disk is in use")
        await asyncio.get_running_loop().run_in_executor(None, _format, MOVE_DEVICE, role)
        log.info("Move: the old disk was erased, now for %s", role)
        _update(erase="", erased=True)
        mark_moved_from(data["old"], erased=True)
        new_role = {ERASE_ROLES[role]: data["old"]}
    except Exception as err:  # noqa: BLE001 - nothing was erased: the disk is left as it was
        log.warning("The old disk was not erased: %s", err)
        _update(erase="", error=str(err))
        new_role = {}
    info = await diskadmin._supervisor("GET", "/addons/self/info")
    options = dict(info.get("options") or {})
    options.pop("move_device", None)
    options.update(new_role)
    await grants.save_options(options)
    asyncio.get_running_loop().create_task(diskadmin._restart_soon())


def _format(device: str, role: str) -> None:
    from . import diskadmin
    _run("wipefs", "-a", device)
    _run("mkfs.ext4", "-F", "-q", "-m", "0", "-L", diskadmin.INIT_LABELS[role], device)


# --- Copying -----------------------------------------------------------------------------------

def _mounts_inside(root: Path) -> List[str]:
    """Folders mounted inside the NAS disk (each person's Immich folder, a view of Immich's own
    library): not copied twice; on the new disk they are mounted again."""
    found = []
    try:
        for line in Path("/proc/mounts").read_text().splitlines():
            point = line.split()[1].replace("\\040", " ")
            if point.startswith(str(root) + "/"):
                found.append("/" + point[len(str(root)) + 1:])
    except (OSError, IndexError):
        pass
    return found


def _excludes(root: Path) -> List[str]:
    return EXCLUDE + [p.rstrip("/") + "/" for p in _mounts_inside(root)]


def rsync_command(src: Path, dst: Path, final: bool) -> List[str]:
    cmd = ["rsync", "-rlt", "--no-perms", "--no-owner", "--no-group", "--info=progress2", "--no-inc-recursive",
           "--modify-window=1"]  # exFAT keeps times less precisely than ext4
    if final:
        # What was deleted meanwhile goes on the copy too, inside the NAS's folders; whatever the
        # new disk had at its top before stays.
        cmd += ["--delete", "--filter=P /*"]
    cmd += [f"--exclude={e}" for e in _excludes(src)]
    return cmd + [str(src) + "/", str(dst) + "/"]


_PROGRESS = re.compile(rb"([\d,.]+)\s+(\d+)%\s+(\S+/s)")


async def _rsync(final: bool) -> None:
    global _proc
    cmd = rsync_command(disks.NAS_ROOT, ROOT, final)
    _proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE,
                                                 stderr=asyncio.subprocess.STDOUT, start_new_session=True)
    buffer, said = b"", []
    while True:
        chunk = await _proc.stdout.read(4096)
        if not chunk:
            break
        buffer = (buffer + chunk)[-4096:]
        lines = re.split(rb"[\r\n]", buffer)
        for line in lines[-3:]:
            match = _PROGRESS.search(line)
            if match:
                _job["copied"] = int(match.group(1).replace(b",", b"").replace(b".", b""))
                _job["percent"] = int(match.group(2))
                _job["speed"] = match.group(3).decode()
        said = [line for line in lines if line.strip() and not _PROGRESS.search(line)][-4:]
    err = b" ".join(said).decode(errors="replace")
    code = await _proc.wait()
    # 24: files vanished while copying (deleted meanwhile): fine while the NAS works, not at the end
    if code != 0 and not (code == 24 and not final):
        raise RuntimeError(f"rsync {code}: {err.strip()[-300:]}")


def _files(root: Path, skip: List[str]) -> Dict[str, int]:
    """Every file under root (as rsync copies it): relative path -> size."""
    found: Dict[str, int] = {}
    for folder, dirs, names in os.walk(root):
        base = os.path.relpath(folder, root)
        base = "" if base == "." else base
        dirs[:] = [d for d in dirs if not _skipped(f"{base}/{d}" if base else d, skip)]
        for name in names:
            rel = f"{base}/{name}" if base else name
            if _skipped(rel, skip):
                continue
            try:
                found[rel] = os.lstat(os.path.join(folder, name)).st_size
            except OSError:
                pass
    return found


def _skipped(rel: str, skip: List[str]) -> bool:
    for pattern in skip:
        p = pattern.rstrip("/")
        if p.startswith("/"):  # anchored at the top
            if rel == p[1:] or rel.startswith(p[1:] + "/"):
                return True
        elif rel == p or rel.startswith(p + "/") or rel.endswith("/" + p) or ("/" + p + "/") in ("/" + rel + "/"):
            return True
    return False


def verify(src: Path, dst: Path) -> Tuple[int, int, List[str]]:
    """Every file of the NAS is on the new disk with the same size: (files, bytes, what's wrong)."""
    skip = _excludes(src)
    wanted = _files(src, skip)
    wrong = []
    for rel, size in wanted.items():
        try:
            if os.lstat(dst / rel).st_size != size:
                wrong.append(rel)
        except OSError:
            wrong.append(rel)
        if len(wrong) > 20:
            break
    return len(wanted), sum(wanted.values()), wrong


def has_other_nas(root: Path) -> bool:
    """The new disk already holds files of a NAS: never mixed with this one."""
    for where in (root, root / storage.DATA_FOLDER):
        if storage._has_folders(where) and storage._has_files(where):
            return True
    return False


# --- The whole move, at startup once the new disk is mounted ------------------------------------

async def on_start() -> None:
    data = load()
    phase = data.get("phase")
    if phase == "switched":
        new = data.get("device", "")
        if disks.state() == "mounted" and NAS_DEVICE and new and \
                os.path.realpath(NAS_DEVICE) == os.path.realpath(new):
            _update(phase="done", percent=100)
            from . import plugplay
            plugplay.forget_known(data.get("old", ""))
            mark_moved_from(data.get("old", ""))
            asyncio.get_running_loop().create_task(_immich_back(data))
            log.info("The NAS moved to %s", data.get("name") or new)
        else:
            _update(phase="failed", error="The NAS didn't start from the new disk. The old disk has all its files: "
                                          "choose it again as the NAS disk on the Disks page")
        return
    if phase == "done" and data.get("erase"):
        if MOVE_STATE == "mounted" and disks.state() == "mounted":
            asyncio.get_running_loop().create_task(_erase())
        return  # else not given yet (a restart to get it follows), or unplugged: the page says so
    if phase not in ("waiting", "copying", "final", "switching"):
        return
    if MOVE_STATE == "uninitialized":
        _update(phase="waiting", error="")
        return  # the page offers to initialize the new disk
    if MOVE_STATE != "mounted" or disks.state() != "mounted":
        return  # not given yet (a restart to get it follows), or away
    asyncio.get_running_loop().create_task(run())


async def run() -> None:
    data = load()
    _job.update(running=True, percent=0, copied=0, speed="")
    paused = holding = False
    try:
        resumed = bool(data.get("copying_started"))
        if not resumed and has_other_nas(ROOT):
            raise RuntimeError("This disk already holds the files of a NAS: choose an empty disk, or erase it first")
        if key_plan(data.get("key", ""), _fstype(MOVE_DEVICE)) is None:
            raise RuntimeError("Immich's photos need this disk as ext4 or exFAT: format it, or choose another one")
        target = shutil.disk_usage(ROOT)
        if target.free + (target.used if resumed else 0) < _used() * MARGIN:
            raise RuntimeError("This disk is too small for everything on the NAS")
        data = _update(phase="copying", copying_started=True, error="", total=_used())
        await _rsync(final=False)
        # The last changes, with nothing changing: the NAS pauses for a moment (after a backup
        # that is running, which reads the NAS disk).
        while not backup._lock.acquire(blocking=False):
            await asyncio.sleep(5)
        holding = True
        data = _update(phase="final", percent=100)
        paused = True
        await _pause(data)
        await _rsync(final=True)
        files, size, wrong = await asyncio.get_running_loop().run_in_executor(None, verify, disks.NAS_ROOT, ROOT)
        if wrong:
            raise RuntimeError(f"{len(wrong)} files are not the same on the new disk, e.g. {wrong[0]}")
        log.info("Move: %d files, %d bytes, all on the new disk", files, size)
        data = _update(phase="switching", files=files, bytes=size)
        await asyncio.get_running_loop().run_in_executor(None, _switch_disks, data)
        await _switch_options(data)
        _update(phase="switched")
        log.info("Move: switching to the new disk, restarting")
        from . import diskadmin
        asyncio.get_running_loop().create_task(diskadmin._restart_soon())
    except Exception as err:  # noqa: BLE001 - whatever it is, the NAS goes on from the old disk
        log.warning("Move stopped: %s", err)
        data = load()
        if not data:
            return  # stopped on request (cancel): it restarts from the old disk
        _update(phase="failed", error=str(err))
        if data.get("phase") == "switching":
            # The disks may be unmounted already: everything as before, and a restart mounts
            # the old disk again (its option was not changed).
            await asyncio.get_running_loop().run_in_executor(None, _undo_switch, data)
            from . import diskadmin
            asyncio.get_running_loop().create_task(diskadmin._restart_soon())
        elif paused:
            await _resume(load())
    finally:
        _job["running"] = False
        if holding:
            backup._lock.release()


def _undo_switch(data: dict) -> None:
    """After a failed switch: the old disk gets its serial back, the new one loses Immich's name."""
    was, key = data.get("old_serial"), data.get("key", "")
    old, new = os.path.realpath(NAS_DEVICE), os.path.realpath(MOVE_DEVICE)
    try:
        if was:
            put_back_serial(old, was)
        if key and key_plan(key, _fstype(new)) == "uuid":
            new_serial(new)
        elif key:
            set_key(new, "NAS", "label")
    except Exception as err:  # noqa: BLE001
        log.warning("Move: couldn't put the disks' names back: %s", err)
    from . import immich
    config = immich._load()
    if config.pop("disk_key", None) is not None:
        immich._save(config)


async def _pause(data: dict) -> None:
    disks.set_state("moving")  # file requests answer "not available" for this minute
    await dlna.halt()
    await shares.halt()
    from . import immich
    config = immich._load()
    slug = config.get("addon")
    if slug:
        try:
            info = await immich._info(slug)
            # Already stopped by this move before a restart: it still goes back on at the end.
            was_on = info.get("state") == "started" or bool(data.get("immich_was_on"))
            _update(immich_was_on=was_on)
            if was_on:
                await immich._sv("POST", f"/addons/{slug}/stop", timeout=300)
        except Exception as err:  # noqa: BLE001
            raise RuntimeError(f"Immich didn't stop: {err}")


async def _resume(data: dict) -> None:
    if disks.state() == "moving":
        disks.set_state("mounted")
    dlna.resume()
    shares.resume()
    await _immich_back(data)


async def _immich_back(data: dict) -> None:
    if not data.get("immich_was_on"):
        return
    from . import immich
    slug = immich._load().get("addon")
    if slug:
        try:
            await immich._start(slug)
        except Exception as err:  # noqa: BLE001
            log.warning("Immich didn't start again: %s", err)


def unmount_all() -> None:
    """Both disks let go: the Immich folders first (mounted inside the NAS disk), then the disks."""
    from . import diskadmin, immich
    immich.hide_folders()
    for point in (disks.NAS_ROOT, ROOT):
        if not diskadmin._unmount(point):
            raise RuntimeError(f"The disk on {point} is in use")


def _switch_disks(data: dict) -> None:
    """Immich's name for the disk passes to the new one (see the top of this file)."""
    key = data.get("key", "")
    unmount_all()
    if not key:
        return
    old, new = os.path.realpath(NAS_DEVICE), os.path.realpath(MOVE_DEVICE)
    plan = key_plan(key, _fstype(new))
    if plan is None:
        raise RuntimeError("The new disk can't take Immich's name for the disk")
    was = new_serial(old)
    _update(old_serial=was)
    try:
        set_key(new, key, plan)
    except Exception:
        put_back_serial(old, was)
        raise
    from . import immich
    config = immich._load()
    config["disk_key"] = key
    immich._save(config)


async def _switch_options(data: dict) -> None:
    from . import diskadmin
    info = await diskadmin._supervisor("GET", "/addons/self/info")
    options = dict(info.get("options") or {})
    options["device"] = data["device"]
    options.pop("move_device", None)
    await grants.save_options(options)
