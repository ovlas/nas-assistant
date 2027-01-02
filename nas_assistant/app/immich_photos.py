"""Faces and search on all your photos, not only the ones the phone sent to Immich, with no way
for Immich to lose a file.

Immich reads other photos as an "external library": a folder it scans. Given the real folders
it could delete a photo (someone deletes it in the Immich app, the trash empties) or write
.xmp files next to it. So it never gets them: NAS Assistant keeps, for each person, a folder of
hard links to their photos and videos (.immich_photos/<user>/..., on the same disk), and
that is what Immich reads. A hard link is the same file under a second name, taking no space:
if Immich deletes it, only that name goes, the photo stays where it is; its .xmp files land in
that folder, not among yours. NAS Assistant only ever makes and removes links in that folder,
and never copies a photo: on a disk that can't make hard links (exFAT), it stays off.

Each person's library belongs to their Immich account: they see their own faces, nobody else's.
"""

import asyncio
import logging
import os
import uuid as uuidlib
from pathlib import Path
from typing import Dict, List, Optional, Set

from fastapi import HTTPException

from . import disks, storage
from .kinds import kind_of

log = logging.getLogger("uvicorn.error")

MIRROR = ".immich_photos"
LIBRARY_NAME = "NAS Assistant"
SYNC_SECONDS = 20 * 60
_syncing = asyncio.Lock()
_last: Dict[str, dict] = {}
_scanned: Set[str] = set()  # libraries scanned since NAS Assistant started


def root() -> Path:
    return disks.NAS_ROOT / MIRROR


def can_link() -> bool:
    """The NAS disk makes hard links (ext4, NTFS): the only way this is ever on."""
    if disks.state() != "mounted":
        return False
    probe_dir = root()
    try:
        probe_dir.mkdir(exist_ok=True)
        a, b = probe_dir / ".link-test-a", probe_dir / ".link-test-b"
        for p in (a, b):
            if p.exists():
                p.unlink()
        a.write_bytes(b"")
        try:
            os.link(a, b)
            return os.stat(a).st_ino == os.stat(b).st_ino
        finally:
            for p in (a, b):
                try:
                    p.unlink()
                except OSError:
                    pass
    except OSError:
        return False


def _space(user_id: str) -> Path:
    """The person's space on the NAS disk (files on an extra disk can't be linked from here)."""
    return storage.disk_roots()[0] / "users" / user_id


def _wanted(src_root: Path) -> Dict[str, Path]:
    """Every photo and video of a space, by path: not their Immich folder (Immich has those
    already), not hidden files or folders."""
    from .immich import FOLDER
    found: Dict[str, Path] = {}
    if not src_root.is_dir():
        return found
    for folder, dirs, names in os.walk(src_root):
        rel_folder = os.path.relpath(folder, src_root)
        rel_folder = "" if rel_folder == "." else rel_folder
        dirs[:] = [d for d in dirs if not d.startswith(".") and not (rel_folder == "" and d == FOLDER)
                   and not os.path.islink(os.path.join(folder, d))]
        for name in names:
            if name.startswith(".") or kind_of(name) not in ("image", "video"):
                continue
            full = Path(folder) / name
            if full.is_symlink() or not full.is_file():
                continue
            found[f"{rel_folder}/{name}" if rel_folder else name] = full
    return found


def sync_user(user_id: str) -> dict:
    """Make the person's folder of links match their photos. Blocking: call it in a thread."""
    src_root, dst_root = _space(user_id), root() / user_id
    mirror = root().resolve()
    if not str(dst_root.resolve()).startswith(str(mirror) + os.sep) or mirror in src_root.resolve().parents:
        raise RuntimeError("Unsafe folders")
    wanted = _wanted(src_root)
    made = removed = 0
    for rel, src in wanted.items():
        dst = dst_root / rel
        try:
            st = src.stat()
            try:
                if os.stat(dst).st_ino == st.st_ino:
                    continue  # already the same file
                dst.unlink()  # a link to an older version of the file: only the link goes
            except FileNotFoundError:
                pass
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.link(src, dst)  # never a copy: if it can't link, it doesn't
            made += 1
        except OSError as err:
            log.info("All photos: no link for %s: %s", rel, err)
    keep: Set[str] = set(wanted)
    for folder, dirs, names in os.walk(dst_root, topdown=False):
        for name in names:
            full = Path(folder) / name
            rel = str(full.relative_to(dst_root))
            base = rel[:-4] if rel.lower().endswith(".xmp") else rel
            if rel in keep or base in keep:
                continue
            try:
                full.unlink()  # a link (or Immich's .xmp) whose photo is gone or moved
                removed += 1
            except OSError:
                pass
        if Path(folder) != dst_root:
            try:
                os.rmdir(folder)  # only if empty
            except OSError:
                pass
    result = {"files": len(wanted), "made": made, "removed": removed}
    _last[user_id] = result
    return result


def forget_user(user_id: str) -> None:
    """Off: the folder of links goes (the photos themselves are never touched)."""
    dst_root = root() / user_id
    mirror = root().resolve()
    if not dst_root.exists() or not str(dst_root.resolve()).startswith(str(mirror) + os.sep):
        return
    for folder, dirs, names in os.walk(dst_root, topdown=False):
        for name in names:
            try:
                os.unlink(os.path.join(folder, name))
            except OSError:
                pass
        try:
            os.rmdir(folder)
        except OSError:
            pass


# --- Immich's side -----------------------------------------------------------------------------

def import_path(user_id: str) -> str:
    from . import immich
    return f"/mnt/{immich.disk_key()}/{MIRROR}/{user_id}"


async def ensure_library(user_id: str) -> Optional[str]:
    """The person's library in Immich (theirs alone), made if missing; scanned. Its id."""
    from . import immich
    account = immich.linked(user_id) or {}
    owner = account.get("immich_id")
    if not owner:
        return None
    path = import_path(user_id)
    libraries = await immich._admin("GET", "/libraries") or []
    mine = next((l for l in libraries if path in (l.get("importPaths") or [])), None)
    if not mine:
        mine = await immich._admin("POST", "/libraries", {
            "ownerId": owner, "name": LIBRARY_NAME, "importPaths": [path],
            "exclusionPatterns": ["**/.*", "**/.*/**", "**/@eaDir/**"]})
        log.info("All photos: Immich library made for %s", user_id)
    await immich._admin("POST", f"/libraries/{mine['id']}/scan", {})
    return mine["id"]


async def remove_library(user_id: str) -> None:
    from . import immich
    path = import_path(user_id)
    for lib in await immich._admin("GET", "/libraries") or []:
        if path in (lib.get("importPaths") or []):
            # Deleting the library removes its photos from Immich only: the links are removed by
            # forget_user, and the photos themselves were never given to it.
            await immich._admin("DELETE", f"/libraries/{lib['id']}")


async def sync_all(scan: bool = True) -> dict:
    """Every person with Immich: links up to date, and Immich told to look again if something changed."""
    from . import immich
    config = immich._load()
    if not config.get("all_photos") or not can_link():
        return {}
    results = {}
    async with _syncing:
        for user_id in (config.get("users") or {}):
            try:
                result = await asyncio.get_running_loop().run_in_executor(None, sync_user, user_id)
                if scan and (result["made"] or result["removed"] or user_id not in _scanned):
                    await ensure_library(user_id)
                    _scanned.add(user_id)
                results[user_id] = result
            except Exception as err:  # noqa: BLE001 - the next round tries again
                log.warning("All photos for %s: %s", user_id, err)
    return results


async def watch() -> None:
    await asyncio.sleep(90)
    while True:
        try:
            await sync_all()
        except Exception as err:  # noqa: BLE001
            log.warning("All photos: %s", err)
        await asyncio.sleep(SYNC_SECONDS)


def status() -> dict:
    from . import immich
    config = immich._load()
    fstype = immich._blkid(os.environ.get("NAS_DEVICE", ""), "TYPE") if os.environ.get("NAS_DEVICE") else ""
    return {"on": bool(config.get("all_photos")), "possible": can_link(), "fstype": fstype}


async def turn(on: bool) -> dict:
    """On: Immich is given the folder of links (a second folder in its add-on options, so it
    restarts once), every person's links are made and their library scanned. Off: libraries and
    links go; the photos stay as they are."""
    from . import immich
    config = immich._load()
    slug = config.get("addon")
    if not config.get("api_key") or not slug:
        raise HTTPException(409, "Immich is not set up yet")
    if on and not can_link():
        raise HTTPException(409, "This needs a NAS disk formatted as ext4")
    config["all_photos"] = bool(on)
    immich._save(config)
    root().mkdir(exist_ok=True)
    options = immich.immich_options(immich.disk_key())
    await immich._set_options(slug, options)
    try:
        await immich._sv("POST", f"/addons/{slug}/restart", timeout=600)
    except immich.SetupError as err:
        log.warning("Immich didn't restart: %s", err)
    if on:
        asyncio.get_running_loop().create_task(_after_restart())
    else:
        for user_id in list(config.get("users") or {}):
            try:
                await remove_library(user_id)
            except Exception as err:  # noqa: BLE001
                log.info("All photos off, library of %s: %s", user_id, err)
            await asyncio.get_running_loop().run_in_executor(None, forget_user, user_id)
    return status()


async def _after_restart() -> None:
    from . import immich
    for _ in range(60):  # Immich takes a while to come back
        try:
            await immich._admin("GET", "/server/ping")
            break
        except Exception:  # noqa: BLE001
            await asyncio.sleep(10)
    await sync_all()
