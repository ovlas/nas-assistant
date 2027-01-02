"""Photos and videos from the phone with Immich, set up and connected by NAS Assistant.

Immich (the community add-on by alexbelgium) does the phone side: its app for iPhone and
Android backs up photos and videos in the background. NAS Assistant does the rest:

- it installs the Postgres and Immich add-ons, with passwords of their own, and has Immich
  keep everything on the NAS disk, in the ".immich" folder at its top. Only that folder is
  given to Immich: the rest of the disk stays out of its sight;
- it makes the Immich administrator account and keeps its key here, in /data;
- it gives a Home Assistant user an Immich account when they ask for one. Immich files their
  photos in .immich/library/<their HA user id>/<year>/<month>/, and that folder shows up,
  read only, as "Immich" in their own space: in their gallery, their collections and the
  nightly backup, like everything else;
- deleting one of those photos asks Immich to put it in its own trash (see the end of this
  file): NAS Assistant never takes a file from Immich's folder itself, or Immich would lose
  track of it. Immich's trash shows in Recently deleted, with everything else.

Immich only works with ext4 and exFAT NAS disks: an NTFS disk mounted by two add-ons at once
is not safe.
"""

import asyncio
import json
import logging
import os
import re
import secrets
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import aiohttp
from fastapi import HTTPException

from . import disks, media, settings_copy, storage
from .auth import User
from .kinds import kind_of

log = logging.getLogger("uvicorn.error")

REPOSITORY = "https://github.com/alexbelgium/hassio-addons"
# The Immich add-on comes in variants; any of them installed is used as is.
IMMICH_APPS = ("immich", "immich_noml", "immich_openvino", "immich_cuda")
DATABASE_APPS = ("postgres_latest", "postgres_15")
FOLDER = "Immich"  # the folder in each user's space
DATA = ".immich"  # Immich's own folder, at the top of the NAS disk
TEMPLATE = "{{y}}/{{MM}}/{{filename}}"  # where Immich files each photo: 2026/12/IMG_0001.HEIC
WEB_PORT = "8080/tcp"
SUPPORTED_FS = ("ext4", "exfat")
ML_MEMORY = 6 * 1024 ** 3  # below this, search and faces start off (they need memory)
ADMIN_EMAIL = "admin@nas-assistant.local"
EMAIL_DOMAIN = "nas-assistant.local"
APPS = {
    "ios": "https://apps.apple.com/app/immich/id1613945652",
    "android": "https://play.google.com/store/apps/details?id=app.alextran.immich",
}
CONFIG_FILE = Path(os.environ.get("NAS_IMMICH_FILE", "/data/immich.json"))
SUPERVISOR = "http://supervisor"
TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
LAN_IP = ""  # the Home Assistant machine's home-network address, set by main.py
URL_OVERRIDE = os.environ.get("NAS_IMMICH_URL", "")  # tests and local development
REAL_MOUNTS = os.environ.get("NAS_IMMICH_MOUNTS", "1") != "0"
JOB_TIMEOUT = 45 * 60  # installing pulls images of a few GB
START_TIMEOUT = 20 * 60
# Postgres keeps its database (and the password it was created with) when it is uninstalled
# without deleting its data: a new password then never reaches it.
DB_PASSWORD_REFUSED = ("Postgres refused Immich's password: it kept an old database. Uninstall the Postgres "
                       "add-on choosing to delete its data too, then try again")


class SetupError(Exception):
    """A step of the setup that went wrong, said in a way the page can show."""


# --- Saved state --------------------------------------------------------------

def _load() -> dict:
    try:
        data = json.loads(CONFIG_FILE.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: dict) -> None:
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1))
    os.chmod(tmp, 0o600)  # it holds the Immich keys
    os.replace(tmp, CONFIG_FILE)
    settings_copy.keep()


def ready() -> bool:
    return bool(_load().get("api_key"))


def linked(user_id: str) -> Optional[dict]:
    return (_load().get("users") or {}).get(user_id)


# --- The NAS disk, as Immich sees it -------------------------------------------

def _blkid(device: str, tag: str) -> str:
    try:
        return subprocess.run(["blkid", "-p", "-s", tag, "-o", "value", device],
                              capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def nas_disk() -> Dict[str, str]:
    """UUID and filesystem of the NAS disk partition."""
    device = os.environ.get("NAS_DEVICE", "")
    if not device:
        return {"uuid": "", "fstype": ""}
    return {"uuid": _blkid(device, "UUID"), "fstype": _blkid(device, "TYPE")}


def disk_key() -> str:
    """Immich's name for the NAS disk, in the paths of its photos (/mnt/<name>/.immich): the
    disk's UUID, or, after the NAS moved to another disk (move.py), the name it passed on, kept
    as that disk's serial or label."""
    kept = _load().get("disk_key", "")
    device = os.environ.get("NAS_DEVICE", "")
    if kept and device and kept in (_blkid(device, "UUID"), _blkid(device, "LABEL")):
        return kept
    return nas_disk()["uuid"]


def memory() -> int:
    """Memory of the machine, in bytes (the container sees the host's)."""
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    return 0


def data_dir() -> Path:
    return disks.NAS_ROOT / DATA


def immich_options(uuid: str) -> Dict[str, str]:
    """Where Immich keeps everything: only the .immich folder of the NAS disk is given to it,
    seen inside the Immich add-on as /mnt/<uuid>/.immich; with faces on all photos, also the
    folder of links to them (immich_photos.py), never the photos' own folders."""
    from .immich_photos import MIRROR
    disks_given = f"{uuid}/{DATA}" + (f",{uuid}/{MIRROR}" if _load().get("all_photos") else "")
    return {"localdisks": disks_given, "data_location": f"/mnt/{uuid}/{DATA}"}


# --- Each user's Immich folder, shown read only in their space -----------------

def _library(user_id: str) -> Path:
    return data_dir() / "library" / user_id


def _mountpoint(user_id: str) -> Path:
    return storage.disk_roots()[0] / "users" / user_id / FOLDER


def _mounts() -> List[str]:
    try:
        lines = Path("/proc/self/mounts").read_text().splitlines()
    except OSError:
        return []
    # Spaces and the like are written as octal escapes (\040).
    return [re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), line.split()[1])
            for line in lines if len(line.split()) > 1]


def _is_mounted(path: Path) -> bool:
    return str(path) in _mounts()


def show_folder(user_id: str) -> bool:
    """Show the user's Immich library as the "Immich" folder of their space, read only."""
    storage.READ_ONLY[user_id] = FOLDER
    if disks.state() != "mounted":
        return False
    source, target = _library(user_id), _mountpoint(user_id)
    try:
        source.mkdir(parents=True, exist_ok=True)
        target.mkdir(parents=True, exist_ok=True)
    except OSError as err:
        log.warning("Immich folder for %s: %s", user_id, err)
        return False
    if not REAL_MOUNTS or _is_mounted(target):
        return True
    for cmd in (["mount", "--bind", str(source), str(target)],
                ["mount", "-o", "remount,bind,ro", str(target)]):
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            log.warning("Can't show the Immich folder of %s: %s", user_id, result.stderr.strip())
            if cmd[1] != "--bind":
                subprocess.run(["umount", str(target)], capture_output=True)  # never writable
            return False
    return True


def hide_folders() -> None:
    """Before the NAS disk is unmounted: the Immich folders are mounted inside it."""
    if not REAL_MOUNTS:
        return
    for user_id in _load().get("users") or {}:
        try:
            target = _mountpoint(user_id)
        except Exception:
            continue
        if _is_mounted(target):
            subprocess.run(["umount", "-l", str(target)], capture_output=True)


def on_start() -> None:
    """At startup: the Immich folders of the users who have one appear in their spaces,
    without the photos in Immich's trash."""
    for user_id in _load().get("users") or {}:
        show_folder(user_id)
    load_hidden()


def _folder_in_the_way(user_id: str) -> bool:
    """A folder of the user's own named Immich, with files in it: never hidden under ours."""
    target = _mountpoint(user_id)
    if not target.is_dir() or _is_mounted(target):
        return False
    return any(target.iterdir())


# --- Talking to the Supervisor and to Immich -----------------------------------

async def _sv(method: str, path: str, body: Optional[dict] = None, timeout: float = 60) -> object:
    """A Supervisor call; its "data", or SetupError with its message."""
    if not TOKEN:
        raise SetupError("Home Assistant is not reachable")
    try:
        async with aiohttp.ClientSession(headers={"Authorization": f"Bearer {TOKEN}"},
                                         timeout=aiohttp.ClientTimeout(total=timeout)) as session:
            async with session.request(method, f"{SUPERVISOR}{path}", json=body) as resp:
                data = await resp.json(content_type=None) or {}
                if resp.status >= 300 or data.get("result") == "error":
                    raise SetupError(data.get("message") or f"Home Assistant refused {path}")
                return data.get("data")
    except (aiohttp.ClientError, asyncio.TimeoutError) as err:
        raise SetupError(f"Home Assistant is not reachable ({err.__class__.__name__})")


def _url(config: Optional[dict] = None) -> str:
    if URL_OVERRIDE:
        return URL_OVERRIDE.rstrip("/")
    port = (config or _load()).get("port") or 8181
    return f"http://127.0.0.1:{port}"  # host network: the port Immich has on the host


class ImmichError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


async def _api(method: str, path: str, body: Optional[dict] = None, *, key: str = "", token: str = "",
               config: Optional[dict] = None, timeout: float = 30) -> object:
    headers = {}
    if key:
        headers["x-api-key"] = key
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as session:
            async with session.request(method, f"{_url(config)}/api{path}", json=body, headers=headers) as resp:
                text = await resp.text()
                data = json.loads(text) if text else None
                if resp.status >= 300:
                    message = data.get("message") if isinstance(data, dict) else text
                    if isinstance(message, list):
                        message = "; ".join(map(str, message))
                    raise ImmichError(resp.status, str(message or resp.reason))
                return data
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
        raise ImmichError(0, f"Immich is not reachable ({err.__class__.__name__})")


async def _admin(method: str, path: str, body: Optional[dict] = None) -> object:
    config = _load()
    if not config.get("api_key"):
        raise HTTPException(409, "Immich is not set up yet")
    try:
        return await _api(method, path, body, key=config["api_key"], config=config)
    except ImmichError as err:
        log.warning("Immich %s %s: %s", method, path, err)
        raise HTTPException(503 if err.status in (0, 502, 503) else 502, f"Immich: {err}")


# --- Setup: add-ons, options, the administrator account ------------------------

STEPS = ("repository", "database", "immich", "starting", "account")
_job: Dict[str, object] = {"running": False, "step": None, "error": None, "started": 0.0}
_lock = asyncio.Lock()
_task: Optional[asyncio.Task] = None  # kept, or the event loop could drop the running setup


def _norm(url: str) -> str:
    return (url or "").lower().rstrip("/").removesuffix(".git")


async def _repository() -> str:
    """The alexbelgium repository's slug in the add-on store, adding it if needed."""
    for attempt in range(2):
        for repo in await _sv("GET", "/store/repositories") or []:
            if _norm(repo.get("source") or repo.get("url")) == _norm(REPOSITORY):
                return repo["slug"]
        if attempt == 0:
            await _sv("POST", "/store/repositories", {"repository": REPOSITORY}, timeout=300)
    raise SetupError("The add-on repository could not be added")


async def _installed(repo: str, names) -> Optional[str]:
    for name in names:
        try:
            info = await _sv("GET", f"/store/addons/{repo}_{name}")
        except SetupError:
            continue
        if info and info.get("installed"):
            return f"{repo}_{name}"
    return None


async def _install(slug: str) -> None:
    started = await _sv("POST", f"/store/addons/{slug}/install", {"background": True}, timeout=JOB_TIMEOUT)
    job_id = (started or {}).get("job_id") if isinstance(started, dict) else None
    deadline = time.monotonic() + JOB_TIMEOUT
    while job_id:
        try:
            job = await _sv("GET", f"/jobs/{job_id}") or {}
        except SetupError as err:
            if "does not exist" not in str(err).lower():
                raise
            break  # the Supervisor drops a job once it is over: whether it worked is checked below
        if job.get("done"):
            errors = job.get("errors") or []
            if errors:
                raise SetupError("; ".join(str(e.get("message", e)) for e in errors))
            return
        if time.monotonic() > deadline:
            raise SetupError("Installing took too long: check the add-on store")
        await asyncio.sleep(3)
    if job_id and not ((await _sv("GET", f"/store/addons/{slug}")) or {}).get("installed"):
        raise SetupError("The add-on store didn't finish installing: try again")


async def _info(slug: str) -> dict:
    return await _sv("GET", f"/addons/{slug}/info") or {}


async def _set_options(slug: str, changes: dict) -> None:
    options = dict((await _info(slug)).get("options") or {})
    options.update(changes)
    await _sv("POST", f"/addons/{slug}/options", {"options": options, "boot": "auto"})


async def _start(slug: str) -> None:
    if (await _info(slug)).get("state") != "started":
        await _sv("POST", f"/addons/{slug}/start", timeout=600)


async def _restart(slug: str) -> None:
    """Start it, or restart it if it runs: an add-on reads its options only when it starts."""
    if (await _info(slug)).get("state") == "started":
        await _sv("POST", f"/addons/{slug}/restart", timeout=600)
    else:
        await _sv("POST", f"/addons/{slug}/start", timeout=600)


async def _log_tail(slug: str, lines: int = 6) -> str:
    try:
        async with aiohttp.ClientSession(headers={"Authorization": f"Bearer {TOKEN}"},
                                         timeout=aiohttp.ClientTimeout(total=15)) as session:
            # Since the add-on last started: older lines tell about older tries (and older passwords).
            async with session.get(f"{SUPERVISOR}/addons/{slug}/logs/latest", headers={"Accept": "text/plain"}) as resp:
                text = await resp.text() if resp.status == 200 else ""
            if not text:
                async with session.get(f"{SUPERVISOR}/addons/{slug}/logs", headers={"Accept": "text/plain"}) as resp:
                    text = await resp.text()
    except Exception:
        return ""
    text = re.sub(r"\x1b\[[0-9;]*m", "", text)
    return "\n".join(line for line in text.splitlines()[-lines:] if line.strip())


def _secret(n: int = 24) -> str:
    return secrets.token_urlsafe(n)


def _password() -> str:
    """Easy to type on a phone: four groups of four letters and digits, no look-alikes."""
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    return "-".join("".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(4))


async def _database(repo: str, config: dict) -> tuple:
    """Postgres for Immich: the one already installed (its password is kept), or a new one."""
    slug = await _installed(repo, DATABASE_APPS)
    if not slug:
        slug = f"{repo}_{DATABASE_APPS[0]}"
        # Remembered before installing: a try again after an interrupted install still knows it.
        config["db_password_set"] = False  # this install gets its own password, before its first start
        _ours(config, slug)
        await _install(slug)
    info = await _info(slug)
    password = (info.get("options") or {}).get("POSTGRES_PASSWORD")
    if slug in config.get("installed", []) and not config.get("db_password_set") and info.get("state") != "started":
        # Used only when the database is first created: set before the first start.
        password = _secret()
        await _set_options(slug, {"POSTGRES_PASSWORD": password})
        config["db_password_set"] = True
        _save(config)
    elif not password:
        raise SetupError("The Postgres add-on has no password set")
    await _start(slug)
    return slug, password


async def _immich_app(repo: str, uuid: str, db_password: str, search: bool, config: dict,
                     take_over: bool = False) -> str:
    """The Immich add-on, keeping everything in the NAS disk's .immich folder. One installed
    before, by someone else, keeps its own photos where they are: it is never reconfigured."""
    ours = immich_options(uuid)
    slug = await _installed(repo, IMMICH_APPS)
    if slug:
        current = (await _info(slug)).get("options") or {}
        if slug not in config.get("installed", []) and current.get("data_location") != ours["data_location"]:
            if not take_over:
                _job["can_take_over"] = True  # the page offers it, with its own warning
                raise SetupError("Immich is already installed and keeps its photos elsewhere: "
                                 "NAS Assistant won't move them")
            # The administrator chose it: NAS Assistant manages this Immich from now on. Photos it
            # kept elsewhere stay there, neither moved nor deleted.
            log.info("Taking over %s (it kept its photos in %s)", slug, current.get("data_location"))
            _ours(config, slug)
    else:
        # Without search and faces, the lighter variant: no machine learning at all.
        slug = f"{repo}_{IMMICH_APPS[0] if search else 'immich_noml'}"
        _ours(config, slug)  # before installing, as for Postgres
        await _install(slug)
    timezone = ""
    try:
        timezone = (await _sv("GET", "/info") or {}).get("timezone") or ""
    except SetupError:
        pass
    changes = {
        **ours,
        "DB_HOSTNAME": "homeassistant.local",  # the add-on turns it into the host address
        "DB_PORT": 5432,
        "DB_USERNAME": "postgres",
        "DB_PASSWORD": db_password,
        "DB_DATABASE_NAME": "immich",
        "DISABLE_MACHINE_LEARNING": not search,
    }
    if not config.get("jwt_set"):
        changes["JWT_SECRET"] = _secret(32)  # the add-on's default one is public
    if timezone:
        changes["TZ"] = timezone
    await _set_options(slug, changes)
    config["jwt_set"] = True
    return slug


def _ours(config: dict, slug: str) -> None:
    """Remember the add-ons NAS Assistant installed: only those it may set up again."""
    installed = config.setdefault("installed", [])
    if slug not in installed:
        installed.append(slug)
    _save(config)


async def _wait_for_immich(slug: str, config: dict) -> None:
    """Until Immich answers and writes on the NAS disk (its .immich marker files)."""
    marker = data_dir() / "upload" / ".immich"
    started = time.monotonic()
    deadline = started + START_TIMEOUT
    answered_at = None
    checked_log = started
    while time.monotonic() < deadline:
        info = await _info(slug)
        if info.get("state") in ("error", "stopped") and time.monotonic() - started > 30:
            tail = await _log_tail(slug)
            raise SetupError("Immich stopped" + (f":\n{tail}" if tail else ""))
        if not answered_at and time.monotonic() - checked_log > 30:
            # Immich keeps restarting when the database refuses its password: say why, not "too long".
            checked_log = time.monotonic()
            if re.search(r"28P01|password authentication failed|auth_failed", await _log_tail(slug, 80)):
                raise SetupError(DB_PASSWORD_REFUSED)
        try:
            await _api("GET", "/server/ping", config=config, timeout=5)
            answered_at = answered_at or time.monotonic()
        except ImmichError:
            pass
        if answered_at and marker.exists():
            return
        if answered_at and time.monotonic() - answered_at > 120:
            raise SetupError("Immich started, but not on the NAS disk: check its localdisks option")
        await asyncio.sleep(5)
    raise SetupError("Immich took too long to start: check its log")


async def _account(config: dict) -> None:
    """The administrator account (NAS Assistant's own) and its key; files go by year and month."""
    server = await _api("GET", "/server/config", config=config) or {}
    if server.get("isInitialized"):
        if not config.get("admin_password"):
            raise SetupError("This Immich already has an administrator: connect it with an API key")
    else:
        config["admin_password"] = _secret()
        _save(config)  # kept before Immich has it: a setup cut short logs in again next time
        await _api("POST", "/auth/admin-sign-up", {"email": ADMIN_EMAIL, "name": "NAS Assistant",
                                                   "password": config["admin_password"]}, config=config)
    login = await _api("POST", "/auth/login", {"email": ADMIN_EMAIL, "password": config["admin_password"]},
                       config=config) or {}
    created = await _api("POST", "/api-keys", {"name": "NAS Assistant", "permissions": ["all"]},
                         token=login.get("accessToken", ""), config=config) or {}
    key = created.get("secret", "")
    if not key:
        raise SetupError("Immich gave no API key")
    await _storage_template(config, key)
    config["api_key"] = key  # saved by the caller: from now on Immich counts as set up


async def _storage_template(config: dict, key: str) -> None:
    settings = await _api("GET", "/system-config", key=key, config=config) or {}
    settings["storageTemplate"] = {**(settings.get("storageTemplate") or {}),
                                   "enabled": True, "hashVerificationEnabled": True, "template": TEMPLATE}
    await _api("PUT", "/system-config", settings, key=key, config=config)


async def run_setup(search: bool, take_over: bool = False) -> None:
    """Install and connect everything; the page follows the steps in status()."""
    async with _lock:
        _job.update(running=True, error=None, step=STEPS[0], started=time.monotonic(), can_take_over=False)
        try:
            disk = nas_disk()
            if disks.state() != "mounted" or not disk["uuid"]:
                raise SetupError("NAS disk not available")
            if disk["fstype"] not in SUPPORTED_FS:
                raise SetupError("Immich needs an ext4 or exFAT NAS disk")
            data_dir().mkdir(parents=True, exist_ok=True)  # Immich gets only this folder
            config = _load()
            repo = await _repository()
            _job["step"] = "database"
            db_slug, db_password = await _database(repo, config)
            _job["step"] = "immich"
            slug = await _immich_app(repo, disk_key(), db_password, search, config, take_over)
            config.update(addon=slug, database=db_slug, search=search)
            config["port"] = ((await _info(slug)).get("network") or {}).get(WEB_PORT)
            if not config["port"]:
                raise SetupError("The Immich web port is turned off in its Network settings")
            _save(config)
            _job["step"] = "starting"
            await _restart(slug)  # with the options just set (a running Immich would keep the old ones)
            await _wait_for_immich(slug, config)
            _job["step"] = "account"
            await _account(config)
            config["since"] = int(time.time())
            _save(config)
        except (SetupError, ImmichError) as err:
            log.warning("Immich setup, step %s: %s", _job["step"], err)
            _job["error"] = str(err)
        except Exception as err:  # never leave the page waiting forever
            log.exception("Immich setup failed")
            _job["error"] = str(err) or err.__class__.__name__
        finally:
            _job["running"] = False


def search_on(config: dict) -> bool:
    """Search and faces: as chosen (or, set up before the choice was kept, as the add-on says)."""
    if "search" in config:
        return bool(config["search"])
    return bool(config.get("addon")) and not config["addon"].endswith("_noml")


async def _queue_ml_jobs(config: dict) -> None:
    """Have Immich look at the photos it already has, not only the new ones. Best effort."""
    for name in ("smartSearch", "faceDetection"):
        try:
            await _api("PUT", f"/jobs/{name}", {"command": "start", "force": False},
                       key=config.get("api_key", ""), config=config)
        except ImmichError as err:
            log.info("Immich job %s not started: %s", name, err)


async def run_search(on: bool) -> None:
    """Turn search and faces on or off, any time after setup. On, from the light Immich: the full
    one is installed next to it, with the same disk, database and secret (photos, accounts and
    albums stay as they are), and the light one is kept stopped. Off: machine learning is turned
    off in the add-on and Immich restarts, which frees its memory."""
    async with _lock:
        _job.update(running=True, error=None, step="immich", started=time.monotonic(), can_take_over=False)
        try:
            config = _load()
            slug = config.get("addon")
            if not slug or not config.get("api_key"):
                raise SetupError("Immich is not set up")
            if on and slug.endswith("_immich_noml"):
                full = f"{slug.split('_', 1)[0]}_{IMMICH_APPS[0]}"
                light = dict((await _info(slug)).get("options") or {})
                kept = {k: light[k] for k in ("localdisks", "data_location", "DB_HOSTNAME", "DB_PORT",
                                               "DB_USERNAME", "DB_PASSWORD", "DB_DATABASE_NAME",
                                               "JWT_SECRET", "TZ") if k in light}
                if not await _installed(slug.split("_", 1)[0], [IMMICH_APPS[0]]):
                    _ours(config, full)
                    await _install(full)
                # Both use the same port: the light one stops first, and stays off.
                if (await _info(slug)).get("state") == "started":
                    await _sv("POST", f"/addons/{slug}/stop", timeout=300)
                await _sv("POST", f"/addons/{slug}/options", {"boot": "manual"})
                await _set_options(full, {**kept, "DISABLE_MACHINE_LEARNING": False})
                slug = full
                config["addon"] = full
                config["port"] = ((await _info(full)).get("network") or {}).get(WEB_PORT) or config.get("port")
            else:
                await _set_options(slug, {"DISABLE_MACHINE_LEARNING": not on})
                if (await _info(slug)).get("state") == "started":
                    await _sv("POST", f"/addons/{slug}/restart", timeout=600)
            config["search"] = on
            _save(config)
            _job["step"] = "starting"
            await _start(slug)
            await _wait_for_immich(slug, config)
            if on:
                await _queue_ml_jobs(config)
        except (SetupError, ImmichError) as err:
            log.warning("Immich search %s, step %s: %s", "on" if on else "off", _job["step"], err)
            _job["error"] = str(err)
        except Exception as err:
            log.exception("Immich search switch failed")
            _job["error"] = str(err) or err.__class__.__name__
        finally:
            _job["running"] = False


def start_search(on: bool) -> None:
    if _job["running"]:
        raise HTTPException(409, "Immich is being set up")
    if not ready():
        raise HTTPException(409, "Immich is not set up")
    global _task
    _task = asyncio.get_running_loop().create_task(run_search(on))


def start_setup(search: bool, take_over: bool = False) -> None:
    if _job["running"]:
        raise HTTPException(409, "Immich is being set up")
    if ready():
        raise HTTPException(409, "Immich is already set up")
    if disks.state() != "mounted":
        raise HTTPException(503, "NAS disk not available")
    global _task
    _task = asyncio.get_running_loop().create_task(run_setup(search, take_over))


async def connect_with_key(key: str) -> None:
    """An Immich that NAS Assistant didn't set up (or set up before its settings were lost):
    connect it with an administrator's API key, if it keeps its files on the NAS disk."""
    key = key.strip()
    if not key:
        raise HTTPException(400, "Paste an API key")
    try:
        repo = await _repository()
        slug = await _installed(repo, IMMICH_APPS)
        if not slug:
            raise SetupError("Immich is not installed")
        info = await _info(slug)
    except SetupError as err:
        raise HTTPException(502, str(err))
    uuid = disk_key()
    if (info.get("options") or {}).get("data_location") != immich_options(uuid)["data_location"]:
        raise HTTPException(409, "This Immich keeps its photos elsewhere, not on the NAS disk")
    config = {**_load(), "addon": slug, "port": (info.get("network") or {}).get(WEB_PORT)}
    try:
        me = await _api("GET", "/users/me", key=key, config=config) or {}
    except ImmichError as err:
        raise HTTPException(400, f"Immich: {err}")
    if not me.get("isAdmin"):
        raise HTTPException(400, "The key must belong to an Immich administrator")
    config["api_key"] = key
    _save(config)


# --- Accounts of the Home Assistant users --------------------------------------

def _email(user: User, taken: set) -> str:
    base = re.sub(r"[^a-z0-9._-]", "", (user.name or "").lower()).strip(".") or f"user-{user.id[:8]}"
    email, n = f"{base}@{EMAIL_DOMAIN}", 2
    while email in taken:
        email, n = f"{base}{n}@{EMAIL_DOMAIN}", n + 1
    return email


# --- From outside home: an address on the house's own Cloudflare tunnel -----------------------

HOSTNAME_RE = re.compile(r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


async def _cloudflared() -> Optional[dict]:
    """The Cloudflared add-on (Home Assistant's own way out through Cloudflare), if installed."""
    try:
        addons = (await _sv("GET", "/addons") or {}).get("addons") or []
    except SetupError:
        return None
    for addon in addons:
        if str(addon.get("slug", "")).endswith("_cloudflared") and addon.get("installed", True):
            info = await _info(addon["slug"])
            return {"slug": addon["slug"], "options": dict(info.get("options") or {}),
                    "state": info.get("state")}
    return None


def _domain(hostname: str) -> str:
    """ha.example.com -> example.com; example.com stays: the zone the house has on Cloudflare."""
    labels = [part for part in hostname.strip().lower().rstrip(".").split(".") if part]
    return ".".join(labels[1:] if len(labels) > 2 else labels)


async def remote(config: Optional[dict] = None) -> dict:
    """How photos can reach Immich from outside home. auto: NAS Assistant adds the address to the
    tunnel itself; manual: the tunnel is managed on Cloudflare's site (a token), the guide says
    what to add there; none: no Cloudflared add-on."""
    config = config or _load()
    tunnel = await _cloudflared()
    if not tunnel:
        return {"mode": "none", "url": config.get("remote_url")}
    options = tunnel["options"]
    base = str(options.get("external_hostname") or "")
    suggested = f"foto.{_domain(base)}" if base else ""
    mode = "manual" if options.get("tunnel_token") else "auto"
    return {"mode": mode, "suggested": suggested, "url": config.get("remote_url"),
            "service": _remote_service(config)}


def _remote_service(config: dict) -> str:
    """Immich as Cloudflared reaches it: its port on the Home Assistant machine."""
    return f"http://{LAN_IP or '172.30.32.1'}:{config.get('port') or 8181}"


async def enable_remote(hostname: str, manual: bool = False) -> dict:
    """Add foto.<the house's domain> to its Cloudflare tunnel, pointing at Immich. Cloudflared makes
    the DNS record itself and restarts (a few seconds without remote access)."""
    hostname = hostname.strip().lower().rstrip(".")
    if not HOSTNAME_RE.match(hostname):
        raise HTTPException(400, "Not a valid address")
    async with _lock:
        config = _load()
        if not config.get("api_key"):
            raise HTTPException(409, "Immich is not set up yet")
        tunnel = await _cloudflared()
        if not tunnel:
            raise HTTPException(409, "The Cloudflared add-on is not installed")
        options = tunnel["options"]
        if manual:
            # Added by the administrator on Cloudflare's site (a tunnel managed there).
            config["remote_url"] = f"https://{hostname}"
            _save(config)
            return {"url": config["remote_url"]}
        if options.get("tunnel_token"):
            raise HTTPException(409, "This tunnel is managed on Cloudflare's site: add the address there")
        hosts = [h for h in (options.get("additional_hosts") or []) if h.get("hostname") != hostname]
        hosts.append({"hostname": hostname, "service": _remote_service(config)})
        options["additional_hosts"] = hosts
        try:
            await _sv("POST", f"/addons/{tunnel['slug']}/options", {"options": options})
            if tunnel["state"] == "started":
                await _sv("POST", f"/addons/{tunnel['slug']}/restart", timeout=300)
        except SetupError as err:
            raise HTTPException(502, str(err))
        config["remote_url"] = f"https://{hostname}"
        _save(config)
        log.info("Immich from outside home: %s", config["remote_url"])
        return {"url": config["remote_url"]}


def server_url(lan_ip: str) -> str:
    port = _load().get("port") or 8181
    return f"http://{lan_ip or 'homeassistant.local'}:{port}"


async def activate(user: User, lan_ip: str) -> dict:
    """An Immich account for this user; their photos land in their space's Immich folder."""
    async with _lock:
        config = _load()
        if not config.get("api_key"):
            raise HTTPException(409, "Immich is not set up yet")
        if (config.get("users") or {}).get(user.id):
            raise HTTPException(409, "Immich is already active for you")
        if disks.state() != "mounted":
            raise HTTPException(503, "NAS disk not available")
        if _folder_in_the_way(user.id):
            raise HTTPException(409, "There is already a folder named Immich in your space: rename it first")
        password = _password()
        people = await _admin("GET", "/admin/users") or []
        mine = next((p for p in people if p.get("storageLabel") == user.id), None)
        if mine:  # an account made before (e.g. before the settings were lost): keep it
            await _admin("PATCH", f"/admin/users/{mine['id']}", {"password": password, "shouldChangePassword": False})
        else:
            mine = await _admin("POST", "/admin/users", {
                "email": _email(user, {p.get("email") for p in people}),
                "name": user.display_name or user.name,
                "password": password,
                "storageLabel": user.id,
                "shouldChangePassword": False,
                "notify": False,
            }) or {}
        config = _load()
        config.setdefault("users", {})[user.id] = {"immich_id": mine.get("id"), "email": mine.get("email")}
        _save(config)
        await _keep_key(user.id, mine.get("email"), password)
    show_folder(user.id)
    return {"email": mine.get("email"), "password": password, "server": server_url(lan_ip)}


async def new_password(user: User, lan_ip: str, need_key: bool = False, renew: bool = False) -> dict:
    """A new Immich password (the phone stays logged in: Immich keeps its sessions). With it
    NAS Assistant also gets the key it deletes photos with, if it has none yet."""
    account = linked(user.id)
    if not account:
        raise HTTPException(409, "Immich is not active for you")
    password = _password()
    await _admin("PATCH", f"/admin/users/{account['immich_id']}", {"password": password, "shouldChangePassword": False})
    if (renew or not account.get("api_key")) and not await _keep_key(user.id, account.get("email"), password) \
            and need_key:
        raise HTTPException(502, "Immich: your account could not be linked, try again")
    return {"email": account.get("email"), "password": password, "server": server_url(lan_ip)}


async def link(user: User, lan_ip: str) -> dict:
    """For accounts whose key is missing (made before 1.2.14) or can't see people (made before
    1.2.30): a new key is made, with a new password (only Immich knows the old one)."""
    return await new_password(user, lan_ip, need_key=True, renew=True)


async def progress(user: User) -> dict:
    """How far the user got: is their phone logged in to Immich, and has it sent photos yet?
    The page ticks the last steps of its guide off with this."""
    account = linked(user.id)
    if not account:
        return {}
    found = {"phone": None, "photos": 0, "videos": 0}
    try:
        sessions = await _admin("GET", f"/admin/users/{account['immich_id']}/sessions") or []
        phones = [s for s in sessions if s.get("appVersion")]  # the web page has none
        if phones:
            newest = max(phones, key=lambda s: s.get("updatedAt") or "")
            found["phone"] = newest.get("deviceType") or newest.get("deviceOS") or "phone"
        stats = await _admin("GET", f"/admin/users/{account['immich_id']}/statistics") or {}
        found["photos"], found["videos"] = stats.get("images", 0), stats.get("videos", 0)
    except HTTPException:
        pass  # Immich restarting: the page asks again
    return found


async def _running(config: dict) -> bool:
    try:
        await _api("GET", "/server/ping", config=config, timeout=3)
        return True
    except ImmichError:
        return False


async def status(user: User, lan_ip: str) -> dict:
    config = _load()
    account = (config.get("users") or {}).get(user.id)
    setup = "ready" if config.get("api_key") else "installing" if _job["running"] else \
        "failed" if _job["error"] else "none"
    result = {
        "setup": setup,
        "step": _job["step"] if setup in ("installing", "failed") else None,
        "steps": list(STEPS),
        "error": _job["error"] if setup == "failed" else None,
        "can_take_over": setup == "failed" and bool(_job.get("can_take_over")),
        "can_install": bool(TOKEN) and user.is_admin,
        "active": bool(account),
        "can_delete": bool((account or {}).get("api_key")),
        "email": (account or {}).get("email"),
        "folder": FOLDER,
        "apps": APPS,
    }
    if setup == "ready":
        result.update(search=search_on(config), busy=_job["running"], busy_step=_job["step"] if _job["running"] else None,
                      busy_error=None if _job["running"] else _job["error"])
        result["remote_url"] = config.get("remote_url")
        if user.is_admin:
            result["memory"] = memory()
            result["remote"] = await remote(config)
        result["running"] = await _running(config)
        result["server"] = server_url(lan_ip)
        if account and result["running"]:
            result["progress"] = await progress(user)
    elif user.is_admin:
        disk = nas_disk() if disks.state() == "mounted" else {"uuid": "", "fstype": ""}
        total = memory()
        result.update(fstype=disk["fstype"], disk_ok=disk["fstype"] in SUPPORTED_FS,
                      memory=total, search_default=total >= ML_MEMORY or not total)
    return result


# --- Deleting photos: through Immich's own trash ---------------------------------
#
# Immich lets only the owner of a photo delete it, not its administrator, so each user gets
# a key of their own (made when they turn Immich on, or once with a new password for the
# accounts made before 1.2.14). A photo deleted here goes to Immich's trash, as if it had been
# deleted in the app: its file stays on the disk until the trash is emptied (Immich does
# that), so NAS Assistant only hides it (storage.HIDDEN) and shows it in Recently deleted.
# Immich is the one that knows what is in its trash: photos deleted in the Immich app show
# up in Recently deleted too, and the ones put back there show again here.

# Reading and deleting the user's photos, and the people Immich found in them (faces: see
# them, name them, hide one, merge two that are the same person). Keys made before 1.2.30 have
# no person.* rights, and before 1.2.33 no person.merge: linking once more makes a new key.
KEY_PERMISSIONS = ["asset.read", "asset.view", "asset.delete", "person.read", "person.update", "person.merge"]
TRASH_PREFIX = "immich-"  # ids of Immich's trash items in Recently deleted
LINK_NEEDED = "Link your Immich account to delete its photos from here"
SYNC_SECONDS = 15 * 60
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_trash_days: Dict[str, float] = {}


async def _keep_key(user_id: str, email: Optional[str], password: str) -> bool:
    """Log in as the user once and keep a key of theirs (their photos and people, nothing else).
    An older key of NAS Assistant's, if there was one, is deleted in Immich: one key per person."""
    config = _load()
    used: List[str] = []
    try:
        login = await _api("POST", "/auth/login", {"email": email, "password": password}, config=config) or {}
        token = login.get("accessToken", "")
        created: dict = {}
        for permissions in (KEY_PERMISSIONS, ["all"]):  # Immich before 1.116 only knows "all"
            try:
                created = await _api("POST", "/api-keys", {"name": "NAS Assistant", "permissions": permissions},
                                     token=token, config=config) or {}
                used = permissions
                break
            except ImmichError as err:
                if err.status != 400:
                    raise
        new_id = (created.get("apiKey") or {}).get("id")
        try:
            for old in await _api("GET", "/api-keys", token=token, config=config) or []:
                if old.get("name") == "NAS Assistant" and new_id and old.get("id") != new_id:
                    await _api("DELETE", f"/api-keys/{old['id']}", token=token, config=config)
        except ImmichError:
            pass  # an old key left behind harms nothing: it is still theirs alone
        try:
            await _api("POST", "/auth/logout", token=token, config=config)  # no session left behind
        except ImmichError:
            pass
    except ImmichError as err:
        log.warning("Immich key for %s: %s", user_id, err)
        return False
    key = created.get("secret", "")
    config = _load()
    account = (config.get("users") or {}).get(user_id)
    if not key or not account:
        return False
    account["api_key"] = key
    account["key_permissions"] = used
    _save(config)
    return True


def can_delete(user_id: str) -> bool:
    return bool((linked(user_id) or {}).get("api_key"))


async def _mine(user_id: str, method: str, path: str, body: Optional[dict] = None) -> object:
    """An Immich call as the user, with their own key."""
    config = _load()
    account = (config.get("users") or {}).get(user_id) or {}
    if not account.get("api_key"):
        raise HTTPException(409, LINK_NEEDED)
    try:
        return await _api(method, path, body, key=account["api_key"], config=config)
    except ImmichError as err:
        if err.status == 401:  # the key was deleted in Immich: link again
            config = _load()
            ((config.get("users") or {}).get(user_id) or {}).pop("api_key", None)
            _save(config)
            raise HTTPException(409, LINK_NEEDED)
        log.warning("Immich %s %s: %s", method, path, err)
        raise HTTPException(503 if err.status in (0, 502, 503) else 502, f"Immich: {err}")


def _needle(user_id: str) -> str:
    return f"/library/{user_id}/"


def _external_needle(user_id: str) -> str:
    from .immich_photos import MIRROR
    return f"/{MIRROR}/{user_id}/"


def _space_path(user_id: str, original: str) -> str:
    """Immich's path of a file (/mnt/<uuid>/.immich/library/<user>/2026/12/IMG_0001.HEIC, or
    another prefix: it depends on the add-on) -> its path in the user's space. A photo of their
    own folders, seen by Immich through its link (/mnt/<uuid>/.immich_photos/<user>/Trips/x.jpg),
    is that photo: Trips/x.jpg."""
    at = (original or "").find(_needle(user_id))
    if at >= 0:
        return f"{FOLDER}/{original[at + len(_needle(user_id)):]}"
    at = (original or "").find(_external_needle(user_id))
    return original[at + len(_external_needle(user_id)):] if at >= 0 else ""


def _inside(path: str) -> str:
    """"Immich/2026/12/IMG_0001.HEIC" -> "2026/12/IMG_0001.HEIC"."""
    parts = path.strip("/").split("/", 1)
    return parts[1].strip("/") if len(parts) == 2 else ""


async def _search(user_id: str, body: dict) -> List[dict]:
    found = await _mine(user_id, "POST", "/search/metadata", body) or {}
    return ((found.get("assets") or {}).get("items")) or []


async def _find(user_id: str, rel: str, external: bool = False) -> dict:
    """The photo a file of the Immich folder is (or, external, a photo of the person's own
    folders seen through its link), or an error: nothing is deleted on a guess."""
    wanted = (_external_needle(user_id) if external else _needle(user_id)) + rel
    items = await _search(user_id, {"originalPath": wanted, "withDeleted": True, "size": 50})
    owner = (linked(user_id) or {}).get("immich_id")
    mine = [a for a in items if not owner or a.get("ownerId") in (None, owner)]
    exact = [a for a in mine if (a.get("originalPath") or "").endswith(wanted)]
    if not exact:  # exFAT: the file name may differ in case only
        exact = [a for a in mine if (a.get("originalPath") or "").casefold().endswith(wanted.casefold())]
    if len(exact) != 1:
        raise HTTPException(409, "Immich doesn't know this file, so it was not deleted")
    return exact[0]


async def _path_of(user_id: str, asset_id: str) -> str:
    try:
        return _space_path(user_id, (await _mine(user_id, "GET", f"/assets/{asset_id}") or {}).get("originalPath", ""))
    except HTTPException:
        return ""


async def _pair(user_id: str, asset: dict) -> Tuple[dict, List[str]]:
    """A Live Photo is a photo and a short video, two files: they go to the trash together."""
    if asset.get("visibility") == "hidden":  # the video of a Live Photo: find its photo
        path = _space_path(user_id, asset.get("originalPath", ""))
        stem = os.path.splitext(_inside(path))[0]
        for other in await _search(user_id, {"originalPath": _needle(user_id) + stem + ".", "size": 50}):
            if other.get("livePhotoVideoId") == asset.get("id"):
                asset = other
                break
    paths = [_space_path(user_id, asset.get("originalPath", ""))]
    if asset.get("livePhotoVideoId"):
        motion = await _path_of(user_id, asset["livePhotoVideoId"])
        if motion:
            paths.append(motion)
    return asset, [p for p in paths if p]


# What is in Immich's trash, as NAS Assistant knows it: config["trash"][user id][asset id] =
# {"paths": files it hides, "deleted": when, "links": favorites and collections to put back,
#  "purged": deleted for good, Immich is removing the files}.

def _records(config: dict, user_id: str) -> dict:
    return config.setdefault("trash", {}).setdefault(user_id, {})


def _apply_hidden(user_id: str, records: dict) -> None:
    storage.HIDDEN[user_id] = {p for r in records.values() for p in r.get("paths", [])}
    media.forget(user_id)


def load_hidden() -> None:
    """At startup: photos in Immich's trash stay hidden, even before Immich answers."""
    config = _load()
    for user_id, records in (config.get("trash") or {}).items():
        _apply_hidden(user_id, records)


async def trash(user: User, path: str) -> Tuple[str, List[str]]:
    """Put a file of the user's Immich folder in Immich's trash. Returns the item id for
    Recently deleted and the files that left the folder (both of a Live Photo)."""
    rel = _inside(path)
    if not rel:
        raise HTTPException(403, "The Immich folder itself can't be deleted")
    full = storage.resolve(user, "personal", path)
    if not full.exists():
        raise HTTPException(404, "Not found")
    if full.is_dir():
        raise HTTPException(409, "In the Immich folder you can delete photos and videos, not folders")
    asset, paths = await _pair(user.id, await _find(user.id, rel))
    await _mine(user.id, "DELETE", "/assets", {"ids": [asset["id"]], "force": False})
    async with _lock:
        config = _load()
        _records(config, user.id)[asset["id"]] = {"paths": paths, "deleted": int(time.time())}
        _save(config)
    _apply_hidden(user.id, _records(config, user.id))
    return TRASH_PREFIX + asset["id"], paths


async def keep_links(user: User, item_id: str, links: dict) -> None:
    if not any(links.values()):
        return
    async with _lock:
        config = _load()
        record = _records(config, user.id).get(item_id[len(TRASH_PREFIX):])
        if record is not None:
            record["links"] = links
            _save(config)


def _asset_id(item_id: str) -> str:
    asset_id = item_id[len(TRASH_PREFIX):] if item_id.startswith(TRASH_PREFIX) else ""
    if not _UUID.match(asset_id):
        raise HTTPException(404, "Not found")
    return asset_id


async def restore(user: User, item_id: str) -> dict:
    """Out of Immich's trash, back in the Immich folder (and in the Immich app)."""
    asset_id = _asset_id(item_id)
    await _mine(user.id, "POST", "/trash/restore/assets", {"ids": [asset_id]})
    async with _lock:
        config = _load()
        record = _records(config, user.id).pop(asset_id, None) or {}
        _save(config)
    _apply_hidden(user.id, _records(config, user.id))
    path = (record.get("paths") or [""])[0] or await _path_of(user.id, asset_id)
    return {"space": "personal", "path": path, "from": path, "links": record.get("links") or {}}


async def delete_forever(user: User, item_id: str) -> None:
    asset_id = _asset_id(item_id)
    await _mine(user.id, "DELETE", "/assets", {"ids": [asset_id], "force": True})
    await _mark_purged(user.id, [asset_id])


async def empty_trash(user: User) -> None:
    """Immich's trash too, if the user has one: "Empty trash" empties everything they see."""
    if not can_delete(user.id):
        return
    await _mine(user.id, "POST", "/trash/empty", {})
    config = _load()
    await _mark_purged(user.id, list(_records(config, user.id)))


async def _mark_purged(user_id: str, asset_ids: List[str]) -> None:
    """Deleted for good: Immich removes the files in a moment, until then they stay hidden."""
    async with _lock:
        config = _load()
        records = _records(config, user_id)
        for asset_id in asset_ids:
            records.setdefault(asset_id, {"paths": [], "deleted": int(time.time())})["purged"] = int(time.time())
        _save(config)


def trash_file(user: User, item_id: str) -> Path:
    """The file of an item of Immich's trash, for its thumbnail."""
    record = _records(_load(), user.id).get(_asset_id(item_id)) or {}
    paths = record.get("paths") or []
    if not paths:
        raise HTTPException(404, "Not found")
    return storage.resolve(user, "personal", paths[0])


def trash_count(user_id: str) -> int:
    return sum(1 for r in _records(_load(), user_id).values() if not r.get("purged"))


def _when(stamp: Optional[str]) -> int:
    try:
        return int(datetime.fromisoformat((stamp or "").replace("Z", "+00:00")).timestamp())
    except ValueError:
        return int(time.time())


async def _trashed(user_id: str) -> List[dict]:
    """Everything in the user's Immich trash (photos deleted here or in the app)."""
    found, page = [], 1
    while page <= 20:  # 20,000 items: plenty
        result = await _mine(user_id, "POST", "/search/metadata",
                             {"trashedAfter": "1970-01-01T00:00:00.000Z", "size": 1000, "page": page}) or {}
        assets = result.get("assets") or {}
        found += [a for a in assets.get("items") or [] if a.get("isTrashed")]
        if not assets.get("nextPage"):
            break
        page += 1
    return found


async def _days() -> Optional[int]:
    """After how many days Immich empties its trash by itself (None: it keeps it)."""
    if time.monotonic() - _trash_days.get("at", -1e9) > 600:
        settings = await _admin("GET", "/system-config") or {}
        trash_settings = settings.get("trash") or {}
        _trash_days["days"] = trash_settings.get("days") if trash_settings.get("enabled", True) else 0
        _trash_days["at"] = time.monotonic()
    return _trash_days.get("days") or None


async def sync(user_id: str) -> List[dict]:
    """Ask Immich what is in the user's trash and hide exactly that; returns it."""
    trashed = await _trashed(user_id)
    by_id = {a["id"]: a for a in trashed if a.get("id")}
    motions = {a.get("livePhotoVideoId") for a in trashed if a.get("livePhotoVideoId")}
    fresh: Dict[str, dict] = {}
    for asset_id, asset in by_id.items():
        if asset_id in motions and by_id.get(asset_id, {}).get("visibility") == "hidden":
            continue  # the video of a Live Photo whose photo is in the trash too: one item
        if not _space_path(user_id, asset.get("originalPath", "")):
            continue
        fresh[asset_id] = asset
    known = dict(_records(_load(), user_id))
    added = {}
    for asset_id, asset in fresh.items():
        if asset_id not in known:  # deleted in the Immich app
            _, paths = await _pair(user_id, asset)
            added[asset_id] = {"paths": paths, "deleted": _when(asset.get("updatedAt"))}
    now = int(time.time())
    dropped = set()
    for asset_id, record in known.items():
        if asset_id in fresh:
            continue
        files_left = any(_exists(user_id, p) for p in record.get("paths", []))
        # Put back in the Immich app, or gone for good: shown again, or nothing left to hide.
        if not record.get("purged") or not files_left or now - record["purged"] > 86400:
            dropped.add(asset_id)
    async with _lock:  # on top of what changed meanwhile (a photo deleted right now)
        config = _load()
        records = _records(config, user_id)
        for asset_id, record in added.items():
            records.setdefault(asset_id, record)
        for asset_id in dropped:
            if records.get(asset_id) == known.get(asset_id):
                records.pop(asset_id, None)
        _save(config)
    _apply_hidden(user_id, records)
    return [dict(fresh[a], _record=records[a]) for a in fresh if a in records and not records[a].get("purged")]


def _exists(user_id: str, path: str) -> bool:
    try:
        return (storage.disk_roots()[0] / "users" / user_id / path).exists()
    except Exception:
        return False


async def list_trash(user: User) -> List[dict]:
    """Immich's trash as items of Recently deleted (the same fields as storage.list_trash)."""
    if not can_delete(user.id):
        return []
    days = await _days()
    items = []
    for asset in await sync(user.id):
        record = asset["_record"]
        path = record["paths"][0] if record.get("paths") else _space_path(user.id, asset.get("originalPath", ""))
        try:
            stat = storage.resolve(user, "personal", path).stat()
        except (HTTPException, OSError):
            continue  # not on the disk (anymore)
        name = path.rsplit("/", 1)[-1]
        items.append({
            "id": TRASH_PREFIX + asset["id"],
            "name": name,
            "space": "personal",
            "path": path,
            "deleted": record["deleted"],
            "expires": record["deleted"] + days * 86400 if days else None,
            "is_dir": False,
            "size": stat.st_size + sum(_size(user, p) for p in record["paths"][1:]),
            "kind": kind_of(name),
            "v": stat.st_mtime_ns,
            "immich": True,
        })
    return items


def _size(user: User, path: str) -> int:
    try:
        return storage.resolve(user, "personal", path).stat().st_size
    except (HTTPException, OSError):
        return 0


async def keep_in_step() -> None:
    """Every few minutes: photos deleted or put back in the Immich app follow here too."""
    while True:
        await asyncio.sleep(SYNC_SECONDS)
        for user_id, account in list((_load().get("users") or {}).items()):
            if account.get("api_key") and disks.state() == "mounted":
                try:
                    await sync(user_id)
                except Exception as err:  # Immich restarting: next round
                    log.info("Immich trash of %s: %s", user_id, err)


# --- People and search in the Photos page ------------------------------------------------------
#
# Immich's machine learning reads every photo of the Immich folder: who is in it (faces) and
# what it shows (smart search: "beach", "Christmas tree", "dog on the sofa"). The Photos page
# shows both, so nobody needs the Immich app for them: people in a row of faces, search in a
# field. Everything goes as the user, with their own key: the administrator's key never reads
# anybody's photos or people. What Immich finds comes back as files of the gallery (the same
# items, so the viewer, the TV, favorites and deleting work as everywhere).

PEOPLE_LINK_NEEDED = "Link your Immich account again to see the people in your photos here"
SEARCH_OFF = "Search and faces are off in Immich"
SEARCH_PAGE = 100
SEARCH_MAX = 300           # the best matches: past these, the results make little sense
PERSON_PAGE = 250
PERSON_MAX = 5000
PEOPLE_MAX = 100
_features: Dict[str, object] = {"at": 0.0, "value": {}}


async def _fetch(method: str, path: str, *, key: str, config: Optional[dict] = None,
                 timeout: float = 30) -> Tuple[bytes, str]:
    """An Immich answer that isn't JSON (a picture): its bytes and content type."""
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as session:
            async with session.request(method, f"{_url(config)}/api{path}", headers={"x-api-key": key}) as resp:
                data = await resp.read()
                if resp.status >= 300:
                    raise ImmichError(resp.status, resp.reason or "error")
                return data, resp.content_type or "image/jpeg"
    except (aiohttp.ClientError, asyncio.TimeoutError) as err:
        raise ImmichError(0, f"Immich is not reachable ({err.__class__.__name__})")


async def _as_user(user_id: str, method: str, path: str, body: Optional[dict] = None, *,
                   picture: bool = False) -> object:
    """An Immich call as the user. A key without the right for it (made before people were
    shown here) asks to link once more, as a missing key does."""
    config = _load()
    account = (config.get("users") or {}).get(user_id) or {}
    if not account.get("api_key"):
        raise HTTPException(409, LINK_NEEDED)
    try:
        if picture:
            return await _fetch(method, path, key=account["api_key"], config=config)
        return await _api(method, path, body, key=account["api_key"], config=config)
    except ImmichError as err:
        if err.status == 401:
            config = _load()
            ((config.get("users") or {}).get(user_id) or {}).pop("api_key", None)
            _save(config)
            raise HTTPException(409, LINK_NEEDED)
        if err.status == 403:
            raise HTTPException(409, PEOPLE_LINK_NEEDED)
        if err.status in (400, 404):
            raise HTTPException(404, f"Immich: {err}")
        log.warning("Immich %s %s: %s", method, path, err)
        raise HTTPException(503 if err.status in (0, 502, 503) else 502, f"Immich: {err}")


async def _server_features(config: dict) -> dict:
    """What Immich's machine learning does now (smart search, faces); asked every few minutes."""
    if time.monotonic() - float(_features["at"]) < 300 and _features["value"]:
        return dict(_features["value"])
    try:
        found = await _api("GET", "/server/features", key=config.get("api_key", ""), config=config, timeout=5) or {}
    except ImmichError:
        found = {}
    if found:
        _features.update(at=time.monotonic(), value=found)
    return dict(found)


def _person(p: dict) -> dict:
    return {"id": p.get("id"), "name": p.get("name") or "", "hidden": bool(p.get("isHidden")),
            "favorite": bool(p.get("isFavorite"))}


async def discover(user: User) -> dict:
    """What the Photos page can offer this person: search, and the people Immich found."""
    config = _load()
    account = (config.get("users") or {}).get(user.id)
    if not config.get("api_key") or not account:
        # Immich is there but not for this person yet: the page offers it, so everyone gets faces and search.
        return {"active": False, "can_activate": bool(config.get("api_key")) and not account}
    features = await _server_features(config)
    on = search_on(config)
    result = {"active": True, "search": on and features.get("smartSearch", True) is not False,
              "faces": on and features.get("facialRecognition", True) is not False,
              "people": [], "hidden": 0, "link_needed": False}
    if not result["faces"]:
        return result
    try:
        found = await _as_user(user.id, "GET", f"/people?withHidden=false&size={PEOPLE_MAX}") or {}
    except HTTPException as err:
        if err.status_code == 409:  # a key from before people were shown here, or none
            result["link_needed"] = True
            return result
        result["error"] = err.detail
        return result
    people = found.get("people") if isinstance(found, dict) else found
    result["people"] = [_person(p) for p in people or [] if not p.get("isHidden")]
    result["hidden"] = int(found.get("hidden") or 0) if isinstance(found, dict) else 0
    return result


def _check_id(value: str) -> str:
    if not _UUID.match(value or ""):
        raise HTTPException(400, "Invalid id")
    return value


async def person_picture(user: User, person_id: str) -> Tuple[bytes, str]:
    return await _as_user(user.id, "GET", f"/people/{_check_id(person_id)}/thumbnail", picture=True)


async def update_person(user: User, person_id: str, name: Optional[str] = None,
                        hidden: Optional[bool] = None) -> dict:
    """Name a person, or hide them from the row (their photos stay, as in Immich)."""
    body: Dict[str, object] = {}
    if name is not None:
        body["name"] = name.strip()[:100]
    if hidden is not None:
        body["isHidden"] = bool(hidden)
    if not body:
        raise HTTPException(400, "Nothing to change")
    path = f"/people/{_check_id(person_id)}"
    try:
        found = await _as_user(user.id, "PATCH", path, body)  # Immich 4
    except HTTPException as err:
        if err.status_code != 404:
            raise
        found = await _as_user(user.id, "PUT", path, body)  # Immich before 4
    return _person(found or {"id": person_id, **body})


FACE_NOT_IN_PHOTO = "This person's face isn't in that photo"


async def set_face(user: User, person_id: str, path: str) -> dict:
    """The photo a person's face is taken from, for the circle in the row: a sharp one, picked
    among their photos, instead of the blurry one Immich chose."""
    _check_id(person_id)
    external = not path.strip("/").startswith(FOLDER + "/")
    rel = path.strip("/") if external else _inside(path)
    try:
        asset = await _find(user.id, rel, external=external)
    except HTTPException as err:
        if err.status_code == 409:
            raise HTTPException(404, FACE_NOT_IN_PHOTO)
        raise
    body = {"featureFaceAssetId": asset["id"]}
    where = f"/people/{person_id}"
    try:
        try:
            found = await _as_user(user.id, "PATCH", where, body)  # Immich 4
        except HTTPException as err:
            if err.status_code != 404:
                raise
            found = await _as_user(user.id, "PUT", where, body)  # Immich before 4
    except HTTPException as err:
        if err.status_code == 404:  # Immich: that photo has no face of this person
            raise HTTPException(400, FACE_NOT_IN_PHOTO)
        raise
    return _person(found or {"id": person_id})


def _same_name(a: str, b: str) -> bool:
    return " ".join((a or "").split()).casefold() == " ".join((b or "").split()).casefold() != ""


async def _my_people(user: User) -> List[dict]:
    """All the people Immich found in this person's photos, hidden ones too."""
    found = await _as_user(user.id, "GET", f"/people?withHidden=true&size={PEOPLE_MAX}") or {}
    return (found.get("people") if isinstance(found, dict) else found) or []


async def named(user: User, name: str, except_id: str = "") -> Optional[dict]:
    """Someone already called this ("Selene" and "selene " are the same name): before giving a
    face that name, the page asks whether it is the same person, to merge the two."""
    if except_id:
        _check_id(except_id)
    if not " ".join((name or "").split()):
        return None
    for person in await _my_people(user):
        if person.get("id") != except_id and _same_name(person.get("name", ""), name):
            return _person(person)
    return None


async def merge_people(user: User, person_id: str, others: List[str]) -> dict:
    """Two (or more) faces that are the same person become one: `person_id` stays, the others'
    photos move to it. In Immich too. Only one's own people."""
    _check_id(person_id)
    others = [_check_id(o) for o in dict.fromkeys(others) if o != person_id]
    if not others:
        raise HTTPException(400, "Choose who to merge")
    mine = {p.get("id"): p for p in await _my_people(user)}
    if person_id not in mine or any(o not in mine for o in others):
        raise HTTPException(404, "Not found")
    try:
        # Immich 3.2.1 and later: an ordered list, the first stays (and gives the name, if it has one)
        answers = await _as_user(user.id, "POST", "/people/merge", {"ids": [person_id] + others})
    except HTTPException as err:
        if err.status_code != 404:
            raise
        answers = await _as_user(user.id, "POST", f"/people/{person_id}/merge", {"ids": others})  # older
    failed = [a.get("id") for a in answers or [] if isinstance(a, dict) and not a.get("success")
              and a.get("id") != person_id]
    if failed and len(failed) == len(others):
        raise HTTPException(502, "Immich could not merge these people")
    # The name: the one that stays, or else the first of the others that has one
    kept = next((p for p in await _my_people(user) if p.get("id") == person_id), None) or mine[person_id]
    if not kept.get("name"):
        name = next((mine[o].get("name") for o in others if mine[o].get("name")), "")
        if name:
            kept = await _as_user(user.id, "PATCH", f"/people/{person_id}", {"name": name}) or {**kept, "name": name}
    return {"person": _person(kept), "merged": [o for o in others if o not in failed], "failed": failed}


def _as_items(user: User, assets: List[dict]) -> List[dict]:
    """Immich's photos -> the same photos in the user's gallery (only those that are there:
    not in Immich's trash, not the video half of a Live Photo)."""
    items = media.gallery(user, "personal")
    by_path = {i["path"]: i for i in items}
    by_fold = {i["path"].casefold(): i for i in items}  # exFAT: the case may differ
    found, seen = [], set()
    for asset in assets:
        if asset.get("visibility") == "hidden" or asset.get("isTrashed"):
            continue
        path = _space_path(user.id, asset.get("originalPath", ""))
        item = by_path.get(path) or by_fold.get(path.casefold())
        if item and item["path"] not in seen:
            seen.add(item["path"])
            found.append(item)
    return found


async def _pages(user: User, path: str, body: dict, size: int, most: int) -> List[dict]:
    assets: List[dict] = []
    page: object = 1
    while page and len(assets) < most:
        found = await _as_user(user.id, "POST", path, {**body, "size": size, "page": int(page)}) or {}
        block = found.get("assets") or {}
        assets += block.get("items") or []
        nxt = block.get("nextPage")
        page = int(nxt) if nxt not in (None, "") and str(nxt).isdigit() else None
    return assets[:most]


async def person_photos(user: User, person_id: str) -> List[dict]:
    """Every photo a person is in, newest first."""
    _check_id(person_id)
    assets = await _pages(user, "/search/metadata", {"personIds": [person_id], "order": "desc"},
                          PERSON_PAGE, PERSON_MAX)
    items = _as_items(user, assets)
    return sorted(items, key=lambda i: i["taken"], reverse=True)


async def search(user: User, query: str) -> List[dict]:
    """Photos for words: by what they show (Immich's smart search), best match first; files
    whose name has the words come first, also outside the Immich folder."""
    query = " ".join((query or "").split())[:200]
    if not query:
        return []
    by_name = [i for i in media.gallery(user, "personal") if query.casefold() in i["name"].casefold()]
    config = _load()
    account = (config.get("users") or {}).get(user.id)
    if not config.get("api_key") or not account:
        return by_name
    features = await _server_features(config)
    if not search_on(config) or features.get("smartSearch", True) is False:
        if by_name:
            return by_name
        raise HTTPException(409, SEARCH_OFF)
    assets = await _pages(user, "/search/smart", {"query": query}, SEARCH_PAGE, SEARCH_MAX)
    seen = {i["path"] for i in by_name}
    return by_name + [i for i in _as_items(user, assets) if i["path"] not in seen]
