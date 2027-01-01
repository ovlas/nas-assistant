"""A copy, on the NAS disk, of the settings that belong with its files: the Immich accounts and
keys, the phones paired with a Shortcut, and the names and passwords for computers. They live in the add-on's own /data, which goes
away when the add-on is removed and which another NAS Assistant (the official add-on and a copy
of it) doesn't see. With the copy in .nas_assistant/settings, the settings come back with the disk.

Only NAS Assistant reads that folder: it is outside every user's space and the TVs' Family share.
The nightly backup copies it to the backup disk with the rest of the NAS disk."""

import json
import logging
import os
from pathlib import Path
from typing import List

from . import disks

log = logging.getLogger("uvicorn.error")


def _folder() -> Path:
    return disks.NAS_ROOT / ".nas_assistant" / "settings"


def _files() -> List[Path]:
    from . import devices, immich, links, shares  # they save through keep(): imported here, not at the top
    return [immich.CONFIG_FILE, devices.DEVICES_FILE, shares.ACCOUNTS_FILE, links.FILE, links.SECRET_FILE]


def _is_immich(path: Path) -> bool:
    from . import immich
    return path == immich.CONFIG_FILE


def _has_key(path: Path) -> bool:
    """An Immich settings file that can drive Immich (the administrator's key is in it)."""
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and bool(data.get("api_key"))


def _write(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    part.write_bytes(data)
    os.chmod(part, 0o600)  # the Immich keys are in it
    os.replace(part, target)


def restore() -> List[str]:
    """At startup: settings this NAS Assistant doesn't have yet come back from the disk.
    An Immich that this NAS Assistant can't drive takes the copy that can; a missing file its copy."""
    if disks.state() != "mounted":
        return []
    restored = []
    for here in _files():
        copy = _folder() / here.name
        if not copy.is_file():
            continue
        if _is_immich(here):
            if _has_key(here) or not _has_key(copy):
                continue
        elif here.exists():
            continue
        try:
            _write(here, copy.read_bytes())
        except OSError as err:
            log.warning("Settings from the NAS disk, %s: %s", here.name, err)
            continue
        restored.append(here.name)
    if restored:
        log.info("Settings back from the NAS disk: %s", ", ".join(restored))
    return restored


def keep() -> None:
    """After every change: the copy on the disk follows. A copy that can drive Immich is never
    replaced by settings that can't (a new install that hasn't got its keys yet)."""
    if disks.state() != "mounted":
        return
    for here in _files():
        copy = _folder() / here.name
        try:
            if not here.is_file():
                continue
            data = here.read_bytes()
            if copy.is_file() and copy.read_bytes() == data:
                continue
            if _is_immich(here) and _has_key(copy) and not _has_key(here):
                continue
            _write(copy, data)
            os.chmod(_folder(), 0o700)
        except OSError as err:
            log.warning("Settings copy on the NAS disk, %s: %s", here.name, err)
