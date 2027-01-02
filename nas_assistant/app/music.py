"""Music for memory films: a few tracks made for NAS Assistant (free to use anywhere), or a song
of your own from your space (fine for films watched at home; for films shared with a link,
the page suggests a NAS Assistant track: sharing someone else's song is the sharer's call).

Films cut on the beat need the beat: the built-in tracks carry theirs; for a song of your own it
is found by listening to it (ffmpeg decodes it, then the beats of its loudness are counted).
"""

import array
import logging
import math
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from fastapi import HTTPException

log = logging.getLogger("uvicorn.error")

ASSETS = Path(__file__).parent / "assets"
TRACKS = [  # id, beats per minute, first beat (s), mood
    {"id": "calma", "bpm": 72, "first": 0.0},
    {"id": "allegra", "bpm": 112, "first": 0.0},
    {"id": "emozione", "bpm": 88, "first": 0.0},
    {"id": "estate", "bpm": 100, "first": 0.0},
]
AUDIO = (".mp3", ".m4a", ".aac", ".wav", ".flac", ".ogg", ".opus", ".aiff", ".aif")
_beats: Dict[Tuple[str, int], Tuple[float, float]] = {}


def builtin(track_id: str) -> Optional[dict]:
    for track in TRACKS:
        if track["id"] == track_id and (ASSETS / f"{track_id}.m4a").exists():
            return {**track, "path": ASSETS / f"{track_id}.m4a"}
    return None


def listing(user, spaces=("personal", "family")) -> dict:
    """The built-in tracks and the songs in your space and Family (at most 200)."""
    from . import storage
    mine: List[dict] = []
    for space in spaces:
        try:
            for folder, name, size, mtime_ns, rel, _ in storage._files(user, space):
                if name.lower().endswith(AUDIO) and not name.startswith("."):
                    mine.append({"space": space, "path": rel, "name": name, "size": size})
                    if len(mine) >= 200:
                        break
        except HTTPException:
            continue
    mine.sort(key=lambda m: m["name"].casefold())
    return {"builtin": [{"id": t["id"], "bpm": t["bpm"]} for t in TRACKS if builtin(t["id"])], "mine": mine}


def resolve(user, choice: str) -> dict:
    """"builtin:allegra" or "mine:<space>:<path>" -> {path, bpm, first, own}."""
    kind, _, rest = (choice or "builtin:calma").partition(":")
    if kind == "builtin":
        track = builtin(rest or "calma")
        if not track:
            raise HTTPException(404, "Music not found")
        return {"path": track["path"], "bpm": track["bpm"], "first": track["first"], "own": False, "label": rest}
    if kind == "mine":
        from . import storage
        space, _, rel = rest.partition(":")
        full = storage.resolve(user, space, rel)
        if not full.is_file() or not full.name.lower().endswith(AUDIO):
            raise HTTPException(404, "Music not found")
        bpm, first = beat_of(full)
        return {"path": full, "bpm": bpm, "first": first, "own": True, "label": full.name}
    raise HTTPException(400, "Music not found")


def beat_of(song: Path) -> Tuple[float, float]:
    """A song's tempo (beats per minute) and where its first beat falls, by listening to its
    first 90 seconds: loudness every 20 ms, its rises (the hits), and the spacing that repeats
    best between 70 and 160 bpm. Good enough to cut pictures on; 100 bpm if it can't tell."""
    key = (str(song), song.stat().st_mtime_ns)
    if key in _beats:
        return _beats[key]
    rate, hop = 8000, 160  # 20 ms frames
    try:
        raw = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-t", "90", "-i", str(song),
                              "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"], capture_output=True, timeout=120).stdout
    except (OSError, subprocess.SubprocessError):
        raw = b""
    samples = array.array("h")
    samples.frombytes(raw[: len(raw) // 2 * 2])
    if len(samples) < rate * 5:
        result = (100.0, 0.0)
    else:
        energy = [math.sqrt(sum(s * s for s in samples[i:i + hop]) / hop) for i in range(0, len(samples) - hop, hop)]
        onset = [max(0.0, energy[i] - energy[i - 1]) for i in range(1, len(energy))]
        fps = rate / hop
        best, best_lag = -1.0, 0
        for lag in range(int(fps * 60 / 160), int(fps * 60 / 70) + 1):
            score = sum(onset[i] * onset[i + lag] for i in range(len(onset) - lag)) / (len(onset) - lag)
            if score > best:
                best, best_lag = score, lag
        period = best_lag
        phase = max(range(period), key=lambda p: sum(onset[p::period]))
        result = (round(60 * fps / period, 1), (phase + 1) / fps)
    _beats[key] = result
    return result
