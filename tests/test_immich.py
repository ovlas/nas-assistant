"""Photos from the phone with Immich: NAS Assistant installs it, sets it up, makes the
accounts, and shows each user's Immich photos read only in their space.

The Supervisor and Immich are fakes here: they answer like the real ones, and remember
what they were asked."""

import asyncio
import shutil

import pytest
from fastapi import HTTPException

from conftest import NAS, as_user

from nas_assistant.app import backup, immich, media, storage

REPO = "db21ed7f"
UUID = "1a2b-3c4d"


class FakeHome:
    """The Supervisor and the add-on store, and the Immich add-on behind them."""

    def __init__(self):
        self.repos = [{"slug": "core", "source": "core"}]
        self.addons = {}  # slug -> {"options", "state", "network"}
        self.calls = []
        # Immich itself
        self.initialized = False
        self.admin = None
        self.keys = []
        self.people = []
        self.config = {"storageTemplate": {"enabled": False, "hashVerificationEnabled": True, "template": "x"},
                       "ffmpeg": {"crf": 23}}
        self.sessions = {}
        self.stats = {}
        self.started_on_nas = True
        self.jobs_dropped = False
        self.user_keys = {}  # a user's own key -> their Immich id
        self.key_perms = {}  # a user's own key -> its permissions
        self.key_ids = {}  # a user's own key -> its id in Immich ("k-1"), named "NAS Assistant"
        self.assets = []  # photos in Immich: {"id", "ownerId", "originalPath", "visibility", ...}
        self.trash_days = 30
        self.faces = []  # people Immich found: {"id", "ownerId", "name", "isHidden", "assets": [ids]}
        self.old_merge = False  # an Immich before 3.2.1: only POST /people/{id}/merge
        self.ml = True  # machine learning on: smart search and faces

    def add_photo(self, user, rel, data=b"photo", motion=None, owner="im-1"):
        """A photo Immich filed (and its file on the disk); motion: the video of a Live Photo."""
        n = len(self.assets) + 1
        asset = {"id": f"00000000-0000-0000-0000-{n:012d}", "ownerId": owner, "visibility": "timeline",
                 "originalPath": f"/mnt/{UUID}/.immich/library/{user}/{rel}", "isTrashed": False,
                 "livePhotoVideoId": None, "updatedAt": "2026-12-31T10:00:00.000Z"}
        # In Immich's library, and seen in the user's Immich folder (a bind mount, for real).
        for full in (NAS / ".immich" / "library" / user / rel, NAS / "users" / user / "Immich" / rel):
            full.parent.mkdir(parents=True, exist_ok=True)
            full.write_bytes(data)
        self.assets.append(asset)
        if motion:
            video = self.add_photo(user, motion, b"video", owner=owner)
            video["visibility"] = "hidden"
            asset["livePhotoVideoId"] = video["id"]
        return asset

    def _gone(self, asset):
        self.assets.remove(asset)
        path = asset["originalPath"].split(f"/mnt/{UUID}/.immich/", 1)[1]
        (NAS / ".immich" / path).unlink(missing_ok=True)
        user, rel = path.split("/", 2)[1:]
        (NAS / "users" / user / "Immich" / rel).unlink(missing_ok=True)

    # --- Supervisor
    async def sv(self, method, path, body=None, timeout=60):
        self.calls.append((method, path, body))
        if path == "/store/repositories":
            if method == "POST":
                self.repos.append({"slug": REPO, "source": body["repository"]})
                return None
            return self.repos
        if path == "/info":
            return {"timezone": "Europe/Rome"}
        if path.startswith("/store/addons/"):
            slug = path.split("/")[3]
            if path.endswith("/install"):
                name = slug.split("_", 1)[1]
                defaults = {"POSTGRES_PASSWORD": "homeassistant"} if "postgres" in name else {
                    "data_location": "/share/immich", "DB_PASSWORD": "homeassistant",
                    "JWT_SECRET": "public-default", "env_vars": []}
                self.addons[slug] = {"options": defaults, "state": "stopped",
                                     "network": {"8080/tcp": 8181} if "immich" in name else {"5432/tcp": 5432}}
                return {"job_id": "job1"}
            return {"installed": slug in self.addons}
        if path == "/addons":
            return {"addons": [{"slug": slug, "installed": True} for slug in self.addons]}
        if path.startswith("/jobs/"):
            if self.jobs_dropped:  # the Supervisor forgets a job once it is over
                raise immich.SetupError("Job does not exist")
            return {"done": True, "errors": []}
        if path.startswith("/addons/"):
            slug = path.split("/")[2]
            addon = self.addons[slug]
            if path.endswith("/info"):
                return {"options": dict(addon["options"]), "state": addon["state"], "network": addon["network"]}
            if path.endswith("/options"):
                if "options" in body:
                    addon["options"] = body["options"]
                if "boot" in body:
                    addon["boot"] = body["boot"]
                return None
            if path.endswith("/stop"):
                addon["state"] = "stopped"
                return None
            if path.endswith("/restart"):
                addon["state"] = "started"
                self.restarts = getattr(self, "restarts", 0) + 1
                return None
            if path.endswith("/start"):
                addon["state"] = "started"
                if "immich" in slug and self.started_on_nas:
                    (NAS / ".immich" / "upload").mkdir(parents=True, exist_ok=True)
                    (NAS / ".immich" / "upload" / ".immich").write_text("")
                return None
        raise immich.SetupError(f"unexpected {method} {path}")

    # --- Immich
    async def api(self, method, path, body=None, *, key="", token="", config=None, timeout=30):
        self.calls.append(("immich", method, path, body))
        admin_only = path.startswith(("/admin", "/system-config"))
        if admin_only and key not in self.keys:
            raise immich.ImmichError(401, "Invalid API key")
        if path == "/server/ping":
            return {"res": "pong"}
        if path == "/server/config":
            return {"isInitialized": self.initialized}
        if path == "/auth/admin-sign-up":
            assert not self.initialized
            self.initialized, self.admin = True, body
            return {"id": "admin-id"}
        if path == "/auth/login":
            if self.admin and body["email"] == self.admin["email"] and body["password"] == self.admin["password"]:
                return {"accessToken": "token1"}
            person = next((p for p in self.people if p["email"] == body["email"]), None)
            if not person or person.get("password") != body["password"]:
                raise immich.ImmichError(401, "Incorrect email or password")
            return {"accessToken": "token-" + person["id"]}
        if path == "/auth/logout":
            return {"successful": True}
        if path == "/api-keys":
            if token == "token1":
                assert body["permissions"] == ["all"]
                self.keys.append(f"key{len(self.keys) + 1}")
                return {"secret": self.keys[-1]}
            owner = token[len("token-"):]
            if method == "GET":
                return [{"id": self.key_ids[k], "name": "NAS Assistant"} for k, o in self.user_keys.items() if o == owner]
            assert token.startswith("token-im-") and body["permissions"] == immich.KEY_PERMISSIONS
            secret = f"user-key-{len(self.key_ids) + 1}"
            self.user_keys[secret] = owner
            self.key_perms[secret] = list(body["permissions"])
            self.key_ids[secret] = f"k-{len(self.key_ids) + 1}"
            return {"secret": secret, "apiKey": {"id": self.key_ids[secret], "name": "NAS Assistant"}}
        if path.startswith("/api-keys/") and method == "DELETE":
            gone = next(k for k, i in self.key_ids.items() if i == path.split("/")[2])
            assert self.user_keys[gone] == token[len("token-"):]  # only their own keys
            del self.user_keys[gone]
            return None
        if path == "/server/features":
            return {"smartSearch": self.ml, "facialRecognition": self.ml, "trash": True}
        if path == "/system-config":
            if method == "PUT":
                self.config = body
            return {**self.config, "trash": {"enabled": True, "days": self.trash_days}}
        if path == "/users/me":
            return {"isAdmin": key in self.keys}
        if path == "/admin/users":
            if method == "POST":
                person = {**body, "id": f"im-{len(self.people) + 1}"}
                person["email"] = person["email"].lower()
                self.people.append(person)
                return person
            return self.people
        if path.startswith("/admin/users/"):
            _, _, _, user_id, *rest = path.split("/")
            if rest == ["sessions"]:
                return self.sessions.get(user_id, [])
            if rest == ["statistics"]:
                return self.stats.get(user_id, {"images": 0, "videos": 0, "total": 0})
            person = next(p for p in self.people if p["id"] == user_id)
            person.update(body)
            return person
        # People, as the user with their own key, and only with a key that has the right.
        if path.startswith("/people"):
            owner = self.user_keys.get(key)
            if not owner:
                raise immich.ImmichError(401, "Invalid API key")
            merging = path == "/people/merge" or path.endswith("/merge")
            need = "person.read" if method == "GET" else "person.merge" if merging else "person.update"
            if need not in self.key_perms[key] and "all" not in self.key_perms[key]:
                raise immich.ImmichError(403, f"Missing required permission: {need}")
            mine = [p for p in self.faces if p["ownerId"] == owner]
            if path.startswith("/people?"):
                shown = [p for p in mine if "withHidden=true" in path or not p["isHidden"]]
                return {"people": [{k: v for k, v in p.items() if k != "assets"} for p in shown],
                        "hidden": len([p for p in mine if p["isHidden"]]), "total": len(mine)}
            if merging:
                if path == "/people/merge":
                    if self.old_merge:
                        raise immich.ImmichError(404, "Cannot POST /api/people/merge")
                    ids = body["ids"]
                else:
                    ids = [path.split("/")[2]] + body["ids"]
                people = [next((p for p in mine if p["id"] == i), None) for i in ids]
                if any(p is None for p in people):
                    raise immich.ImmichError(400, "Not found or no person.merge access")
                kept = people[0]
                kept["name"] = next((p["name"] for p in people if p["name"]), "")
                for other in people[1:]:
                    kept["assets"] += [a for a in other["assets"] if a not in kept["assets"]]
                    self.faces.remove(other)
                return [{"id": i, "success": True} for i in ids[1:]]
            person = next((p for p in mine if p["id"] == path.split("/")[2]), None)
            if not person:
                raise immich.ImmichError(400, "Not found or no person.read access")
            if method in ("PATCH", "PUT"):
                if "featureFaceAssetId" in body and body["featureFaceAssetId"] not in person["assets"]:
                    raise immich.ImmichError(400, "Asset is not a face of this person")
                person.update(body)
                return {k: v for k, v in person.items() if k != "assets"}
        # As a user, with their own key: only their own photos (the administrator can't).
        if path in ("/search/metadata", "/search/smart", "/assets", "/trash/restore/assets", "/trash/empty") or \
                path.startswith("/assets/"):
            owner = self.user_keys.get(key)
            if not owner:
                raise immich.ImmichError(401, "Invalid API key")
            mine = [a for a in self.assets if a["ownerId"] == owner]
            if path in ("/search/metadata", "/search/smart"):
                found = [a for a in mine if body.get("withDeleted") or "trashedAfter" in body or not a["isTrashed"]]
                if "trashedAfter" in body:
                    found = [a for a in found if a["isTrashed"]]
                if "originalPath" in body:
                    found = [a for a in found if body["originalPath"].lower() in a["originalPath"].lower()]
                if "personIds" in body:
                    ids = {i for p in self.faces if p["id"] in body["personIds"] and p["ownerId"] == owner
                           for i in p["assets"]}
                    found = [a for a in found if a["id"] in ids]
                if path == "/search/smart":
                    if not self.ml:
                        raise immich.ImmichError(400, "Smart search is not enabled")
                    found = [a for a in found if body["query"].lower() in a.get("shows", [])]
                if "page" in body:  # pages as Immich gives them: the next page's number, as text
                    start = (body["page"] - 1) * body["size"]
                    more = start + body["size"] < len(found)
                    return {"assets": {"items": [dict(a) for a in found[start:start + body["size"]]],
                                       "nextPage": str(body["page"] + 1) if more else None}}
                return {"assets": {"items": [dict(a) for a in found], "nextPage": None}}
            if path.startswith("/assets/"):
                return dict(next(a for a in mine if a["id"] == path.split("/")[2]))
            picked = [a for a in mine if a["id"] in (body or {}).get("ids", [])]
            if len(picked) != len((body or {}).get("ids", [])):
                raise immich.ImmichError(400, "Not found or no asset.delete access")
            if path == "/assets" and method == "DELETE":
                for asset in picked:
                    if body["force"]:
                        self._gone(asset)
                        motion = next((a for a in self.assets if a["id"] == asset["livePhotoVideoId"]), None)
                        if motion:
                            self._gone(motion)
                    else:
                        asset["isTrashed"] = True
                return None
            if path == "/trash/restore/assets":
                for asset in picked:
                    asset["isTrashed"] = False
                return {"count": len(picked)}
            if path == "/trash/empty":
                for asset in [a for a in mine if a["isTrashed"]]:
                    self._gone(asset)
                return {"count": 0}
        raise immich.ImmichError(404, f"unexpected {method} {path}")

    async def fetch(self, method, path, *, key, config=None, timeout=30):
        """A person's face picture (not JSON)."""
        owner = self.user_keys.get(key)
        if not owner:
            raise immich.ImmichError(401, "Invalid API key")
        if "person.read" not in self.key_perms[key] and "all" not in self.key_perms[key]:
            raise immich.ImmichError(403, "Missing required permission: person.read")
        person = next((p for p in self.faces if p["id"] == path.split("/")[2] and p["ownerId"] == owner), None)
        if not person:
            raise immich.ImmichError(404, "Not found")
        return b"face-" + person["id"].encode(), "image/jpeg"


@pytest.fixture
def home(monkeypatch, tmp_path):
    fake = FakeHome()
    monkeypatch.setattr(immich, "_sv", fake.sv)
    monkeypatch.setattr(immich, "_api", fake.api)
    monkeypatch.setattr(immich, "_fetch", fake.fetch)
    immich._features.update(at=0.0, value={})
    monkeypatch.setattr(immich, "CONFIG_FILE", tmp_path / "immich.json")
    monkeypatch.setattr(immich, "TOKEN", "supervisor-token")
    monkeypatch.setattr(immich, "REAL_MOUNTS", False)
    monkeypatch.setattr(immich, "nas_disk", lambda: {"uuid": UUID, "fstype": "ext4"})
    monkeypatch.setattr(immich, "memory", lambda: 8 * 1024 ** 3)

    async def no_tail(slug, lines=6):
        return ""
    monkeypatch.setattr(immich, "_log_tail", no_tail)
    immich._job.update(running=False, step=None, error=None, started=0.0)
    immich._trash_days.clear()
    storage.READ_ONLY.clear()
    storage.HIDDEN.clear()
    yield fake
    storage.READ_ONLY.clear()
    storage.HIDDEN.clear()
    shutil.rmtree(NAS / ".immich", ignore_errors=True)
    for user in ("alice1", "bob1", "admin1"):
        shutil.rmtree(NAS / "users" / user / "Immich", ignore_errors=True)
        media.forget(user)  # the next tests see the gallery as it is now


def set_up(home, search=True):
    asyncio.run(immich.run_setup(search))
    assert immich._job["error"] is None, immich._job["error"]


def test_setup_installs_postgres_and_immich_on_the_nas_disk(home):
    set_up(home)
    assert [r["slug"] for r in home.repos] == ["core", REPO]
    db, app = home.addons[f"{REPO}_postgres_latest"], home.addons[f"{REPO}_immich"]
    assert db["state"] == app["state"] == "started"
    options = app["options"]
    # Only the .immich folder of the NAS disk is given to Immich.
    assert options["localdisks"] == f"{UUID}/.immich"
    assert options["data_location"] == f"/mnt/{UUID}/.immich"
    # Passwords of their own, never the add-ons' public defaults.
    assert options["DB_PASSWORD"] == db["options"]["POSTGRES_PASSWORD"] != "homeassistant"
    assert options["JWT_SECRET"] != "public-default" and len(options["JWT_SECRET"]) > 30
    assert options["DISABLE_MACHINE_LEARNING"] is False
    assert options["TZ"] == "Europe/Rome"
    assert options["env_vars"] == []  # what was there is kept
    # The administrator account is NAS Assistant's own; photos are filed by year and month.
    assert home.admin["email"] == immich.ADMIN_EMAIL
    assert home.config["storageTemplate"] == {"enabled": True, "hashVerificationEnabled": True,
                                              "template": immich.TEMPLATE}
    assert home.config["ffmpeg"] == {"crf": 23}  # the rest of the settings untouched
    assert immich.ready() and immich._load()["port"] == 8181


def test_a_job_the_supervisor_already_forgot_counts_as_done(home):
    """Seen on a real system: polling a finished install answered "Job does not exist"."""
    home.jobs_dropped = True
    set_up(home)
    assert home.addons[f"{REPO}_immich"]["state"] == "started"


def test_an_install_interrupted_midway_is_still_ours_on_the_next_try(home):
    """Seen on a real system: the install broke before it finished, then the next try refused
    "Immich is already installed and keeps its photos elsewhere" for NAS Assistant's own one."""
    real_install = immich._install

    async def broken(slug):
        await real_install(slug)  # the add-on store installs it...
        raise immich.SetupError("Job does not exist")  # ...but the answer gets lost

    immich._install = broken
    try:
        asyncio.run(immich.run_setup(True))
    finally:
        immich._install = real_install
    assert immich._job["error"] == "Job does not exist"
    set_up(home)
    db, app = home.addons[f"{REPO}_postgres_latest"], home.addons[f"{REPO}_immich"]
    assert app["options"]["data_location"].startswith("/mnt/") and app["state"] == "started"
    # The database got a password of its own before its first start, never the public default.
    assert db["options"]["POSTGRES_PASSWORD"] != "homeassistant"
    assert app["options"]["DB_PASSWORD"] == db["options"]["POSTGRES_PASSWORD"]


def test_search_and_faces_can_be_turned_on_and_off_later(home):
    set_up(home, search=False)
    light = f"{REPO}_immich_noml"
    assert immich._load()["addon"] == light and not immich.search_on(immich._load())
    secret = home.addons[light]["options"]["JWT_SECRET"]
    asyncio.run(immich.run_search(True))
    assert immich._job["error"] is None, immich._job["error"]
    full = f"{REPO}_immich"
    config = immich._load()
    assert config["addon"] == full and immich.search_on(config) and full in config["installed"]
    options = home.addons[full]["options"]
    # Same disk, same database, same secret: photos, accounts and albums stay as they are.
    assert options["data_location"] == f"/mnt/{UUID}/.immich" and options["JWT_SECRET"] == secret
    assert options["DB_PASSWORD"] == home.addons[light]["options"]["DB_PASSWORD"]
    assert options["DISABLE_MACHINE_LEARNING"] is False and home.addons[full]["state"] == "started"
    # The light one is kept, stopped, and does not start with Home Assistant.
    assert home.addons[light]["state"] == "stopped" and home.addons[light]["boot"] == "manual"
    assert ("immich", "PUT", "/jobs/faceDetection", {"command": "start", "force": False}) in home.calls
    # Off: machine learning off in the add-on, which restarts.
    asyncio.run(immich.run_search(False))
    assert immich._job["error"] is None and not immich.search_on(immich._load())
    assert home.addons[full]["options"]["DISABLE_MACHINE_LEARNING"] is True and home.restarts == 1


def test_postgres_reinstalled_gets_a_new_password_and_an_old_database_is_explained(home, monkeypatch):
    set_up(home, search=False)
    db = f"{REPO}_postgres_latest"
    first = home.addons[db]["options"]["POSTGRES_PASSWORD"]
    # Uninstalled by hand, then installed again by NAS Assistant: a password of its own again.
    del home.addons[db]
    config = immich._load()
    config.pop("api_key")
    immich._save(config)
    set_up(home, search=False)
    second = home.addons[db]["options"]["POSTGRES_PASSWORD"]
    assert second not in ("homeassistant", first)

    # The database it kept from before refuses the new password: Immich restarts over and over.
    async def refused(slug, lines=6):
        return "error: password authentication failed for user \"postgres\"\n  code: '28P01'"
    monkeypatch.setattr(immich, "_log_tail", refused)
    monkeypatch.setattr(immich, "_api", _never_answers)
    t = [0.0]
    monkeypatch.setattr(immich.time, "monotonic", lambda: t.__setitem__(0, t[0] + 20) or t[0])
    monkeypatch.setattr(immich.asyncio, "sleep", _no_sleep)
    with pytest.raises(immich.SetupError, match="kept an old database"):
        asyncio.run(immich._wait_for_immich(f"{REPO}_immich_noml", immich._load()))


async def _never_answers(*args, **kwargs):
    raise immich.ImmichError(0, "not up yet")


async def _no_sleep(seconds):
    return None


def test_an_immich_already_running_restarts_with_the_new_settings(home):
    """Seen on a real system: Immich kept running with the old database password."""
    set_up(home, search=False)
    light = f"{REPO}_immich_noml"
    assert home.addons[light]["state"] == "started"
    config = immich._load()
    config.pop("api_key")  # set up again, e.g. after Postgres was installed again
    immich._save(config)
    home.restarts = 0
    set_up(home, search=False)
    assert home.restarts == 1


def test_cloudflare_houses_back_up_from_outside_through_their_own_domain(home, monkeypatch):
    set_up(home, search=False)
    tunnel = "9074a9fa_cloudflared"
    home.addons[tunnel] = {"options": {"external_hostname": "ha.casafretto.it", "additional_hosts": [
        {"hostname": "router.casafretto.it", "service": "http://192.168.1.1"}]}, "state": "started", "network": {}}
    monkeypatch.setattr(immich, "LAN_IP", "192.168.178.2")
    info = asyncio.run(immich.remote())
    assert info["mode"] == "auto" and info["suggested"] == "foto.casafretto.it"
    home.restarts = 0
    assert asyncio.run(immich.enable_remote("foto.casafretto.it")) == {"url": "https://foto.casafretto.it"}
    hosts = home.addons[tunnel]["options"]["additional_hosts"]
    assert hosts == [{"hostname": "router.casafretto.it", "service": "http://192.168.1.1"},  # kept
                     {"hostname": "foto.casafretto.it", "service": "http://192.168.178.2:8181"}]
    assert home.addons[tunnel]["options"]["external_hostname"] == "ha.casafretto.it"
    assert home.restarts == 1 and immich._load()["remote_url"] == "https://foto.casafretto.it"
    # Again: the same address is not added twice.
    asyncio.run(immich.enable_remote("foto.casafretto.it"))
    assert len(home.addons[tunnel]["options"]["additional_hosts"]) == 2
    with pytest.raises(HTTPException):
        asyncio.run(immich.enable_remote("not an address"))


def test_a_tunnel_managed_on_cloudflares_site_is_never_changed(home):
    set_up(home, search=False)
    tunnel = "9074a9fa_cloudflared"
    home.addons[tunnel] = {"options": {"tunnel_token": "secret-token", "external_hostname": "villaesse.com"},
                           "state": "started", "network": {}}
    info = asyncio.run(immich.remote())
    assert info["mode"] == "manual" and info["suggested"] == "foto.villaesse.com"
    with pytest.raises(HTTPException):
        asyncio.run(immich.enable_remote("foto.villaesse.com"))
    asyncio.run(immich.enable_remote("foto.villaesse.com", manual=True))  # added there by hand
    assert immich._load()["remote_url"] == "https://foto.villaesse.com"
    assert home.addons[tunnel]["options"] == {"tunnel_token": "secret-token", "external_hostname": "villaesse.com"}


def test_without_cloudflared_nothing_is_offered(home):
    set_up(home, search=False)
    assert asyncio.run(immich.remote())["mode"] == "none"


def test_without_search_the_light_immich_is_installed(home):
    set_up(home, search=False)
    app = home.addons[f"{REPO}_immich_noml"]
    assert f"{REPO}_immich" not in home.addons
    assert app["options"]["DISABLE_MACHINE_LEARNING"] is True


def test_a_postgres_already_there_keeps_its_password(home):
    home.repos.append({"slug": REPO, "source": immich.REPOSITORY + ".git"})
    home.addons[f"{REPO}_postgres_15"] = {"options": {"POSTGRES_PASSWORD": "their-own"}, "state": "started",
                                          "network": {}}
    set_up(home)
    assert home.addons[f"{REPO}_postgres_15"]["options"] == {"POSTGRES_PASSWORD": "their-own"}
    assert home.addons[f"{REPO}_immich"]["options"]["DB_PASSWORD"] == "their-own"
    assert f"{REPO}_postgres_latest" not in home.addons
    assert not any(c[:2] == ("POST", "/store/repositories") for c in home.calls)


def test_an_immich_someone_already_uses_is_never_reconfigured(home):
    home.repos.append({"slug": REPO, "source": immich.REPOSITORY})
    home.addons[f"{REPO}_immich"] = {"options": {"data_location": "/share/immich"}, "state": "started",
                                     "network": {"8080/tcp": 8181}}
    asyncio.run(immich.run_setup(True))
    assert "elsewhere" in immich._job["error"]
    assert home.addons[f"{REPO}_immich"]["options"] == {"data_location": "/share/immich"}
    assert not immich.ready()
    assert immich._job["can_take_over"]  # the page offers to let NAS Assistant take over


def test_the_administrator_can_let_nas_assistant_take_over_an_immich_already_there(home):
    home.repos.append({"slug": REPO, "source": immich.REPOSITORY})
    home.addons[f"{REPO}_immich"] = {"options": {"data_location": "/share/immich", "DB_PASSWORD": "homeassistant",
                                                 "JWT_SECRET": "public-default", "env_vars": []},
                                     "state": "stopped", "network": {"8080/tcp": 8181}}
    asyncio.run(immich.run_setup(False))
    assert immich._job["can_take_over"]
    asyncio.run(immich.run_setup(False, take_over=True))
    assert immich._job["error"] is None, immich._job["error"]
    options = home.addons[f"{REPO}_immich"]["options"]
    assert options["data_location"] == f"/mnt/{UUID}/.immich" and options["DISABLE_MACHINE_LEARNING"] is True
    assert immich.ready() and f"{REPO}_immich" in immich._load()["installed"]


def test_trying_again_after_a_failure_reuses_what_was_installed(home):
    home.started_on_nas = False  # e.g. the disk was not given to Immich: it writes nowhere
    immich.START_TIMEOUT, saved = 0, immich.START_TIMEOUT
    try:
        asyncio.run(immich.run_setup(True))
    finally:
        immich.START_TIMEOUT = saved
    assert immich._job["error"] and not immich.ready()
    home.started_on_nas = True
    home.addons[f"{REPO}_immich"]["state"] = "stopped"
    set_up(home)  # the Immich NAS Assistant installed itself may be set up again
    assert immich.ready()


@pytest.mark.parametrize("fstype", ["ntfs", "vfat", ""])
def test_immich_needs_an_ext4_or_exfat_disk(home, monkeypatch, fstype):
    monkeypatch.setattr(immich, "nas_disk", lambda: {"uuid": UUID, "fstype": fstype})
    asyncio.run(immich.run_setup(True))
    assert immich._job["error"]
    assert not home.addons


def test_only_administrators_set_it_up(client, home, alice):
    assert client.post("/api/immich/setup", headers=alice, json={"search": "1"}).status_code == 403
    assert client.get("/api/immich", headers=alice).json()["can_install"] is False


def test_status_before_setup_tells_the_administrator_what_to_expect(client, home, admin):
    info = client.get("/api/immich", headers=admin).json()
    assert info["setup"] == "none" and info["can_install"] is True
    assert info["disk_ok"] is True and info["search_default"] is True
    assert info["app_qr_svg"].startswith("<svg") and info["app_qr"].endswith("/immich/app") or \
        info["app_qr"] == immich.APPS["ios"]


def activate(client, who="alice1"):
    response = client.post("/api/immich/activate", headers=as_user(who))
    assert response.status_code == 200, response.text
    return response.json()


def test_each_user_gets_an_account_whose_photos_land_in_their_space(client, home, alice):
    set_up(home)
    creds = activate(client)
    person = home.people[0]
    assert person["storageLabel"] == "alice1"  # Immich files them in library/alice1/…
    assert creds["email"] == person["email"] == "alice1@nas-assistant.local"
    assert creds["password"] == person["password"] and len(creds["password"]) == 19
    assert person["shouldChangePassword"] is False and person["notify"] is False
    assert creds["server"].endswith(":8181")
    assert (NAS / "users" / "alice1" / "Immich").is_dir()
    assert (NAS / ".immich" / "library" / "alice1").is_dir()
    info = client.get("/api/immich", headers=alice).json()
    assert info["active"] and info["email"] == creds["email"]
    assert "password" not in info and "api_key" not in str(info)


def test_twice_is_once(client, home, alice):
    set_up(home)
    activate(client)
    assert client.post("/api/immich/activate", headers=alice).status_code == 409
    assert len(home.people) == 1


def test_an_own_folder_named_immich_is_never_hidden(client, home, alice):
    set_up(home)
    mine = NAS / "users" / "alice1" / "Immich"
    mine.mkdir(parents=True, exist_ok=True)
    (mine / "notes.txt").write_text("mine")
    assert client.post("/api/immich/activate", headers=alice).status_code == 409
    assert (mine / "notes.txt").read_text() == "mine"


def test_emails_never_clash(client, home):
    set_up(home)
    home.people.append({"id": "im-0", "email": "bob1@nas-assistant.local", "storageLabel": "someone-else"})
    assert activate(client, "bob1")["email"] == "bob12@nas-assistant.local"


def test_an_account_made_before_is_kept(client, home):
    set_up(home)
    home.people.append({"id": "im-old", "email": "alice@nas-assistant.local", "storageLabel": "alice1"})
    creds = activate(client)
    assert len(home.people) == 1 and creds["email"] == "alice@nas-assistant.local"
    assert home.people[0]["password"] == creds["password"]


def test_a_new_password_when_it_is_forgotten(client, home, alice):
    set_up(home)
    first = activate(client)
    second = client.post("/api/immich/password", headers=alice).json()
    assert second["password"] != first["password"] == first["password"]
    assert home.people[0]["password"] == second["password"]


def test_the_guide_ticks_off_phone_and_first_photos(client, home, alice):
    set_up(home)
    activate(client)
    assert client.get("/api/immich", headers=alice).json()["progress"] == {"phone": None, "photos": 0, "videos": 0}
    home.sessions["im-1"] = [{"appVersion": None, "deviceType": "Chrome", "updatedAt": "1"},
                             {"appVersion": "2.4.0", "deviceType": "iOS", "deviceOS": "iOS", "updatedAt": "2"}]
    home.stats["im-1"] = {"images": 12, "videos": 3, "total": 15}
    assert client.get("/api/immich", headers=alice).json()["progress"] == {"phone": "iOS", "photos": 12, "videos": 3}


def test_the_immich_folder_is_read_only(client, home, alice):
    set_up(home)
    activate(client)
    photo = NAS / "users" / "alice1" / "Immich" / "2026" / "12"
    photo.mkdir(parents=True)
    (photo / "IMG_0001.HEIC").write_bytes(b"photo")
    (NAS / "users" / "alice1" / "Notes").mkdir(exist_ok=True)
    tries = [
        client.post("/api/upload", headers=alice, data={"space": "personal", "path": "Immich/2026"},
                    files={"file": ("x.jpg", b"x")}),
        client.post("/api/folders", headers=alice, data={"space": "personal", "path": "Immich", "name": "New"}),
        client.post("/api/rename", headers=alice, data={"space": "personal", "path": "Immich", "name": "Mine"}),
        client.post("/api/rename", headers=alice, data={"space": "personal", "path": "immich/2026/12/IMG_0001.HEIC",
                                                         "name": "a.heic"}),
        client.post("/api/move", headers=alice, data={"space": "personal", "path": "Immich/2026/12/IMG_0001.HEIC",
                                                       "to_space": "personal", "to_path": "Notes"}),
        client.post("/api/move", headers=alice, data={"space": "personal", "path": "Notes",
                                                       "to_space": "personal", "to_path": "Immich"}),
        client.delete("/api/files", headers=alice, params={"space": "personal", "path": "Immich"}),
    ]
    assert [r.status_code for r in tries] == [403] * len(tries), [r.text for r in tries]
    assert "Immich app" in tries[0].json()["detail"]
    assert (photo / "IMG_0001.HEIC").read_bytes() == b"photo"
    # …while it can be read and downloaded like everything else.
    names = [e["name"] for e in client.get("/api/files", headers=alice, params={"space": "personal"}).json()["entries"]]
    assert "Immich" in names
    r = client.get("/api/download", headers=alice, params={"space": "personal", "path": "Immich/2026/12/IMG_0001.HEIC"})
    assert r.status_code == 200 and r.content == b"photo"


def test_other_users_and_the_family_space_are_not_affected(client, home, bob):
    set_up(home)
    activate(client)  # alice
    r = client.post("/api/folders", headers=bob, data={"space": "personal", "path": "", "name": "Immich"})
    assert r.status_code == 200, r.text
    r = client.post("/api/folders", headers=bob, data={"space": "family", "path": "", "name": "Immich"})
    assert r.status_code == 200, r.text
    shutil.rmtree(NAS / "family" / "Immich", ignore_errors=True)


def test_the_nightly_backup_copies_the_photos_once(home):
    for made_again in ("library/alice1/2026/a.jpg", "thumbs/x/y.webp", "encoded-video/x/y.mp4", "upload/x/y.jpg"):
        assert backup._excluded(".immich/" + made_again)
    assert not backup._excluded(".immich/backups/immich-db-backup.sql.gz")
    assert not backup._excluded("users/alice1/Immich/2026/12/IMG_0001.HEIC")


def test_the_qr_code_leads_to_the_right_store(client):
    iphone = client.get("/immich/app", headers={"user-agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0)"},
                        follow_redirects=False)
    android = client.get("/immich/app", headers={"user-agent": "Mozilla/5.0 (Linux; Android 15)"},
                         follow_redirects=False)
    desk = client.get("/immich/app", headers={"user-agent": "Mozilla/5.0 (Macintosh)"})
    assert iphone.headers["location"] == immich.APPS["ios"]
    assert android.headers["location"] == immich.APPS["android"]
    assert desk.status_code == 200 and immich.APPS["ios"] in desk.text and immich.APPS["android"] in desk.text


def test_connect_an_immich_set_up_by_hand(client, home, admin):
    home.repos.append({"slug": REPO, "source": immich.REPOSITORY})
    home.addons[f"{REPO}_immich"] = {"options": {"data_location": "/share/immich"}, "state": "started",
                                     "network": {"8080/tcp": 8181}}
    home.keys.append("their-key")
    r = client.post("/api/immich/key", headers=admin, json={"key": "their-key"})
    assert r.status_code == 409  # its photos are not on the NAS disk
    home.addons[f"{REPO}_immich"]["options"]["data_location"] = f"/mnt/{UUID}/.immich"
    assert client.post("/api/immich/key", headers=admin, json={"key": "wrong"}).status_code == 400
    assert client.post("/api/immich/key", headers=admin, json={"key": "their-key"}).status_code == 200
    assert immich.ready()


def test_a_setup_cut_short_after_the_admin_account_logs_in_again(home):
    real = home.api
    calls = {"n": 0}

    async def flaky(method, path, body=None, **kw):
        if path == "/system-config" and method == "PUT" and not calls["n"]:
            calls["n"] += 1
            raise immich.ImmichError(0, "Immich is not reachable (ClientConnectorError)")
        return await real(method, path, body, **kw)
    immich._api = flaky  # restored by the fixture's monkeypatch of _api
    asyncio.run(immich.run_setup(True))
    assert immich._job["error"] and not immich.ready()  # no key saved while the setup is unfinished
    set_up(home)  # the administrator Immich already has is NAS Assistant's own: it logs in again
    assert immich.ready() and home.config["storageTemplate"]["enabled"] is True


# --- Deleting Immich photos from NAS Assistant: through Immich's own trash ---------

def listed(client, who, path):
    r = client.get("/api/files", headers=as_user(who), params={"space": "personal", "path": path})
    return [e["name"] for e in r.json()["entries"]]


def in_trash(client, who="alice1"):
    r = client.get("/api/trash", headers=as_user(who))
    assert r.status_code == 200, r.text
    return r.json()


def delete(client, path, who="alice1"):
    return client.delete("/api/files", headers=as_user(who), params={"space": "personal", "path": path})


def test_turning_immich_on_keeps_a_key_of_the_user_for_deleting(client, home):
    set_up(home)
    activate(client)
    account = immich.linked("alice1")
    assert home.user_keys[account["api_key"]] == account["immich_id"]
    assert client.get("/api/immich", headers=as_user("alice1")).json()["can_delete"] is True
    # Only what deleting needs, and no session left behind.
    assert ("immich", "POST", "/auth/logout", None) in home.calls


def test_deleting_an_immich_photo_puts_it_in_immichs_trash(client, home, alice):
    set_up(home)
    activate(client)
    photo = home.add_photo("alice1", "2026/12/IMG_0001.HEIC")
    home.add_photo("alice1", "2026/12/IMG_0002.HEIC")
    r = delete(client, "Immich/2026/12/IMG_0001.HEIC")
    assert r.status_code == 200, r.text
    item_id = r.json()["id"]
    assert item_id == immich.TRASH_PREFIX + photo["id"]
    # In Immich's trash (the app shows it there too); the file is Immich's to remove.
    assert photo["isTrashed"] is True
    assert (NAS / ".immich" / "library" / "alice1" / "2026/12/IMG_0001.HEIC").exists()
    # Gone from the folder and the gallery, in Recently deleted with everything else.
    assert listed(client, "alice1", "Immich/2026/12") == ["IMG_0002.HEIC"]
    gallery = client.get("/api/photos", headers=alice, params={"space": "personal"}).json()["items"]
    assert [i["path"] for i in gallery if i["path"].startswith("Immich/")] == ["Immich/2026/12/IMG_0002.HEIC"]
    trash = in_trash(client)
    assert trash["immich_ok"] is True
    [item] = trash["items"]
    assert item["id"] == item_id and item["name"] == "IMG_0001.HEIC" and item["immich"] is True
    assert item["path"] == "Immich/2026/12/IMG_0001.HEIC" and item["expires"] - item["deleted"] == 30 * 86400
    assert client.get("/api/home", headers=alice).json()["trash"] == 1
    # Undo / Restore: out of Immich's trash, back in the folder.
    r = client.post("/api/trash/restore", headers=alice, data={"id": item_id})
    assert r.status_code == 200, r.text
    assert r.json()["path"] == "Immich/2026/12/IMG_0001.HEIC"
    assert photo["isTrashed"] is False
    assert sorted(listed(client, "alice1", "Immich/2026/12")) == ["IMG_0001.HEIC", "IMG_0002.HEIC"]
    assert in_trash(client)["items"] == []


def test_deleting_for_good_goes_through_immich_too(client, home, alice):
    set_up(home)
    activate(client)
    photo = home.add_photo("alice1", "2026/12/IMG_0001.HEIC")
    item_id = delete(client, "Immich/2026/12/IMG_0001.HEIC").json()["id"]
    assert client.delete("/api/trash", headers=alice, params={"id": item_id}).status_code == 200
    assert photo not in home.assets
    assert not (NAS / "users" / "alice1" / "Immich" / "2026/12/IMG_0001.HEIC").exists()
    assert in_trash(client)["items"] == []


def test_empty_trash_empties_immichs_trash_too(client, home, alice):
    set_up(home)
    activate(client)
    home.add_photo("alice1", "2026/12/IMG_0001.HEIC")
    (NAS / "users" / "alice1" / "notes.txt").write_text("x")
    assert delete(client, "Immich/2026/12/IMG_0001.HEIC").status_code == 200
    assert delete(client, "notes.txt").status_code == 200  # one Delete for every file
    assert len(in_trash(client)["items"]) == 2
    assert client.delete("/api/trash", headers=alice, params={"all": "1"}).status_code == 200
    assert home.assets == [] and in_trash(client)["items"] == []


def test_a_live_photo_goes_to_the_trash_with_its_video(client, home):
    set_up(home)
    activate(client)
    photo = home.add_photo("alice1", "2026/12/IMG_0003.HEIC", motion="2026/12/IMG_0003.MOV")
    # Deleting the short video deletes the Live Photo: both files leave the folder together.
    r = delete(client, "Immich/2026/12/IMG_0003.MOV")
    assert r.status_code == 200, r.text
    assert r.json()["id"] == immich.TRASH_PREFIX + photo["id"] and photo["isTrashed"]
    assert listed(client, "alice1", "Immich/2026/12") == []
    [item] = in_trash(client)["items"]
    assert item["name"] == "IMG_0003.HEIC" and item["size"] == len(b"photo") + len(b"video")


def test_photos_deleted_in_the_immich_app_show_in_recently_deleted(client, home):
    set_up(home)
    activate(client)
    photo = home.add_photo("alice1", "2026/12/IMG_0001.HEIC")
    photo["isTrashed"] = True  # deleted on the phone
    [item] = in_trash(client)["items"]
    assert item["id"] == immich.TRASH_PREFIX + photo["id"]
    assert listed(client, "alice1", "Immich/2026/12") == []
    photo["isTrashed"] = False  # put back in the app: it shows again here
    assert in_trash(client)["items"] == []
    assert listed(client, "alice1", "Immich/2026/12") == ["IMG_0001.HEIC"]


def test_photos_in_immichs_trash_stay_hidden_after_a_restart(client, home):
    set_up(home)
    activate(client)
    home.add_photo("alice1", "2026/12/IMG_0001.HEIC")
    assert delete(client, "Immich/2026/12/IMG_0001.HEIC").status_code == 200
    storage.HIDDEN.clear()
    immich.on_start()  # before Immich answers
    assert listed(client, "alice1", "Immich/2026/12") == []


def test_a_file_immich_doesnt_know_is_never_deleted(client, home):
    set_up(home)
    activate(client)
    stray = NAS / "users" / "alice1" / "Immich" / "2026" / "12" / "stray.jpg"
    stray.parent.mkdir(parents=True, exist_ok=True)
    stray.write_bytes(b"x")
    r = delete(client, "Immich/2026/12/stray.jpg")
    assert r.status_code == 409 and "Immich doesn't know" in r.json()["detail"]
    assert stray.exists()
    # Nor the Immich folder itself, or its folders.
    assert delete(client, "Immich").status_code == 403
    assert delete(client, "Immich/2026").status_code == 409


def test_other_peoples_photos_cant_be_deleted(client, home):
    set_up(home)
    activate(client)
    activate(client, "bob1")
    theirs = home.add_photo("alice1", "2026/12/IMG_0001.HEIC")
    assert delete(client, "Immich/2026/12/IMG_0001.HEIC", who="bob1").status_code == 404  # not in bob's space
    assert theirs["isTrashed"] is False


def test_an_account_made_before_is_linked_once_with_a_new_password(client, home, alice):
    set_up(home)
    activate(client)
    config = immich._load()
    config["users"]["alice1"].pop("api_key")  # made by 1.1, which kept no key
    immich._save(config)
    home.add_photo("alice1", "2026/12/IMG_0001.HEIC")
    r = delete(client, "Immich/2026/12/IMG_0001.HEIC")
    assert r.status_code == 409 and r.json()["detail"] == immich.LINK_NEEDED
    assert client.get("/api/immich", headers=alice).json()["can_delete"] is False
    r = client.post("/api/immich/link", headers=alice)
    assert r.status_code == 200, r.text
    assert r.json()["password"]  # shown once, like any new password
    assert delete(client, "Immich/2026/12/IMG_0001.HEIC").status_code == 200


def test_a_key_deleted_in_immich_asks_to_link_again(client, home):
    set_up(home)
    activate(client)
    home.add_photo("alice1", "2026/12/IMG_0001.HEIC")
    home.user_keys.clear()
    r = delete(client, "Immich/2026/12/IMG_0001.HEIC")
    assert r.status_code == 409 and r.json()["detail"] == immich.LINK_NEEDED
    assert not immich.can_delete("alice1")


def test_recently_deleted_still_opens_when_immich_is_down(client, home):
    set_up(home)
    activate(client)
    (NAS / "users" / "alice1" / "notes.txt").write_text("x")
    assert delete(client, "notes.txt").status_code == 200

    async def down(*args, **kwargs):
        raise immich.ImmichError(0, "Immich is not reachable (ClientConnectorError)")
    immich._api = down  # restored by the fixture's monkeypatch of _api
    trash = in_trash(client)
    assert trash["immich_ok"] is False and [i["name"] for i in trash["items"]] == ["notes.txt"]
    client.delete("/api/trash", headers=as_user("alice1"), params={"all": "1"})


def test_favorites_of_a_live_photo_come_back_with_it(client, home, alice):
    set_up(home)
    activate(client)
    home.add_photo("alice1", "2026/12/IMG_0003.HEIC", motion="2026/12/IMG_0003.MOV")
    for path in ("Immich/2026/12/IMG_0003.HEIC", "Immich/2026/12/IMG_0003.MOV"):
        r = client.post("/api/favorites", headers=alice, data={"space": "personal", "path": path, "favorite": "1"})
        assert r.status_code == 200, r.text
    item_id = delete(client, "Immich/2026/12/IMG_0003.HEIC").json()["id"]
    assert client.get("/api/favorites", headers=alice).json()["entries"] == []
    assert client.post("/api/trash/restore", headers=alice, data={"id": item_id}).status_code == 200
    favs = sorted(e["path"] for e in client.get("/api/favorites", headers=alice).json()["entries"])
    assert favs == ["Immich/2026/12/IMG_0003.HEIC", "Immich/2026/12/IMG_0003.MOV"]


# --- People and search in Photos ---------------------------------------------------------------

def _faces(home, owner="im-1"):
    """Two photos with Alice's mum in them, one with the beach; Immich found her face."""
    mum1 = home.add_photo("alice1", "2026/07/IMG_0101.HEIC")
    mum2 = home.add_photo("alice1", "2026/08/IMG_0102.HEIC")
    beach = home.add_photo("alice1", "2026/08/IMG_0103.HEIC")
    beach["shows"] = ["spiaggia", "mare"]
    mum2["shows"] = ["spiaggia"]
    home.faces.append({"id": "aaaaaaaa-0000-0000-0000-000000000001", "ownerId": owner, "name": "",
                       "isHidden": False, "isFavorite": False, "assets": [mum1["id"], mum2["id"]]})
    media.forget("alice1")
    return mum1, mum2, beach


def test_the_people_immich_found_show_in_photos_with_their_photos(client, home, alice):
    set_up(home)
    activate(client)
    _faces(home)
    info = client.get("/api/immich/discover", headers=alice).json()
    assert info["active"] and info["search"] and info["faces"] and not info["link_needed"]
    assert info["people"] == [{"id": "aaaaaaaa-0000-0000-0000-000000000001", "name": "", "hidden": False,
                               "favorite": False}]
    person = info["people"][0]["id"]
    photos = client.get(f"/api/immich/people/{person}/photos", headers=alice).json()
    # The same items as the gallery's (the viewer, the TV, favorites and deleting work as there)
    assert sorted(i["path"] for i in photos["items"]) == ["Immich/2026/07/IMG_0101.HEIC", "Immich/2026/08/IMG_0102.HEIC"]
    takens = [i["taken"] for i in photos["items"]]
    assert takens == sorted(takens, reverse=True)  # newest first
    assert {"name", "kind", "taken", "size", "v", "fav"} <= set(photos["items"][0])
    assert photos["total"] == 2 and photos["images"] == 2
    face = client.get(f"/api/immich/people/{person}/thumb", headers=alice)
    assert face.status_code == 200 and face.content == b"face-" + person.encode()
    assert face.headers["content-type"] == "image/jpeg" and "private" in face.headers["cache-control"]
    # Named here, named in Immich too
    assert client.post(f"/api/immich/people/{person}", data={"name": " Mamma "}, headers=alice).json()["name"] == "Mamma"
    assert home.faces[0]["name"] == "Mamma"
    # Hidden: out of the row (her photos stay)
    client.post(f"/api/immich/people/{person}", data={"hidden": "1"}, headers=alice)
    info = client.get("/api/immich/discover", headers=alice).json()
    assert info["people"] == [] and info["hidden"] == 1
    assert client.get(f"/api/immich/people/{person}/photos", headers=alice).json()["total"] == 2


SELENE = "aaaaaaaa-0000-0000-0000-000000000001"
SELENE2 = "aaaaaaaa-0000-0000-0000-000000000002"
BOBS = "bbbbbbbb-0000-0000-0000-000000000001"


def _two_faces_of_one_person(home):
    """Immich found Selene twice: one face named, one not, in different photos."""
    mum1, mum2, beach = _faces(home)
    home.faces[0]["name"] = "Selene"
    home.faces.append({"id": SELENE2, "ownerId": "im-1", "name": "", "isHidden": False, "isFavorite": False,
                       "assets": [beach["id"]]})
    return mum1, mum2, beach


def test_a_name_already_given_is_found_to_ask_if_it_is_the_same_person(client, home, alice):
    set_up(home)
    activate(client)
    _two_faces_of_one_person(home)
    found = client.get("/api/immich/people/named", params={"name": "  selene ", "except_id": SELENE2},
                       headers=alice).json()["person"]
    assert found["id"] == SELENE and found["name"] == "Selene"
    # Not herself, and not a name nobody has
    assert client.get("/api/immich/people/named", params={"name": "Selene", "except_id": SELENE},
                      headers=alice).json()["person"] is None
    assert client.get("/api/immich/people/named", params={"name": "Mario"}, headers=alice).json()["person"] is None
    # A hidden person with that name counts too
    home.faces[0]["isHidden"] = True
    assert client.get("/api/immich/people/named", params={"name": "Selene", "except_id": SELENE2},
                      headers=alice).json()["person"]["id"] == SELENE


def test_two_faces_of_the_same_person_become_one(client, home, alice):
    set_up(home)
    activate(client)
    _two_faces_of_one_person(home)
    r = client.post(f"/api/immich/people/{SELENE}/merge", data={"ids": SELENE2}, headers=alice)
    assert r.status_code == 200, r.text
    assert r.json()["person"] == {"id": SELENE, "name": "Selene", "hidden": False, "favorite": False}
    assert r.json()["merged"] == [SELENE2]
    merges = [c for c in home.calls if c[:3] == ("immich", "POST", "/people/merge")]
    assert merges[-1][3] == {"ids": [SELENE, SELENE2]}  # the one that stays comes first
    info = client.get("/api/immich/discover", headers=alice).json()
    assert [p["id"] for p in info["people"]] == [SELENE]
    photos = client.get(f"/api/immich/people/{SELENE}/photos", headers=alice).json()
    assert photos["total"] == 3  # her photos from both faces


def test_merging_into_an_unnamed_face_keeps_the_name(client, home, alice):
    set_up(home)
    activate(client)
    _two_faces_of_one_person(home)
    home.old_merge = True  # an older Immich: the other way of asking
    r = client.post(f"/api/immich/people/{SELENE2}/merge", data={"ids": SELENE}, headers=alice)
    assert r.status_code == 200 and r.json()["person"]["name"] == "Selene"
    assert any(c[:3] == ("immich", "POST", f"/people/{SELENE2}/merge") for c in home.calls)


def test_only_ones_own_people_are_merged(client, home, alice):
    set_up(home)
    activate(client)
    _two_faces_of_one_person(home)
    home.faces.append({"id": BOBS, "ownerId": "im-2", "name": "Bob", "isHidden": False, "isFavorite": False,
                       "assets": []})
    r = client.post(f"/api/immich/people/{SELENE}/merge", data={"ids": BOBS}, headers=alice)
    assert r.status_code == 404 and len(home.faces) == 3
    assert client.post(f"/api/immich/people/{SELENE}/merge", data={"ids": SELENE}, headers=alice).status_code == 400
    assert client.post(f"/api/immich/people/{SELENE}/merge", data={"ids": "../x"}, headers=alice).status_code == 400


def test_a_key_without_the_right_to_merge_asks_to_link_once(client, home, alice):
    set_up(home)
    activate(client)
    _two_faces_of_one_person(home)
    old = next(iter(home.user_keys))
    home.key_perms[old] = ["asset.read", "asset.view", "asset.delete", "person.read", "person.update"]  # 1.2.30
    assert len(client.get("/api/immich/discover", headers=alice).json()["people"]) == 2  # people still show
    r = client.post(f"/api/immich/people/{SELENE}/merge", data={"ids": SELENE2}, headers=alice)
    assert r.status_code == 409 and r.json()["detail"] == immich.PEOPLE_LINK_NEEDED
    assert client.post("/api/immich/link", headers=alice).status_code == 200
    assert "person.merge" in home.key_perms[next(iter(home.user_keys))]
    assert client.post(f"/api/immich/people/{SELENE}/merge", data={"ids": SELENE2}, headers=alice).status_code == 200


def test_search_finds_photos_by_what_they_show_and_files_by_name(client, home, alice):
    set_up(home)
    activate(client)
    _, mum2, beach = _faces(home)
    mine = NAS / "users" / "alice1" / "Foto"
    mine.mkdir(parents=True, exist_ok=True)
    (mine / "spiaggia di Eraclea.jpg").write_bytes(b"jpg")  # not in Immich: found by its name
    media.forget("alice1")
    found = client.get("/api/immich/search", params={"q": "  Spiaggia "}, headers=alice).json()
    paths = [i["path"] for i in found["items"]]
    assert paths[0] == "Foto/spiaggia di Eraclea.jpg"
    assert sorted(paths[1:]) == ["Immich/2026/08/IMG_0102.HEIC", "Immich/2026/08/IMG_0103.HEIC"]
    asked = [c for c in home.calls if c[:3] == ("immich", "POST", "/search/smart")]
    assert asked and asked[-1][3]["query"] == "Spiaggia" and asked[-1][3]["page"] == 1
    assert client.get("/api/immich/search", params={"q": "neve"}, headers=alice).json()["items"] == []
    mine.joinpath("spiaggia di Eraclea.jpg").unlink()
    media.forget("alice1")


def test_many_results_come_in_pages_and_stop_at_the_best(client, home, alice, monkeypatch):
    set_up(home)
    activate(client)
    for n in range(7):
        home.add_photo("alice1", f"2026/08/IMG_{n:04d}.HEIC")["shows"] = ["mare"]
    media.forget("alice1")
    monkeypatch.setattr(immich, "SEARCH_PAGE", 3)
    monkeypatch.setattr(immich, "SEARCH_MAX", 5)
    found = client.get("/api/immich/search", params={"q": "mare"}, headers=alice).json()
    assert found["total"] == 5
    pages = [c[3]["page"] for c in home.calls if c[:3] == ("immich", "POST", "/search/smart")]
    assert pages == [1, 2]


def test_a_key_from_before_asks_to_link_once_then_people_show_and_the_old_key_goes(client, home, alice):
    set_up(home)
    activate(client)
    _faces(home)
    old = next(iter(home.user_keys))
    home.key_perms[old] = ["asset.read", "asset.view", "asset.delete"]  # made before 1.2.30
    info = client.get("/api/immich/discover", headers=alice).json()
    assert info["link_needed"] and info["people"] == [] and info["search"]
    r = client.get("/api/immich/people/aaaaaaaa-0000-0000-0000-000000000001/photos", headers=alice)
    assert r.status_code == 200  # photos of a person are searched with asset.read: fine
    r = client.get("/api/immich/people/aaaaaaaa-0000-0000-0000-000000000001/thumb", headers=alice)
    assert r.status_code == 409 and r.json()["detail"] == immich.PEOPLE_LINK_NEEDED
    assert client.post("/api/immich/link", headers=alice).status_code == 200
    assert old not in home.user_keys and len(home.user_keys) == 1  # one key per person in Immich
    new = next(iter(home.user_keys))
    assert "person.read" in home.key_perms[new] and immich.linked("alice1")["key_permissions"] == immich.KEY_PERMISSIONS
    assert len(client.get("/api/immich/discover", headers=alice).json()["people"]) == 1
    # Deleting still works with the new key
    assert delete(client, "Immich/2026/07/IMG_0101.HEIC").status_code == 200


def test_with_machine_learning_off_search_and_faces_say_so(client, home, alice):
    set_up(home, search=False)
    activate(client)
    _faces(home)
    info = client.get("/api/immich/discover", headers=alice).json()
    assert info["active"] and not info["search"] and not info["faces"] and info["people"] == []
    r = client.get("/api/immich/search", params={"q": "spiaggia"}, headers=alice)
    assert r.status_code == 409 and r.json()["detail"] == immich.SEARCH_OFF
    # A file name still finds its file
    assert client.get("/api/immich/search", params={"q": "IMG_0103"}, headers=alice).json()["total"] == 1


def test_nobody_sees_another_persons_people_or_gets_them_without_immich(client, home, alice, bob):
    set_up(home)
    activate(client)
    _faces(home)
    assert client.get("/api/immich/discover", headers=bob).json() == {"active": False, "can_activate": True}  # offered, nothing shown
    person = "aaaaaaaa-0000-0000-0000-000000000001"
    assert client.get(f"/api/immich/people/{person}/thumb", headers=bob).status_code == 409  # no Immich: no key
    activate(client, "bob1")
    assert client.get(f"/api/immich/people/{person}/thumb", headers=bob).status_code == 404
    assert client.post(f"/api/immich/people/{person}", data={"name": "x"}, headers=bob).status_code == 404
    assert client.get(f"/api/immich/people/{person}/photos", headers=bob).json()["items"] == []
    assert client.get("/api/immich/people/../thumb", headers=alice).status_code in (400, 404)
    assert client.get("/api/immich/people/not-an-id/photos", headers=alice).status_code == 400
    # The administrator's key never reads anybody's people or photos: the fake Immich answers
    # those only to a user's own key (401 otherwise), and every call above went through.
    assert not set(home.keys) & set(home.user_keys)


def test_photos_in_immichs_trash_never_come_back_in_results(client, home, alice):
    set_up(home)
    activate(client)
    mum1, mum2, beach = _faces(home)
    assert delete(client, "Immich/2026/08/IMG_0102.HEIC").status_code == 200
    media.forget("alice1")
    person = "aaaaaaaa-0000-0000-0000-000000000001"
    paths = [i["path"] for i in client.get(f"/api/immich/people/{person}/photos", headers=alice).json()["items"]]
    assert paths == ["Immich/2026/07/IMG_0101.HEIC"]
    found = client.get("/api/immich/search", params={"q": "spiaggia"}, headers=alice).json()
    assert [i["path"] for i in found["items"]] == ["Immich/2026/08/IMG_0103.HEIC"]


def test_the_face_of_a_person_can_come_from_a_sharper_photo(client, home, alice):
    set_up(home)
    activate(client)
    mum1, mum2, beach = _faces(home)
    person = "aaaaaaaa-0000-0000-0000-000000000001"
    r = client.post(f"/api/immich/people/{person}/face", data={"path": "Immich/2026/08/IMG_0102.HEIC"}, headers=alice)
    assert r.status_code == 200, r.text
    assert home.faces[0]["featureFaceAssetId"] == mum2["id"]
    # A photo she isn't in, or a file Immich doesn't know: said so, nothing changes
    r = client.post(f"/api/immich/people/{person}/face", data={"path": "Immich/2026/08/IMG_0103.HEIC"}, headers=alice)
    assert r.status_code == 400 and r.json()["detail"] == immich.FACE_NOT_IN_PHOTO
    r = client.post(f"/api/immich/people/{person}/face", data={"path": "Immich/2026/08/none.HEIC"}, headers=alice)
    assert r.status_code == 404
    assert home.faces[0]["featureFaceAssetId"] == mum2["id"]
    assert client.post(f"/api/immich/people/{person}/face", data={"path": "../x.jpg"}, headers=alice).status_code in (400, 404)
    assert client.post("/api/immich/people/not-an-id/face", data={"path": "Immich/2026/08/IMG_0102.HEIC"},
                       headers=alice).status_code == 400


def test_someone_without_immich_yet_is_offered_faces_and_search(client, home, alice, bob):
    set_up(home)
    activate(client)  # alice has her account
    assert client.get("/api/immich/discover", headers=bob).json() == {"active": False, "can_activate": True}
    assert client.get("/api/immich/discover", headers=alice).json()["active"]
