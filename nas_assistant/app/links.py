"""Share links: photos, an album, a folder or a file for someone without Home Assistant.

"Share a link" makes a secret address (the public address of NAS Assistant, or the home one)
that opens a simple page in any browser, with no account: the photos as a grid, a viewer,
and downloads (one file, or everything as a .zip). A link can end after a few days, and can
ask for a password. Whoever made it sees their links and can stop any of them.

What a link shows is decided when it is opened, with its maker's own rights: an album shows
what is in it now; a folder its files and the folders inside, never anything above it. A link
never reaches anything else: every file is looked up again under what was shared.
"""

import hashlib
import hmac
import json
import logging
import os
import posixpath
import secrets
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from fastapi import HTTPException

from . import storage
from .auth import User
from .kinds import kind_of

log = logging.getLogger("uvicorn.error")

FILE = Path(os.environ.get("NAS_LINKS_FILE", "/data/links.json"))
SECRET_FILE = FILE.with_name("links.key")
DAYS = (1, 7, 30, 0)  # 0: it doesn't end
MAX_FILES = 5000
KINDS = ("album", "folder", "files")
TRIES = 10             # wrong passwords per link...
TRIES_SECONDS = 600    # ...in ten minutes
_tries: Dict[str, List[float]] = {}


def _load() -> Dict[str, dict]:
    try:
        data = json.loads(FILE.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: Dict[str, dict]) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    os.chmod(tmp, 0o600)
    os.replace(tmp, FILE)
    from . import settings_copy
    settings_copy.keep()


def _secret() -> bytes:
    try:
        return bytes.fromhex(SECRET_FILE.read_text().strip())
    except (OSError, ValueError):
        key = secrets.token_bytes(32)
        SECRET_FILE.parent.mkdir(parents=True, exist_ok=True)
        SECRET_FILE.write_text(key.hex())
        os.chmod(SECRET_FILE, 0o600)
        return key


def _hash(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32).hex()


def _owner(link: dict) -> User:
    return User(id=link["owner"], name=link.get("owner_name", ""), display_name=link.get("owner_name", ""),
                is_admin=False, device="", device_id="")


def _alive(link: Optional[dict]) -> bool:
    return bool(link) and (not link.get("expires") or link["expires"] > time.time())


# --- Making and stopping -------------------------------------------------------------------

def create(user: User, kind: str, title: str, days: int, password: str = "", space: str = "", path: str = "",
           album: str = "", items: Optional[List[dict]] = None) -> dict:
    if kind not in KINDS:
        raise HTTPException(400, "Unknown type")
    if days not in DAYS:
        raise HTTPException(400, "Invalid duration")
    link = {"owner": user.id, "owner_name": user.display_name or user.name, "kind": kind,
            "title": (title or "").strip()[:120], "created": int(time.time()),
            "expires": int(time.time() + days * 86400) if days else 0, "views": 0}
    if kind == "album":
        from . import albums
        col = albums.items(user, album)  # refuses an album this person can't see
        link["album"] = album
        link["title"] = link["title"] or col["name"]
    elif kind == "folder":
        target = storage.resolve(user, space, path)
        if not target.is_dir():
            raise HTTPException(404, "Folder not found")
        link.update(space=space, path=storage._clean_rel(path))
        link["title"] = link["title"] or (target.name if path.strip("/") else "")
    else:
        picked = []
        for item in (items or [])[:MAX_FILES]:
            sp, rel = str(item.get("space", "")), storage._clean_rel(str(item.get("path", "")))
            if storage.resolve(user, sp, rel).is_file():
                picked.append({"space": sp, "path": rel})
        if not picked:
            raise HTTPException(404, "File not found")
        link["items"] = picked
        if not link["title"]:
            link["title"] = posixpath.basename(picked[0]["path"]) if len(picked) == 1 else ""
    if password:
        salt = secrets.token_bytes(16)
        link["salt"], link["password"] = salt.hex(), _hash(password, salt)
    token = secrets.token_urlsafe(18)
    data = _load()
    # Links that ended more than a month ago are forgotten.
    data = {k: v for k, v in data.items() if not v.get("expires") or v["expires"] > time.time() - 30 * 86400}
    data[token] = link
    _save(data)
    return {"token": token, **public(token, link)}


def public(token: str, link: dict) -> dict:
    """What the maker sees of a link on their page."""
    return {"token": token, "kind": link["kind"], "title": link.get("title", ""), "created": link["created"],
            "expires": link.get("expires", 0), "password": bool(link.get("password")), "views": link.get("views", 0),
            "last_view": link.get("last_view"), "alive": _alive(link),
            "count": len(link.get("items") or []) if link["kind"] == "files" else None}


def mine(user: User) -> List[dict]:
    items = [public(t, l) for t, l in _load().items() if l.get("owner") == user.id]
    return sorted(items, key=lambda l: -l["created"])


def stop(user: User, token: str) -> None:
    data = _load()
    link = data.get(token)
    if not link or (link.get("owner") != user.id and not user.is_admin):
        raise HTTPException(404, "Not found")
    del data[token]
    _save(data)


# --- Opening ---------------------------------------------------------------------------------

def get(token: str) -> dict:
    link = _load().get(token)
    if not _alive(link):
        raise HTTPException(404, "This link doesn't work anymore")
    return link


def key(token: str, link: dict) -> str:
    """The value of the cookie that opens a link with a password (changes if the password does)."""
    return hmac.new(_secret(), f"{token}:{link.get('password', '')}".encode(), hashlib.sha256).hexdigest()


def unlocked(token: str, link: dict, cookie: Optional[str]) -> bool:
    return not link.get("password") or bool(cookie) and hmac.compare_digest(cookie, key(token, link))


def unlock(token: str, password: str) -> str:
    link = get(token)
    now = time.time()
    recent = [t for t in _tries.get(token, []) if t > now - TRIES_SECONDS]
    if len(recent) >= TRIES:
        raise HTTPException(429, "Too many tries: wait a few minutes")
    if not link.get("password") or hmac.compare_digest(_hash(password, bytes.fromhex(link["salt"])), link["password"]):
        _tries.pop(token, None)
        return key(token, link)
    _tries[token] = recent + [now]
    raise HTTPException(403, "Wrong password")


def seen(token: str) -> None:
    data = _load()
    if token in data:
        data[token]["views"] = data[token].get("views", 0) + 1
        data[token]["last_view"] = int(time.time())
        _save(data)


def _clean_sub(sub: str) -> str:
    """A folder inside a shared folder: never above it."""
    sub = posixpath.normpath("/" + (sub or "").strip("/")).lstrip("/")
    return "" if sub == "." else sub


def _entry(full: Path, item_id: str) -> Optional[dict]:
    try:
        st = full.stat()
    except OSError:
        return None
    return {"id": item_id, "name": full.name, "size": st.st_size, "kind": kind_of(full.name) or "other",
            "modified": int(st.st_mtime), "v": st.st_mtime_ns}


def listing(token: str, link: dict, sub: str = "") -> dict:
    """The files of a link (and, for a folder, the folders in it), for its page."""
    owner = _owner(link)
    folders: List[str] = []
    files: List[dict] = []
    if link["kind"] == "folder":
        sub = _clean_sub(sub)
        rel = posixpath.join(link["path"], sub) if sub else link["path"]
        try:
            entries = storage.list_dir(owner, link["space"], rel)
        except HTTPException:
            raise HTTPException(404, "Folder not found")
        for e in entries:
            if e.get("name", "").startswith("."):
                continue
            item_id = posixpath.join(sub, e["name"]) if sub else e["name"]
            if e.get("is_dir"):
                folders.append(e["name"])
            else:
                files.append({"id": item_id, "name": e["name"], "size": e.get("size", 0),
                              "kind": kind_of(e["name"]) or "other", "modified": e.get("modified", 0),
                              "v": e.get("v") or e.get("modified", 0)})
        files.sort(key=lambda f: (f["kind"] not in ("image", "video"), -f["modified"]))
        folders.sort(key=str.casefold)
    else:
        for index, (space, path) in enumerate(_items(link)):
            try:
                full = storage.resolve(owner, space, path)
            except HTTPException:
                continue
            entry = _entry(full, str(index)) if full.is_file() else None
            if entry:
                files.append(entry)
    return {"title": link.get("title", ""), "owner": link.get("owner_name", ""), "kind": link["kind"],
            "expires": link.get("expires", 0), "sub": sub if link["kind"] == "folder" else "",
            "folders": folders, "files": files}


def _items(link: dict) -> List[Tuple[str, str]]:
    if link["kind"] == "album":
        from . import albums
        try:
            col = albums.items(_owner(link), link["album"])
        except HTTPException:
            return []  # the album was deleted
        return [(i["space"], i["path"]) for i in col["items"]]
    return [(i["space"], i["path"]) for i in link.get("items") or []]


def file(token: str, link: dict, item_id: str) -> Path:
    """One file of a link, looked up again under what was shared."""
    owner = _owner(link)
    if link["kind"] == "folder":
        sub = _clean_sub(item_id)
        if not sub:
            raise HTTPException(404, "File not found")
        full = storage.resolve(owner, link["space"], posixpath.join(link["path"], sub))
        base = storage.candidates(owner, link["space"], link["path"])
        if not any(full == b or b in full.parents for b in base):
            raise HTTPException(404, "File not found")
    else:
        items = _items(link)
        try:
            space, path = items[int(item_id)]
        except (ValueError, IndexError):
            raise HTTPException(404, "File not found")
        full = storage.resolve(owner, space, path)
    if not full.is_file() or full.name.startswith("."):
        raise HTTPException(404, "File not found")
    return full


def all_files(token: str, link: dict, sub: str = "") -> List[Tuple[Path, str]]:
    """Everything of a link (a folder: this folder and the ones inside), for the .zip."""
    from . import downloads
    owner = _owner(link)
    if link["kind"] == "folder":
        sub = _clean_sub(sub)
        rel = posixpath.join(link["path"], sub) if sub else link["path"]
        return downloads.folder_files(storage.candidates(owner, link["space"], rel))
    found, names = [], set()
    for index in range(len(_items(link))):
        try:
            full = file(token, link, str(index))
        except HTTPException:
            continue
        name, n = full.name, 1
        while name in names:  # two photos with the same name from two folders
            n += 1
            name = f"{full.stem} ({n}){full.suffix}"
        names.add(name)
        found.append((full, name))
    return found
