"""Home Assistant's own disk is never offered, nor usable, whatever page asks: not on the
setup screen, not on the Disks page, not for backups or extra storage. Only the disks
plugged in for NAS Assistant (USB, SATA) are. It is recognised in two independent ways: a
"hassos" partition label, or being the disk that holds the add-on's own /data folder."""

import asyncio

import pytest
from fastapi import HTTPException

from nas_assistant.app import diskadmin, disks

HA_OS = {  # Home Assistant OS on the mini PC's internal disk
    "name": "nvme0n1", "path": "/dev/nvme0n1", "type": "disk", "maj:min": "259:0", "size": 256e9,
    "model": "Internal SSD", "tran": "nvme", "children": [
        {"name": "nvme0n1p1", "path": "/dev/nvme0n1p1", "type": "part", "maj:min": "259:1", "size": 32e6,
         "fstype": "vfat", "label": "hassos-boot", "partlabel": "hassos-boot"},
        {"name": "nvme0n1p8", "path": "/dev/nvme0n1p8", "type": "part", "maj:min": "259:8", "size": 250e9,
         "fstype": "ext4", "label": "hassos-data", "partlabel": "hassos-data"},
    ]}
PLAIN_SYSTEM = {  # Supervised on Debian: no hassos labels, but /data is on it
    "name": "sda", "path": "/dev/sda", "type": "disk", "maj:min": "8:0", "size": 500e9, "model": "Debian disk",
    "tran": "sata", "children": [
        {"name": "sda1", "path": "/dev/sda1", "type": "part", "maj:min": "8:1", "size": 500e9,
         "fstype": "ext4", "label": "", "partlabel": ""}]}
USB = {  # the disk plugged in for the NAS or the backups
    "name": "sdb", "path": "/dev/sdb", "type": "disk", "maj:min": "8:16", "size": 1e12, "model": "Samsung T7",
    "tran": "usb", "children": [
        {"name": "sdb1", "path": "/dev/sdb1", "type": "part", "maj:min": "8:17", "size": 1e12,
         "fstype": "exfat", "label": "T7", "partlabel": "", "uuid": "1234-ABCD"}]}
IDS = {"/dev/nvme0n1": "/dev/disk/by-id/nvme-Internal", "/dev/nvme0n1p8": "/dev/disk/by-id/nvme-Internal-part8",
       "/dev/sda": "/dev/disk/by-id/ata-Debian", "/dev/sda1": "/dev/disk/by-id/ata-Debian-part1",
       "/dev/sdb": "/dev/disk/by-id/usb-Samsung_T7", "/dev/sdb1": "/dev/disk/by-id/usb-Samsung_T7-part1"}


@pytest.fixture
def machine(monkeypatch, tmp_path):
    monkeypatch.setattr(disks, "_lsblk", lambda: [HA_OS, PLAIN_SYSTEM, USB])
    monkeypatch.setattr(disks, "_system_devices", lambda: {"8:1"})  # /data lives on sda1
    monkeypatch.setattr(disks, "_probe", lambda node: None)
    monkeypatch.setattr(disks, "_readable", lambda path: True)
    monkeypatch.setattr(diskadmin, "_by_id", lambda: dict(IDS))
    monkeypatch.setattr(diskadmin, "EJECTED_FILE", tmp_path / "ejected.json")
    monkeypatch.setitem(diskadmin.ROLES, "backup", ("backup_device", "", "none", ""))
    monkeypatch.setitem(diskadmin.ROLES, "storage", ("storage_device", "", "none", ""))

    async def supervisor(method, path, body=None):
        raise AssertionError("the system disk must be refused before anything is changed")
    monkeypatch.setattr(diskadmin, "_supervisor", supervisor)


def test_the_disks_page_shows_only_the_plugged_in_disk(machine):
    assert [d["model"] for d in diskadmin.overview()] == ["Samsung T7"]


def test_the_setup_screen_shows_only_the_plugged_in_disk(machine):
    assert [d["model"] for d in disks.list_disks()] == ["Samsung T7"]


def test_the_health_checks_see_the_system_disk_only_as_system(machine):
    found = {d["model"]: d for d in diskadmin.overview(include_system=True)}
    for name in ("Internal SSD", "Debian disk"):
        assert found[name]["system"] and {p["role"] for p in found[name]["partitions"]} == {"system"}


@pytest.mark.parametrize("role", ["backup", "storage", "nas"])
@pytest.mark.parametrize("device", ["/dev/disk/by-id/nvme-Internal-part8", "/dev/disk/by-id/nvme-Internal",
                                    "/dev/disk/by-id/ata-Debian-part1", "/dev/disk/by-id/ata-Debian"])
def test_the_system_disk_can_never_be_given_a_role(machine, monkeypatch, role, device):
    monkeypatch.setattr(disks, "state", lambda: "none")  # even with no NAS disk yet
    with pytest.raises(HTTPException) as refused:
        asyncio.run(diskadmin.set_role(device, role))
    assert refused.value.status_code == 400


def test_the_plugged_in_disk_can_be_chosen_for_backups(machine, monkeypatch):
    saved = {}

    async def supervisor(method, path, body=None):
        return {"options": {"device": "/dev/disk/by-id/usb-Other-part1"}}

    async def save_options(options):
        saved.update(options)

    async def no_restart():
        return None
    monkeypatch.setattr(diskadmin, "_supervisor", supervisor)
    monkeypatch.setattr(diskadmin.grants, "save_options", save_options)
    monkeypatch.setattr(diskadmin, "_restart_soon", no_restart)

    async def choose():
        await diskadmin.set_role("/dev/disk/by-id/usb-Samsung_T7-part1", "backup")
        await asyncio.sleep(0)
    asyncio.run(choose())
    assert saved["backup_device"] == "/dev/disk/by-id/usb-Samsung_T7-part1"
