"""Watch on the TV: play photos and videos on a TV, through Home Assistant.

Home Assistant already knows the TVs and speakers of the house (Chromecast, Google TV,
Samsung, LG, Apple TV…) as media_player entities. NAS Assistant asks it to play a link;
the TV then fetches the file straight from the add-on on the home network.

Each link is a random secret that works for a few hours and only from the home network:
requests coming through a tunnel (Cloudflare) are refused, so a link can't leak outside.
Photos are sent as JPEG (TVs don't read HEIC), videos as they are, except the ones filmed
with the phone upright: the picture is stored on its side with a note to turn it, which
Chromecast ignores, so the TV gets an upright copy (made once, then kept).
"""

import asyncio
import ipaddress
import json
import logging
import mimetypes
import os
import re
import secrets
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import aiohttp
from fastapi import HTTPException, Request
from PIL import Image, ImageOps

from . import auth, media
from .kinds import media_kind

log = logging.getLogger("uvicorn.error")

LINK_SECONDS = 4 * 3600
PHOTO_SECONDS = 7  # each photo of a slideshow
_links: Dict[str, tuple] = {}  # token -> (file, expires)
_shows: Dict[str, asyncio.Task] = {}  # entity_id -> running slideshow
SUPERVISOR = "http://supervisor/core/api"


async def _ha(method: str, path: str, body: Optional[dict] = None):
    token = os.environ.get("SUPERVISOR_TOKEN")
    if not token:
        raise HTTPException(503, "Home Assistant is not reachable")
    try:
        async with aiohttp.ClientSession(headers={"Authorization": f"Bearer {token}"},
                                         timeout=aiohttp.ClientTimeout(total=20)) as session:
            async with session.request(method, SUPERVISOR + path, json=body) as resp:
                if resp.status >= 300:
                    why = (await resp.text())[:200].strip()
                    log.warning("Home Assistant %s %s: %s %s", method, path, resp.status, why)
                    raise HTTPException(502, "Home Assistant refused the request")
                return await resp.json(content_type=None)
    except (aiohttp.ClientError, asyncio.TimeoutError):
        raise HTTPException(503, "Home Assistant is not reachable")


PLAY_MEDIA = 512  # MediaPlayerEntityFeature.PLAY_MEDIA

# The same TV is often known to Home Assistant two or three times, once per integration
# ("TV salotto", "TV salotto 2"…). Only some of them can play a link:
PLAYS_LINKS = {"cast": (0, "Google Cast"), "dlna_dmr": (1, "DLNA"), "apple_tv": (2, "AirPlay")}
# …while these say they play media but only change channels and open apps: sent a photo,
# Samsung and LG do nothing at all, the others answer with an error.
REMOTE_ONLY = {"samsungtv", "webostv", "lg_netcast", "androidtv_remote", "androidtv", "braviatv",
               "philips_js", "vizio", "panasonic_viera", "samsungtv_smart", "samsungtv_tizen"}
AUDIO_ONLY = {"music_assistant", "mass", "sonos", "squeezebox", "linkplay", "bluesound", "snapcast", "spotify"}


def _base_name(name: str) -> str:
    """"TV camera padronale 2" -> "tv camera padronale"."""
    return re.sub(r"[\s_-]*\d+$", "", name.strip().casefold()) or name.strip().casefold()


async def _registry() -> Dict[str, dict]:
    """Which integration each entity comes from, and of which device (empty if unknown)."""
    try:
        entries = await auth._ws_call(auth.SUPERVISOR_WS_URL, auth.SUPERVISOR_TOKEN,
                                      {"type": "config/entity_registry/list"}) or []
        return {e["entity_id"]: e for e in entries if isinstance(e, dict) and "entity_id" in e}
    except Exception as err:  # an older Home Assistant, or too big an answer: the plain list
        log.info("Entity registry not readable: %s", err)
        return {}


async def players() -> List[dict]:
    """The players of the house that can show a picture: they accept a link to play, and are
    not speakers (Music Assistant players are audio only). Each TV once: the entity of the
    integration that really plays a link on it, never the remote-control ones."""
    states = await _ha("GET", "/states")
    registry = await _registry()
    found = []
    for item in states:
        entity_id = item.get("entity_id", "")
        attrs = item.get("attributes") or {}
        entry = registry.get(entity_id) or {}
        platform = entry.get("platform", "")
        waking = item.get("state") == "unknown" and platform in PLAYS_LINKS  # Cast, before its first news
        if (not entity_id.startswith("media_player.") or item.get("state") == "unavailable"
                or (item.get("state") == "unknown" and not waking)
                or not int(attrs.get("supported_features") or 0) & PLAY_MEDIA
                or attrs.get("device_class") == "speaker" or "mass_player_type" in attrs
                or platform in REMOTE_ONLY or platform in AUDIO_ONLY
                or entry.get("hidden_by") or entry.get("disabled_by")):
            continue
        rank, label = PLAYS_LINKS.get(platform, (3, platform))  # another integration: its name shows
        found.append({"id": entity_id, "name": attrs.get("friendly_name") or entity_id,
                      "state": item.get("state"), "playing": entity_id in _shows, "detail": label,
                      "_rank": rank, "_device": entry.get("device_id") or entity_id})
    # One TV seen by Cast and by DLNA is still one TV: the better of the two.
    best: Dict[str, dict] = {}
    for player in sorted(found, key=lambda p: p["_rank"]):
        best.setdefault(player["_device"], player)
    found = list(best.values())
    # …also when Home Assistant made two devices of it: "TV camera padronale" (Google Cast) and
    # "TV camera padronale 2" (another integration) are one TV. Two players of the same rank
    # ("TV 1" and "TV 2", both Cast) are two TVs: both stay.
    by_name: Dict[str, int] = {}
    for player in found:
        key = _base_name(player["name"])
        by_name[key] = min(by_name.get(key, 9), player["_rank"])
    found = [p for p in found if not registry or p["_rank"] == by_name[_base_name(p["name"])]]
    # Two players still sharing a name: tell them apart.
    names = [p["name"] for p in found]
    for player in found:
        if names.count(player["name"]) > 1 and not player["detail"]:
            player["detail"] = player["id"].split(".", 1)[1]
        del player["_rank"], player["_device"]
    return sorted(found, key=lambda p: (p["state"] == "off", p["name"].lower()))


def link(base_url: str, src: Path) -> str:
    """A secret, temporary link to one file, for the TV."""
    now = time.time()
    for token in [t for t, (_, expires) in _links.items() if expires < now]:
        del _links[token]
    token = secrets.token_urlsafe(18)
    _links[token] = (src, now + LINK_SECONDS)
    name = "photo.jpg" if media_kind(src.name) == "image" else src.name
    return f"{base_url}/tv/{token}/{name}"


def from_home(request: Request) -> bool:
    """True for a device of the home network talking to the add-on directly (not through a tunnel)."""
    if any(h in request.headers for h in ("cf-connecting-ip", "x-forwarded-for", "cf-ray")):
        return False
    try:
        return ipaddress.ip_address(request.client.host).is_private
    except (AttributeError, ValueError):
        return False


def target(token: str) -> Path:
    entry = _links.get(token)
    if not entry or entry[1] < time.time() or not entry[0].is_file():
        raise HTTPException(404, "Not found")
    return entry[0]


def tv_photo(src: Path) -> Path:
    """The photo as a Full HD JPEG, upright: what every TV can show. Cached."""
    out = media.thumb_path(src, "l").with_suffix(".tv.jpg")
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        img = ImageOps.exif_transpose(Image.open(src))
        img.thumbnail((1920, 1920))
        partial = out.with_suffix(f".{os.getpid()}.part")
        img.convert("RGB").save(partial, "JPEG", quality=88)
        os.replace(partial, out)
    except (OSError, SyntaxError):
        raise HTTPException(415, "Can't read the photo")
    return out


def _content_type(src: Path) -> str:
    if media_kind(src.name) == "image":
        return "image/jpeg"
    if src.suffix.lower() in (".mov", ".m4v"):
        return "video/mp4"  # QuickTime from an iPhone: TVs play it when told it's MP4
    return mimetypes.guess_type(src.name)[0] or "video/mp4"


# --- Videos filmed upright -------------------------------------------------------

_turns: Dict[tuple, int] = {}
_upright_lock = asyncio.Lock()


def rotation(src: Path) -> int:
    """How far a video is turned by its metadata: 90 or 270 for an iPhone held upright."""
    try:
        stat = src.stat()
    except OSError:
        return 0
    key = (str(src), stat.st_mtime_ns, stat.st_size)
    if key not in _turns:
        turn = 0
        try:
            out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                  "stream_side_data=rotation:stream_tags=rotate", "-of", "json", str(src)],
                                 capture_output=True, text=True, timeout=20).stdout
            stream = (json.loads(out or "{}").get("streams") or [{}])[0]
            sides = [s["rotation"] for s in stream.get("side_data_list") or [] if "rotation" in s]
            turn = int(float(sides[0] if sides else (stream.get("tags") or {}).get("rotate", 0))) % 360
        except (OSError, subprocess.SubprocessError, ValueError, TypeError, IndexError):
            pass
        _turns[key] = turn
    return _turns[key]


def _upright_path(src: Path) -> Path:
    return media.thumb_path(src, "l").with_suffix(".tv.mp4")


def _transcode(src: Path, out: Path) -> None:
    """The video with the turn applied to the picture itself (ffmpeg turns it while decoding),
    Full HD at most, H.264 and AAC: what every TV plays. Slow: run it in a worker thread."""
    out.parent.mkdir(parents=True, exist_ok=True)
    partial = out.with_suffix(f".{os.getpid()}.part.mp4")
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-map", "0:v:0", "-map", "0:a:0?",
                        "-vf", "scale='min(1920,iw)':'min(1920,ih)':force_original_aspect_ratio=decrease:"
                               "force_divisible_by=2,format=yuv420p",  # smaller only, never bigger
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(partial)],
                       check=True, capture_output=True, timeout=3600)
        os.replace(partial, out)
    finally:
        partial.unlink(missing_ok=True)


def _poster(src: Path) -> Path:
    """The first frame of a video, upright, to show on the TV while the upright copy is made."""
    out = media.thumb_path(src, "l")
    return media.make_thumbnail(src, "l", out)


async def _tv_file(src: Path) -> Tuple[Path, bool]:
    """What the TV gets for a file: the file itself, or the upright copy of a turned video.
    The second value is False while that copy is still to be made."""
    if media_kind(src.name) != "video" or not await asyncio.to_thread(rotation, src):
        return src, True
    out = _upright_path(src)
    return out, out.exists()


async def _show(entity_id: str, base_url: str, src: Path, poster_first: bool = True) -> None:
    """Put one file on the TV; a turned video first as its upright still, then upright."""
    target, ready = await _tv_file(src)
    if not ready:
        if poster_first:
            poster = await asyncio.to_thread(_poster, src)
            await _play(entity_id, link(base_url, poster), poster)
        try:
            async with _upright_lock:  # one at a time: the machine has other work too
                if not target.exists():
                    await asyncio.to_thread(_transcode, src, target)
        except (OSError, subprocess.SubprocessError) as err:
            log.warning("Upright copy of %s: %s", src.name, err)
            target = src  # sideways is better than nothing
    await _play(entity_id, link(base_url, target), target)


async def _play(entity_id: str, url: str, src: Path) -> None:
    await _ha("POST", "/services/media_player/play_media", {
        "entity_id": entity_id,
        "media_content_id": url,
        "media_content_type": _content_type(src),
        "extra": {"title": src.name},
    })


async def play(entity_id: str, base_url: str, files: List[Path], seconds: int = PHOTO_SECONDS) -> None:
    """Play one file, or a slideshow of many (photos for a few seconds, videos to the end)."""
    await stop(entity_id, quiet=True)
    if not files:
        raise HTTPException(400, "Nothing to show")
    target, ready = await _tv_file(files[0])
    if ready:
        await _play(entity_id, link(base_url, target), target)  # errors reach the page
    else:  # a video filmed upright, not turned yet: its still at once, the video when ready
        poster = await asyncio.to_thread(_poster, files[0])
        await _play(entity_id, link(base_url, poster), poster)
    if len(files) > 1 or not ready:
        _shows[entity_id] = asyncio.get_running_loop().create_task(
            _slideshow(entity_id, base_url, files, seconds, played_first=ready))


async def _wait_video(entity_id: str) -> None:
    """Until the TV has finished the video (or after 3 hours at most)."""
    started = False
    for _ in range(3 * 3600 // 2):
        await asyncio.sleep(2)
        try:
            state = (await _ha("GET", f"/states/{entity_id}")).get("state")
        except HTTPException:
            continue
        if state in ("playing", "buffering", "paused"):
            started = True
        elif started or state in ("off", "unavailable"):
            return


async def _slideshow(entity_id: str, base_url: str, files: List[Path], seconds: int,
                     played_first: bool = True) -> None:
    try:
        for index, src in enumerate(files):
            if index or not played_first:
                await _show(entity_id, base_url, src, poster_first=bool(index))
            if len(files) == 1:
                break  # one video, now playing upright
            if media_kind(src.name) == "video":
                await _wait_video(entity_id)
            else:
                await asyncio.sleep(seconds)
    except asyncio.CancelledError:
        raise
    except Exception as err:  # the TV went away: stop quietly
        log.info("Slideshow on %s stopped: %s", entity_id, err)
    finally:
        if _shows.get(entity_id) is asyncio.current_task():
            del _shows[entity_id]


async def stop(entity_id: str, quiet: bool = False) -> None:
    task = _shows.pop(entity_id, None)
    if task:
        task.cancel()
    if not quiet:
        try:
            await _ha("POST", "/services/media_player/media_stop", {"entity_id": entity_id})
        except HTTPException:
            pass
