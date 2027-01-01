"""The NAS from a computer away from home: WebDAV at /dav/, with the name and password of the
Computer page. The same files as the page: own space and Family, Immich read only, deleting to
Recently deleted, other people's spaces never reachable."""

import base64
import shutil

import pytest

from conftest import NAS
from nas_assistant.app import shares, storage, webdav
from nas_assistant.app.auth import User

ALICE = User(id="alice1", name="alice", display_name="Alice")
BOB = User(id="bob1", name="bob", display_name="Bob")


@pytest.fixture
def dav(client, monkeypatch, tmp_path):
    monkeypatch.setattr(shares, "ACCOUNTS_FILE", tmp_path / "shares.json")
    monkeypatch.setattr(shares, "PASSWD", tmp_path / "passwd")
    webdav._failures.clear()
    webdav._known.clear()
    made = shares.new_password(ALICE)
    shares.new_password(BOB)
    auth = {"Authorization": "Basic " + base64.b64encode(f"{made['login']}:{made['password']}".encode()).decode()}

    def call(method, path, **kw):
        headers = {**auth, **kw.pop("headers", {})}
        return client.request(method, path, headers=headers, **kw)
    yield call
    for folder in ("Lavoro", "Spostata", "Copia", "Immich", "note.txt", "._note.txt"):
        target = NAS / "users" / "alice1" / folder
        shutil.rmtree(target, ignore_errors=True) if target.is_dir() else target.unlink(missing_ok=True)
    (NAS / "family" / "cena.txt").unlink(missing_ok=True)
    storage.READ_ONLY.pop("alice1", None)
    storage.empty_trash(ALICE)
    webdav._failures.clear()
    webdav._known.clear()


def test_the_finder_is_asked_for_a_name_and_password(client, dav):
    answer = client.request("PROPFIND", "/dav/")
    assert answer.status_code == 401 and answer.headers["www-authenticate"].startswith("Basic")
    assert client.options("/dav/").headers["dav"] == "1, 2"
    wrong = {"Authorization": "Basic " + base64.b64encode(b"alice:nope").decode()}
    assert client.request("PROPFIND", "/dav/", headers=wrong).status_code == 401


def test_guessing_passwords_is_stopped(client, dav):
    wrong = {"Authorization": "Basic " + base64.b64encode(b"alice:nope").decode()}
    for _ in range(webdav.MAX_FAILURES):
        client.request("PROPFIND", "/dav/", headers=wrong)
    assert client.request("PROPFIND", "/dav/", headers=wrong).status_code == 429


def test_the_top_shows_own_space_and_family_only(dav):
    answer = dav("PROPFIND", "/dav/", headers={"Depth": "1"})
    assert answer.status_code == 207
    assert "<D:href>/dav/Alice/</D:href>" in answer.text and "<D:href>/dav/Family/</D:href>" in answer.text
    assert "Bob" not in answer.text
    assert dav("PROPFIND", "/dav/Bob/", headers={"Depth": "0"}).status_code == 404
    assert dav("GET", "/dav/Alice/../Bob/x").status_code in (400, 404)


def test_folders_and_files_as_on_a_disk(dav):
    assert dav("MKCOL", "/dav/Alice/Lavoro").status_code == 201
    assert dav("MKCOL", "/dav/Alice/Lavoro").status_code == 405
    assert dav("PUT", "/dav/Alice/Lavoro/nota.txt", content=b"ciao dal Mac").status_code == 201
    assert (NAS / "users/alice1/Lavoro/nota.txt").read_bytes() == b"ciao dal Mac"
    assert dav("PUT", "/dav/Alice/Lavoro/nota.txt", content=b"ciao di nuovo").status_code == 204
    assert dav("PUT", "/dav/Alice/Manca/nota.txt", content=b"x").status_code == 409
    listing = dav("PROPFIND", "/dav/Alice/Lavoro/", headers={"Depth": "1"})
    assert "<D:href>/dav/Alice/Lavoro/nota.txt</D:href>" in listing.text
    assert "<D:getcontentlength>13</D:getcontentlength>" in listing.text
    got = dav("GET", "/dav/Alice/Lavoro/nota.txt")
    assert got.status_code == 200 and got.content == b"ciao di nuovo"
    part = dav("GET", "/dav/Alice/Lavoro/nota.txt", headers={"Range": "bytes=0-3"})
    assert part.status_code == 206 and part.content == b"ciao"
    # The Mac's own little files are kept too (the page doesn't show them)
    assert dav("PUT", "/dav/Alice/._note.txt", content=b"mac").status_code == 201
    assert all(e["name"] != "._note.txt" for e in storage.list_dir(ALICE, "personal", ""))


def test_moving_renaming_and_copying(dav):
    dav("MKCOL", "/dav/Alice/Lavoro")
    dav("PUT", "/dav/Alice/Lavoro/nota.txt", content=b"1")
    moved = dav("MOVE", "/dav/Alice/Lavoro/nota.txt",
                headers={"Destination": "https://nas.example.com/dav/Alice/Lavoro/nuova.txt"})
    assert moved.status_code == 201 and (NAS / "users/alice1/Lavoro/nuova.txt").exists()
    assert dav("MOVE", "/dav/Alice/Lavoro", headers={"Destination": "/dav/Alice/Spostata/"}).status_code == 201
    assert (NAS / "users/alice1/Spostata/nuova.txt").exists()
    assert dav("COPY", "/dav/Alice/Spostata", headers={"Destination": "/dav/Alice/Copia"}).status_code == 201
    assert (NAS / "users/alice1/Copia/nuova.txt").exists()
    # To Family, and a taken name is replaced only when asked
    dav("PUT", "/dav/Family/cena.txt", content=b"old")
    assert dav("COPY", "/dav/Alice/Copia/nuova.txt",
               headers={"Destination": "/dav/Family/cena.txt", "Overwrite": "F"}).status_code == 412
    assert dav("MOVE", "/dav/Alice/Copia/nuova.txt",
               headers={"Destination": "/dav/Family/cena.txt"}).status_code == 204
    assert (NAS / "family/cena.txt").read_bytes() == b"1"
    assert any(i["name"] == "cena.txt" for i in storage.list_trash(ALICE))  # the one replaced


def test_deleting_goes_to_recently_deleted(dav):
    dav("PUT", "/dav/Alice/note.txt", content=b"keep me")
    assert dav("DELETE", "/dav/Alice/note.txt").status_code == 204
    assert not (NAS / "users/alice1/note.txt").exists()
    item = [i for i in storage.list_trash(ALICE) if i["name"] == "note.txt"][0]
    storage.restore(ALICE, item["id"])
    assert (NAS / "users/alice1/note.txt").read_bytes() == b"keep me"
    assert dav("DELETE", "/dav/Alice/").status_code == 403


def test_the_immich_folder_is_read_only(dav):
    folder = NAS / "users/alice1/Immich/2026"
    folder.mkdir(parents=True)
    (folder / "IMG_1.jpg").write_bytes(b"jpg")
    storage.READ_ONLY["alice1"] = "Immich"
    assert dav("GET", "/dav/Alice/Immich/2026/IMG_1.jpg").content == b"jpg"
    assert dav("PUT", "/dav/Alice/Immich/2026/new.jpg", content=b"x").status_code == 403
    assert dav("DELETE", "/dav/Alice/Immich/2026/IMG_1.jpg").status_code == 403
    assert dav("MOVE", "/dav/Alice/Immich/2026/IMG_1.jpg", headers={"Destination": "/dav/Alice/x.jpg"}).status_code == 403
    assert (folder / "IMG_1.jpg").exists()


def test_locks_that_let_the_finder_write(dav):
    locked = dav("LOCK", "/dav/Alice/note.txt", content=b"<lockinfo/>")
    assert locked.status_code == 201 and locked.headers["lock-token"].startswith("<opaquelocktoken:")
    assert (NAS / "users/alice1/note.txt").exists()
    assert dav("LOCK", "/dav/Alice/note.txt").status_code == 200
    assert dav("UNLOCK", "/dav/Alice/note.txt", headers={"Lock-Token": locked.headers["lock-token"]}).status_code == 204
    assert dav("PROPPATCH", "/dav/Alice/note.txt", content=b"<propertyupdate/>").status_code == 207
