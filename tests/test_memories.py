"""Memories: the photos of this day in the years before, and their film."""

import asyncio
import shutil
import time
from datetime import date, datetime
from pathlib import Path

import pytest
from PIL import Image

from conftest import NAS
from nas_assistant.app import media, memories

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")


def item(path, when, kind="image"):
    return {"path": path, "name": path.split("/")[-1], "kind": kind, "taken": int(when.timestamp()), "size": 10, "v": 1}


@pytest.fixture
def photos(monkeypatch):
    gallery = [
        item("2025/a.jpg", datetime(2025, 1, 2, 10)), item("2025/b.jpg", datetime(2025, 1, 3, 11)),
        item("2025/v.mov", datetime(2025, 1, 2, 12), "video"),
        item("2024/c.jpg", datetime(2023, 12, 31, 20)),           # across the year's end: 2 days from Jan 2
        item("2022/far.jpg", datetime(2022, 1, 20)),               # same month, not the same days
        item("2026/new.jpg", datetime(2026, 12, 30)),              # this year: not a memory
    ]
    monkeypatch.setattr(media, "gallery", lambda user, space: gallery)
    return gallery


def test_this_day_in_the_years_before(photos, alice_user):
    found = memories.find(alice_user, "personal", today=date(2027, 1, 2))
    assert [(m["year"], m["years_ago"], m["count"], m["images"]) for m in found] == [(2025, 2, 3, 2), (2024, 3, 1, 1)]
    assert found[0]["id"] == "day-2025-01-02" and found[0]["kind"] == "day"
    assert [i["name"] for i in found[0]["items"]] == ["a.jpg", "v.mov", "b.jpg"]  # in order, videos too


def test_nothing_around_today_then_this_month(photos, alice_user):
    found = memories.find(alice_user, "personal", today=date(2027, 1, 15))
    assert [(m["kind"], m["year"]) for m in found] == [("month", 2025), ("month", 2022)]


def test_an_unknown_memory(photos, alice_user):
    with pytest.raises(Exception):
        memories.get(alice_user, "personal", "day-1999-01-01")


def test_at_most_sixty_shown_spread_over_the_day():
    many = [{"taken": n, "kind": "image"} for n in range(200)]
    picked = memories._spread(many, 60)
    assert len(picked) == 60 and picked[0]["taken"] == 0 and picked[-1]["taken"] == 199


@pytest.fixture
def alice_user():
    from nas_assistant.app.auth import User
    return User(id="alice1", name="alice1", display_name="Alice", is_admin=False, device="", device_id="")


@needs_ffmpeg
def test_the_film_is_made_kept_and_saved(tmp_path, monkeypatch, alice_user, client, alice):
    folder = NAS / "users" / "alice1" / "Natale 2024"
    folder.mkdir(parents=True, exist_ok=True)
    when = datetime(2024, date.today().month, date.today().day, 12)
    gallery = []
    for n, size in enumerate([(1600, 1200), (900, 1600), (1600, 900)]):
        path = folder / f"mem{n}.jpg"
        Image.new("RGB", size, (50 * n, 100, 150)).save(path)
        gallery.append(item(f"Natale 2024/mem{n}.jpg", when.replace(hour=10 + n)))
    monkeypatch.setattr(media, "gallery", lambda user, space: gallery)
    monkeypatch.setattr(memories, "SECONDS", 1.0)
    monkeypatch.setattr(memories, "FADE", 0.4)
    monkeypatch.setattr(memories, "BIG", (640, 360))
    monkeypatch.setattr(memories, "W", 320)
    monkeypatch.setattr(memories, "H", 180)
    found = client.get("/api/memories", params={"space": "personal"}, headers=alice).json()["memories"]
    mid = found[0]["id"]
    assert client.get("/api/memories/film", params={"space": "personal", "id": mid}, headers=alice).json()["state"] == "none"
    r = client.post("/api/memories/film", data={"space": "personal", "id": mid, "title": "2 anni fa", "subtitle": "oggi"}, headers=alice)
    assert r.status_code == 200 and r.json()["state"] in ("making", "ready")
    for _ in range(300):
        st = client.get("/api/memories/film", params={"space": "personal", "id": mid}, headers=alice).json()
        if st["state"] != "making":
            break
        time.sleep(0.2)
    assert st["state"] == "ready", st
    film = client.get("/api/memories/film/file", params={"space": "personal", "id": mid}, headers=alice)
    assert film.status_code == 200 and film.content[4:8] == b"ftyp"
    kept = client.post("/api/memories/film/save", data={"space": "personal", "id": mid, "name": "2 anni fa - oggi", "folder": "Ricordi"},
                       headers=alice).json()
    assert kept["path"] == "Ricordi/2 anni fa - oggi.mp4"
    assert (NAS / "users" / "alice1" / "Ricordi" / "2 anni fa - oggi.mp4").stat().st_size > 1000
    # Someone else can't watch it
    from conftest import NAS as _


@needs_ffmpeg
def test_a_film_on_the_beat_with_a_video_and_a_song_of_your_own(monkeypatch, client, alice):
    import subprocess
    folder = NAS / "users" / "alice1" / "Estate 2024"
    folder.mkdir(parents=True, exist_ok=True)
    when = datetime(2024, date.today().month, date.today().day, 9)
    gallery = []
    for n in range(3):
        Image.new("RGB", (1200, 900), (60 * n, 120, 200)).save(folder / f"beat{n}.jpg")
        gallery.append(item(f"Estate 2024/beat{n}.jpg", when.replace(hour=9 + n)))
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=360x640:rate=25",
                    "-t", "3", "-pix_fmt", "yuv420p", str(folder / "clip.mp4")], check=True)
    gallery.append(item("Estate 2024/clip.mp4", when.replace(hour=13), "video"))
    # A song of her own: a click every half second (120 bpm)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "aevalsrc='if(lt(mod(t,0.5),0.03),sin(2*PI*880*t),0)':s=44100", "-t", "20", str(folder / "song.wav")], check=True)
    monkeypatch.setattr(media, "gallery", lambda user, space: gallery)
    monkeypatch.setattr(memories, "BIG", (480, 270))
    monkeypatch.setattr(memories, "W", 320)
    monkeypatch.setattr(memories, "H", 180)
    songs = client.get("/api/music", headers=alice).json()
    assert [t["id"] for t in songs["builtin"]] == ["calma", "allegra", "emozione", "estate"]
    assert any(s["path"] == "Estate 2024/song.wav" for s in songs["mine"])
    mid = client.get("/api/memories", params={"space": "personal"}, headers=alice).json()["memories"][0]["id"]
    r = client.post("/api/memories/film", data={"space": "personal", "id": mid, "title": "Estate", "subtitle": "2024",
                                                 "style": "rhythm", "music": "mine:personal:Estate 2024/song.wav"}, headers=alice)
    assert r.status_code == 200, r.text
    for _ in range(300):
        st = client.get("/api/memories/film", params={"space": "personal", "id": mid}, headers=alice).json()
        if st["state"] != "making":
            break
        time.sleep(0.2)
    assert st["state"] == "ready" and st["style"] == "rhythm" and st["own_music"], st
    # Someone else's song can't be used
    r = client.post("/api/memories/film", data={"space": "personal", "id": mid, "title": "x", "subtitle": "y",
                                                 "style": "rhythm", "music": "mine:personal:../bob1/x.mp3"}, headers=alice)
    assert r.status_code in (400, 404)


@needs_ffmpeg
def test_the_beat_of_a_song():
    import subprocess
    from nas_assistant.app import music
    wav = Path("/tmp/beat-test.wav")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "aevalsrc='if(lt(mod(t,0.6),0.03),sin(2*PI*660*t),0)':s=44100", "-t", "30", str(wav)], check=True)
    bpm, first = music.beat_of(wav)
    assert 97 <= bpm <= 103  # a click every 0.6 s: 100 bpm
