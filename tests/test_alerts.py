"""Alerts: a failing disk or a failed backup reaches Home Assistant and the phones once, and
leaves when the problem is over."""

import asyncio

import pytest

from nas_assistant.app import alerts, backup, health


@pytest.fixture
def ha(tmp_path, monkeypatch):
    """A fake Home Assistant: two phones, and every call it gets."""
    calls = []
    monkeypatch.setattr(alerts, "FILE", tmp_path / "alerts.json")

    async def core(method, path, body=None):
        calls.append((method, path, body))
        if path == "/services":
            return [{"domain": "notify", "services": {"mobile_app_iphone_di_salvatore": {}, "mobile_app_pixel_selene": {},
                                                      "mobile_app_apple_tv": {}, "mobile_app_mac_di_selene": {},
                                                      "mobile_app_ipad_di_salvatore": {}, "persistent_notification": {}}},
                    {"domain": "light", "services": {"turn_on": {}}}]
        if path == "/config":
            return {"language": "it-IT"}
        return {}
    monkeypatch.setattr(alerts, "_core", core)
    return calls


def _pushes(calls):
    return [path for method, path, body in calls if path.startswith("/services/notify/")]


def test_a_failing_disk_is_told_once_and_cleared_when_fine(ha):
    result = {"state": "failing", "reasons": ["pending", "hot"]}
    asyncio.run(health._tell("/dev/sdb", "WD Elements 2621", result))
    asyncio.run(health._tell("/dev/sdc", "WD Elements 2621", result))  # same disk, another name: not again
    assert _pushes(ha) == ["/services/notify/mobile_app_iphone_di_salvatore", "/services/notify/mobile_app_pixel_selene"]
    bell = [b for m, p, b in ha if p == "/services/persistent_notification/create"]
    assert len(bell) == 1 and "settori che non riesce a leggere" in bell[0]["message"]  # in Home Assistant's language
    (alert,) = alerts.active()
    assert alert["level"] == "danger" and alert["key"] == "disk_wd_elements_2621"
    asyncio.run(health._tell("/dev/sdb", "WD Elements 2621", {"state": "good", "reasons": []}))
    assert alerts.active() == []
    assert ("POST", "/services/persistent_notification/dismiss", {"notification_id": "nas_assistant_disk_wd_elements_2621"}) in ha


def test_getting_worse_is_told_again(ha):
    asyncio.run(health._tell("/dev/sdb", "Disk", {"state": "warning", "reasons": ["reallocated"]}))
    asyncio.run(health._tell("/dev/sdb", "Disk", {"state": "failing", "reasons": ["pending"]}))
    assert len(_pushes(ha)) == 4
    asyncio.run(health._tell("/dev/sdb", "Disk", {"state": "unknown", "reasons": ["unreadable"]}))
    assert alerts.active()  # can't read it now: the alert stays


def test_only_the_chosen_phones(ha):
    asyncio.run(alerts.set_phone("mobile_app_pixel_selene", False))
    asyncio.run(alerts.raise_alert("backup_failed", "backup_failed", why="disk full"))
    assert _pushes(ha) == ["/services/notify/mobile_app_iphone_di_salvatore"]
    phones = asyncio.run(alerts.phones())
    assert [(p["name"], p["on"]) for p in phones] == [
        ("Apple TV", False), ("iPad di Salvatore", False), ("iPhone di Salvatore", True), ("Mac di Selene", False),
        ("Pixel Selene", False)]
    with pytest.raises(Exception):
        asyncio.run(alerts.set_phone("mobile_app_unknown", True))


def test_got_it_hides_the_banner(client, admin, alice, ha):
    asyncio.run(alerts.raise_alert("backup_missing", "backup_missing"))
    assert [a["key"] for a in client.get("/api/status", headers=admin).json()["alerts"]] == ["backup_missing"]
    assert "alerts" not in client.get("/api/status", headers=alice).json()  # administrators only
    assert client.post("/api/alerts/seen", data={"key": "backup_missing"}, headers=admin).status_code == 200
    assert client.get("/api/status", headers=admin).json()["alerts"] == []


def test_no_backup_disk_tonight(ha, monkeypatch):
    from nas_assistant.app import grants
    monkeypatch.setattr(backup, "STATE", "none")
    monkeypatch.setattr(grants, "chosen", lambda: {"backup_device": "/dev/disk/by-id/usb-Backup-part1"})
    asyncio.run(backup._nightly())
    assert [a["key"] for a in alerts.active()] == ["backup_missing"]
    monkeypatch.setattr(grants, "chosen", lambda: {})
    alerts._save({})
    asyncio.run(backup._nightly())
    assert alerts.active() == []  # no backup disk chosen: nothing expected, nothing told


def test_a_tap_opens_nas_assistant(ha, monkeypatch):
    monkeypatch.setenv("HOSTNAME", "e290d85b-nas-assistant")
    asyncio.run(alerts.raise_alert("disk_x", "disk_failing", name="X", why="hot"))
    body = next(b for m, p, b in ha if p.startswith("/services/notify/"))
    assert body["data"]["url"] == "/hassio/ingress/e290d85b_nas_assistant"
    assert body["data"]["push"] == {"interruption-level": "time-sensitive"}


@pytest.fixture
def backup_disk(tmp_path, monkeypatch, ha):
    """A NAS disk with a few files, backed up once to a backup disk."""
    from nas_assistant.app import disks
    nas, bak = tmp_path / "nas", tmp_path / "backup"
    (nas / "users/alice1").mkdir(parents=True)
    for i in range(5):
        (nas / f"users/alice1/f{i}.txt").write_bytes(f"file {i}".encode() * 100)
    folder = bak / "NAS Assistant Backup"
    monkeypatch.setattr(disks, "NAS_ROOT", nas)
    monkeypatch.setattr(backup, "STATE", "mounted")
    monkeypatch.setattr(backup, "ROOT", bak)
    monkeypatch.setattr(backup, "FOLDER", folder)
    monkeypatch.setattr(backup, "CURRENT", folder / "current")
    monkeypatch.setattr(backup, "VERSIONS", folder / "versions")
    monkeypatch.setattr(backup, "STATUS_FILE", tmp_path / "backup.json")
    monkeypatch.setattr(backup, "_sources", lambda: [("", nas)])
    assert backup.run()["ok"]
    return nas, folder / "current"


def test_the_backup_check_reads_the_copy_back(backup_disk):
    nas, current = backup_disk
    result = backup.verify()
    assert result["ok"] and result["files"] == 5 and not result["bad"]
    assert backup.status()["verified"]["files"] == 5


def test_a_damaged_copy_is_found_and_copied_again(backup_disk):
    import os
    nas, current = backup_disk
    bad = current / "users/alice1/f3.txt"
    st = bad.stat()
    bad.write_bytes(b"X" * st.st_size)              # same size, same date: a nightly backup wouldn't notice
    os.utime(bad, (st.st_atime, st.st_mtime))
    result = backup.verify()
    assert result["bad"] == ["users/alice1/f3.txt"] and result["repaired"] == 1
    assert bad.read_bytes() == (nas / "users/alice1/f3.txt").read_bytes()
    assert backup.verify()["ok"]


def test_a_file_changed_since_the_backup_is_not_a_fault(backup_disk):
    nas, current = backup_disk
    (nas / "users/alice1/f1.txt").write_bytes(b"newer")
    result = backup.verify()
    assert result["ok"] and result["files"] == 4


def test_previous_versions_of_a_file(backup_disk, client, alice, monkeypatch):
    import os
    nas, current = backup_disk
    doc = nas / "users/alice1/f2.txt"
    first = doc.read_bytes()
    # The file changes twice, with a backup after each change.
    doc.write_bytes(b"second version")
    os.utime(doc, (time_ago(-5), time_ago(-5)))  # a little later than the first
    assert backup.run()["ok"]
    doc.write_bytes(b"third, of now")
    versions = backup.versions(doc)
    # Tonight's copy (the second) and the one the backup replaced (the first)
    assert [v["size"] for v in versions] == [len(b"second version"), len(first)]
    copy = backup.version_file(doc, versions[-1]["id"])
    assert copy.read_bytes() == first
    for bad in ["..", "../current", "", "x/y"]:
        with pytest.raises(Exception):
            backup.version_file(doc, bad)


def time_ago(seconds):
    import time
    return time.time() - seconds


def test_putting_a_version_back(backup_disk, client, alice, monkeypatch):
    from nas_assistant.app import storage
    nas, current = backup_disk
    monkeypatch.setattr(storage, "NAS_ROOT", nas)
    doc = nas / "users/alice1/f4.txt"
    old = doc.read_bytes()
    doc.write_bytes(b"spoiled")
    r = client.get("/api/versions", params={"space": "personal", "path": "f4.txt"}, headers=alice)
    info = r.json()
    assert r.status_code == 200, r.text
    assert info["backup"] and info["versions"]
    vid = info["versions"][0]["id"]
    r = client.post("/api/versions/restore", data={"space": "personal", "path": "f4.txt", "id": vid, "mode": "copy"}, headers=alice)
    assert r.status_code == 200, r.text
    assert (nas / "users/alice1" / r.json()["name"]).read_bytes() == old and doc.read_bytes() == b"spoiled"
    r = client.post("/api/versions/restore", data={"space": "personal", "path": "f4.txt", "id": vid, "mode": "replace"}, headers=alice)
    assert r.status_code == 200 and r.json()["trash_id"]
    assert doc.read_bytes() == old
