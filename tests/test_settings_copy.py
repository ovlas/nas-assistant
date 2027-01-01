"""The settings that belong with the files (Immich accounts and keys, paired phones) are copied
to the NAS disk, and come back from it in a NAS Assistant that doesn't have them: a new install,
or the other NAS Assistant add-on (official or copy) on the same disk."""

import json
import shutil
import stat

import pytest

from conftest import NAS
from nas_assistant.app import devices, immich, settings_copy

COPY = NAS / ".nas_assistant" / "settings"
FULL = {"api_key": "admin-key", "admin_password": "secret", "addon": "abc_immich",
        "users": {"salvatore1": {"email": "salvatore@nas-assistant.local", "api_key": "user-key"}}}


@pytest.fixture
def here(monkeypatch, tmp_path):
    shutil.rmtree(COPY, ignore_errors=True)
    monkeypatch.setattr(immich, "CONFIG_FILE", tmp_path / "immich.json")
    monkeypatch.setattr(devices, "DEVICES_FILE", tmp_path / "devices.json")
    yield tmp_path
    shutil.rmtree(COPY, ignore_errors=True)


def test_every_save_is_copied_to_the_nas_disk_readable_only_by_the_add_on(here):
    immich._save(FULL)
    assert json.loads((COPY / "immich.json").read_text()) == FULL
    assert stat.S_IMODE((COPY / "immich.json").stat().st_mode) == 0o600
    assert stat.S_IMODE(COPY.stat().st_mode) == 0o700
    devices._save([{"id": "d1", "name": "iPhone"}])
    assert json.loads((COPY / "devices.json").read_text()) == [{"id": "d1", "name": "iPhone"}]


def test_the_other_add_on_on_the_same_disk_gets_the_settings_back(here, tmp_path_factory):
    immich._save(FULL)
    devices._save([{"id": "d1", "name": "iPhone"}])
    # The other add-on: its own empty /data, or an Immich setup that stopped at "already has an administrator"
    other = tmp_path_factory.mktemp("other")
    immich.CONFIG_FILE = other / "immich.json"
    devices.DEVICES_FILE = other / "devices.json"
    immich.CONFIG_FILE.write_text(json.dumps({"addon": "abc_immich", "port": 8181}))
    assert settings_copy.restore() == ["immich.json", "devices.json"]
    assert immich._load() == FULL and immich.ready()
    assert devices._load() == [{"id": "d1", "name": "iPhone"}]
    assert stat.S_IMODE(immich.CONFIG_FILE.stat().st_mode) == 0o600


def test_settings_that_work_are_never_replaced(here):
    immich._save(FULL)
    mine = {**FULL, "api_key": "another-key"}
    immich.CONFIG_FILE.write_text(json.dumps(mine))
    devices.DEVICES_FILE.write_text("[]")
    assert settings_copy.restore() == []
    assert immich._load() == mine and devices._load() == []


def test_a_new_install_without_keys_never_spoils_the_copy(here):
    immich._save(FULL)
    immich.CONFIG_FILE.write_text(json.dumps({"addon": "abc_immich"}))
    settings_copy.keep()
    assert json.loads((COPY / "immich.json").read_text()) == FULL


def test_nothing_happens_while_the_disk_is_away(here, monkeypatch):
    immich._save(FULL)
    immich.CONFIG_FILE.unlink()
    monkeypatch.setattr(settings_copy.disks, "state", lambda: "missing")
    assert settings_copy.restore() == []
    assert not immich.CONFIG_FILE.exists()
