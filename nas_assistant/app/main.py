import asyncio
import logging
import errno
import hashlib
import io
import json
import os
import secrets
import shutil
import tempfile
import time
from typing import Dict, List, Optional
from pathlib import Path

import aiohttp
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from urllib.parse import urlencode, quote

from . import move as nas_move
from . import links as share_links
from . import immich_photos, memories, music, tailscale
from . import alerts, albums, auth, backup, cleanup, devices, diskadmin, disks, dlna, downloads, favorites, grants, health, immich, media, pieces, plugplay, rawdisk, settings_copy, shares, storage, tv, webdav
from .auth import User, admin_user, avatar, current_user
from .kinds import media_kind

import segno

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

log = logging.getLogger("uvicorn.error")
app = FastAPI(title="NAS Assistant", version="0.28.0")

# Small boards: decode at most two big images at once. Waiting requests queue
# here, outside the worker threads, so uploads and browsing never stall behind them.
_thumb_slots = asyncio.Semaphore(2)


@app.on_event("startup")
async def start_backup_scheduler():
    asyncio.get_running_loop().create_task(backup.scheduler())


@app.on_event("startup")
async def warm_folders():
    # Big disks: read every folder once now, so the first pages don't wait for it.
    asyncio.get_running_loop().run_in_executor(None, storage.warm)


def _disks_to_watch():
    return [(d["path"], d["model"], [p["path"] for p in d["partitions"]]) for d in diskadmin.overview()]


@app.on_event("startup")
async def start_disk_health():
    asyncio.get_running_loop().create_task(health.watch(_disks_to_watch))


@app.on_event("startup")
async def start_tv_media_server():
    asyncio.get_running_loop().create_task(dlna.start())


@app.on_event("shutdown")
def stop_tv_media_server():
    dlna.stop()


@app.on_event("startup")
async def start_disk_watch():
    # The chosen disks that are plugged in go back in the options first (restarting once if
    # Home Assistant must grant them); then plugged and unplugged disks are followed.
    if await grants.on_start():
        return
    # Moving the NAS to another disk goes on (or ends) once that disk is mounted; first, so the
    # disk it moved away from is never taken back as an old NAS disk.
    await nas_move.on_start()
    asyncio.get_running_loop().create_task(plugplay.watch())
    asyncio.get_running_loop().create_task(tailscale.watch())
    asyncio.get_running_loop().create_task(immich_photos.watch())


@app.on_event("shutdown")
async def release_disks():
    await grants.on_stop()


@app.on_event("startup")
async def find_home_address():
    """The IP address of Home Assistant on the home network, from the Supervisor."""
    global LAN_IP_URL
    token = os.environ.get("SUPERVISOR_TOKEN")
    if not token:
        return
    try:
        async with aiohttp.ClientSession(headers={"Authorization": f"Bearer {token}"},
                                         timeout=aiohttp.ClientTimeout(total=10)) as session:
            async with session.get("http://supervisor/network/info") as resp:
                interfaces = (await resp.json()).get("data", {}).get("interfaces", [])
        for iface in sorted(interfaces, key=lambda i: not i.get("primary")):
            for address in (iface.get("ipv4") or {}).get("address") or []:
                LAN_IP_URL = f"http://{address.split('/')[0]}:8456"
                shares.set_lan_ip(address.split("/")[0])  # computers find the network drive there
                return
    except (aiohttp.ClientError, TimeoutError, ValueError):
        pass


@app.on_event("startup")
def start_network_drive():
    # After the home address is known: Bonjour announces the network drive there.
    asyncio.get_running_loop().create_task(shares.start())


@app.on_event("shutdown")
def stop_network_drive():
    shares.stop()


app.include_router(webdav.router)


@app.on_event("startup")
def show_immich_folders():
    # Settings missing here come back from the NAS disk first (a new install, or the other
    # NAS Assistant add-on on the same disk); then the disk keeps a copy of ours.
    settings_copy.restore()
    settings_copy.keep()
    # The Immich folder of each user who has one appears, read only, in their space.
    immich.on_start()
    asyncio.get_running_loop().create_task(immich.keep_in_step())


@app.on_event("startup")
def keep_temp_files_on_nas_disk():
    """Uploads are buffered in temp files: keep them on the NAS disk, not on Home Assistant's."""
    if disks.state() == "mounted":
        tmp = disks.NAS_ROOT / ".nas_assistant" / "tmp"
        shutil.rmtree(tmp, ignore_errors=True)  # leftovers of an interrupted upload
        tmp.mkdir(parents=True, exist_ok=True)
        tempfile.tempdir = str(tmp)


# --- Devices: uploads from a phone in the background (iOS Shortcuts) ----------

PUBLIC_URL = os.environ.get("NAS_PUBLIC_URL", "").rstrip("/")
LAN_URL = "http://homeassistant.local:8456"
LAN_IP_URL = ""  # e.g. http://192.168.1.10:8456, found at startup: Android can't resolve .local names
PHOTO_FOLDERS = {"it": "Foto", "es": "Fotos", "de": "Fotos", "fr": "Photos"}
UPLOAD_FOLDERS = {"it": "Caricati", "es": "Subidas", "de": "Hochgeladen", "fr": "Importés"}


async def uploader(request: Request) -> User:
    """A device key (upload only) or a normal Home Assistant login."""
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer " + devices.PREFIX):
        user = await run_in_threadpool(devices.owner, auth[len("Bearer "):])
        if not user:
            raise HTTPException(401, "Not authorized")
        return user
    return await current_user(request)


@app.get("/api/devices")
def list_devices(user: User = Depends(current_user)):
    return {"devices": devices.listing(user), "public_url": PUBLIC_URL, "lan_url": LAN_URL}


def _base_urls() -> dict:
    return {"public": PUBLIC_URL, "lan": LAN_URL, "lan_ip": LAN_IP_URL}


def _pairing_qr(code: str) -> dict:
    # A web address, so a phone camera without the app opens a page that explains what to do.
    # The code is after "#": browsers never send that part to the server or to Cloudflare.
    params = urlencode({"v": 1, "code": code, "url": PUBLIC_URL, "lan": LAN_URL, "ip": LAN_IP_URL})
    text = f"{PUBLIC_URL or LAN_URL}/pair#{params}"
    svg = io.BytesIO()
    # A viewBox, no fixed size: the page shrinks the SVG to its box; with width/height
    # set the browser cut the code off instead, and no camera could read it.
    segno.make(text, error="m").save(svg, kind="svg", scale=6, border=2, dark="#0b1f4d", xmldecl=False, svgns=True,
                                     omitsize=True)
    return {"qr": text, "qr_svg": svg.getvalue().decode()}


def _qr_svg(text: str) -> str:
    svg = io.BytesIO()
    segno.make(text, error="m").save(svg, kind="svg", scale=6, border=2, dark="#0b1f4d", xmldecl=False, svgns=True,
                                     omitsize=True)
    return svg.getvalue().decode()


# --- Photos and videos from the phone, with Immich -------------------------------

def _lan_ip() -> str:
    return LAN_IP_URL.removeprefix("http://").rsplit(":", 1)[0] if LAN_IP_URL else ""


def _app_qr() -> dict:
    """A QR code a phone camera opens: it goes to the Immich app in the App Store or Google Play."""
    base = LAN_IP_URL or PUBLIC_URL
    text = f"{base}/immich/app" if base else immich.APPS["ios"]
    return {"app_qr": text, "app_qr_svg": _qr_svg(text)}


@app.get("/api/immich")
async def immich_status(user: User = Depends(current_user)):
    immich.LAN_IP = _lan_ip()
    return {**await immich.status(user, _lan_ip()), **_app_qr()}


@app.post("/api/immich/remote")
async def immich_remote(request: Request, user: User = Depends(admin_user)):
    """Photos from outside home: foto.<the house's domain> on its Cloudflare tunnel."""
    hostname, manual = await _fields(request, "hostname", "manual", optional=("manual",))
    immich.LAN_IP = _lan_ip()
    return await immich.enable_remote(hostname, manual.lower() in ("1", "true", "yes"))


@app.post("/api/immich/setup")
async def immich_setup(request: Request, user: User = Depends(admin_user)):
    """Install and set up Postgres and Immich (a few minutes: the page follows the steps)."""
    search, take_over = await _fields(request, "search", "take_over", optional=("search", "take_over"))
    yes = ("1", "true", "on", "yes")
    # take_over: an Immich already installed is managed by NAS Assistant from now on (asked in the page)
    immich.start_setup(search.lower() in yes, take_over.lower() in yes)
    return {"ok": True}


@app.post("/api/immich/search")
async def immich_search(request: Request, user: User = Depends(admin_user)):
    """Search and faces on or off, any time after setup (a few minutes: the page follows)."""
    (on,) = await _fields(request, "on")
    immich.start_search(on.lower() in ("1", "true", "on", "yes"))
    return {"ok": True}


@app.post("/api/immich/key")
async def immich_key(request: Request, user: User = Depends(admin_user)):
    """Connect an Immich set up by hand, with an administrator's API key."""
    (key,) = await _fields(request, "key")
    await immich.connect_with_key(key)
    return {"ok": True}


@app.post("/api/immich/activate")
async def immich_activate(user: User = Depends(current_user)):
    """An Immich account for me: what to type in the app, shown once."""
    return {**await immich.activate(user, _lan_ip()), **_app_qr()}


@app.post("/api/immich/password")
async def immich_password(user: User = Depends(current_user)):
    return {**await immich.new_password(user, _lan_ip()), **_app_qr()}


@app.post("/api/immich/link")
async def immich_link(user: User = Depends(current_user)):
    """Once, for accounts made before 1.2.14: the key NAS Assistant deletes photos with."""
    return {**await immich.link(user, _lan_ip()), **_app_qr()}


# --- People and search in Photos (Immich's machine learning, shown here) ---------------

def _with_favs(user: User, items: list) -> list:
    favs = favorites.paths(user, "personal")
    return [{**i, "fav": i["path"] in favs} for i in items]


@app.get("/api/immich/discover")
async def immich_discover(user: User = Depends(current_user)):
    """What Photos can offer this person: search, and the people Immich found in their photos."""
    return await immich.discover(user)


@app.get("/api/immich/search")
async def immich_search(q: str = "", user: User = Depends(current_user)):
    items = _with_favs(user, await immich.search(user, q))
    return {"query": q, "items": items, "total": len(items)}


@app.get("/api/immich/people/named")
async def immich_person_named(name: str = "", except_id: str = "", user: User = Depends(current_user)):
    """Someone already called this (before naming a face: is it the same person?)."""
    return {"person": await immich.named(user, name, except_id)}


@app.post("/api/immich/people/{person_id}/merge")
async def immich_person_merge(person_id: str, ids: str = Form(...), user: User = Depends(current_user)):
    """The faces in `ids` (comma separated) are the same person as this one: merge them into it."""
    return await immich.merge_people(user, person_id, [i.strip() for i in ids.split(",") if i.strip()])


@app.get("/api/immich/people/{person_id}/photos")
async def immich_person_photos(person_id: str, user: User = Depends(current_user)):
    items = _with_favs(user, await immich.person_photos(user, person_id))
    images = sum(1 for i in items if i["kind"] == "image")
    return {"items": items, "total": len(items), "images": images, "videos": len(items) - images}


@app.get("/api/immich/people/{person_id}/thumb")
async def immich_person_thumb(person_id: str, user: User = Depends(current_user)):
    data, kind = await immich.person_picture(user, person_id)
    return Response(data, media_type=kind, headers={"Cache-Control": "private, max-age=3600"})


@app.post("/api/immich/people/{person_id}/face")
async def immich_person_face(person_id: str, path: str = Form(...), user: User = Depends(current_user)):
    """Take this person's face from this photo (one of theirs, where it is sharp)."""
    return await immich.set_face(user, person_id, path)


@app.post("/api/immich/people/{person_id}")
async def immich_person_update(person_id: str, name: Optional[str] = Form(None), hidden: Optional[str] = Form(None),
                               user: User = Depends(current_user)):
    """Name a person, or hide them from the row of faces."""
    return await immich.update_person(user, person_id, name, None if hidden is None else hidden in ("1", "true"))


_APP_PAGE = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Immich</title>
<style>body{{font:17px -apple-system,system-ui,sans-serif;margin:0;display:grid;place-items:center;min-height:100vh;
background:#f5f5f7;color:#1d1d1f}}main{{text-align:center;padding:24px}}a{{display:block;margin:14px auto;padding:14px 22px;
border-radius:14px;background:#0a84ff;color:#fff;text-decoration:none;max-width:260px}}
@media (prefers-color-scheme:dark){{body{{background:#000;color:#f5f5f7}}}}</style></head>
<body><main><h1>Immich</h1><a href="{ios}">App Store</a><a href="{android}">Google Play</a></main></body></html>"""


@app.get("/immich/app", include_in_schema=False)
def immich_app(request: Request):
    """Where the QR code leads: the store of the phone that scanned it."""
    agent = request.headers.get("user-agent", "")
    if any(word in agent for word in ("iPhone", "iPad", "iPod")):
        return Response(status_code=307, headers={"Location": immich.APPS["ios"]})
    if "Android" in agent:
        return Response(status_code=307, headers={"Location": immich.APPS["android"]})
    return HTMLResponse(_APP_PAGE.format(**immich.APPS))


@app.post("/api/devices/pairing")
async def start_pairing(user: User = Depends(current_user)):
    """A one-time QR code (10 minutes) for the mobile app to pair this phone."""
    pairing = devices.start_pairing(user)
    return {**pairing, **_pairing_qr(pairing["code"]), "started": int(time.time())}


@app.get("/api/devices/review")
def review_code_status(user: User = Depends(admin_user)):
    return {"expires": devices.review_expires(), "public_url": PUBLIC_URL}


@app.post("/api/devices/review")
def start_review_code(user: User = Depends(admin_user)):
    """A long-lived QR code for app store reviewers, who can only reach the NAS from outside."""
    if not PUBLIC_URL:
        raise HTTPException(409, "Set the public address first: reviewers can't reach the home network")
    review = devices.start_review()
    return {**review, **_pairing_qr(review["code"])}


@app.delete("/api/devices/review")
def stop_review_code(user: User = Depends(admin_user)):
    devices.stop_review()
    return {"ok": True}


@app.get("/api/devices/paired")
def paired(since: int, user: User = Depends(current_user)):
    return {"paired": devices.is_paired(user, since)}


@app.post("/api/device/pair")
async def pair_device(request: Request):
    """Called by the app with the code read from the QR: no login, the code is the proof."""
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(422, "Required fields: code")
    if not isinstance(body, dict) or not isinstance(body.get("code"), str):
        raise HTTPException(422, "Required fields: code")
    client = request.headers.get("CF-Connecting-IP") or (request.client.host if request.client else "")
    result = await run_in_threadpool(devices.pair, body["code"], str(body.get("name", ""))[:60],
                                     str(body.get("platform", ""))[:20], client)
    return {**result, "urls": _base_urls()}


@app.delete("/api/device")
def disconnect_self(user: User = Depends(uploader)):
    """The app's "Disconnect": a device removes its own key."""
    if not user.device_id:
        raise HTTPException(400, "Only a device can disconnect itself")
    devices.revoke(user, user.device_id)
    return {"ok": True}


@app.get("/api/device/info")
def device_info(user: User = Depends(uploader)):
    return {"user": {"display_name": user.display_name}, "device": {"name": user.device},
            "usage": storage.usage(), "version": app.version}


@app.post("/api/devices")
async def add_device(request: Request, user: User = Depends(current_user)):
    (name,) = await _fields(request, "name")
    key = await run_in_threadpool(devices.create, user, name)
    return {"key": key, "public_url": PUBLIC_URL, "lan_url": LAN_URL}


@app.delete("/api/devices")
def remove_device(id: str, user: User = Depends(current_user)):
    devices.revoke(user, id)
    return {"ok": True}


def _incoming() -> Path:
    folder = disks.NAS_ROOT / ".nas_assistant" / "incoming"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _store_from_device(user: User, upload: UploadFile, space: str, lang: str) -> dict:
    name = os.path.basename(upload.filename or "") or f"file-{int(time.time())}"
    tmp = _incoming() / secrets.token_hex(8)
    with open(tmp, "wb") as out:
        shutil.copyfileobj(upload.file, out, 4 * 1024 * 1024)
    return _place(user, tmp, name, space, lang)


def _place(user: User, tmp: Path, name: str, space: str, lang: str) -> dict:
    """Move a received file into the user's space: photos and videos by capture date."""
    if user.id == devices.REVIEW_USER.id and space != "personal":  # reviewers stay in their own folder
        tmp.unlink(missing_ok=True)
        raise HTTPException(403, "This device can only upload to its own space")
    try:
        kind = media_kind(name)
        if kind:
            # Photos and videos go to Photos/<year>/<month> of when they were taken, like the camera roll.
            taken = time.localtime(media._taken(tmp, kind, time.time()))
            folder = f"{PHOTO_FOLDERS.get(lang, 'Photos')}/{taken.tm_year}/{taken.tm_mon:02d}"
        else:
            folder = UPLOAD_FOLDERS.get(lang, "Uploads")
        target_dir = storage.resolve(user, space, folder)
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / storage._check_name(name)
        size = tmp.stat().st_size
        # Shortcuts may send the same photo again: skip what is already there.
        if target.exists() and target.stat().st_size == size:
            return {"path": storage.to_rel(user, space, target), "skipped": True}
        target = storage._free_name(target_dir, target.name)
        os.replace(tmp, target)
        return {"path": storage.to_rel(user, space, target), "size": size, "skipped": False}
    finally:
        tmp.unlink(missing_ok=True)


@app.post("/api/device/upload")
async def device_upload(request: Request, file: UploadFile = File(...), space: str = Form("personal"),
                        user: User = Depends(uploader)):
    """One file per request, multipart field "file": what an iOS Shortcut's
    "Get contents of URL" sends. Folders are chosen by the server."""
    lang = request.headers.get("Accept-Language", "en")[:2].lower()
    return await run_in_threadpool(_store_from_device, user, file, space, lang)


def _device_partial(user: User, name: str) -> Path:
    """Where a chunked device upload grows: one hidden file per user and name."""
    name = storage._check_name(os.path.basename(name))
    # One folder per device: two phones of the same person may send files with the same name.
    folder = _incoming() / user.id / (user.device_id or "web")
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f".{name}.part"


@app.get("/api/device/upload")
def device_upload_status(name: str, user: User = Depends(uploader)):
    partial = _device_partial(user, name)
    return {"offset": partial.stat().st_size if partial.exists() else 0}


@app.put("/api/device/upload")
async def device_upload_chunk(request: Request, name: str, offset: int = 0, final: bool = False,
                              space: str = "personal", user: User = Depends(uploader)):
    """Resumable upload for big files (videos), 16 MB pieces, same protocol as /api/upload;
    the last piece (final=1) places the file like POST /api/device/upload."""
    partial = _device_partial(user, name)
    have = partial.stat().st_size if partial.exists() else 0
    if offset and offset != have:
        raise HTTPException(409, {"message": "Resuming upload", "offset": have})
    with open(partial, "ab" if offset else "wb") as out:
        async for chunk in request.stream():
            out.write(chunk)
    if not final:
        return {"offset": partial.stat().st_size}
    lang = request.headers.get("Accept-Language", "en")[:2].lower()
    return await run_in_threadpool(_place, user, partial, os.path.basename(name), space, lang)


# --- Computers: the network drive at home, WebDAV from outside ----------------------

@app.get("/api/computer")
async def computer_status(user: User = Depends(current_user)):
    return shares.status(user)


@app.post("/api/computer/password")
async def computer_password(user: User = Depends(current_user)):
    """A new name-and-password for this person's computers, shown once (switches it on)."""
    if user.device:
        raise HTTPException(403, "Not from a device key")
    return {**shares.new_password(user), **shares.status(user)}


@app.delete("/api/computer")
async def computer_off(user: User = Depends(current_user)):
    if user.device:
        raise HTTPException(403, "Not from a device key")
    shares.forget(user)
    return shares.status(user)


@app.get("/api/backup")
async def backup_status(user: User = Depends(current_user)):
    return await run_in_threadpool(backup.status)


@app.post("/api/backup/run")
async def backup_now(user: User = Depends(admin_user)):
    if not await backup.start():
        raise HTTPException(409, "A backup is already running")
    return {"ok": True}


@app.get("/api/versions")
async def file_versions(space: str, path: str, user: User = Depends(current_user)):
    """Earlier versions of one of your files, from the nightly backup."""
    if backup.STATE != "mounted":
        return {"backup": False, "versions": []}
    full = storage.resolve(user, space, path)
    if not full.is_file():
        raise HTTPException(404, "File not found")
    return {"backup": True, "versions": await run_in_threadpool(backup.versions, full),
            "keep_days": backup.KEEP_DAYS, "kept_by_immich": bool(storage.kept_by(user, space, path))}


@app.get("/api/versions/file")
async def file_version_download(space: str, path: str, id: str, user: User = Depends(current_user)):
    full = storage.resolve(user, space, path)
    copy = backup.version_file(full, id)
    stamp = time.strftime("%Y-%m-%d %H.%M", time.localtime(copy.stat().st_mtime))
    response = file_response(copy)
    response.headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(f'{full.stem} ({stamp}){full.suffix}')}"
    return response


@app.post("/api/versions/restore")
async def file_version_restore(request: Request, user: User = Depends(current_user)):
    """Put an earlier version back: "replace" (the file of now goes to Recently deleted, so it
    can come back too) or "copy" (next to it, with the date in its name)."""
    space, path, version_id, mode = await _fields(request, "space", "path", "id", "mode")
    if mode not in ("replace", "copy"):
        raise HTTPException(400, "Unknown mode")
    if storage.kept_by(user, space, path):
        raise HTTPException(409, "Immich keeps this photo: it can't be replaced here")
    full = storage.resolve(user, space, path)
    if not full.is_file():
        raise HTTPException(404, "File not found")
    copy = backup.version_file(full, version_id)
    stamp = time.strftime("%Y-%m-%d %H.%M", time.localtime(copy.stat().st_mtime))

    def put_back() -> dict:
        if mode == "replace":
            item_id = storage.move_to_trash(user, space, path)
            target = full
        else:
            item_id = None
            target = storage._free_name(full.parent, f"{full.stem} ({stamp}){full.suffix}")
        partial = target.with_name(f".{target.name}.restore")
        shutil.copy2(copy, partial)
        os.replace(partial, target)
        return {"name": target.name, "trash_id": item_id}
    return await run_in_threadpool(put_back)


@app.post("/api/backup/verify")
async def backup_verify(user: User = Depends(admin_user)):
    """Read some files back from the backup disk and compare them with the originals, now."""
    return await run_in_threadpool(backup.verify)


@app.get("/api/avatar")
async def user_avatar(user: User = Depends(current_user)):
    """The user's picture from their Home Assistant person, if they have one."""
    picture = await avatar(user.id)
    if not picture:
        raise HTTPException(404, "Not found")
    return Response(picture[0], media_type=picture[1], headers={"Cache-Control": "private, max-age=600"})


@app.exception_handler(OSError)
async def disk_errors(request: Request, err: OSError):
    """A full NAS disk is the most likely write error: say so plainly (507 Insufficient Storage)."""
    if err.errno == errno.ENOSPC:
        return JSONResponse({"detail": "NAS disk is full"}, status_code=507)
    raise err


@app.get("/api/me")
async def me(user: User = Depends(current_user)):
    return {"id": user.id, "name": user.name, "display_name": user.display_name, "is_admin": user.is_admin}


@app.get("/api/status")
async def status(user: User = Depends(current_user)):
    state = disks.state()
    result = {"disk": state, "usage": storage.usage() if state == "mounted" else None}
    if user.is_admin:
        result["new_disks"] = list(plugplay.new_disks.values())  # plugged in, waiting for a choice
        result["alerts"] = [a for a in alerts.active() if not a.get("seen")]  # a failing disk, a failed backup
    return result


@app.post("/api/alerts/seen")
async def alert_seen(request: Request, user: User = Depends(admin_user)):
    """"Got it" on an alert banner."""
    (key,) = await _fields(request, "key")
    alerts.seen(key)
    return {"ok": True}


@app.get("/api/alerts/phones")
async def alert_phones(user: User = Depends(admin_user)):
    """The phones with the Home Assistant app, and which ones get the alerts."""
    return {"phones": await alerts.phones()}


@app.post("/api/alerts/phones")
async def alert_phone_set(request: Request, user: User = Depends(admin_user)):
    phone, on = await _fields(request, "id", "on")
    return {"phones": await alerts.set_phone(phone, on == "1")}


@app.post("/api/alerts/test")
async def alert_test(request: Request, user: User = Depends(admin_user)):
    (phone,) = await _fields(request, "id")
    if not await alerts.test(phone):
        raise HTTPException(502, "The test alert didn't go out")
    return {"ok": True}


@app.get("/api/disks")
def list_disks(user: User = Depends(admin_user)):
    return {"disks": disks.list_disks()}


async def _fields(request: Request, *names: str, optional: tuple = ()) -> list:
    """Read fields from a form (web UI) or a JSON body (mobile apps).
    Fields listed in `optional` may be empty, e.g. the root folder path."""
    if request.headers.get("content-type", "").startswith("application/json"):
        data = await request.json()
    else:
        data = await request.form()
    values = [data.get(name, "" if name in optional else None) for name in names]
    if not all(isinstance(v, str) and (v or n in optional) for n, v in zip(names, values)):
        raise HTTPException(422, f"Required fields: {', '.join(names)}")
    return values


@app.get("/api/disks/overview")
def disks_overview(user: User = Depends(admin_user)):
    return {"disks": diskadmin.overview(), "nas": disks.state(),
            "nas_error": os.environ.get("NAS_MOUNT_ERROR", "") if disks.state() != "mounted" else "",
            "roles": {role: {"state": state, "fstype": fstype} for role, (_, _, state, fstype) in diskadmin.ROLES.items()},
            "storage_name": storage.EXTRA_NAME, "away": plugplay.away()}


# --- Watch on the TV ------------------------------------------------------------

@app.get("/api/tv/players")
async def tv_players(user: User = Depends(current_user)):
    return {"players": await tv.players(), "ready": bool(LAN_IP_URL)}


@app.post("/api/tv/play")
async def tv_play(request: Request, user: User = Depends(current_user)):
    """Play one file, or a slideshow (items in order), on a TV known to Home Assistant."""
    data = await request.json()
    entity_id, items = data.get("entity_id"), data.get("items")
    if not (isinstance(entity_id, str) and entity_id.startswith("media_player.") and isinstance(items, list) and items
            and all(isinstance(i, dict) and isinstance(i.get("space"), str) and isinstance(i.get("path"), str)
                    for i in items)):
        raise HTTPException(422, "Required fields: entity_id, items")
    if not LAN_IP_URL:
        raise HTTPException(503, "Home network address unknown: restart NAS Assistant")
    files = [_source(user, i["space"], i["path"]) for i in items[:2000]]
    await tv.play(entity_id, LAN_IP_URL, [f for f in files if f.is_file()])
    return {"ok": True, "slideshow": len(files) > 1}


# --- Memories: this day in the years before, and a little film of it ------------------------

@app.get("/api/memories")
async def list_memories(space: str = "personal", user: User = Depends(current_user)):
    found = await run_in_threadpool(memories.find, user, space)
    return {"memories": found}


@app.get("/api/memories/film")
async def memory_film(space: str, id: str, user: User = Depends(current_user)):
    memory = await run_in_threadpool(memories.get, user, space, id)
    return memories.status(user, space, memory)


@app.post("/api/memories/film")
async def make_memory_film(request: Request, user: User = Depends(current_user)):
    """Make the film of a memory, in the background (title and date as the page writes them)."""
    space, memory_id, title, subtitle = await _fields(request, "space", "id", "title", "subtitle")
    form = await request.form()
    style, music_choice = str(form.get("style") or "classic"), str(form.get("music") or "")
    memory = await run_in_threadpool(memories.get, user, space, memory_id)
    return await run_in_threadpool(memories.start, user, space, memory, title, subtitle, style, music_choice)


@app.get("/api/music")
async def music_list(user: User = Depends(current_user)):
    """Music for the films: NAS Assistant's own tracks, and the songs in your space and Family."""
    return await run_in_threadpool(music.listing, user)


@app.get("/api/music/preview/{track_id}")
async def music_preview(track_id: str, user: User = Depends(current_user)):
    track = music.builtin(track_id)
    if not track:
        raise HTTPException(404, "Music not found")
    return file_response(track["path"], inline=True)


@app.api_route("/api/memories/film/file", methods=["GET", "HEAD"])
async def memory_film_file(space: str, id: str, user: User = Depends(current_user)):
    memory = await run_in_threadpool(memories.get, user, space, id)
    film = memories.film_path(user, space, memory)
    if not film.exists():
        raise HTTPException(404, "The film isn't made yet")
    return file_response(film, inline=True)


@app.post("/api/memories/film/save")
async def save_memory_film(request: Request, user: User = Depends(current_user)):
    """Keep the film in your space (Memories folder), to share, download or find again."""
    space, memory_id, name = await _fields(request, "space", "id", "name")
    folder = (await request.form()).get("folder") or "Memories"
    memory = await run_in_threadpool(memories.get, user, space, memory_id)
    return await run_in_threadpool(memories.save, user, space, memory, name, str(folder))


@app.post("/api/memories/tv")
async def memory_on_tv(request: Request, user: User = Depends(current_user)):
    """A memory on the TV: its film if it is made, else its photos as a slideshow."""
    entity_id, space, memory_id = await _fields(request, "entity_id", "space", "id")
    if not entity_id.startswith("media_player."):
        raise HTTPException(422, "Required fields: entity_id, items")
    if not LAN_IP_URL:
        raise HTTPException(503, "Home network address unknown: restart NAS Assistant")
    memory = await run_in_threadpool(memories.get, user, space, memory_id)
    film = memories.film_path(user, space, memory)
    files = [film] if film.exists() else [_source(user, space, i["path"]) for i in memory["items"]]
    await tv.play(entity_id, LAN_IP_URL, [f for f in files if f.is_file()])
    return {"ok": True, "film": film.exists()}


@app.post("/api/tv/stop")
async def tv_stop(request: Request, user: User = Depends(current_user)):
    (entity_id,) = await _fields(request, "entity_id")
    await tv.stop(entity_id)
    return {"ok": True}


@app.api_route("/tv/{token}/{name}", methods=["GET", "HEAD"])
async def tv_file(token: str, name: str, request: Request):
    """The file a TV asked for: only from the home network, with a link made for it."""
    if not tv.from_home(request):
        raise HTTPException(404, "Not found")
    src = tv.target(token)
    if media.kind_of(src.name) == "image":
        out = await run_in_threadpool(tv.tv_photo, src)
        return FileResponse(out, media_type="image/jpeg", headers={"Cache-Control": "no-store", **FILE_HEADERS})
    return BigFileResponse(src, media_type=tv._content_type(src), headers={"Cache-Control": "no-store", **FILE_HEADERS})


@app.post("/api/disks/health")
async def disks_health_now(user: User = Depends(admin_user)):
    """Read the SMART data of every disk now (a few seconds each)."""
    disks_now = await run_in_threadpool(_disks_to_watch)
    return await run_in_threadpool(health.check, [d for d, _, _ in disks_now], {d: p for d, _, p in disks_now})


@app.post("/api/disks/health/allow")
async def disks_health_allow(user: User = Depends(admin_user)):
    """Give NAS Assistant the whole disks it uses, to read their health. Restarts."""
    return {"disks": await diskadmin.allow_health(), "restarting": True}


@app.get("/api/dlna")
def dlna_status(user: User = Depends(admin_user)):
    return dlna.status()


@app.post("/api/dlna")
async def dlna_switch(request: Request, user: User = Depends(admin_user)):
    """Turn the TV media server (Family only) on or off. NAS Assistant restarts."""
    (on,) = await _fields(request, "on")
    info = await diskadmin._supervisor("GET", "/addons/self/info")
    options = dict(info.get("options") or {})
    options["dlna"] = on == "1"
    await grants.save_options(options)
    asyncio.get_running_loop().create_task(diskadmin._restart_soon())
    return {"ok": True, "restarting": True}


@app.get("/api/disk/roots")
def disk_roots(user: User = Depends(admin_user)):
    """The disks whose other files can be browsed."""
    return {"disks": [{"space": rawdisk.PREFIX + key, "role": key} for key in rawdisk.mounts()]}


@app.post("/api/disk/copy")
async def disk_copy(request: Request, user: User = Depends(admin_user)):
    """Copy a file or folder of the disk into My space or Family (in the background)."""
    space, path, to_space, to_path = await _fields(request, "space", "path", "to_space", "to_path", optional=("to_path",))
    return await run_in_threadpool(rawdisk.start_copy, user, space, path, to_space, to_path)


@app.get("/api/disk/jobs")
def disk_jobs(user: User = Depends(admin_user)):
    return {"jobs": rawdisk.user_jobs(user)}


@app.post("/api/disks/role")
async def set_disk_role(request: Request, user: User = Depends(admin_user)):
    """role: backup, storage or none. The add-on restarts to apply it; nothing is erased."""
    device_id, role = await _fields(request, "id", "role")
    await diskadmin.set_role(device_id, None if role == "none" else role)
    plugplay.forget_new(device_id)
    return {"ok": True, "restarting": True}


@app.post("/api/disks/dismiss")
async def dismiss_new_disk(request: Request, user: User = Depends(admin_user)):
    """"Not now" on the new-disk banner."""
    (device_id,) = await _fields(request, "id")
    plugplay.forget_new(device_id)
    return {"ok": True}


@app.get("/api/disks/move")
def move_status(user: User = Depends(admin_user)):
    return nas_move.status()


@app.post("/api/disks/move")
async def move_nas(request: Request, user: User = Depends(admin_user)):
    """Move the NAS, with everything on it, to this free disk. Nothing on the old disk is erased."""
    (device_id,) = await _fields(request, "id")
    return {**await nas_move.start(device_id), "restarting": True}


@app.delete("/api/disks/move")
async def move_cancel(user: User = Depends(admin_user)):
    return await nas_move.cancel()


@app.post("/api/disks/move/close")
def move_close(user: User = Depends(admin_user)):
    return nas_move.forget()


@app.post("/api/disks/move/erase")
async def move_erase_old(request: Request, user: User = Depends(admin_user)):
    """After a move: erase the old disk and use it for backups (role backup) or extra storage."""
    role, confirm = await _fields(request, "role", "confirm")
    return {**await nas_move.erase_old(role, confirm), "restarting": True}


@app.post("/api/disks/eject")
async def eject_disk(request: Request, user: User = Depends(admin_user)):
    """Safely eject a disk: role nas (pauses the NAS), backup or storage."""
    (role,) = await _fields(request, "role")
    await diskadmin.eject(role)
    return {"ok": True}


@app.post("/api/disks/reactivate")
async def reactivate_nas(user: User = Depends(admin_user)):
    """The NAS disk is plugged back in after an eject: restart to mount it."""
    await diskadmin.reactivate()
    return {"ok": True, "restarting": True}


@app.post("/api/disks/initialize")
async def initialize_disk(request: Request, user: User = Depends(admin_user)):
    """Erase the backup or storage disk and make it ext4, only when its filesystem can't be used."""
    role, confirm = await _fields(request, "role", "confirm")
    await diskadmin.initialize(role, confirm)
    return {"ok": True, "restarting": True}


@app.post("/api/disks/use")
async def use_disk(request: Request, user: User = Depends(admin_user)):
    (uuid,) = await _fields(request, "uuid")
    await run_in_threadpool(disks.use_partition, uuid)
    return {"ok": True}


@app.post("/api/disks/format")
async def format_disk(request: Request, user: User = Depends(admin_user)):
    path, confirm = await _fields(request, "path", "confirm")
    await run_in_threadpool(disks.format_disk, path, confirm)
    return {"ok": True}


def _source(user: User, space: str, path: str):
    """A file of a space, or (administrators) of "Other files on the disk"."""
    if space.startswith(rawdisk.PREFIX):
        if not user.is_admin:
            raise HTTPException(403, "Only administrators can do this")
        return rawdisk.resolve(space, path)
    return storage.resolve(user, space, path)


@app.get("/api/files")
async def list_files(space: str = "personal", path: str = "", user: User = Depends(current_user)):
    if space.startswith(rawdisk.PREFIX):
        _source(user, space, "")
        return {"space": space, "path": path, "entries": await run_in_threadpool(rawdisk.list_dir, space, path)}
    entries = media.with_created(storage.list_dir(user, space, path))
    favs = favorites.paths(user, space)
    for entry in entries:
        entry["fav"] = os.path.normpath(os.path.join(path.strip("/"), entry["name"])) in favs
    return {"space": space, "path": path, "entries": entries}


@app.get("/api/folder-sizes")
async def folder_sizes(space: str = "personal", path: str = "", user: User = Depends(current_user)):
    """How big each sub-folder is (all it holds, at any depth): the list shows it next to the folders."""
    if space.startswith(rawdisk.PREFIX):
        _source(user, space, "")
        folders = [rawdisk.resolve(space, path)]
    else:
        folders = storage.space_folder(user, space, path)
    return await run_in_threadpool(storage.folder_sizes, folders)


@app.get("/api/files/by-kind")
def files_by_kind(space: str, kind: str, user: User = Depends(current_user)):
    entries = media.with_created(storage.files_by_kind(user, space, kind))
    favs = favorites.paths(user, space)
    for entry in entries:
        entry["fav"] = entry["path"] in favs
    return {"space": space, "kind": kind, "entries": entries}


@app.get("/api/favorites")
def list_favorites(space: str = "personal", user: User = Depends(current_user)):
    return {"space": space, "entries": media.with_created(favorites.listing(user, space))}


@app.post("/api/favorites")
async def set_favorite(request: Request, user: User = Depends(current_user)):
    """Body: space, path, favorite ("1" to add, "0" to remove)."""
    space, path, on = await _fields(request, "space", "path", "favorite")
    favorites.set_favorite(user, space, path, on in ("1", "true"))
    return {"ok": True}


@app.post("/api/rename")
async def rename(request: Request, user: User = Depends(current_user)):
    space, path, name = await _fields(request, "space", "path", "name")
    result = storage.rename(user, space, path, name)
    new_path = os.path.join(os.path.dirname(path.strip("/")), result["name"])
    favorites.moved(user, space, path, space, new_path)
    albums.moved(user, space, path, space, new_path)
    return result


@app.post("/api/move")
async def move(request: Request, user: User = Depends(current_user)):
    space, path, to_space, to_path = await _fields(request, "space", "path", "to_space", "to_path", optional=("to_path",))
    result = await run_in_threadpool(storage.move, user, space, path, to_space, to_path)
    favorites.moved(user, space, path, to_space, result["path"])
    albums.moved(user, space, path, to_space, result["path"])
    return result


@app.get("/api/home")
def home(user: User = Depends(current_user)):
    """Everything the welcome page shows, in one request."""
    photos = media.gallery(user, "personal")
    favs = favorites.paths(user, "personal")
    recent = [{**item, "fav": item["path"] in favs} for item in photos[:8]]  # the list is shared: copies
    images = sum(1 for p in photos if p["kind"] == "image")
    return {
        "photos": {"images": images, "videos": len(photos) - images, "recent": recent},
        # Photos and videos have their own card.
        "recent": storage.recent_files(user, "personal", 8, skip_kinds=("image", "video")),
        "family": storage.recent_files(user, "family", 5),
        "favorites": media.with_created(favorites.listing(user, "personal")[:6]),
        "trash": storage.trash_count(user) + immich.trash_count(user.id),
    }


# --- Collections: albums and dossiers -------------------------------------------

@app.get("/api/collections")
def list_collections(user: User = Depends(current_user)):
    collections = albums.listing(user)
    for col in collections:
        media.with_created(col["covers"])
    return {"collections": collections}


@app.post("/api/collections")
async def create_collection(request: Request, user: User = Depends(current_user)):
    """Body: name, kind (album or dossier), shared ("1" for the whole family)."""
    name, kind, shared = await _fields(request, "name", "kind", "shared", optional=("shared",))
    return albums.create(user, name, kind, shared in ("1", "true"))


@app.post("/api/collections/rename")
async def rename_collection(request: Request, user: User = Depends(current_user)):
    collection_id, name = await _fields(request, "id", "name")
    albums.rename(user, collection_id, name)
    return {"ok": True}


@app.delete("/api/collections")
def delete_collection(id: str, user: User = Depends(current_user)):
    albums.delete(user, id)
    return {"ok": True}


@app.get("/api/collections/items")
def collection_items(id: str, user: User = Depends(current_user)):
    data = albums.items(user, id)
    media.with_created(data["items"])
    favs = {space: favorites.paths(user, space) for space in storage.SPACES}
    for item in data["items"]:
        item["fav"] = item["path"] in favs[item["space"]]
    return data


@app.post("/api/collections/items")
async def add_to_collection(request: Request, user: User = Depends(current_user)):
    collection_id, space, path = await _fields(request, "id", "space", "path")
    albums.add(user, collection_id, space, path)
    return {"ok": True}


@app.delete("/api/collections/items")
def remove_from_collection(id: str, space: str, path: str, user: User = Depends(current_user)):
    albums.remove(user, id, space, path)
    return {"ok": True}


@app.get("/api/photos")
def photos(space: str = "personal", offset: int = 0, limit: int = 0, favorite: bool = False,
           kind: str = "", user: User = Depends(current_user)):
    """The gallery, newest first. With `limit`, one page of it (the page asks for more while
    scrolling); the first page also says how many items each month has. With `kind`, only
    the images or only the videos."""
    items = media.gallery(user, space)
    favs = favorites.paths(user, space)
    if favorite:
        items = [i for i in items if i["path"] in favs]
    if kind:
        items = [i for i in items if i["kind"] == kind]
    page = items[offset:offset + limit] if limit else items
    result = {"space": space, "items": [{**i, "fav": i["path"] in favs} for i in page],
              "offset": offset, "total": len(items)}
    if not offset:
        images = sum(1 for i in items if i["kind"] == "image")
        months: Dict[str, int] = {}
        for i in items:
            month = time.strftime("%Y-%m", time.gmtime(i["taken"]))
            months[month] = months.get(month, 0) + 1
        result.update({"images": images, "videos": len(items) - images, "months": months})
        media.prepare_thumbs(user, space)  # the next tiles are ready before they're shown
    return result


@app.get("/api/thumb")
async def thumb(space: str, path: str, size: str = "s", user: User = Depends(current_user)):
    src = _source(user, space, path)
    out = media.thumb_path(src, size)
    if not out.exists():
        async with _thumb_slots:
            await run_in_threadpool(media.make_thumbnail, src, size, out)
    # The URL carries the file version (?v=mtime), so the browser may cache it forever.
    return FileResponse(out, media_type="image/webp",
                        headers={"Cache-Control": "private, max-age=31536000, immutable"})


@app.post("/api/folders")
async def create_folder(
    space: str = Form(...), path: str = Form(""), name: str = Form(...),
    user: User = Depends(current_user),
):
    storage.make_dir(user, space, path, name)
    return {"ok": True}


@app.post("/api/upload")
def upload(
    space: str = Form(...), path: str = Form(""), file: UploadFile = File(...),
    user: User = Depends(current_user),
):
    # Sync handler: FastAPI runs it in a thread, so big copies don't block the event loop.
    return storage.save_file(user, space, path, file.filename or "file", file.file)


# --- Uploads straight to the add-on ------------------------------------------------
#
# Through Home Assistant's Ingress an upload crawls (measured: minutes for 20 MB), while the
# add-on's own port takes 60 MB/s on the home network, and the public address (Cloudflare)
# a few MB/s from outside. The page asks for an upload pass (12 hours, this user, uploads
# only) and sends the pieces straight there; with no direct way it keeps using Ingress.

UPLOAD_PASS_PREFIX = "upl_"
UPLOAD_PASS_SECONDS = 12 * 3600
_upload_passes: Dict[str, tuple] = {}  # pass -> (user, expires)
UPLOAD_PATHS = ("/api/upload", "/api/upload/ping", "/api/upload/batch")


@app.middleware("http")
async def upload_cors(request: Request, call_next):
    """Let the page (served through Home Assistant) send uploads to the add-on's own address.
    Only the upload endpoints, and only with an upload pass: no cookies are involved."""
    if request.url.path not in UPLOAD_PATHS:
        return await call_next(request)
    headers = {"Access-Control-Allow-Origin": request.headers.get("origin", "*"),
               "Access-Control-Allow-Methods": "GET, PUT, POST",
               "Access-Control-Allow-Headers": "Authorization, Content-Type",
               "Access-Control-Allow-Private-Network": "true",
               "Access-Control-Max-Age": "600", "Vary": "Origin"}
    if request.method == "OPTIONS":
        return Response(status_code=204, headers=headers)
    response = await call_next(request)
    response.headers.update(headers)
    return response


async def web_uploader(request: Request) -> User:
    """An upload pass (direct uploads) or the normal Home Assistant login (Ingress)."""
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer " + UPLOAD_PASS_PREFIX):
        entry = _upload_passes.get(auth[len("Bearer "):])
        if not entry or entry[1] < time.time():
            raise HTTPException(401, "Not authorized")
        return entry[0]
    return await current_user(request)


# Small files go many at a time: one request for up to a few hundred of them, instead of
# four round trips each (is it there? two browser checks, the file). A multipart POST
# with the pass in the form is a "simple" request: no preflight check before it either.
BATCH_MAX_FILES = 300


def _store_small(user: User, space: str, item: dict, upload) -> dict:
    name, path, size = str(item.get("name", "")), str(item.get("path", "")), int(item.get("size", -1))
    plan = storage.upload_plan(user, space, path, name, size)
    if plan["complete"]:
        return {"state": "skipped", "name": plan["name"]}
    partial, target = storage.chunk_targets(user, space, path, plan["name"])
    with open(partial, "wb") as out:
        shutil.copyfileobj(upload.file, out, 1024 * 1024)
    if partial.stat().st_size != size:  # never keep a file that isn't whole
        partial.unlink(missing_ok=True)
        return {"state": "failed", "error": "incomplete"}
    os.replace(partial, target)
    pieces.forget(partial)
    return {"state": "done", "name": target.name}


@app.post("/api/upload/batch")
async def upload_batch(request: Request):
    form = await request.form(max_files=BATCH_MAX_FILES, max_fields=BATCH_MAX_FILES + 10)
    token = str(form.get("pass") or "")
    if token.startswith(UPLOAD_PASS_PREFIX):
        entry = _upload_passes.get(token)
        if not entry or entry[1] < time.time():
            raise HTTPException(401, "Not authorized")
        user = entry[0]
    else:
        user = await current_user(request)
    space = str(form.get("space") or "")
    try:
        items = json.loads(str(form.get("items") or "[]"))
    except ValueError:
        raise HTTPException(422, "Required fields: items")
    started = time.monotonic()
    results = []
    for item in items[:BATCH_MAX_FILES]:
        upload = form.get(str(item.get("field", "")))
        if upload is None or isinstance(upload, str):
            results.append({"state": "failed", "error": "missing"})
            continue
        try:
            results.append(await run_in_threadpool(_store_small, user, space, item, upload))
        except HTTPException as err:
            results.append({"state": "failed", "error": tr_detail(err.detail)})
    stored = sum(1 for r in results if r["state"] == "done")
    log.info("Uploaded %d small files in one go (%d already there) in %.1f s from %s", stored,
             sum(1 for r in results if r["state"] == "skipped"), time.monotonic() - started, _route(request))
    return {"results": results}


def tr_detail(detail) -> str:
    return detail if isinstance(detail, str) else "failed"


@app.post("/api/upload/session")
def upload_session(user: User = Depends(current_user)):
    now = time.time()
    for key in [k for k, (_, expires) in _upload_passes.items() if expires < now]:
        del _upload_passes[key]
    token = UPLOAD_PASS_PREFIX + secrets.token_urlsafe(24)
    _upload_passes[token] = (user, now + UPLOAD_PASS_SECONDS)
    return {"token": token, "lan": LAN_IP_URL, "public": PUBLIC_URL}


@app.post("/api/upload/report")
async def upload_report(request: Request, user: User = Depends(current_user)):
    """A piece the browser couldn't send, and why: only the browser knows, the log shows it."""
    form = await request.form()
    log.warning("Upload piece failed for %s: %s at %s of %s by %s — %s | %s", user.name,
                str(form.get("name", ""))[:120], form.get("offset", "?"), form.get("size", "?"),
                str(form.get("route", ""))[:80], str(form.get("error", ""))[:200], str(form.get("agent", ""))[:160])
    return {"ok": True}


@app.get("/api/upload/ping")
def upload_ping():
    return {"ok": True}


@app.get("/api/upload")
async def upload_status(space: str, name: str, path: str = "", size: int = -1, user: User = Depends(web_uploader)):
    """How many bytes of an interrupted upload the server already has. With `size`, the
    whole plan: already there (skip), resume, or the name to use if it is taken."""
    if size >= 0:
        return await run_in_threadpool(storage.upload_plan, user, space, path, name, size)
    partial, _ = storage.chunk_targets(user, space, path, name)
    return {"offset": partial.stat().st_size if partial.exists() else 0}


@app.put("/api/upload")
async def upload_chunk(
    request: Request, space: str, name: str, path: str = "", offset: int = 0, final: bool = False,
    size: int = -1, piece: bool = False, user: User = Depends(web_uploader),
):
    """Resumable upload, one chunk per request: send the file in pieces with
    their byte offset; the last piece has final=1 (and the file's size, checked
    before the file is kept). A 409 tells the client how much the server
    already has, so it can resume from there.
    With piece=1 (and size), pieces may come in any order and at the same time:
    see pieces.py."""
    partial, target = storage.chunk_targets(user, space, path, name)
    if piece:
        return await _upload_piece(request, partial, target, offset, size)
    # In order: go on from the end of what arrived in one stretch (a piece upload
    # switched to this way can have holes further on: those are dropped).
    ranges = pieces.load(partial)
    have = ranges[0][1] if ranges and ranges[0][0] == 0 else 0
    if partial.exists() and partial.stat().st_size != have:
        os.truncate(partial, have)
        pieces.forget(partial)
    if offset and offset != have:
        raise HTTPException(409, {"message": "Resuming upload", "offset": have})
    started = time.monotonic()
    if not offset:
        _upload_started[str(partial)] = started
    # The disk may be slow (USB 2, NTFS): write in a worker thread, in big blocks, so other
    # requests (and the other pieces) never wait behind it.
    out = await run_in_threadpool(open, partial, "ab" if offset else "wb")
    buffer = bytearray()
    try:
        async for chunk in request.stream():
            buffer += chunk
            if len(buffer) >= 4 * 1024 * 1024:
                await run_in_threadpool(out.write, bytes(buffer))
                buffer.clear()
    finally:
        # Also when the connection drops mid-piece: keep every byte that arrived, so the
        # upload goes on from exactly there instead of sending the piece again.
        if buffer:
            await run_in_threadpool(out.write, bytes(buffer))
        await run_in_threadpool(out.close)
    received = partial.stat().st_size
    seconds = time.monotonic() - started
    if seconds > 10:
        log.info("Slow piece of %s: %s in %.0f s from %s", name, _mb(received - offset), seconds, _route(request))
    if not final:
        return {"offset": received}
    # Never keep a file that isn't whole: a piece lost on the way leaves it shorter.
    if size >= 0 and received != size:
        log.warning("Upload of %s incomplete (%d of %d bytes): resuming", name, received, size)
        raise HTTPException(409, {"message": "Resuming upload", "offset": received})
    await run_in_threadpool(os.replace, partial, target)
    pieces.forget(partial)
    _log_done(request, partial, target, received, started)
    return {"name": target.name, "size": target.stat().st_size}


async def _upload_piece(request: Request, partial: Path, target: Path, offset: int, size: int) -> dict:
    if size < 0 or not 0 <= offset <= size:
        raise HTTPException(422, "Required fields: offset, size")
    if not partial.exists() and target.is_file() and target.stat().st_size == size:
        return {"done": True, "received": 0}  # a late copy of a piece of a finished file
    started = time.monotonic()
    _upload_started.setdefault(str(partial), started)
    await pieces.begin(partial)
    end = await pieces.receive(request.stream(), partial, offset, size)
    if time.monotonic() - started > 10:
        log.info("Slow piece of %s: %s in %.0f s from %s", target.name, _mb(end - offset),
                 time.monotonic() - started, _route(request))
    done = await pieces.note(partial, target, offset, end, size)
    if done:
        _log_done(request, partial, target, size, started)
    return {"done": done, "received": end - offset}


def _log_done(request: Request, partial: Path, target: Path, size: int, started: float) -> None:
    total = time.monotonic() - _upload_started.pop(str(partial), started)
    log.info("Uploaded %s: %s in %.1f s (%s/s) from %s", target.name, _mb(size), total,
             _mb(size / max(total, 0.001)), _route(request))


_upload_started: Dict[str, float] = {}


def _mb(size: float) -> str:
    return f"{size / 1024 / 1024:.1f} MB"


def _route(request: Request) -> str:
    """Which way an upload came: home network, tunnel or Ingress (for the log)."""
    client = request.client.host if request.client else "?"
    if "cf-connecting-ip" in request.headers:
        return "the public address (tunnel)"
    return "Ingress" if client == auth.INGRESS_IP else f"the home network ({client})"


@app.get("/api/cleanup")
def cleanup_status(space: str = "personal", user: User = Depends(current_user)):
    """Duplicates and similar photos found by the last scan of a space (see cleanup.py)."""
    storage._check_space(user, space)
    return cleanup.status(user, space)


@app.post("/api/cleanup/scan")
async def cleanup_scan(request: Request, user: User = Depends(current_user)):
    (space,) = await _fields(request, "space")
    storage._check_space(user, space)
    return cleanup.start(user, space)


@app.get("/api/trash")
async def trash(user: User = Depends(current_user)):
    """Recently deleted: NAS Assistant's own trash and the user's Immich trash, together."""
    items = await run_in_threadpool(storage.list_trash, user)
    immich_ok = True
    try:
        items += await immich.list_trash(user)
    except HTTPException as err:  # Immich not answering: its photos show when it is back
        log.warning("Immich trash: %s", err.detail)
        immich_ok = False
    items.sort(key=lambda i: i["deleted"], reverse=True)
    return {"items": items, "days": storage.TRASH_DAYS, "immich_ok": immich_ok}


@app.get("/api/trash/thumb")
async def trash_thumb(id: str, size: str = "s", user: User = Depends(current_user)):
    src = immich.trash_file(user, id) if id.startswith(immich.TRASH_PREFIX) else storage.trash_file(user, id)
    out = media.thumb_path(src, size)
    if not out.exists():
        async with _thumb_slots:
            await run_in_threadpool(media.make_thumbnail, src, size, out)
    return FileResponse(out, media_type="image/webp",
                        headers={"Cache-Control": "private, max-age=31536000, immutable"})


@app.post("/api/trash/restore")
async def restore(request: Request, user: User = Depends(current_user)):
    (item_id,) = await _fields(request, "id")
    if item_id.startswith(immich.TRASH_PREFIX):
        result = await immich.restore(user, item_id)
        # Back where it was, with its Live Photo video: every link as it was.
        old = new = ""
    else:
        result = await run_in_threadpool(storage.restore, user, item_id)
        old, new = result["from"], result["path"]
    links = result.pop("links")  # other users can be in the links: not for the client
    result.pop("from")
    favorites.restored(user, links.get("favorites", []), result["space"], old, new)
    albums.restored(user, links.get("collections", []), result["space"], old, new)
    return result


@app.delete("/api/trash")
async def delete_forever(id: str = "", all: bool = False, user: User = Depends(current_user)):
    """Delete one item for good, or empty the whole trash with all=1 (Immich's too)."""
    if all:
        await run_in_threadpool(storage.empty_trash, user)
        await immich.empty_trash(user)
    elif id.startswith(immich.TRASH_PREFIX):
        await immich.delete_forever(user, id)
    elif id:
        await run_in_threadpool(storage.delete_forever, user, id)
    else:
        raise HTTPException(422, "Required fields: id")
    return {"ok": True}


# Files people uploaded are shown in the browser only if they can't run code there: an
# HTML or SVG file opened "inline" would otherwise run as a page of NAS Assistant, i.e. of
# Home Assistant (same origin, behind Ingress), and could take over the viewer's login.
# Every file response also tells the browser to treat it as a sandboxed, foreign document.
SAFE_INLINE = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".heif", ".bmp", ".tif", ".tiff",
               ".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi", ".3gp", ".mp3", ".m4a", ".aac", ".flac",
               ".wav", ".ogg", ".opus", ".pdf", ".txt"}
FILE_HEADERS = {"Content-Security-Policy": "sandbox; default-src 'none'; img-src 'self' data:; media-src 'self'; "
                                           "style-src 'unsafe-inline'",
                "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"}
# The browsers' PDF viewers refuse to open in a sandbox; a PDF can't script the page anyway.
PDF_HEADERS = {k: v for k, v in FILE_HEADERS.items() if k != "Content-Security-Policy"}


class BigFileResponse(FileResponse):
    """Sends a file 1 MB at a time instead of 64 KB: every piece is one hop to a worker thread,
    and on a small home server those hops, not the disk or the network, capped downloads
    at about 40 MB/s. Range requests (video seeking, resumed downloads) work the same."""
    chunk_size = 1024 * 1024


def file_response(target: Path, inline: bool = False, media_type: Optional[str] = None) -> FileResponse:
    inline = inline and target.suffix.lower() in SAFE_INLINE
    if inline and target.suffix.lower() == ".txt":
        media_type = "text/plain; charset=utf-8"
    # Supports HTTP Range requests, which Safari/iOS need to play videos.
    headers = PDF_HEADERS if target.suffix.lower() == ".pdf" else FILE_HEADERS
    return BigFileResponse(target, filename=target.name, media_type=media_type, headers=headers,
                           content_disposition_type="inline" if inline else "attachment")


@app.get("/api/download")
async def download(space: str, path: str, inline: bool = False, user: User = Depends(current_user)):
    target = _source(user, space, path)
    if not target.is_file():
        raise HTTPException(404, "File not found")
    return file_response(target, inline)


@app.post("/api/download/link")
async def download_link(request: Request, user: User = Depends(current_user)):
    """A secret link (a few hours) to download one file, or a folder as .zip, straight from the
    add-on: fast at home and from outside, resumable for files. See downloads.py."""
    space, path = await _fields(request, "space", "path")
    if space.startswith(rawdisk.PREFIX):
        targets = [_source(user, space, path)]
    else:
        targets = storage.candidates(user, space, path) or [storage.resolve(user, space, path)]
    return downloads.make(targets)


@app.post("/api/download/selection")
async def download_selection(request: Request, user: User = Depends(current_user)):
    """A secret link, like the one above, to many files and folders of a space in one .zip."""
    data = await request.json()
    space, paths = data.get("space"), data.get("paths")
    if not (isinstance(space, str) and isinstance(paths, list) and paths and all(isinstance(p, str) and p for p in paths)):
        raise HTTPException(422, "Required fields: space, paths")

    def find(path: str) -> List[Path]:
        if space.startswith(rawdisk.PREFIX):
            return [_source(user, space, path)]
        return storage.candidates(user, space, path)

    picked = await run_in_threadpool(lambda: [(p.strip("/"), find(p)) for p in dict.fromkeys(paths)])
    return downloads.make_selection(picked)


@app.api_route("/dl/{token}/{name}", methods=["GET", "HEAD"])
async def download_by_link(token: str, name: str, inline: bool = False):
    selection = downloads.get_selection(token)
    if selection:
        files, filename = await run_in_threadpool(downloads.selection_files, selection[0]), selection[1]
    else:
        targets, filename = downloads.get(token)
        if targets[0].is_file():
            return file_response(targets[0], inline)
        files = await run_in_threadpool(downloads.folder_files, targets)
    return StreamingResponse(downloads.zip_stream(files), media_type="application/zip",
                             headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}",
                                      **FILE_HEADERS})


# --- Share links: for someone without Home Assistant (see links.py) -----------------------

@app.post("/api/links")
async def make_link(request: Request, user: User = Depends(current_user)):
    """A link to photos, an album, a folder or a file, with a duration and maybe a password."""
    data = await request.json()
    try:
        days = int(data.get("days", 7))
    except (TypeError, ValueError):
        raise HTTPException(400, "Invalid duration")
    link = await run_in_threadpool(
        share_links.create, user, str(data.get("kind", "")), str(data.get("title") or ""), days,
        str(data.get("password") or ""), str(data.get("space") or ""), str(data.get("path") or ""),
        str(data.get("album") or ""), data.get("items") if isinstance(data.get("items"), list) else None)
    return {**link, "url": f"{PUBLIC_URL or LAN_IP_URL}/s/{link['token']}", "outside": bool(PUBLIC_URL)}


@app.get("/api/immich/all-photos")
async def all_photos_status(user: User = Depends(admin_user)):
    return await run_in_threadpool(immich_photos.status)


@app.post("/api/immich/all-photos")
async def all_photos_turn(request: Request, user: User = Depends(admin_user)):
    """Faces and search on all photos (through links, never the photos' folders): on or off."""
    (on,) = await _fields(request, "on")
    return await immich_photos.turn(on == "1")


@app.get("/api/tailscale")
async def tailscale_status(user: User = Depends(current_user)):
    """Tailscale: its address for everyone; for administrators, whether it is installed and signed in."""
    return await tailscale.status(user.is_admin)


@app.post("/api/tailscale/install")
async def tailscale_install(user: User = Depends(admin_user)):
    """Install and start the Tailscale add-on (only on a yes: NAS Assistant never does it by itself)."""
    await tailscale.install()
    return await tailscale.status(True)


@app.post("/api/tailscale/dismiss")
async def tailscale_dismiss(user: User = Depends(admin_user)):
    tailscale.dismiss()
    return {"ok": True}


@app.get("/api/links")
async def my_links(user: User = Depends(current_user)):
    base = PUBLIC_URL or LAN_IP_URL
    return {"links": [{**l, "url": f"{base}/s/{l['token']}"} for l in share_links.mine(user)], "outside": bool(PUBLIC_URL)}


@app.delete("/api/links")
async def stop_link(token: str, user: User = Depends(current_user)):
    share_links.stop(user, token)
    return {"ok": True}


SHARE_HTML = (WEB_DIR / "share.html").read_text()
SHARE_HEADERS = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow", "Referrer-Policy": "no-referrer",
                 "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY"}


def _share_cookie(token: str) -> str:
    return "nas_link_" + hashlib.sha256(token.encode()).hexdigest()[:16]


def _open_link(token: str, request: Request) -> dict:
    link = share_links.get(token)
    if not share_links.unlocked(token, link, request.cookies.get(_share_cookie(token))):
        raise HTTPException(401, "This link has a password")
    return link


@app.get("/s/{token}", include_in_schema=False)
async def share_page(token: str):
    return HTMLResponse(SHARE_HTML, headers=SHARE_HEADERS)


@app.get("/s/{token}/api", include_in_schema=False)
async def share_listing(token: str, request: Request, p: str = ""):
    link = share_links.get(token)
    if not share_links.unlocked(token, link, request.cookies.get(_share_cookie(token))):
        return JSONResponse({"locked": True, "title": link.get("title", "")}, status_code=401, headers=SHARE_HEADERS)
    result = await run_in_threadpool(share_links.listing, token, link, p)
    if not p:
        await run_in_threadpool(share_links.seen, token)
    return JSONResponse(result, headers=SHARE_HEADERS)


@app.post("/s/{token}/unlock", include_in_schema=False)
async def share_unlock(token: str, request: Request):
    (password,) = await _fields(request, "password")
    value = await run_in_threadpool(share_links.unlock, token, password)
    response = JSONResponse({"ok": True}, headers=SHARE_HEADERS)
    secure = request.headers.get("x-forwarded-proto") == "https" or request.url.scheme == "https"
    response.set_cookie(_share_cookie(token), value, path=f"/s/{token}", httponly=True, samesite="lax",
                        secure=secure, max_age=30 * 86400)
    return response


@app.get("/s/{token}/t/{size}", include_in_schema=False)
async def share_thumb(token: str, size: str, i: str, request: Request):
    link = _open_link(token, request)
    src = await run_in_threadpool(share_links.file, token, link, i)
    out = media.thumb_path(src, size)
    if not out.exists():
        async with _thumb_slots:
            await run_in_threadpool(media.make_thumbnail, src, size, out)
    return FileResponse(out, media_type="image/webp", headers={**SHARE_HEADERS, "Cache-Control": "private, max-age=86400"})


@app.api_route("/s/{token}/f", methods=["GET", "HEAD"], include_in_schema=False)
async def share_file(token: str, i: str, request: Request, dl: int = 0):
    link = _open_link(token, request)
    src = await run_in_threadpool(share_links.file, token, link, i)
    response = file_response(src, inline=not dl)
    response.headers.update({k: v for k, v in SHARE_HEADERS.items() if k != "X-Frame-Options"})
    return response


@app.get("/s/{token}/zip", include_in_schema=False)
async def share_zip(token: str, request: Request, p: str = ""):
    link = _open_link(token, request)
    files = await run_in_threadpool(share_links.all_files, token, link, p)
    if not files:
        raise HTTPException(404, "File not found")
    name = f"{link.get('title') or 'NAS Assistant'}.zip"
    return StreamingResponse(downloads.zip_stream(files), media_type="application/zip",
                             headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}",
                                      **FILE_HEADERS, **SHARE_HEADERS})


@app.delete("/api/files")
async def delete(space: str, path: str, user: User = Depends(current_user)):
    """One Delete for every file: the photos Immich keeps go to Immich's trash (through
    Immich, which keeps track of them), the others to NAS Assistant's. Both are in
    Recently deleted, and Undo works the same."""
    if storage.kept_by(user, space, path):
        item_id, paths = await immich.trash(user, path)
        links: dict = {"favorites": [], "collections": []}
        for gone in paths:
            links["favorites"] += favorites.removed(user, space, gone)
            links["collections"] += albums.removed(user, space, gone)
        await immich.keep_links(user, item_id, links)
        return {"id": item_id}
    item_id = storage.move_to_trash(user, space, path)
    storage.keep_links(user, item_id, {"favorites": favorites.removed(user, space, path),
                                       "collections": albums.removed(user, space, path)})
    return {"id": item_id}


# The web UI must never be kept by proxies such as Cloudflare (which otherwise
# caches .js/.css for hours) and browsers must check for a new version on every
# load. On top of that, index.html links the files with ?v=<version>, so an
# update always means new URLs.
UI_CACHE = "private, no-cache"
INDEX_HTML = (WEB_DIR / "index.html").read_text().replace("{{version}}", app.version)


@app.get("/", include_in_schema=False)
@app.get("/index.html", include_in_schema=False)
async def index():
    return HTMLResponse(INDEX_HTML, headers={"Cache-Control": UI_CACHE})


@app.get("/pair", include_in_schema=False)
async def pair_page():
    """Opened by a phone camera that scans the pairing QR without the app installed."""
    return FileResponse(WEB_DIR / "pair.html", headers={"Cache-Control": UI_CACHE})


class WebFiles(StaticFiles):
    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = UI_CACHE
        return response


app.mount("/", WebFiles(directory=WEB_DIR, html=True), name="web")
