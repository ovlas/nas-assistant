"""The NAS as a network drive: the Mac's Finder (and Windows, and the Files app of an iPhone)
sees "NAS Assistant" on the home network, like any NAS, without the Samba share add-on.

Each person turns it on for themselves on the Computer page and gets a name and a password
(their Home Assistant one can't be used: SMB logs in with a hash NAS Assistant would need
to keep). They see two shared folders: their own space and Family. Nobody sees another
person's space. The Immich folder stays read only (it is mounted so), and what is deleted
from the computer goes to Recently deleted, as from the page.

At home it is SMB, served by Samba's smbd inside the add-on and announced with Bonjour, so
the Finder lists it under Network by itself. Away from home the same name and password open
the WebDAV folder (webdav.py) at the public address.

Only one program can answer on the SMB port: while the Samba share add-on runs, this one
waits, says so, and starts by itself once it is stopped.
"""

import asyncio
import json
import logging
import os
import re
import secrets
import signal
import socket
import struct
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from fastapi import HTTPException

from . import disks, settings_copy, storage
from .auth import User

log = logging.getLogger("uvicorn.error")

ACCOUNTS_FILE = Path(os.environ.get("NAS_SHARES_FILE", "/data/shares.json"))
WORK = Path(os.environ.get("NAS_SAMBA_DIR", "/data/samba"))        # config, passwords, state
RUN = Path(os.environ.get("NAS_SAMBA_RUN", "/run/samba"))          # locks, sockets, cache
PASSWD = Path(os.environ.get("NAS_PASSWD_FILE", "/etc/passwd"))    # the container's own
SMB_PORT = int(os.environ.get("NAS_SMB_PORT", "445"))
FAMILY_NAME = os.environ.get("NAS_FAMILY_NAME", "") or "Family"
NAME = "NAS Assistant"
HOST = "nas-assistant"
FIRST_UID = 21000
# From the computer, deleted files first land here (one folder per login, then the space),
# and are moved into that person's Recently deleted within a minute.
INBOX = ".network"
QUIET_SECONDS = 15          # a folder being deleted: wait until it is all there
COLLECT_SECONDS = 20
# Only the home network: the SMB port is never meant for the internet.
LOCAL_NETWORKS = "127.0.0.1 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 169.254.0.0/16 fc00::/7 fe80::/10 ::1"

_lock = threading.Lock()
_process: Optional[asyncio.subprocess.Process] = None
_halted = False
_blocked = False            # another program (the Samba share add-on) has the SMB port
_lan_ip = ""
_bonjour = None             # zeroconf, while announcing


# --- NT hash (MD4 of the UTF-16 password): what SMB checks --------------------------------

def _md4(data: bytes) -> bytes:
    """MD4 (RFC 1320). OpenSSL 3 dropped it from hashlib, and SMB still needs it."""
    def rol(x, n):
        x &= 0xFFFFFFFF
        return ((x << n) | (x >> (32 - n))) & 0xFFFFFFFF
    msg = data + b"\x80" + b"\x00" * ((55 - len(data)) % 64) + struct.pack("<Q", len(data) * 8)
    a, b, c, d = 0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476
    for i in range(0, len(msg), 64):
        x = struct.unpack("<16I", msg[i:i + 64])
        aa, bb, cc, dd = a, b, c, d
        f = lambda x_, y, z: (x_ & y) | (~x_ & z)
        g = lambda x_, y, z: (x_ & y) | (x_ & z) | (y & z)
        h = lambda x_, y, z: x_ ^ y ^ z
        for k in range(16):
            s = (3, 7, 11, 19)[k % 4]
            if k % 4 == 0: a = rol(a + f(b, c, d) + x[k], s)
            elif k % 4 == 1: d = rol(d + f(a, b, c) + x[k], s)
            elif k % 4 == 2: c = rol(c + f(d, a, b) + x[k], s)
            else: b = rol(b + f(c, d, a) + x[k], s)
        for k, idx in enumerate((0, 4, 8, 12, 1, 5, 9, 13, 2, 6, 10, 14, 3, 7, 11, 15)):
            s = (3, 5, 9, 13)[k % 4]
            if k % 4 == 0: a = rol(a + g(b, c, d) + x[idx] + 0x5A827999, s)
            elif k % 4 == 1: d = rol(d + g(a, b, c) + x[idx] + 0x5A827999, s)
            elif k % 4 == 2: c = rol(c + g(d, a, b) + x[idx] + 0x5A827999, s)
            else: b = rol(b + g(c, d, a) + x[idx] + 0x5A827999, s)
        for k, idx in enumerate((0, 8, 4, 12, 2, 10, 6, 14, 1, 9, 5, 13, 3, 11, 7, 15)):
            s = (3, 9, 11, 15)[k % 4]
            if k % 4 == 0: a = rol(a + h(b, c, d) + x[idx] + 0x6ED9EBA1, s)
            elif k % 4 == 1: d = rol(d + h(a, b, c) + x[idx] + 0x6ED9EBA1, s)
            elif k % 4 == 2: c = rol(c + h(d, a, b) + x[idx] + 0x6ED9EBA1, s)
            else: b = rol(b + h(c, d, a) + x[idx] + 0x6ED9EBA1, s)
        a, b, c, d = [(v + w) & 0xFFFFFFFF for v, w in ((a, aa), (b, bb), (c, cc), (d, dd))]
    return struct.pack("<4I", a, b, c, d)


def nt_hash(password: str) -> str:
    return _md4(password.encode("utf-16-le")).hex().upper()


# --- Accounts ------------------------------------------------------------------------------

def _load() -> dict:
    try:
        data = json.loads(ACCOUNTS_FILE.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: dict) -> None:
    ACCOUNTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = ACCOUNTS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1))
    os.chmod(tmp, 0o600)  # the password hashes are in it
    os.replace(tmp, ACCOUNTS_FILE)
    settings_copy.keep()


def accounts() -> Dict[str, dict]:
    return _load().get("users") or {}


def _system_names() -> set:
    """Login names the container already uses for itself (root, nobody…), never ours."""
    names = set()
    try:
        for line in PASSWD.read_text().splitlines():
            name, _, rest = line.partition(":")
            if name and "NAS Assistant" not in rest:
                names.add(name)
    except OSError:
        pass
    return names


def _login_for(user: User, taken: set) -> str:
    base = re.sub(r"[^a-z0-9._-]", "", (user.name or "").lower()).strip("._-")[:24] or f"user-{user.id[:8]}"
    if base[0].isdigit():
        base = "u" + base
    login, n = base, 2
    while login in taken:
        login, n = f"{base}{n}", n + 1
    return login


_NOT_IN_SHARE_NAMES = re.compile(r'[\\/:*?"<>|\[\];,=+%]')


def _share_name(user: User, taken: set) -> str:
    base = _NOT_IN_SHARE_NAMES.sub("", (user.display_name or user.name or "").strip())[:60].strip() or "Home"
    name, n = base, 2
    while name.casefold() in taken:
        name, n = f"{base} {n}", n + 1
    return name


PASSWORD_LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"  # no 0/o, 1/l/i: easy to type from the screen


def _password() -> str:
    return "-".join("".join(secrets.choice(PASSWORD_LETTERS) for _ in range(4)) for _ in range(3))


def new_password(user: User) -> dict:
    """A new password for this person (their first, or one that replaces the old one): shown
    once. Also switches the network drive on for them."""
    password = _password()
    with _lock:
        data = _load()
        users = data.setdefault("users", {})
        mine = users.get(user.id) or {}
        others = {uid: a for uid, a in users.items() if uid != user.id}
        login = mine.get("login") or _login_for(user, {a["login"] for a in others.values()} | _system_names())
        share = mine.get("share") or _share_name(user, {a["share"].casefold() for a in others.values()} |
                                                  {FAMILY_NAME.casefold()})
        users[user.id] = {"login": login, "share": share, "nt": nt_hash(password), "set": int(time.time())}
        _save(data)
    _apply()
    return {"login": login, "password": password}


def forget(user: User) -> None:
    """Switch the network drive off for this person: their name and password stop working."""
    with _lock:
        data = _load()
        if (data.get("users") or {}).pop(user.id, None) is None:
            return
        _save(data)
    _apply()


def check(login: str, password: str) -> Optional[Tuple[str, dict]]:
    """(user id, account) for a right name and password (WebDAV sends them in each request)."""
    wanted = nt_hash(password)
    for uid, account in accounts().items():
        if account.get("login") == login.strip().lower() and secrets.compare_digest(account.get("nt", ""), wanted):
            return uid, account
    return None


# --- Samba: configuration --------------------------------------------------------------------

def _data_root() -> Path:
    return storage.disk_roots()[0]


def _has_xattrs(folder: Path) -> bool:
    """ext4 keeps the Mac's extra file data (xattrs); exFAT and NTFS over ntfs-3g don't:
    then the Mac keeps it in ._ files, as on any USB stick."""
    probe = folder / ".nas_assistant_xattr_test"
    try:
        probe.touch()
        os.setxattr(probe, "user.nas-assistant", b"1")
        return True
    except OSError:
        return False
    finally:
        probe.unlink(missing_ok=True)


def _section(name: str, path: Path, logins: List[str], space: str, mac: str) -> List[str]:
    return [
        f"[{name}]",
        f"  path = {path}",
        f"  valid users = {' '.join(logins)}",
        "  read only = no",
        "  browseable = yes",
        f"  vfs objects = {mac} recycle",
        f"  recycle:repository = {_data_root() / '.trash' / INBOX}/%U/{space}",
        "  recycle:keeptree = yes",
        "  recycle:versions = yes",
        "  recycle:touch_mtime = yes",
        "  recycle:directory_mode = 0700",
        "  recycle:exclude = .DS_Store,._*,~$*,*.tmp,.~lock*",
        "  recycle:exclude_dir = .TemporaryItems,.Trashes,.Spotlight-V100,.fseventsd",
        "",
    ]


def _networks() -> str:
    """Who may connect: the home network, and the family's own devices on Tailscale when it is on."""
    from . import tailscale
    return LOCAL_NETWORKS + (f" {tailscale.TAILNET}" if tailscale.address() else "")


def config_text(users: Dict[str, dict], root: Path, xattrs: bool) -> str:
    """smb.conf: one share for each person's own space, one for Family (everyone who is on)."""
    mac = "catia fruit streams_xattr" if xattrs else "catia"
    lines = [
        "[global]",
        f"  server string = {NAME}",
        "  netbios name = NAS-ASSISTANT",
        "  workgroup = WORKGROUP",
        "  server role = standalone server",
        "  disable netbios = yes",
        f"  smb ports = {SMB_PORT}",
        "  server min protocol = SMB2_10",
        f"  passdb backend = smbpasswd:{WORK / 'smbpasswd'}",
        "  security = user",
        "  idmap config * : backend = tdb",
        "  idmap config * : range = 3000-7999",
        "  map to guest = never",
        "  restrict anonymous = 2",
        f"  hosts allow = {_networks()}",
        "  load printers = no",
        "  printing = bsd",
        "  printcap name = /dev/null",
        "  disable spoolss = yes",
        f"  lock directory = {RUN / 'lock'}",
        f"  cache directory = {RUN / 'cache'}",
        f"  pid directory = {RUN}",
        f"  ncalrpc dir = {RUN / 'ncalrpc'}",
        f"  state directory = {WORK / 'state'}",
        f"  private dir = {WORK / 'private'}",
        f"  binddns dir = {RUN / 'bind-dns'}",
        "  usershare path =",
        f"  log file = {RUN / 'smbd.log'}",
        "  max log size = 500",
        # Refused logins always; everything a computer asks with the add-on's "debug" log level.
        f"  log level = {'3' if os.environ.get('NAS_LOG_LEVEL') == 'debug' else '1 auth_audit:2'}",
        # Files are written as the add-on writes them (it runs as root): the page and the
        # computer then see and change the same files.
        "  force user = root",
        "  force group = root",
        "  create mask = 0664",
        "  directory mask = 0775",
        "  veto files = /.nas_trash.json/",
        "  delete veto files = yes",
        f"  ea support = {'yes' if xattrs else 'no'}",
    ]
    if xattrs:
        lines += [
            "  fruit:metadata = stream",
            "  fruit:model = MacSamba",
            "  fruit:posix_rename = yes",
            "  fruit:veto_appledouble = no",
            "  fruit:nfs_aces = no",
            "  fruit:wipe_intentionally_left_blank_rfork = yes",
            "  fruit:delete_empty_adfiles = yes",
        ]
    lines.append("")
    logins = []
    for uid, account in sorted(users.items(), key=lambda item: item[1]["share"].casefold()):
        if not storage._SAFE_ID.match(uid):
            continue
        logins.append(account["login"])
        lines += _section(account["share"], root / "users" / uid, [account["login"]], "personal", mac)
    if logins:
        lines += _section(FAMILY_NAME, root / "family", logins, "family", mac)
    return "\n".join(lines) + "\n"


def smbpasswd_text(users: Dict[str, dict]) -> str:
    lines = []
    for n, account in enumerate(sorted(users.values(), key=lambda a: a["login"])):
        lines.append(f"{account['login']}:{FIRST_UID + n}:{'X' * 32}:{account['nt']}:[U          ]:"
                     f"LCT-{int(account.get('set', 0)):08X}:")
    return "\n".join(lines) + ("\n" if lines else "")


def _write_passwd(users: Dict[str, dict]) -> None:
    """Samba wants a system account behind each login: ours, no shell, no home, no password."""
    try:
        kept = [line for line in PASSWD.read_text().splitlines() if ":NAS Assistant:" not in line]
    except OSError:
        kept = []
    ours = [f"{a['login']}:x:{FIRST_UID + n}:{FIRST_UID}:NAS Assistant:/nonexistent:/sbin/nologin"
            for n, a in enumerate(sorted(users.values(), key=lambda a: a["login"]))]
    PASSWD.write_text("\n".join(kept + ours) + "\n")


def _write_config() -> Path:
    users = accounts()
    root = _data_root()
    for folder in (WORK / "state", WORK / "private", RUN / "lock", RUN / "cache", RUN / "ncalrpc"):
        folder.mkdir(parents=True, exist_ok=True)
    for uid in users:
        if storage._SAFE_ID.match(uid):
            (root / "users" / uid).mkdir(parents=True, exist_ok=True)
    (root / "family").mkdir(parents=True, exist_ok=True)
    _write_passwd(users)
    secret = WORK / "smbpasswd"
    tmp = secret.with_suffix(".tmp")
    tmp.write_text(smbpasswd_text(users))
    os.chmod(tmp, 0o600)
    os.replace(tmp, secret)
    conf = WORK / "smb.conf"
    conf.write_text(config_text(users, root, _has_xattrs(root)))
    return conf


# --- Samba: the server -------------------------------------------------------------------------

def _port_free() -> bool:
    for family, address in ((socket.AF_INET, "0.0.0.0"), (socket.AF_INET6, "::")):
        try:
            with socket.socket(family, socket.SOCK_STREAM) as probe:
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                if family == socket.AF_INET6:
                    probe.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
                probe.bind((address, SMB_PORT))
        except OSError as err:
            if err.errno == 98:  # EADDRINUSE: someone else serves SMB here
                return False
            log.warning("Network drive: can't take port %s (%s %s): %s", SMB_PORT, address, err.errno, err)
    return True


def running() -> bool:
    return bool(_process and _process.returncode is None)


def status(user: User) -> dict:
    mine = accounts().get(user.id)
    public = os.environ.get("NAS_PUBLIC_URL", "").rstrip("/")
    return {
        "on": bool(mine),
        "login": (mine or {}).get("login", ""),
        "share": (mine or {}).get("share", ""),
        "family": FAMILY_NAME,
        "running": running(),
        "blocked": _blocked,
        "name": NAME,
        "smb": f"smb://{_lan_ip}" if _lan_ip else f"smb://{HOST}.local",
        "windows": f"\\\\{_lan_ip}" if _lan_ip else f"\\\\{HOST}.local",
        "webdav": f"{public}/dav/" if public else "",
        "tailscale": f"smb://{_tailscale()}" if _tailscale() else "",
    }


def _tailscale() -> str:
    from . import tailscale
    return tailscale.address()


def set_lan_ip(address: str) -> None:
    global _lan_ip
    _lan_ip = address


def _apply() -> None:
    """After a change of accounts: the server follows (started, reloaded or stopped)."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return  # tests and scripts: nothing runs
    loop.create_task(_follow())


async def _follow() -> None:
    if disks.state() != "mounted" or _halted:
        return
    if not accounts():
        await _stop_server()
        return
    if running():
        _write_config()
        _process.send_signal(signal.SIGHUP)  # smbd reads its config and passwords again
        return
    asyncio.get_running_loop().create_task(_serve())


async def _serve() -> None:
    """Run smbd while someone has the network drive on, and the port is ours."""
    global _process, _blocked
    if running():
        return
    while accounts() and disks.state() == "mounted" and not _halted:
        if not _port_free():
            if not _blocked:
                log.warning("Network drive waiting: another program (the Samba share add-on?) uses port %s", SMB_PORT)
            _blocked = True
            await asyncio.sleep(30)
            continue
        _blocked = False
        try:
            conf = _write_config()
            # In a session of its own: smbd and its helpers signal their whole process group
            # when they stop, and that must never reach NAS Assistant itself. Input closed: on a
            # socket smbd would serve that one connection and quit.
            _process = await asyncio.create_subprocess_exec(
                "smbd", "--foreground", "--no-process-group", "--debug-stdout", "-s", str(conf),
                stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT, start_new_session=True)
        except OSError as err:
            log.warning("Network drive not started: %s", err)
            return
        log.info("Network drive on: computers at home find \"%s\" (%d %s)", NAME, len(accounts()),
                 "person" if len(accounts()) == 1 else "people")
        await _announce()
        asyncio.get_running_loop().create_task(_check_listening())
        tail = await _relay(_process)
        await _process.wait()
        await _unannounce()
        if _halted or not accounts():
            return
        log.warning("Network drive stopped (%s): %s", _process.returncode, " | ".join(tail))
        await asyncio.sleep(10)


# What smbd says that helps when a computer can't connect (refused logins, errors), in the add-on's log.
_SMBD_NOISE = ("idmap range not specified", "Copyright Andrew Tridgell", "Profiling turned",
               "daemon 'smbd'")


async def _relay(process) -> List[str]:
    tail: List[str] = []
    while True:
        line = await process.stdout.readline()
        if not line:
            return tail
        text = line.decode(errors="replace").strip()
        if not text or any(noise in text for noise in _SMBD_NOISE):
            continue
        tail = (tail + [text])[-8:]
        log.info("Network drive: %s", text[:600])


async def _check_listening() -> None:
    """A few seconds after the start: is smbd really answering, here and at the home address?"""
    await asyncio.sleep(4)
    for address in ["127.0.0.1"] + ([_lan_ip] if _lan_ip else []):
        try:
            _, writer = await asyncio.wait_for(asyncio.open_connection(address, SMB_PORT), 5)
            writer.close()
            log.info("Network drive answering at %s:%s", address, SMB_PORT)
        except (OSError, asyncio.TimeoutError) as err:
            log.warning("Network drive not answering at %s:%s: %s", address, SMB_PORT, err or type(err).__name__)


async def _stop_server() -> None:
    if running():
        _process.terminate()
        try:
            await asyncio.wait_for(_process.wait(), 10)
        except asyncio.TimeoutError:
            _process.kill()
            await _process.wait()


async def start() -> None:
    """At startup: serve if anyone has it on; move what was deleted from computers meanwhile."""
    if disks.state() != "mounted":
        return
    collect()
    asyncio.get_running_loop().create_task(_collect_forever())
    if accounts():
        await _serve()


async def halt() -> None:
    """Let go of the NAS disk (to eject it): open files would keep it busy."""
    global _halted
    _halted = True
    await _stop_server()


def resume() -> None:
    global _halted
    if _halted:
        _halted = False
        asyncio.get_running_loop().create_task(_serve())


def stop() -> None:
    if running():
        _process.terminate()


# --- Bonjour: the Finder lists it under Network -------------------------------------------------

async def _announce() -> None:
    global _bonjour
    if not _lan_ip or _bonjour:
        return
    try:
        from zeroconf import IPVersion
        from zeroconf.asyncio import AsyncServiceInfo, AsyncZeroconf
        zc = AsyncZeroconf(interfaces=[_lan_ip], ip_version=IPVersion.V4Only)
        address = [socket.inet_aton(_lan_ip)]
        services = [
            AsyncServiceInfo("_smb._tcp.local.", f"{NAME}._smb._tcp.local.", addresses=address,
                             port=SMB_PORT, server=f"{HOST}.local."),
            AsyncServiceInfo("_device-info._tcp.local.", f"{NAME}._device-info._tcp.local.",
                             addresses=address, port=0, properties={"model": "Xserve"}, server=f"{HOST}.local."),
        ]
        for info in services:
            await zc.async_register_service(info, allow_name_change=True)
        _bonjour = (zc, services)
    except Exception as err:  # without Bonjour it still works, by address
        log.info("Network drive not announced on the network: %s", err)


async def _unannounce() -> None:
    global _bonjour
    if not _bonjour:
        return
    zc, services = _bonjour
    _bonjour = None
    try:
        for info in services:
            await zc.async_unregister_service(info)
        await zc.async_close()
    except Exception:
        pass


# --- Deleted from a computer: into Recently deleted ----------------------------------------------

_COPY_OF = re.compile(r"^Copy #\d+ of (.+)$")


def _newest(path: Path) -> float:
    newest = path.lstat().st_mtime
    if path.is_dir():
        for sub in path.rglob("*"):
            try:
                newest = max(newest, sub.lstat().st_mtime)
            except OSError:
                pass
    return newest


def _deleted_items(inbox: Path, live: Path) -> List[str]:
    """What was deleted, from what Samba kept: a folder deleted whole comes back as one item
    (the highest folder that is gone from the space), single files as themselves."""
    found = set()
    for path in sorted(inbox.rglob("*")):
        if path.is_dir() and any(path.iterdir()):
            continue  # its files speak for it
        parts = path.relative_to(inbox).parts
        for depth in range(1, len(parts) + 1):
            if depth == len(parts) or not (live / Path(*parts[:depth])).exists():
                found.add(str(Path(*parts[:depth])))
                break
    # A folder and something inside it: the folder is enough.
    return sorted(p for p in found if not any(p.startswith(other + "/") for other in found if other != p))


def collect() -> int:
    """Move what computers deleted into each person's Recently deleted. Returns how many items."""
    if disks.state() != "mounted":
        return 0
    root = _data_root()
    base = root / ".trash" / INBOX
    if not base.is_dir():
        return 0
    by_login = {a["login"]: uid for uid, a in accounts().items()}
    moved = 0
    for login_dir in base.iterdir():
        uid = by_login.get(login_dir.name)
        if not uid or not storage._SAFE_ID.match(uid):
            continue
        for space in storage.SPACES:
            inbox = login_dir / space
            if not inbox.is_dir():
                continue
            live = root / ("users/" + uid if space == "personal" else "family")
            for rel in _deleted_items(inbox, live):
                src = inbox / rel
                try:
                    if time.time() - _newest(src) < QUIET_SECONDS:
                        continue  # still being deleted
                    name = _COPY_OF.sub(r"\1", src.name)
                    slot = root / ".trash" / uid / str(time.time_ns())
                    slot.mkdir(parents=True)
                    os.rename(src, slot / name)
                    (slot / storage.TRASH_INFO).write_text(json.dumps({
                        "name": name, "space": space,
                        "path": str(Path(rel).parent / name) if "/" in rel else name,
                        "deleted": int(time.time()), "from": "network",
                    }))
                    moved += 1
                except OSError as err:
                    log.warning("Deleted from a computer, %s: %s", rel, err)
            _prune(inbox)
    return moved


def _prune(folder: Path) -> None:
    """Empty folders left behind in the inbox go."""
    for sub in sorted((p for p in folder.rglob("*") if p.is_dir()), key=lambda p: -len(p.parts)):
        try:
            sub.rmdir()
        except OSError:
            pass


async def _collect_forever() -> None:
    while True:
        await asyncio.sleep(COLLECT_SECONDS)
        try:
            await asyncio.get_running_loop().run_in_executor(None, collect)
        except Exception as err:
            log.warning("Deleted from a computer: %s", err)
