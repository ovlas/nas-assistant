"""Memories, like the iPhone's: the photos of this day in the years before ("1 year ago"), and
a little film of them, with slow zooms, soft crossfades and music, to watch on the phone, on
the TV, or to keep and share.

A memory is found, not stored: the photos of a space taken within a few days of today's date,
one memory per year. If there are none around today, the same month in earlier years.
The film is made once (in the background, a minute or two) and kept with the thumbnails.
"""

import hashlib
import json
import logging
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import HTTPException
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from . import media
from .auth import User

log = logging.getLogger("uvicorn.error")

DAYS_AROUND = 3          # "on this day": a few days either side
MAX_ITEMS = 60           # shown in a memory
FILM_PHOTOS = 24         # at most, in a film
MIN_PHOTOS = 3
W, H, FPS = 1920, 1080, 25
SECONDS = 3.6            # each photo
FADE = 0.9               # crossfade between two photos
BIG = (2880, 1620)       # photos are prepared bigger than the film, so the zoom stays smooth
MUSIC = Path(__file__).parent / "assets" / "calma.m4a"
FONTS = ["/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
         "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"]

_jobs: Dict[str, dict] = {}   # film key -> {"state", "percent", "error"}
_lock = threading.Lock()      # one film at a time: the server is small


# --- Finding them ----------------------------------------------------------------------------

def _day_distance(a: date, b: date) -> int:
    """Days between two dates' month/day, across the year's end too (Dec 30 ~ Jan 2)."""
    da = a.replace(year=2000) if not (a.month == 2 and a.day == 29) else date(2000, 2, 29)
    db = b.replace(year=2000) if not (b.month == 2 and b.day == 29) else date(2000, 2, 29)
    d = abs((da - db).days)
    return min(d, 366 - d)


def find(user: User, space: str, today: Optional[date] = None) -> List[dict]:
    today = today or date.today()
    items = [i for i in media.gallery(user, space) if i.get("taken")]
    by_year: Dict[int, List[dict]] = {}
    for item in items:
        taken = datetime.fromtimestamp(item["taken"]).date()
        ago = round((today - taken).days / 365.25)  # Dec 31, three years ago, is "3 years ago" on Jan 2
        if ago >= 1 and _day_distance(taken, today) <= DAYS_AROUND:
            by_year.setdefault(today.year - ago, []).append(item)
    kind = "day"
    if not by_year:  # nothing around today: this month, years ago
        kind = "month"
        for item in items:
            taken = datetime.fromtimestamp(item["taken"]).date()
            if taken.year < today.year and taken.month == today.month:
                by_year.setdefault(taken.year, []).append(item)
    memories = []
    for year in sorted(by_year, reverse=True):
        chosen = sorted(by_year[year], key=lambda i: i["taken"])
        images = [i for i in chosen if i["kind"] == "image"]
        if not images:
            continue
        shown = _spread(chosen, MAX_ITEMS)
        cover = images[len(images) // 2]
        memories.append({"id": f"{kind}-{year}-{today.month:02d}-{today.day:02d}" if kind == "day" else f"month-{year}-{today.month:02d}",
                         "kind": kind, "year": year, "years_ago": today.year - year,
                         "date": int(datetime(year, today.month, min(today.day, 28) if kind == "month" else today.day).timestamp())
                         if not (today.month == 2 and today.day == 29) else chosen[0]["taken"],
                         "count": len(chosen), "images": len(images), "cover": cover, "items": shown})
    return memories


def _spread(items: List[dict], n: int) -> List[dict]:
    """n of the items, spread evenly over the day (the first and the last kept)."""
    if len(items) <= n:
        return items
    step = (len(items) - 1) / (n - 1)
    return [items[round(k * step)] for k in range(n)]


def get(user: User, space: str, memory_id: str) -> dict:
    for memory in find(user, space):
        if memory["id"] == memory_id:
            return memory
    raise HTTPException(404, "Memory not found")


# --- The film --------------------------------------------------------------------------------

def _film_dir(user: User) -> Path:
    path = media._meta_dir() / "memories" / user.id
    path.mkdir(parents=True, exist_ok=True)
    return path


STYLES = ("classic", "rhythm")
MUSIC_DEFAULT = {"classic": "builtin:calma", "rhythm": "builtin:allegra"}
RHYTHM_ITEMS = 32        # at most, in a film cut on the beat
VIDEO_BEATS = 2          # a video clip lasts twice a photo
RHYTHM_MIN = 12.0        # seconds: a film on the beat is never shorter (title card aside)


def _choices_file(user: User) -> Path:
    return _film_dir(user) / "choices.json"


def _choices(user: User) -> dict:
    try:
        return json.loads(_choices_file(user).read_text())
    except (OSError, ValueError):
        return {}


def choice(user: User, space: str, memory: dict) -> dict:
    """The film's style and music last chosen for this memory (the classic one at first)."""
    return _choices(user).get(f"{space}-{memory['id']}") or {"style": "classic", "music": MUSIC_DEFAULT["classic"]}


def _key(user: User, space: str, memory: dict, style: str, music_choice: str) -> str:
    """The same photos, style and music make the same film: anything new makes a new one."""
    text = f"{space}|{style}|{music_choice}|" + "|".join(f"{i['path']}:{i['v']}" for i in memory["items"])
    h = hashlib.sha256(text.encode()).hexdigest()[:12]
    return f"{space}-{memory['id']}-{h}"


def film_path(user: User, space: str, memory: dict, style: str = "", music_choice: str = "") -> Path:
    if not style:
        chosen = choice(user, space, memory)
        style, music_choice = chosen["style"], chosen["music"]
    return _film_dir(user) / f"{_key(user, space, memory, style, music_choice)}.mp4"


def status(user: User, space: str, memory: dict) -> dict:
    chosen = choice(user, space, memory)
    out = film_path(user, space, memory)
    base = {"style": chosen["style"], "music": chosen["music"], "own_music": chosen["music"].startswith("mine:")}
    if out.exists():
        return {**base, "state": "ready", "percent": 100, "size": out.stat().st_size}
    job = _jobs.get(f"{user.id}/{out.name}")
    if job:
        return {**base, **job}
    return {**base, "state": "none", "percent": 0, "can": memory["images"] >= MIN_PHOTOS}


def start(user: User, space: str, memory: dict, title: str, subtitle: str, style: str = "classic",
          music_choice: str = "") -> dict:
    from . import music, storage
    if style not in STYLES:
        raise HTTPException(400, "Unknown style")
    if memory["images"] < MIN_PHOTOS:
        raise HTTPException(400, "A film needs at least 3 photos")
    music_choice = music_choice or MUSIC_DEFAULT[style]
    track = music.resolve(user, music_choice)  # refuses a song that isn't yours, or isn't a song
    choices = _choices(user)
    choices[f"{space}-{memory['id']}"] = {"style": style, "music": music_choice}
    _choices_file(user).write_text(json.dumps(choices))
    out = film_path(user, space, memory, style, music_choice)
    job_key = f"{user.id}/{out.name}"
    if out.exists() or (_jobs.get(job_key) or {}).get("state") == "making":
        return status(user, space, memory)
    if style == "classic":
        chosen = _spread([i for i in memory["items"] if i["kind"] == "image"], FILM_PHOTOS)
    else:
        chosen = _spread(memory["items"], RHYTHM_ITEMS)
    items = [(storage.resolve(user, space, i["path"]), i["kind"]) for i in chosen]
    _jobs[job_key] = {"state": "making", "percent": 0}
    threading.Thread(target=_make, args=(job_key, items, out, title[:60], subtitle[:80], style, track),
                     daemon=True).start()
    return status(user, space, memory)


def _make(job_key: str, items: List[tuple], out: Path, title: str, subtitle: str, style: str = "classic",
          track: Optional[dict] = None) -> None:
    job = _jobs[job_key]
    track = track or {"path": MUSIC, "bpm": 72, "first": 0.0}
    with _lock:
        work = Path(tempfile.mkdtemp(prefix="memory-", dir=str(out.parent)))
        try:
            if style == "rhythm":
                clips = _rhythm(job, items, work, title, subtitle, track)
                _join(clips, work, out, track["path"], length=None)
            else:
                frames = []
                photos = [src for src, kind in items if kind == "image"]
                for n, src in enumerate(photos):
                    frame = work / f"p{n:03d}.jpg"
                    try:
                        _prepare(src, frame, title if n == 0 else "", subtitle if n == 0 else "")
                        frames.append(frame)
                    except (OSError, SyntaxError, ValueError) as err:
                        log.info("Memory film: skipping %s: %s", src.name, err)
                    job["percent"] = int(15 * (n + 1) / len(photos))
                if len(frames) < MIN_PHOTOS:
                    raise RuntimeError("Not enough readable photos")
                clips = []
                for n, frame in enumerate(frames):
                    clip = work / f"c{n:03d}.mp4"
                    nxt = frames[n + 1] if n + 1 < len(frames) else None
                    _clip(frame, nxt, n, len(frames), clip)
                    clips.append(clip)
                    job["percent"] = 15 + int(80 * (n + 1) / len(frames))
                _join(clips, work, out, track["path"], length=SECONDS * len(clips) + FADE)
            job.update(state="ready", percent=100)
            log.info("Memory film made: %s (%s, %d items)", out.name, style, len(items))
        except Exception as err:  # noqa: BLE001 - the page says it didn't work, and it can be tried again
            log.warning("Memory film not made: %s", err)
            job.update(state="failed", error=str(err)[:200])
        finally:
            shutil.rmtree(work, ignore_errors=True)


# --- Cut on the beat ---------------------------------------------------------------------------
#
# Like the reels of Instagram or TikTok: the title on the first photo until the fourth beat, then
# one picture every beat or two (a second, more or less) with a quick push in, videos a little
# longer (their middle, with the music over them), every cut exactly on a beat of the music.

def _rhythm(job: dict, items: List[tuple], work: Path, title: str, subtitle: str, track: dict) -> List[Path]:
    beat = 60.0 / max(40.0, float(track["bpm"]))
    photos = [src for src, kind in items if kind == "image"]
    if not photos:
        raise RuntimeError("Not enough readable photos")
    # Beats per photo: about a second each; a short memory holds each photo longer (up to about
    # 2.5 s), so that the film lasts at least RHYTHM_MIN seconds.
    weight = sum(VIDEO_BEATS if kind == "video" else 1 for _, kind in items)
    unit = max(1, round(1.1 / beat))
    unit = max(unit, min(max(1, round(2.5 / beat)), math.ceil(RHYTHM_MIN / (weight * beat))))
    first = float(track.get("first") or 0.0)
    # The title card: the first photo, until the fourth beat after the song's first.
    bounds = [0.0, first + 4 * beat]
    plan = [("title", photos[0])]
    for src, kind in items:
        plan.append((kind, src))
        bounds.append(bounds[-1] + unit * beat * (VIDEO_BEATS if kind == "video" else 1))
    clips = []
    for n, (kind, src) in enumerate(plan):
        frames = int(round(bounds[n + 1] * FPS)) - int(round(bounds[n] * FPS))
        clip = work / f"r{n:03d}.mp4"
        last = n == len(plan) - 1
        try:
            if kind == "video":
                _video_clip(src, frames, clip, last)
            else:
                frame = work / f"r{n:03d}.jpg"
                _prepare(src, frame, title if kind == "title" else "", subtitle if kind == "title" else "")
                _punch(frame, frames, n, clip, last, slow=kind == "title")
        except Exception as err:  # noqa: BLE001 - an unreadable picture: a short black beat instead
            log.info("Memory film: %s left out: %s", src.name, err)
            _black(frames, clip)
        clips.append(clip)
        job["percent"] = int(95 * (n + 1) / len(plan))
    return clips


def _encode(inputs: List[str], graph: str, frames: int, out: Path) -> None:
    cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", *inputs, "-filter_complex", graph, "-map", "[v]",
           "-frames:v", str(frames), "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-r", str(FPS),
           "-pix_fmt", "yuv420p", str(out)]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg: {result.stderr.strip()[-300:]}")


def _punch(frame: Path, frames: int, index: int, out: Path, last: bool, slow: bool = False) -> None:
    """A photo for a beat or two: a quick push in (slower on the title)."""
    amount = 0.05 if slow else 0.08
    t = f"(on/{max(1, frames)})"
    x = "(iw-iw/zoom)/2" if index % 3 == 0 else ("(iw-iw/zoom)*0.35" if index % 3 == 1 else "(iw-iw/zoom)*0.65")
    graph = (f"[0:v]scale={BIG[0]}:{BIG[1]},zoompan=z='1+{amount}*{t}':x='{x}':y='(ih-ih/zoom)/2':d=1:s={W}x{H}:fps={FPS},"
             f"format=yuv420p" + (f",fade=t=out:st={max(0.0, frames / FPS - 0.8):.2f}:d=0.8" if last else "")
             + ("" if index else ",fade=t=in:st=0:d=0.5") + "[v]")
    _encode(["-loop", "1", "-framerate", str(FPS), "-t", f"{frames / FPS + 0.5:.2f}", "-i", str(frame)], graph, frames, out)


def _video_clip(src: Path, frames: int, out: Path, last: bool) -> None:
    """A video's middle for the clip's length, filling the picture (upright ones on a blurred copy)."""
    length = frames / FPS
    try:
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)],
                               capture_output=True, text=True, timeout=30).stdout.strip()
        duration = float(probe or 0)
    except (OSError, ValueError, subprocess.SubprocessError):
        duration = 0.0
    start = max(0.0, duration / 2 - length / 2)
    graph = (f"[0:v]split=2[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=24:2,"
             f"eq=brightness=-0.06[bg];[b]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];"
             f"[bg][fg]overlay=(W-w)/2:(H-h)/2,fps={FPS},setsar=1,format=yuv420p"
             + (f",fade=t=out:st={max(0.0, length - 0.8):.2f}:d=0.8" if last else "") + "[v]")
    _encode(["-ss", f"{start:.2f}", "-t", f"{length + 1:.2f}", "-i", str(src)], graph, frames, out)


def _black(frames: int, out: Path) -> None:
    _encode(["-f", "lavfi", "-i", f"color=c=black:s={W}x{H}:r={FPS}"], "[0:v]format=yuv420p[v]", frames, out)


def _font(size: int):
    for path in FONTS:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _prepare(src: Path, out: Path, title: str, subtitle: str) -> None:
    """One photo as a film frame: filling the picture; an upright photo stands on a soft,
    blurred copy of itself, as on the iPhone. The first one carries the title."""
    img = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    img.draft("RGB", (BIG[0], BIG[1]))
    ratio = img.width / img.height
    if ratio >= 1.25:
        frame = ImageOps.fit(img, BIG, Image.LANCZOS, centering=(0.5, 0.45))
    else:
        frame = ImageOps.fit(img, BIG, Image.BILINEAR).filter(ImageFilter.GaussianBlur(40))
        frame = Image.blend(frame, Image.new("RGB", BIG, (0, 0, 0)), 0.35)
        fg = img.copy()
        fg.thumbnail((BIG[0], int(BIG[1] * 0.92)), Image.LANCZOS)
        frame.paste(fg, ((BIG[0] - fg.width) // 2, (BIG[1] - fg.height) // 2))
    if title:
        shade = Image.new("L", BIG, 0)
        ImageDraw.Draw(shade).rectangle([0, int(BIG[1] * 0.55), BIG[0], BIG[1]], fill=150)
        shade = shade.filter(ImageFilter.GaussianBlur(120))
        frame = Image.composite(Image.new("RGB", BIG, (0, 0, 0)), frame, shade)
        draw = ImageDraw.Draw(frame)
        big, small = _font(150), _font(64)
        x = int(BIG[0] * 0.07)
        draw.text((x, int(BIG[1] * 0.70)), title, font=big, fill=(255, 255, 255))
        if subtitle:
            draw.text((x, int(BIG[1] * 0.70) + 185), subtitle, font=small, fill=(235, 235, 235))
    frame.save(out, "JPEG", quality=92)


# Slow moves, one per photo, in turn: in, out, to the right, to the left.
MOVES = [
    ("1+0.12*{t}", "(iw-iw/zoom)/2", "(ih-ih/zoom)/2"),
    ("1.12-0.12*{t}", "(iw-iw/zoom)/2", "(ih-ih/zoom)/2"),
    ("1.10", "(iw-iw/zoom)*{t}", "(ih-ih/zoom)/2"),
    ("1.10", "(iw-iw/zoom)*(1-{t})", "(ih-ih/zoom)/2"),
]


def _motion(index: int, start: float, length: float) -> str:
    """zoompan for photo `index`, from `start` seconds of its move, `length` seconds long."""
    total = SECONDS + FADE
    t = f"((on+{int(start * FPS)})/{int(total * FPS)})"
    z, x, y = (e.format(t=t) for e in MOVES[index % len(MOVES)])
    return (f"scale={BIG[0]}:{BIG[1]},zoompan=z='{z}':x='{x}':y='{y}':d=1:s={W}x{H}:fps={FPS},"
            f"trim=duration={length:.3f},setpts=PTS-STARTPTS,format=yuv420p")


def _clip(frame: Path, nxt: Optional[Path], index: int, count: int, out: Path) -> None:
    """One photo's part of the film, ending in the crossfade to the next one (which then goes on
    with the same move from where the crossfade left it)."""
    start = FADE if index else 0.0           # the first FADE seconds were shown in the last clip
    length = SECONDS if index else SECONDS + FADE
    inputs = ["-loop", "1", "-framerate", str(FPS), "-t", f"{length + 0.5:.2f}", "-i", str(frame)]
    if nxt is None:
        out_fade = min(1.2, length * 0.6)
        graph = f"[0:v]{_motion(index, start, length)},fade=t=out:st={length - out_fade:.2f}:d={out_fade:.2f}[v]"
    else:
        inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{FADE + 0.5:.2f}", "-i", str(nxt)]
        graph = (f"[0:v]{_motion(index, start, length)}[a];[1:v]{_motion(index + 1, 0.0, FADE)}[b];"
                 f"[a][b]xfade=transition=fade:duration={FADE}:offset={length - FADE:.3f}[v]")
        if index == 0:
            graph = graph.replace("[a];", ",fade=t=in:st=0:d=0.8[a];", 1)
    cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", *inputs, "-filter_complex", graph, "-map", "[v]",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-r", str(FPS), "-pix_fmt", "yuv420p", str(out)]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg: {result.stderr.strip()[-300:]}")


def _join(clips: List[Path], work: Path, out: Path, music_path: Optional[Path] = None,
          length: Optional[float] = None) -> None:
    """The clips one after the other, with the music under them (again from the start if the film
    is longer), fading out at the end."""
    listing = work / "clips.txt"
    listing.write_text("".join(f"file '{c.name}'\n" for c in clips))
    if length is None:
        length = sum(_duration(c) for c in clips)
    partial = work / "film.mp4"
    music_path = music_path or MUSIC
    cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing)]
    if music_path and Path(music_path).exists():
        cmd += ["-stream_loop", "-1", "-i", str(music_path), "-map", "0:v", "-map", "1:a",
                "-af", f"afade=t=in:d=0.3,afade=t=out:st={max(0.0, length - 2.5):.2f}:d=2.5", "-c:a", "aac", "-b:a", "160k"]
    cmd += ["-c:v", "copy", "-t", f"{length:.2f}", "-movflags", "+faststart", str(partial)]
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=str(work), timeout=600)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg: {result.stderr.strip()[-300:]}")
    os.replace(partial, out)


def _duration(clip: Path) -> float:
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(clip)],
                           capture_output=True, text=True, timeout=30).stdout.strip()
    return float(probe or 0)


def save(user: User, space: str, memory: dict, name: str, folder_name: str = "Memories") -> dict:
    """Keep the film among your files (Memories folder of your space): then it is a video like
    any other, to share with a link, put on the TV, or download."""
    from . import storage
    film = film_path(user, space, memory)
    if not film.exists():
        raise HTTPException(409, "The film isn't made yet")
    folder_rel = re.sub(r'[\\/:*?"<>|.]+', " ", folder_name or "").strip()[:40] or "Memories"
    folder = storage.resolve(user, "personal", folder_rel)
    folder.mkdir(parents=True, exist_ok=True)
    clean = re.sub(r'[\\/:*?"<>|]+', " ", name).strip()[:80] or memory["id"]
    target = storage._free_name(folder, f"{clean}.mp4")
    partial = target.with_name(f".{target.name}.part")
    shutil.copyfile(film, partial)
    os.replace(partial, target)
    media.forget(user.id)
    return {"space": "personal", "path": f"{folder_rel}/{target.name}", "name": target.name}
