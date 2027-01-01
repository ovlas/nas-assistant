"""The NAS from a computer away from home: a WebDAV folder at <public address>/dav/.

On a Mac: Finder, Go, Connect to Server, https://nas.example.com/dav/, with the name and
password of the Computer page (the same as at home). It shows the same two folders as the
network drive at home: one's own space and Family. It goes through NAS Assistant's own file
code, so it is the same as the page: the Immich folder is read only, deleting goes to Recently
deleted, a folder on both disks of the pool is one folder.

Only what the Finder needs of WebDAV: reading and writing files and folders, moving, copying,
and locks that lock nothing (the Finder opens a server without them read only).
Big files from outside: Cloudflare takes at most 100 MB in one request, so the page (which
sends files in pieces) is the way for those.
"""

import base64
import hashlib
import mimetypes
import os
import shutil
import time
import uuid
from email.utils import formatdate
from pathlib import Path
from typing import Dict, Optional, Tuple
from urllib.parse import quote, unquote, urlparse
from xml.sax.saxutils import escape

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response

from . import disks, shares, storage
from .auth import User

router = APIRouter()

PREFIX = "/dav"
METHODS = "OPTIONS, GET, HEAD, PUT, DELETE, PROPFIND, PROPPATCH, MKCOL, COPY, MOVE, LOCK, UNLOCK"
REALM = 'Basic realm="NAS Assistant", charset="UTF-8"'
MAX_FAILURES = 10           # wrong passwords per minute and address
CACHE_SECONDS = 300

_failures: Dict[str, Tuple[float, int]] = {}
_known: Dict[str, Tuple[float, User]] = {}


# --- Who is it -----------------------------------------------------------------------------------

def _client(request: Request) -> str:
    return request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "")


def _user(request: Request) -> User:
    header = request.headers.get("authorization", "")
    client = _client(request)
    start, count = _failures.get(client, (0.0, 0))
    if count >= MAX_FAILURES and time.monotonic() - start < 60:
        raise HTTPException(429, "Too many attempts, try again in a minute")
    if header.lower().startswith("basic "):
        key = hashlib.sha256(header.encode()).hexdigest()
        cached = _known.get(key)
        if cached and cached[0] > time.monotonic():
            return cached[1]
        try:
            login, _, password = base64.b64decode(header[6:]).decode("utf-8").partition(":")
        except (ValueError, UnicodeDecodeError):
            login = password = ""
        found = shares.check(login, password) if login and password else None
        if found:
            uid, account = found
            user = User(id=uid, name=account["login"], display_name=account["share"])
            if len(_known) > 1000:
                _known.clear()
            _known[key] = (time.monotonic() + CACHE_SECONDS, user)
            return user
        now = time.monotonic()
        if now - start > 60:
            start, count = now, 0
        _failures[client] = (start, count + 1)
        if len(_failures) > 10000:
            _failures.clear()
    raise HTTPException(401, "Name or password not right", headers={"WWW-Authenticate": REALM})


# --- Where is it ---------------------------------------------------------------------------------

def _tops(user: User) -> Dict[str, str]:
    """The two folders at the top: the person's own space, and Family."""
    return {user.display_name: "personal", shares.FAMILY_NAME: "family"}


def _locate(user: User, path: str) -> Tuple[Optional[str], str, str]:
    """(space, path inside it, top folder name) of a WebDAV path; (None, "", "") for the top."""
    parts = [p for p in unquote(path).split("/") if p]
    if not parts:
        return None, "", ""
    for top, space in _tops(user).items():
        if parts[0].casefold() == top.casefold():
            rel = "/".join(parts[1:])
            if any(p in (".", "..") for p in parts[1:]):
                raise HTTPException(400, "Invalid path")
            return space, rel, top
    raise HTTPException(404, "Not found")


def _existing(user: User, space: str, rel: str) -> Optional[Path]:
    if not rel:
        return storage.roots(user, space)[0][1]
    found = storage.candidates(user, space, rel)
    return found[0] if found else None


def _href(*parts: str, folder: bool = False) -> str:
    path = "/".join(quote(p) for p in parts if p)
    return f"{PREFIX}/{path}" + ("/" if folder and path else "") if path else f"{PREFIX}/"


def _destination(request: Request, user: User) -> Tuple[str, str]:
    dest = request.headers.get("destination", "")
    path = urlparse(dest).path
    if not path.startswith(PREFIX + "/"):
        raise HTTPException(502, "Destination elsewhere")
    space, rel, _ = _locate(user, path[len(PREFIX):])
    if space is None or not rel:
        raise HTTPException(403, "Not here")
    return space, rel.rstrip("/")


# --- Answers ---------------------------------------------------------------------------------------

def _prop(href: str, name: str, is_dir: bool, size: int, mtime: float, ctime: float,
          quota: Optional[Tuple[int, int]] = None) -> str:
    when = formatdate(mtime, usegmt=True)
    created = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ctime))
    props = [f"<D:displayname>{escape(name)}</D:displayname>",
             f"<D:getlastmodified>{when}</D:getlastmodified>",
             f"<D:creationdate>{created}</D:creationdate>",
             f'<D:getetag>"{int(mtime * 1000):x}-{size:x}"</D:getetag>',
             "<D:supportedlock><D:lockentry><D:lockscope><D:exclusive/></D:lockscope>"
             "<D:locktype><D:write/></D:locktype></D:lockentry></D:supportedlock>",
             "<D:lockdiscovery/>"]
    if is_dir:
        props.append("<D:resourcetype><D:collection/></D:resourcetype>")
        if quota:
            props.append(f"<D:quota-used-bytes>{quota[0]}</D:quota-used-bytes>"
                         f"<D:quota-available-bytes>{quota[1]}</D:quota-available-bytes>")
    else:
        kind = mimetypes.guess_type(name)[0] or "application/octet-stream"
        props += ["<D:resourcetype/>", f"<D:getcontentlength>{size}</D:getcontentlength>",
                  f"<D:getcontenttype>{kind}</D:getcontenttype>"]
    return (f"<D:response><D:href>{escape(href)}</D:href><D:propstat><D:prop>{''.join(props)}</D:prop>"
            "<D:status>HTTP/1.1 200 OK</D:status></D:propstat></D:response>")


def _multistatus(responses) -> Response:
    body = '<?xml version="1.0" encoding="utf-8"?><D:multistatus xmlns:D="DAV:">' + "".join(responses) + \
           "</D:multistatus>"
    return Response(body, status_code=207, media_type="application/xml; charset=utf-8")


def _quota() -> Tuple[int, int]:
    usage = storage.usage()
    return usage["used"], usage["free"]


def _entry_prop(user: User, top: str, space: str, rel: str, path: Path) -> str:
    stat = path.stat()
    is_dir = path.is_dir()
    parts = [top] + [p for p in rel.split("/") if p]
    return _prop(_href(*parts, folder=is_dir), parts[-1], is_dir, 0 if is_dir else stat.st_size,
                 stat.st_mtime, stat.st_ctime, _quota() if is_dir and not rel else None)


def _propfind(user: User, path: str, depth: str) -> Response:
    space, rel, top = _locate(user, path)
    now = time.time()
    if space is None:  # the top: the two folders
        responses = [_prop(_href(), "NAS Assistant", True, 0, now, now, _quota())]
        if depth != "0":
            for name, where in _tops(user).items():
                root = storage.roots(user, where)[0][1]
                stat = root.stat()
                responses.append(_prop(_href(name, folder=True), name, True, 0, stat.st_mtime, stat.st_ctime))
        return _multistatus(responses)
    target = _existing(user, space, rel)
    if target is None or rel in storage._hidden(user, space):
        raise HTTPException(404, "Not found")
    responses = [_entry_prop(user, top, space, rel, target)]
    if depth != "0" and target.is_dir():
        for entry in storage.list_dir(user, space, rel):
            sub = f"{rel}/{entry['name']}" if rel else entry["name"]
            parts = [top] + sub.split("/")
            responses.append(_prop(_href(*parts, folder=entry["is_dir"]), entry["name"], entry["is_dir"],
                                   entry["size"], entry["modified"], entry["added"]))
    return _multistatus(responses)


def _check_leaf(name: str) -> str:
    """A file or folder name from a computer. Dot files are fine here (the Mac's ._ files and
    .DS_Store): the page doesn't show them."""
    if not name or name in (".", "..") or "/" in name or "\\" in name:
        raise HTTPException(400, "Invalid name")
    return name


def _parent_folder(user: User, space: str, rel: str) -> Path:
    parent = os.path.dirname(rel)
    folder = _existing(user, space, parent)
    if folder is None or not folder.is_dir():
        raise HTTPException(409, "The folder isn't there")
    return folder


async def _put(request: Request, user: User, space: str, rel: str) -> Response:
    name = _check_leaf(os.path.basename(rel))
    storage.check_writable(user, space, rel)
    existed = _existing(user, space, rel)
    if existed is not None and existed.is_dir():
        raise HTTPException(405, "A folder has that name")
    target = existed or storage.resolve(user, space, rel)
    if existed is None:
        _parent_folder(user, space, rel)
        target.parent.mkdir(parents=True, exist_ok=True)  # the folder on the disk it goes to
    partial = target.parent / f".{name}.dav-part"
    try:
        with open(partial, "wb") as out:
            async for chunk in request.stream():
                out.write(chunk)
        os.replace(partial, target)
    finally:
        partial.unlink(missing_ok=True)
    return Response(status_code=204 if existed is not None else 201)


def _delete(user: User, space: str, rel: str) -> None:
    if not rel:
        raise HTTPException(403, "Not the whole space")
    if storage.kept_by(user, space, rel):
        storage.check_writable(user, space, rel)
    storage.move_to_trash(user, space, rel)  # to Recently deleted, as from the page


def _move_or_copy(user: User, space: str, rel: str, request: Request, copy: bool) -> Response:
    if not rel:
        raise HTTPException(403, "Not the whole space")
    to_space, to_rel = _destination(request, user)
    if (space, rel) == (to_space, to_rel):
        raise HTTPException(403, "Same place")
    source = _existing(user, space, rel)
    if source is None:
        raise HTTPException(404, "Not found")
    storage.check_writable(user, to_space, to_rel)
    if not copy:
        storage.check_writable(user, space, rel)
    overwrite = request.headers.get("overwrite", "T").upper() != "F"
    replaced = _existing(user, to_space, to_rel) is not None
    if replaced:
        if not overwrite:
            raise HTTPException(412, "Already there")
        _delete(user, to_space, to_rel)
    _parent_folder(user, to_space, to_rel)
    new_name = _check_leaf(os.path.basename(to_rel))
    if copy:
        target = storage.resolve(user, to_space, to_rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(source, target)
        else:
            shutil.copy2(source, target)
    else:
        parent, old_parent = os.path.dirname(to_rel), os.path.dirname(rel)
        moved = rel
        if (to_space, parent) != (space, old_parent):
            moved = storage.move(user, space, rel, to_space, parent)["path"]
        if os.path.basename(moved) != new_name:
            sources = storage.candidates(user, to_space, moved)
            for src in sources:
                os.rename(src, src.parent / new_name)
    return Response(status_code=204 if replaced else 201)


def _lock(request: Request, path: str, user: User, space: Optional[str], rel: str) -> Response:
    """A lock that locks nothing: the Finder writes only to servers that offer locks."""
    created = False
    if space is not None and rel and _existing(user, space, rel) is None:
        storage.check_writable(user, space, rel)
        _parent_folder(user, space, rel)
        target = storage.resolve(user, space, rel)
        target.touch()
        created = True
    token = f"opaquelocktoken:{uuid.uuid4()}"
    timeout = request.headers.get("timeout", "Second-3600").split(",")[0].strip() or "Second-3600"
    body = ('<?xml version="1.0" encoding="utf-8"?><D:prop xmlns:D="DAV:"><D:lockdiscovery><D:activelock>'
            "<D:locktype><D:write/></D:locktype><D:lockscope><D:exclusive/></D:lockscope><D:depth>0</D:depth>"
            f"<D:timeout>{escape(timeout)}</D:timeout><D:locktoken><D:href>{token}</D:href></D:locktoken>"
            f"<D:lockroot><D:href>{escape(PREFIX + path)}</D:href></D:lockroot>"
            "</D:activelock></D:lockdiscovery></D:prop>")
    return Response(body, status_code=201 if created else 200, media_type="application/xml; charset=utf-8",
                    headers={"Lock-Token": f"<{token}>"})


def _proppatch(path: str) -> Response:
    """Properties the Finder sets (dates, Windows attributes): said yes to, kept nowhere."""
    return _multistatus([f"<D:response><D:href>{escape(PREFIX + path)}</D:href><D:propstat><D:prop/>"
                         "<D:status>HTTP/1.1 200 OK</D:status></D:propstat></D:response>"])


@router.api_route(PREFIX, methods=METHODS.split(", "), include_in_schema=False)
@router.api_route(PREFIX + "/{path:path}", methods=METHODS.split(", "), include_in_schema=False)
async def dav(request: Request, path: str = "") -> Response:
    method = request.method
    if method == "OPTIONS":
        headers = {"DAV": "1, 2", "Allow": METHODS, "MS-Author-Via": "DAV"}
        return Response(status_code=200, headers=headers)
    user = _user(request)
    if disks.state() != "mounted":
        raise HTTPException(503, "NAS disk not available")
    path = "/" + path.strip("/")
    if method == "PROPFIND":
        return _propfind(user, path, request.headers.get("depth", "1"))
    space, rel, _ = _locate(user, path)
    if method == "LOCK":
        return _lock(request, path, user, space, rel)
    if method == "UNLOCK":
        return Response(status_code=204)
    if method == "PROPPATCH":
        return _proppatch(path)
    if space is None:
        if method in ("GET", "HEAD"):
            return Response("NAS Assistant", media_type="text/plain")
        raise HTTPException(403, "Not at the top")
    if method in ("GET", "HEAD"):
        target = _existing(user, space, rel)
        if target is None:
            raise HTTPException(404, "Not found")
        if target.is_dir():
            return Response(f"{os.path.basename(rel) or space}", media_type="text/plain")
        return FileResponse(target, media_type=mimetypes.guess_type(target.name)[0] or "application/octet-stream")
    if method == "PUT":
        return await _put(request, user, space, rel)
    if method == "DELETE":
        if _existing(user, space, rel) is None:
            raise HTTPException(404, "Not found")
        _delete(user, space, rel)
        return Response(status_code=204)
    if method == "MKCOL":
        if await request.body():
            raise HTTPException(415, "No body here")
        if not rel:
            raise HTTPException(405, "Already there")
        if _existing(user, space, rel) is not None:
            raise HTTPException(405, "Already there")
        storage.check_writable(user, space, rel)
        _parent_folder(user, space, rel)
        storage.resolve(user, space, rel).mkdir(parents=True)
        return Response(status_code=201)
    if method in ("MOVE", "COPY"):
        return _move_or_copy(user, space, rel, request, copy=method == "COPY")
    raise HTTPException(405, "Not allowed")
