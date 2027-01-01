"""Moving the NAS to a bigger disk: the copy, the checks, Immich's name for the disk, and the
old disk, never erased unless asked and checked."""

import asyncio
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from nas_assistant.app import disks, move

from conftest import NAS  # noqa: F401


def _tree(root: Path, files: dict) -> None:
    for rel, data in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


@pytest.fixture
def target(tmp_path, monkeypatch):
    """The new disk, an empty folder; the NAS disk, a fresh one."""
    src, dst = tmp_path / "nas", tmp_path / "move"
    src.mkdir()
    dst.mkdir()
    monkeypatch.setattr(disks, "NAS_ROOT", src)
    monkeypatch.setattr(move, "ROOT", dst)
    monkeypatch.setattr(move, "STATE_FILE", tmp_path / "move.json")
    return src, dst


def test_immich_name_for_the_disk():
    assert move.key_plan("6B27-D209", "exfat") == "uuid"   # the same serial
    assert move.key_plan("6B27-D209", "ext4") == "label"   # ext4 UUIDs are longer: its label
    uuid = "0b6e1c7a-2f8d-4a61-9d3e-5c1f7a2b9e40"
    assert move.key_plan(uuid, "ext4") == "uuid"
    assert move.key_plan(uuid, "exfat") is None            # too long for an exFAT label
    assert move.key_plan("6B27-D209", "ntfs") is None
    assert move.key_plan("", "ntfs") == "none"             # no Immich: anything goes


@pytest.mark.skipif(not shutil.which("rsync"), reason="rsync not installed")
def test_copy_then_last_changes_then_check(target):
    src, dst = target
    _tree(src, {"users/alice1/Documents/a.txt": b"alice", "users/bob1/b.bin": b"b" * 5000,
                "family/photo.jpg": b"jpg", ".trash/alice1/old.txt": b"old",
                ".nas_assistant/settings/shares.json": b"{}", ".nas_assistant/thumbs/x.jpg": b"thumb",
                ".immich/library/alice1/2026/p.jpg": b"immich"})
    _tree(dst, {"something-of-its-own.txt": b"keep"})
    asyncio.run(move._rsync(final=False))
    assert (dst / "users/alice1/Documents/a.txt").read_bytes() == b"alice"
    assert (dst / ".immich/library/alice1/2026/p.jpg").exists()
    assert not (dst / ".nas_assistant/thumbs").exists()       # made again
    # Meanwhile the NAS works: a file changes, one is deleted, one is new.
    (src / "users/alice1/Documents/a.txt").write_bytes(b"alice, again")
    (src / "family/photo.jpg").unlink()
    _tree(src, {"users/bob1/new.txt": b"new"})
    files, size, wrong = move.verify(src, dst)
    assert wrong                                              # not the same yet
    asyncio.run(move._rsync(final=True))
    assert (dst / "users/alice1/Documents/a.txt").read_bytes() == b"alice, again"
    assert not (dst / "family/photo.jpg").exists()
    assert (dst / "users/bob1/new.txt").exists()
    assert (dst / "something-of-its-own.txt").exists()        # what the disk had at its top stays
    files, size, wrong = move.verify(src, dst)
    assert not wrong and files == 6


def test_the_check_finds_a_different_file(target):
    src, dst = target
    _tree(src, {"users/alice1/a.txt": b"12345"})
    _tree(dst, {"users/alice1/a.txt": b"1234"})
    assert move.verify(src, dst)[2] == ["users/alice1/a.txt"]


def test_another_nas_on_the_new_disk_is_never_mixed_in(target):
    src, dst = target
    assert not move.has_other_nas(dst)
    _tree(dst, {"users/carol/c.txt": b"c"})
    assert move.has_other_nas(dst)


def test_the_old_disk_is_erased_only_if_unchanged(target):
    src, dst = target   # after the move the old disk is mounted on /move (dst here)
    _tree(dst, {"users/alice1/a.txt": b"alice", "family/f.txt": b"ff"})
    found = move._files(dst, move.EXCLUDE)
    data = {"files": len(found), "bytes": sum(found.values())}
    assert move._same_as_copied(data) is None
    _tree(dst, {"users/alice1/new.txt": b"added later"})
    assert "changed" in move._same_as_copied(data)


def test_erasing_needs_the_typed_word_and_a_finished_move(target):
    with pytest.raises(Exception) as err:
        asyncio.run(move.erase_old("backup", "yes"))
    assert "not confirmed" in str(err.value.detail)
    move.save({"phase": "copying", "old": "/dev/disk/by-id/old"})
    with pytest.raises(Exception) as err:
        asyncio.run(move.erase_old("backup", disks.FORMAT_CONFIRM))
    assert err.value.detail == "Disk not selectable"
    with pytest.raises(Exception):
        asyncio.run(move.erase_old("nas", disks.FORMAT_CONFIRM))


def test_no_disk_changes_while_moving(client, admin, target):
    move.save({"phase": "copying", "device": "/dev/disk/by-id/new"})
    r = client.post("/api/disks/role", data={"id": "/dev/disk/by-id/x", "role": "backup"}, headers=admin)
    assert r.status_code == 409
    r = client.post("/api/disks/move/close", headers=admin)
    assert r.status_code == 409
    move.save({})


def test_status_is_for_administrators(client, alice, admin, target):
    assert client.get("/api/disks/move", headers=alice).status_code == 403
    assert client.get("/api/disks/move", headers=admin).json() == {"phase": None}


def test_a_failed_copy_leaves_the_nas_as_it_was(target, monkeypatch):
    src, dst = target
    _tree(src, {"users/alice1/a.txt": b"a"})
    move.save({"phase": "waiting", "device": "/dev/disk/by-id/new", "key": ""})
    resumed = []

    async def broken(final):
        raise RuntimeError("rsync 11: No space left on device")

    async def resume(data):
        resumed.append(True)
    monkeypatch.setattr(move, "_rsync", broken)
    monkeypatch.setattr(move, "_resume", resume)
    monkeypatch.setattr(move, "_fstype", lambda device: "ext4")
    asyncio.run(move.run())
    state = move.load()
    assert state["phase"] == "failed" and "No space" in state["error"]
    assert not resumed and disks.state() == "mounted"   # never paused: nothing to resume


def test_the_whole_move_then_the_switch(target, monkeypatch):
    src, dst = target
    _tree(src, {"users/alice1/a.txt": b"a", "users/bob1/b.txt": b"bb"})
    move.save({"phase": "waiting", "device": "/dev/disk/by-id/new", "key": ""})
    steps = []

    async def pause(data):
        steps.append("pause")

    async def switch_options(data):
        steps.append(("options", data["device"]))

    async def restart():
        steps.append("restart")
    monkeypatch.setattr(move, "_pause", pause)
    monkeypatch.setattr(move, "_switch_options", switch_options)
    monkeypatch.setattr(move, "_switch_disks", lambda data: steps.append("switch"))
    monkeypatch.setattr(move, "_fstype", lambda device: "ext4")
    from nas_assistant.app import diskadmin
    monkeypatch.setattr(diskadmin, "_restart_soon", restart)

    async def go():
        await move.run()
        await asyncio.sleep(0)
    asyncio.run(go())
    state = move.load()
    assert state["phase"] == "switched", state
    assert state["files"] == 2 and state["bytes"] == 3
    assert steps[:3] == ["pause", "switch", ("options", "/dev/disk/by-id/new")]
    assert (dst / "users/bob1/b.txt").read_bytes() == b"bb"


def _image(tmp_path, fstype):
    img = tmp_path / f"{fstype}.img"
    with open(img, "wb") as f:
        f.truncate(64 * 1024 * 1024)
    cmd = {"exfat": ["mkfs.exfat", str(img)], "ext4": ["mkfs.ext4", "-F", "-q", str(img)]}[fstype]
    subprocess.run(cmd, check=True, capture_output=True)
    return str(img)


def _blkid(img, tag):
    return subprocess.run(["blkid", "-p", "-s", tag, "-o", "value", img], capture_output=True, text=True).stdout.strip()


@pytest.mark.skipif(not (shutil.which("tune.exfat") and shutil.which("mkfs.exfat") and shutil.which("tune2fs")),
                    reason="filesystem tools not installed")
@pytest.mark.parametrize("fstype", ["exfat", "ext4"])
def test_the_new_disk_takes_immichs_name_and_the_old_one_a_new_one(tmp_path, fstype):
    old = _image(tmp_path, "exfat")
    os.rename(old, tmp_path / "old.img")
    old = str(tmp_path / "old.img")
    subprocess.run(["tune.exfat", "-I", "0x6b27d209", old], check=True, capture_output=True)
    assert _blkid(old, "UUID") == "6B27-D209"
    new = _image(tmp_path, fstype)
    key = "6B27-D209"
    plan = move.key_plan(key, fstype)
    was = move.new_serial(old)
    assert was == key and _blkid(old, "UUID") != key
    move.set_key(new, key, plan)
    assert key in (_blkid(new, "UUID"), _blkid(new, "LABEL"))
    # And back, as after a failed switch.
    move.put_back_serial(old, was)
    assert _blkid(old, "UUID") == key


def test_the_old_disk_is_never_extra_storage_with_its_files(client, admin, target):
    move.MOVED_FROM_FILE = move.STATE_FILE.with_name("moved_from.json")
    move.mark_moved_from("/dev/disk/by-id/usb-Old-part2")
    move.save({})  # even after "Keep it as it is"
    r = client.post("/api/disks/role", data={"id": "usb-Old-part1", "role": "storage"}, headers=admin)
    assert r.status_code == 409 and "erase it first" in r.json()["detail"]
    move.mark_moved_from("/dev/disk/by-id/usb-Old-part2", erased=True)
    assert not move.is_moved_from("usb-Old-part2")


def test_the_disk_moved_from_never_comes_back_as_an_old_nas_disk(tmp_path, monkeypatch):
    import json
    from nas_assistant.app import diskadmin, plugplay
    known = tmp_path / "known.json"
    known.write_text(json.dumps({
        "/dev/disk/by-id/usb-Old-0:0-part2": {"role": "nas", "at": 1, "group": "/dev/disk/by-id/usb-Old-0:0"},
        "/dev/disk/by-id/wwn-0x5000-part2": {"role": "nas", "at": 1, "group": "/dev/disk/by-id/usb-Old-0:0"},
        "/dev/disk/by-id/usb-Backup-part1": {"role": "backup", "at": 1, "group": "/dev/disk/by-id/usb-Backup"}}))
    monkeypatch.setattr(plugplay, "KNOWN_FILE", known)
    monkeypatch.setattr(diskadmin, "_ejected", lambda: {})
    plugplay.forget_known("/dev/disk/by-id/usb-Old-0:0-part2")
    assert list(json.loads(known.read_text())) == ["/dev/disk/by-id/usb-Backup-part1"]


def test_trying_again_goes_on_from_the_copy(target, monkeypatch):
    from nas_assistant.app import diskadmin, grants
    move.save({"phase": "failed", "device": "usb-New-part1", "copying_started": True})
    monkeypatch.setattr(diskadmin, "free_partition", lambda i: {"id": i, "size": 0, "name": "New"})
    monkeypatch.setattr(diskadmin, "nas_name", lambda: "Old")

    async def supervisor(method, path, body=None):
        return {"options": {}}

    async def save_options(options):
        assert options["move_device"] == "usb-New-part1"

    async def restart():
        pass
    monkeypatch.setattr(diskadmin, "_supervisor", supervisor)
    monkeypatch.setattr(grants, "save_options", save_options)
    monkeypatch.setattr(diskadmin, "_restart_soon", restart)

    async def go():
        await move.start("usb-New-part1")
        await asyncio.sleep(0)
    asyncio.run(go())
    assert move.load()["copying_started"] is True and move.load()["phase"] == "waiting"
    move.save({})
