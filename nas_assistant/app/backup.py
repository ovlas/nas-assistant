"""Backup of the NAS disk to a second disk, like a mature NAS.

Every night (and on demand) the NAS disk is copied to the backup disk,
incrementally: only files whose size or date changed are copied. Nothing is lost between two
backups: when a file is changed or deleted, its previous copy moves to
versions/<date>/ and stays there for `backup_keep_days` days.

Everything is written inside one folder of the backup disk,
"NAS Assistant Backup"; nothing else on that disk is ever touched, and the
disk is never formatted.
"""

import asyncio
import hashlib
import json
import logging
import os
import random
import shutil
import stat
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool

from . import alerts, disks, storage

log = logging.getLogger("uvicorn.error")

ROOT = Path(os.environ.get("NAS_BACKUP_ROOT", "/backup"))
FOLDER = ROOT / "NAS Assistant Backup"
CURRENT = FOLDER / "current"
VERSIONS = FOLDER / "versions"
STATUS_FILE = Path(os.environ.get("NAS_BACKUP_STATUS", "/data/backup.json"))
STATE = os.environ.get("NAS_BACKUP_STATE", "none")  # none, mounted, missing, same
SAME_DISK = os.environ.get("NAS_BACKUP_SAME_DISK") == "1"
AT = os.environ.get("NAS_BACKUP_TIME", "03:00")
KEEP_DAYS = int(os.environ.get("NAS_BACKUP_KEEP_DAYS", "30"))
STAMP = "%Y-%m-%d_%H%M"
# Rebuilt by the add-on, deleted on purpose, or written by the operating system.
EXCLUDED_PATHS = (
    ".nas_assistant/thumbs", ".trash", "lost+found", "System Volume Information", "$RECYCLE.BIN",
    # Immich: its photos are copied from each user's Immich folder (users/<id>/Immich); what it
    # makes from them is made again. Its own database dumps (.immich/backups) are kept.
    ".immich/library", ".immich/thumbs", ".immich/encoded-video", ".immich/upload",
    # The links Immich reads for faces on all photos (immich_photos.py): the photos are copied from their folders.
    ".immich_photos",
)
CHUNK = 4 * 1024 * 1024

_lock = threading.Lock()
_progress = {"running": False, "percent": 0, "started": None}


def _load() -> dict:
    try:
        return json.loads(STATUS_FILE.read_text())
    except (OSError, ValueError):
        return {}


def _save(data: dict) -> None:
    STATUS_FILE.write_text(json.dumps(data))


def next_run(now: Optional[datetime] = None) -> datetime:
    now = now or datetime.now()
    hour, minute = map(int, AT.split(":"))
    run = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return run if run > now else run + timedelta(days=1)


def _prune_versions() -> None:
    limit = datetime.now() - timedelta(days=KEEP_DAYS)
    for version in VERSIONS.iterdir():
        try:
            taken = datetime.strptime(version.name, STAMP)
        except ValueError:
            continue  # not ours
        if taken < limit:
            shutil.rmtree(version, ignore_errors=True)


def _excluded(rel: str) -> bool:
    name = rel.rsplit("/", 1)[-1]
    if name.startswith(".") and name.endswith(".part"):
        return True  # uploads in progress
    return any(rel == e or rel.startswith(e + "/") for e in EXCLUDED_PATHS)


# The extra-storage disk is backed up too, into its own folder of the copy.
EXTRA_PREFIX = "Extra disk"


def _sources() -> list:
    """(prefix in the backup, real folder) for each disk to copy."""
    found = [("", disks.NAS_ROOT)]
    if storage.EXTRA_STATE == "mounted":
        # Only NAS Assistant's folders of the extra disk, wherever they are on it.
        extra = storage.data_root(storage.EXTRA_MOUNT, storage.EXTRA_MOUNT / storage.DATA_FOLDER)
        if extra.is_dir():
            found.append((EXTRA_PREFIX, extra))
    return found


def _source_path(rel: str) -> Path:
    for prefix, root in reversed(_sources()):
        if prefix and (rel == prefix or rel.startswith(prefix + "/")):
            return root / rel[len(prefix) + 1:]
    return disks.NAS_ROOT / rel


def _scan(root: Path) -> dict:
    """{relative path: (size, mtime)} of every file under root, skipping exclusions."""
    files = {}
    for folder, dirs, names in os.walk(root):
        base = os.path.relpath(folder, root)
        base = "" if base == "." else base + "/"
        dirs[:] = [d for d in dirs if not _excluded(base + d)]
        for name in names:
            rel = base + name
            if _excluded(rel):
                continue
            try:
                st = os.lstat(os.path.join(folder, name))
            except OSError:
                continue  # vanished meanwhile
            if stat.S_ISREG(st.st_mode):  # regular files only, no links or devices
                files[rel] = (st.st_size, st.st_mtime)
    return files


def _keep_old(rel: str, version_dir: Path) -> None:
    """Move the backup copy of a file into this run's versions folder."""
    old = CURRENT / rel
    target = version_dir / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    os.replace(old, target)


def _copy(rel: str, done: list, total: int) -> None:
    src = _source_path(rel)
    dst = CURRENT / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    partial = dst.with_name(f".{dst.name}.nasbackup")
    with open(src, "rb") as fin, open(partial, "wb") as fout:
        while True:
            chunk = fin.read(CHUNK)
            if not chunk:
                break
            fout.write(chunk)
            done[0] += len(chunk)
            _progress["percent"] = min(99, int(done[0] * 100 / total)) if total else 0
    shutil.copystat(src, partial)
    os.replace(partial, dst)


def run() -> dict:
    """Run one backup now. Blocking: call it from a worker thread.

    Only what changed (size or modification time) is copied. The previous
    copy of a changed or deleted file is moved to versions/<date>/."""
    if STATE != "mounted":
        raise HTTPException(503, "Backup disk not available")
    if disks.state() != "mounted":
        raise HTTPException(503, "NAS disk not available")
    if not _lock.acquire(blocking=False):
        raise HTTPException(409, "A backup is already running")
    started = int(time.time())
    result = {"start": started, "ok": False, "files": 0, "bytes": 0, "kept": 0}
    errors = []
    try:
        _progress.update(running=True, percent=0, started=started)
        CURRENT.mkdir(parents=True, exist_ok=True)
        VERSIONS.mkdir(parents=True, exist_ok=True)
        version_dir = VERSIONS / datetime.now().strftime(STAMP)
        source = {}
        for prefix, root in _sources():
            source.update({(f"{prefix}/{rel}" if prefix else rel): info for rel, info in _scan(root).items()
                           if not (not prefix and rel.split("/")[0] == EXTRA_PREFIX)})
        backed = _scan(CURRENT)
        # FAT/exFAT keep times to 2 seconds: smaller differences are not changes.
        changed = [rel for rel, (size, mtime) in source.items()
                   if rel not in backed or backed[rel][0] != size or abs(backed[rel][1] - mtime) > 2]
        gone = [rel for rel in backed if rel not in source]
        total = sum(source[rel][0] for rel in changed)
        done = [0]
        for rel in gone:
            try:
                _keep_old(rel, version_dir)
                result["kept"] += 1
            except OSError as err:
                errors.append(f"{rel}: {err}")
        for rel in changed:
            try:
                if rel in backed:
                    _keep_old(rel, version_dir)
                    result["kept"] += 1
                _copy(rel, done, total)
                result["files"] += 1
                result["bytes"] += source[rel][0]
            except OSError as err:
                errors.append(f"{rel}: {err}")
        # Folders that no longer exist on the NAS disk (now empty in the backup).
        for folder, dirs, names in os.walk(CURRENT, topdown=False):
            if folder != str(CURRENT) and not os.listdir(folder):
                rel = os.path.relpath(folder, CURRENT)
                if not _source_path(rel).is_dir():
                    os.rmdir(folder)
        result["ok"] = not errors
        result["message"] = f"{len(errors)} errors, first: {errors[0]}" if errors else ""
        _prune_versions()
    except OSError as err:
        result["message"] = str(err)
    finally:
        result["end"] = int(time.time())
        _progress.update(running=False, percent=0, started=None)
        data = _load()
        data["last"] = result
        if result["ok"]:
            data["last_ok"] = result["end"]
        _save(data)
        _lock.release()
        if result["ok"]:
            for key in ("backup_failed", "backup_late", "backup_missing"):
                alerts.run_soon(alerts.clear(key))
        else:
            alerts.run_soon(alerts.raise_alert("backup_failed", "backup_failed",
                                               why=(result.get("message") or "?")[:160]))
        log.info("Backup %s: %s", "done" if result["ok"] else "failed",
                 {k: v for k, v in result.items() if k != "message"} | {"message": result.get("message", "")[:200]})
    return result


# --- The check: is the copy really good? ---------------------------------------------------------
# After each good backup some files picked at random are read back from the backup disk and
# compared with the originals, byte for byte (SHA-256). A copy that differs is copied again.
CHECK_FILES = 20
CHECK_BYTES = 2 * 1024 ** 3     # at most this much read per check (twice: copy and original)
CHECK_MAX_FILE = 1024 ** 3      # a huge video is left for another time


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def verify(count: int = CHECK_FILES, rng: Optional[random.Random] = None) -> dict:
    """Compare some files of the copy with the originals. Blocking: call it from a worker thread.
    Only files unchanged since they were copied count (else a difference is just a newer original)."""
    if STATE != "mounted" or disks.state() != "mounted":
        raise HTTPException(503, "Backup disk not available")
    if not _lock.acquire(blocking=False):
        raise HTTPException(409, "A backup is already running")
    result = {"at": int(time.time()), "files": 0, "bytes": 0, "bad": [], "repaired": 0}
    try:
        backed = [(rel, info) for rel, info in _scan(CURRENT).items() if 0 < info[0] <= CHECK_MAX_FILE]
        (rng or random).shuffle(backed)
        for rel, (size, mtime) in backed:
            if result["files"] >= count or result["bytes"] + size > CHECK_BYTES:
                break
            src = _source_path(rel)
            try:
                st = src.stat()
                if st.st_size != size or abs(st.st_mtime - mtime) > 2:
                    continue  # changed since the backup: the next one copies it
                same = _digest(CURRENT / rel) == _digest(src)
            except OSError:
                continue
            result["files"] += 1
            result["bytes"] += size
            if not same:
                result["bad"].append(rel)
                try:
                    _copy(rel, [0], 0)  # the copy is wrong: copy it again
                    result["repaired"] += 1
                except OSError as err:
                    log.warning("Backup check: can't copy %s again: %s", rel, err)
        result["ok"] = not result["bad"]
    finally:
        _lock.release()
    data = _load()
    data["verified"] = result
    _save(data)
    if result["bad"]:
        log.warning("Backup check: %d of %d files differed from the originals: %s",
                    len(result["bad"]), result["files"], result["bad"][:5])
        alerts.run_soon(alerts.raise_alert("backup_broken", "backup_broken", n=len(result["bad"]), total=result["files"]))
    else:
        log.info("Backup check: %d files read back, all the same as the originals", result["files"])
        alerts.run_soon(alerts.clear("backup_broken"))
    return result


# --- Previous versions of a file: what the nightly backup kept ----------------------------------

def _backup_rel(full: Path) -> Optional[str]:
    """Where a file of the NAS is in the backup (its path in current/ and in each versions/<date>/)."""
    for prefix, root in sorted(_sources(), key=lambda s: -len(str(s[1]))):
        root = Path(root)
        if full == root or root in full.parents:
            rel = str(full.relative_to(root))
            return f"{prefix}/{rel}" if prefix else rel
    return None


def versions(full: Path) -> list:
    """The earlier copies of a file the backup keeps, newest first: each one as the file was when
    a backup replaced it (kept `backup_keep_days` days), and tonight's copy if the file changed since."""
    if STATE != "mounted":
        raise HTTPException(503, "Backup disk not available")
    rel = _backup_rel(full)
    if not rel or _excluded(rel):
        return []
    found = []
    try:
        now = full.stat()
        current = (now.st_size, now.st_mtime)
    except OSError:
        current = None
    candidates = [("current", CURRENT / rel)]
    if VERSIONS.is_dir():
        candidates += [(v.name, v / rel) for v in VERSIONS.iterdir() if v.is_dir()]
    for version_id, copy in candidates:
        try:
            st = copy.stat()
        except OSError:
            continue
        if not copy.is_file() or (current and st.st_size == current[0] and abs(st.st_mtime - current[1]) <= 2):
            continue  # the same as the file now
        found.append({"id": version_id, "modified": int(st.st_mtime), "size": st.st_size})
    found.sort(key=lambda v: -v["modified"])
    seen, result = set(), []
    for v in found:  # the same old copy kept twice counts once
        key = (v["modified"], v["size"])
        if key not in seen:
            seen.add(key)
            result.append(v)
    return result


def version_file(full: Path, version_id: str) -> Path:
    if STATE != "mounted":
        raise HTTPException(503, "Backup disk not available")
    rel = _backup_rel(full)
    if not rel or "/" in version_id or version_id in ("", ".", ".."):
        raise HTTPException(404, "Version not found")
    base = CURRENT if version_id == "current" else VERSIONS / version_id
    copy = (base / rel).resolve()
    if not copy.is_file() or FOLDER.resolve() not in copy.parents:
        raise HTTPException(404, "Version not found")
    return copy


def status() -> dict:
    data = _load()
    info = {
        "state": STATE,
        "same_disk": SAME_DISK,
        "running": _progress["running"],
        "percent": _progress["percent"],
        "last": data.get("last"),
        "last_ok": data.get("last_ok"),
        "verified": data.get("verified"),
        "next": int(next_run().timestamp()) if STATE == "mounted" else None,
        "time": AT,
        "keep_days": KEEP_DAYS,
        # For the "open the add-on configuration" link: the hostname is the slug with dashes.
        "addon": os.environ.get("HOSTNAME", "").replace("-", "_"),
    }
    if STATE == "mounted":
        total, used, free = shutil.disk_usage(ROOT)
        info["usage"] = {"total": total, "used": used, "free": free}
        info["versions"] = len([v for v in VERSIONS.iterdir() if v.is_dir()]) if VERSIONS.exists() else 0
    return info


async def start() -> bool:
    """Start a backup in the background; False if one is already running."""
    if _lock.locked():
        return False
    asyncio.get_running_loop().create_task(_run_logged())
    return True


async def _run_logged() -> None:
    try:
        result = await run_in_threadpool(run)
    except HTTPException as err:
        log.warning("Backup not started: %s", err.detail)
        return
    if result.get("ok"):
        try:
            await run_in_threadpool(verify)
        except HTTPException as err:
            log.info("Backup check not done: %s", err.detail)


LATE_DAYS = 3


def expected() -> bool:
    """A backup disk was chosen (plugged in or not): backups are expected every night."""
    from . import grants
    return STATE == "mounted" or bool(grants.chosen().get("backup_device"))


async def _nightly() -> None:
    """The nightly backup, or the alert saying why there was none."""
    if STATE == "mounted":
        await _run_logged()
    elif expected():
        await alerts.raise_alert("backup_missing", "backup_missing")
    last_ok = _load().get("last_ok") or 0
    if expected() and last_ok and time.time() - last_ok > LATE_DAYS * 86400:
        await alerts.raise_alert("backup_late", "backup_late", days=int((time.time() - last_ok) // 86400))


async def scheduler() -> None:
    """Daily backups at backup_time. If the last one is over a day old
    (Home Assistant was off at night), catch up a few minutes after start."""
    alerts.bind_loop()
    if not expected():
        return
    last_ok = _load().get("last_ok") or 0
    if STATE == "mounted" and time.time() - last_ok > 25 * 3600:
        await asyncio.sleep(5 * 60)
        await _run_logged()
    while True:
        await asyncio.sleep(max(1, (next_run() - datetime.now()).total_seconds()))
        try:
            await _nightly()
        except Exception as err:  # noqa: BLE001 - the next night comes anyway
            log.warning("Nightly backup: %s", err)
