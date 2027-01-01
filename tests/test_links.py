"""Share links: someone without Home Assistant opens photos, an album or a folder with a link,
and reaches nothing else; the link ends, can ask for a password, and can be stopped."""

import io
import time
import zipfile

import pytest
from PIL import Image

from conftest import NAS
from nas_assistant.app import links

NOBODY = {}  # a browser with no Home Assistant login


def _photo(path, color="red"):
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), color).save(buf, "JPEG")
    path.write_bytes(buf.getvalue())


@pytest.fixture
def trip():
    base = NAS / "users" / "alice1" / "Natale"
    _photo(base / "xmas_1.jpg")
    _photo(base / "xmas_2.jpg", "blue")
    (base / "xmas_note.txt").write_text("lista regali")
    _photo(base / "Cena" / "xmas_3.jpg", "green")
    _photo(NAS / "users" / "alice1" / "link_private.jpg")
    _photo(NAS / "users" / "bob1" / "boxmas_2.jpg")
    return base


def make(client, user, **what):
    r = client.post("/api/links", json={"days": 7, **what}, headers=user)
    assert r.status_code == 200, r.text
    link = r.json()
    return link, "/s/" + link["token"]


def test_a_folder_link_shows_the_folder_and_nothing_above(client, alice, trip):
    link, url = make(client, alice, kind="folder", space="personal", path="Natale")
    assert link["url"].endswith(url)
    page = client.get(url, headers=NOBODY)
    assert page.status_code == 200 and "noindex" in page.headers["x-robots-tag"]
    data = client.get(url + "/api", headers=NOBODY).json()
    assert data["title"] == "Natale" and data["owner"] == "alice1"
    assert sorted(f["name"] for f in data["files"]) == ["xmas_1.jpg", "xmas_2.jpg", "xmas_note.txt"] and data["folders"] == ["Cena"]
    assert client.get(url + "/api", params={"p": "Cena"}, headers=NOBODY).json()["files"][0]["name"] == "xmas_3.jpg"
    assert client.get(url + "/f", params={"i": "xmas_1.jpg"}, headers=NOBODY).content == (trip / "xmas_1.jpg").read_bytes()
    assert client.get(url + "/t/s", params={"i": "Cena/xmas_3.jpg"}, headers=NOBODY).headers["content-type"] == "image/webp"
    # Never above the shared folder, never another space.
    for bad in ["../link_private.jpg", "../../bob1/boxmas_2.jpg", "/link_private.jpg", "Cena/../../link_private.jpg", "..", ""]:
        assert client.get(url + "/f", params={"i": bad}, headers=NOBODY).status_code == 404, bad
    above = client.get(url + "/api", params={"p": "../.."}, headers=NOBODY).json()
    assert sorted(f["name"] for f in above["files"]) == ["xmas_1.jpg", "xmas_2.jpg", "xmas_note.txt"]  # "../.." is the shared folder itself


def test_everything_as_a_zip(client, alice, trip):
    link, url = make(client, alice, kind="folder", space="personal", path="Natale")
    r = client.get(url + "/zip", headers=NOBODY)
    names = sorted(zipfile.ZipFile(io.BytesIO(r.content)).namelist())
    assert names == ["Natale/Cena/xmas_3.jpg", "Natale/xmas_1.jpg", "Natale/xmas_2.jpg", "Natale/xmas_note.txt"]


def test_picked_photos_only(client, alice, trip):
    link, url = make(client, alice, kind="files", items=[{"space": "personal", "path": "Natale/xmas_1.jpg"},
                                                          {"space": "personal", "path": "Natale/Cena/xmas_3.jpg"}])
    data = client.get(url + "/api", headers=NOBODY).json()
    assert [f["name"] for f in data["files"]] == ["xmas_1.jpg", "xmas_3.jpg"]
    assert client.get(url + "/f", params={"i": "1"}, headers=NOBODY).content == (trip / "Cena" / "xmas_3.jpg").read_bytes()
    assert client.get(url + "/f", params={"i": "2"}, headers=NOBODY).status_code == 404
    assert client.get(url + "/f", params={"i": "xmas_2.jpg"}, headers=NOBODY).status_code == 404


def test_someone_elses_files_cant_be_shared(client, bob, trip):
    r = client.post("/api/links", json={"kind": "files", "days": 7, "items": [{"space": "personal", "path": "../alice1/link_private.jpg"}]},
                    headers=bob)
    assert r.status_code in (400, 404)


def test_an_album_shows_what_is_in_it_now(client, alice, trip):
    col = client.post("/api/collections", headers=alice, data={"name": "Natale 2026", "kind": "album", "shared": "0"}).json()
    client.post("/api/collections/items", headers=alice, data={"id": col["id"], "space": "personal", "path": "Natale/xmas_1.jpg"})
    link, url = make(client, alice, kind="album", album=col["id"])
    data = client.get(url + "/api", headers=NOBODY).json()
    assert data["title"] == "Natale 2026" and [f["name"] for f in data["files"]] == ["xmas_1.jpg"]
    client.post("/api/collections/items", headers=alice, data={"id": col["id"], "space": "personal", "path": "Natale/xmas_2.jpg"})
    assert len(client.get(url + "/api", headers=NOBODY).json()["files"]) == 2


def test_someone_elses_album_cant_be_shared(client, alice, bob, trip):
    col = client.post("/api/collections", headers=alice, data={"name": "Mio", "kind": "album", "shared": "0"}).json()
    r = client.post("/api/links", json={"kind": "album", "days": 7, "album": col["id"]}, headers=bob)
    assert r.status_code == 404


def test_a_password(client, alice, trip):
    link, url = make(client, alice, kind="folder", space="personal", path="Natale", password="panettone")
    assert client.get(url + "/api", headers=NOBODY).status_code == 401
    assert client.get(url + "/f", params={"i": "xmas_1.jpg"}, headers=NOBODY).status_code == 401
    assert client.post(url + "/unlock", data={"password": "pandoro"}, headers=NOBODY).status_code == 403
    r = client.post(url + "/unlock", data={"password": "panettone"}, headers=NOBODY)
    assert r.status_code == 200
    cookie = r.cookies
    assert client.get(url + "/api", headers=NOBODY, cookies=cookie).status_code == 200
    client.cookies.clear()


def test_too_many_wrong_passwords(client, alice, trip):
    link, url = make(client, alice, kind="folder", space="personal", path="Natale", password="panettone")
    for _ in range(links.TRIES):
        client.post(url + "/unlock", data={"password": "no"}, headers=NOBODY)
    assert client.post(url + "/unlock", data={"password": "panettone"}, headers=NOBODY).status_code == 429


def test_a_link_ends_and_can_be_stopped(client, alice, bob, trip):
    link, url = make(client, alice, kind="folder", space="personal", path="Natale")
    mine = client.get("/api/links", headers=alice).json()["links"]
    assert link["token"] in [l["token"] for l in mine]
    assert client.get("/api/links", headers=bob).json()["links"] == [] or \
        link["token"] not in [l["token"] for l in client.get("/api/links", headers=bob).json()["links"]]
    assert client.delete("/api/links", params={"token": link["token"]}, headers=bob).status_code == 404  # not his
    assert client.delete("/api/links", params={"token": link["token"]}, headers=alice).status_code == 200
    assert client.get(url + "/api", headers=NOBODY).status_code == 404
    # A link past its day doesn't open.
    link, url = make(client, alice, kind="folder", space="personal", path="Natale")
    data = links._load()
    data[link["token"]]["expires"] = int(time.time()) - 1
    links._save(data)
    assert client.get(url + "/api", headers=NOBODY).status_code == 404
    assert client.get(url + "/f", params={"i": "xmas_1.jpg"}, headers=NOBODY).status_code == 404


def test_views_are_counted(client, alice, trip):
    link, url = make(client, alice, kind="folder", space="personal", path="Natale")
    client.get(url + "/api", headers=NOBODY)
    client.get(url + "/api", headers=NOBODY)
    assert next(l for l in client.get("/api/links", headers=alice).json()["links"] if l["token"] == link["token"])["views"] == 2
