"""Tailscale, if the family wants it: a private, encrypted road from their phones and computers
to home, instead of the open internet through Cloudflare. Nothing is sent through a tunnel
anyone else can open, and big files have no 100 MB limit.

Never required. NAS Assistant recommends it to administrators and, on a yes, installs the
Tailscale add-on (Home Assistant Community Add-ons) and starts it, as it does with Immich. The
one step left to them is signing in, on the add-on's page in Home Assistant; then they install
the Tailscale app on their phone or computer with the same account.

Tailscale's own network interface (tailscale0) appears on the host: NAS Assistant, on the host
network, sees its address (100.x.y.z) and gives it out: the network drive from outside
(smb://100.x.y.z), full speed, no limit.
"""

import asyncio
import fcntl
import json
import logging
import os
import socket
import struct
from pathlib import Path
from typing import Optional

from fastapi import HTTPException

log = logging.getLogger("uvicorn.error")

SLUG = "a0d7b954_tailscale"
REPOSITORY = "https://github.com/hassio-addons/repository"
INTERFACE = "tailscale0"
TAILNET = "100.64.0.0/10"
STATE_FILE = Path(os.environ.get("NAS_TAILSCALE_FILE", "/data/tailscale.json"))
_installing: Optional[asyncio.Task] = None
_error = ""
_last_address: Optional[str] = None


def address() -> str:
    """This machine's Tailscale address, once Tailscale is running and signed in; "" otherwise."""
    forced = os.environ.get("NAS_TAILSCALE_ADDRESS")
    if forced is not None:
        return forced
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            packed = fcntl.ioctl(s.fileno(), 0x8915, struct.pack("256s", INTERFACE.encode()))  # SIOCGIFADDR
            return socket.inet_ntoa(packed[20:24])
    except OSError:
        return ""


def _load() -> dict:
    try:
        return json.loads(STATE_FILE.read_text())
    except (OSError, ValueError):
        return {}


def dismiss() -> None:
    """"Not now": the recommendation leaves the Home page (Tailscale stays on the Computer page)."""
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps({**_load(), "dismissed": True}))


async def status(admin: bool) -> dict:
    ip = address()
    result = {"address": ip, "on": bool(ip)}
    if not admin:
        return result
    from . import immich
    installed, state = False, ""
    try:
        info = await immich._sv("GET", f"/addons/{SLUG}/info", timeout=15) or {}
        installed, state = bool(info.get("version")), info.get("state", "")
    except immich.SetupError:
        pass
    return {**result, "installed": installed, "state": state, "installing": bool(_installing and not _installing.done()),
            "error": _error, "dismissed": bool(_load().get("dismissed")), "panel": f"/hassio/ingress/{SLUG}"}


async def install() -> None:
    """Install the Tailscale add-on and start it (in the background: it takes a minute or two)."""
    global _installing, _error
    if _installing and not _installing.done():
        return
    _error = ""
    _installing = asyncio.get_running_loop().create_task(_install())


async def _install() -> None:
    global _error
    from . import immich
    try:
        try:
            store = await immich._sv("GET", f"/store/addons/{SLUG}") or {}
        except immich.SetupError:
            # The community add-ons are in every Home Assistant, unless someone took them out.
            await immich._sv("POST", "/store/repositories", {"repository": REPOSITORY}, timeout=300)
            store = await immich._sv("GET", f"/store/addons/{SLUG}") or {}
        if not store.get("installed"):
            log.info("Tailscale: installing the add-on")
            await immich._install(SLUG)
        await immich._sv("POST", f"/addons/{SLUG}/options", {"boot": "auto"})
        info = await immich._sv("GET", f"/addons/{SLUG}/info") or {}
        if info.get("state") != "started":
            await immich._sv("POST", f"/addons/{SLUG}/start", timeout=300)
        log.info("Tailscale: add-on started, waiting for the sign-in")
    except immich.SetupError as err:
        _error = str(err)
        log.warning("Tailscale not installed: %s", err)


async def watch() -> None:
    """When Tailscale comes up (or goes away), the network drive lets its devices in (or not)."""
    global _last_address
    from . import shares
    while True:
        now = address()
        if now != _last_address:
            if _last_address is not None:
                log.info("Tailscale address: %s", now or "none")
            _last_address = now
            try:
                if shares.running():
                    await asyncio.get_running_loop().run_in_executor(None, shares._apply)
            except Exception as err:  # noqa: BLE001
                log.info("Network drive not updated for Tailscale: %s", err)
        await asyncio.sleep(60)


def check_admin(user) -> None:
    if not user.is_admin:
        raise HTTPException(403, "Administrators only")
