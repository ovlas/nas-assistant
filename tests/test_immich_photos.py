"""Faces on all photos: Immich reads links to them, never the photos' own folders, so nothing
it does can delete or change a photo."""

import asyncio
import os

import pytest

from conftest import NAS
from nas_assistant.app import immich, immich_photos


@pytest.fixture
def space():
    base = NAS / "users" / "alice1"
    (base / "Viaggi" / "Praga").mkdir(parents=True, exist_ok=True)
    (base / "Viaggi" / "Praga" / "ponte.jpg").write_bytes(b"jpg-ponte")
    (base / "Viaggi" / "video.mov").write_bytes(b"mov")
    (base / "note.pdf").write_bytes(b"pdf")
    (base / ".nascosta").mkdir(exist_ok=True)
    (base / ".nascosta" / "x.jpg").write_bytes(b"hidden")
    (base / "Immich").mkdir(exist_ok=True)  # Immich's own library view: not linked again
    yield base
    immich_photos.forget_user("alice1")


def test_links_are_the_same_files_and_only_photos_and_videos(space):
    if not immich_photos.can_link():
        pytest.skip("this filesystem can't make hard links")
    result = immich_photos.sync_user("alice1")
    mirror = immich_photos.root() / "alice1"
    linked = {str(p.relative_to(mirror)) for p in mirror.rglob("*") if p.is_file()}
    assert {"Viaggi/Praga/ponte.jpg", "Viaggi/video.mov"} <= linked
    assert not any(n.endswith(".pdf") or n.startswith((".nascosta", "Immich/")) for n in linked)
    assert os.stat(mirror / "Viaggi/Praga/ponte.jpg").st_ino == os.stat(space / "Viaggi/Praga/ponte.jpg").st_ino
    assert result["made"] == len(linked)
    assert immich_photos.sync_user("alice1")["made"] == 0  # nothing new: nothing done


def test_what_immich_does_to_a_link_never_reaches_the_photo(space):
    if not immich_photos.can_link():
        pytest.skip("this filesystem can't make hard links")
    immich_photos.sync_user("alice1")
    link = immich_photos.root() / "alice1" / "Viaggi/Praga/ponte.jpg"
    link.unlink()                                             # Immich empties its trash
    (link.parent / "ponte.jpg.xmp").write_text("<xmp/>")       # Immich writes a sidecar
    assert (space / "Viaggi/Praga/ponte.jpg").read_bytes() == b"jpg-ponte"
    assert not (space / "Viaggi/Praga/ponte.jpg.xmp").exists()
    immich_photos.sync_user("alice1")                         # the link comes back, the .xmp stays with it
    assert link.exists() and (link.parent / "ponte.jpg.xmp").exists()


def test_a_deleted_or_moved_photo_loses_its_link_never_the_other_way(space):
    if not immich_photos.can_link():
        pytest.skip("this filesystem can't make hard links")
    immich_photos.sync_user("alice1")
    (space / "Viaggi" / "video.mov").rename(space / "video.mov")
    result = immich_photos.sync_user("alice1")
    mirror = immich_photos.root() / "alice1"
    assert not (mirror / "Viaggi/video.mov").exists() and (mirror / "video.mov").exists()
    assert result["removed"] == 1
    immich_photos.forget_user("alice1")                       # off: the links go, the photos stay
    assert not mirror.exists()
    assert (space / "video.mov").read_bytes() == b"mov" and (space / "Viaggi/Praga/ponte.jpg").exists()


def test_immichs_path_of_a_linked_photo_is_the_photo(monkeypatch):
    assert immich._space_path("alice1", "/mnt/6B27-D209/.immich_photos/alice1/Viaggi/Praga/ponte.jpg") == "Viaggi/Praga/ponte.jpg"
    assert immich._space_path("alice1", "/mnt/6B27-D209/.immich/library/alice1/2026/01/IMG_1.HEIC") == "Immich/2026/01/IMG_1.HEIC"
    assert immich._space_path("alice1", "/mnt/6B27-D209/.immich_photos/bob1/x.jpg") == ""  # someone else's


def test_never_on_a_disk_without_links(client, admin, monkeypatch):
    monkeypatch.setattr(immich_photos, "can_link", lambda: False)
    monkeypatch.setattr(immich, "_load", lambda: {"api_key": "k", "addon": "db21ed7f_immich"})
    r = client.post("/api/immich/all-photos", data={"on": "1"}, headers=admin)
    assert r.status_code == 409 and "ext4" in r.json()["detail"]


def test_immich_is_given_the_links_folder_only_when_on(monkeypatch):
    monkeypatch.setattr(immich, "_load", lambda: {"all_photos": True})
    assert immich.immich_options("6B27-D209")["localdisks"] == "6B27-D209/.immich,6B27-D209/.immich_photos"
    monkeypatch.setattr(immich, "_load", lambda: {})
    assert immich.immich_options("6B27-D209")["localdisks"] == "6B27-D209/.immich"
