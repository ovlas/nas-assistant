"""The network drive for computers: accounts, Samba's configuration, and what is deleted from a
computer going to Recently deleted. With smbd and smbclient installed (and as root), one test
also runs the real server."""

import json
import os
import shutil
import socket
import stat
import subprocess
import time
from pathlib import Path

import pytest

from conftest import NAS
from nas_assistant.app import settings_copy, shares, storage
from nas_assistant.app.auth import User

ALICE = User(id="alice1", name="alice", display_name="Alice")
BOB = User(id="bob1", name="Bob.Rossi", display_name="Bob")


@pytest.fixture
def fresh(monkeypatch, tmp_path):
    monkeypatch.setattr(shares, "ACCOUNTS_FILE", tmp_path / "shares.json")
    monkeypatch.setattr(shares, "WORK", tmp_path / "samba")
    monkeypatch.setattr(shares, "RUN", tmp_path / "run")
    monkeypatch.setattr(shares, "PASSWD", tmp_path / "passwd")
    (tmp_path / "passwd").write_text("root:x:0:0:root:/root:/bin/sh\nnobody:x:65534:65534:nobody:/:/sbin/nologin\n")
    shutil.rmtree(NAS / ".trash" / shares.INBOX, ignore_errors=True)
    shutil.rmtree(NAS / ".nas_assistant" / "settings", ignore_errors=True)
    yield tmp_path
    shutil.rmtree(NAS / ".nas_assistant" / "settings", ignore_errors=True)


def test_the_nt_hash_is_the_one_smb_checks():
    assert shares.nt_hash("password") == "8846F7EAEE8FB117AD06BDD830B7586C"
    assert shares.nt_hash("") == "31D6CFE0D16AE931B73C59D7E0C089C0"


def test_each_person_gets_a_login_a_share_and_a_password_shown_once(fresh):
    made = shares.new_password(ALICE)
    assert made["login"] == "alice"
    assert len(made["password"]) == 14 and made["password"].count("-") == 2
    saved = json.loads(shares.ACCOUNTS_FILE.read_text())["users"]["alice1"]
    assert saved["share"] == "Alice" and made["password"] not in json.dumps(saved)
    assert stat.S_IMODE(shares.ACCOUNTS_FILE.stat().st_mode) == 0o600
    assert shares.check("alice", made["password"])[0] == "alice1"
    assert shares.check("Alice ", made["password"])[0] == "alice1"  # as typed on a Mac
    assert shares.check("alice", "wrong") is None
    # A new password replaces the old one; the name stays
    again = shares.new_password(ALICE)
    assert again["login"] == "alice" and shares.check("alice", made["password"]) is None
    assert shares.check("alice", again["password"])


def test_logins_never_clash_with_each_other_or_the_system(fresh):
    assert shares.new_password(BOB)["login"] == "bob.rossi"
    root = User(id="r1", name="root", display_name="Alice")
    made = shares.new_password(root)
    assert made["login"] == "root2"
    assert shares.accounts()["r1"]["share"] == "Alice"
    shares.new_password(ALICE)
    assert shares.accounts()["alice1"]["share"] == "Alice 2"
    family = User(id="f1", name="fam", display_name="Family")
    shares.new_password(family)
    assert shares.accounts()["f1"]["share"] != "Family"


def test_switching_it_off_stops_the_password(fresh):
    made = shares.new_password(ALICE)
    shares.forget(ALICE)
    assert shares.check("alice", made["password"]) is None
    assert shares.status(ALICE)["on"] is False


def test_accounts_are_copied_to_the_nas_disk(fresh):
    shares.new_password(ALICE)
    copy = NAS / ".nas_assistant" / "settings" / "shares.json"
    assert json.loads(copy.read_text())["users"]["alice1"]["login"] == "alice"


def test_each_person_sees_only_their_space_and_family(fresh):
    shares.new_password(ALICE)
    shares.new_password(BOB)
    text = shares.config_text(shares.accounts(), NAS, xattrs=True)
    assert "[Alice]\n" in text and f"path = {NAS}/users/alice1\n" in text
    assert "[Bob]\n" in text and "valid users = bob.rossi\n" in text
    family = text.split("[Family]")[1]
    assert "valid users = alice bob.rossi" in family and f"path = {NAS}/family" in family
    assert "map to guest = never" in text
    assert "hosts allow = 127.0.0.1 10.0.0.0/8" in text
    assert f"recycle:repository = {NAS}/.trash/.network/%U/personal" in text
    assert "fruit:metadata = stream" in text and "streams_xattr" in text
    # exFAT and NTFS: no extended attributes, the Mac keeps its ._ files
    plain = shares.config_text(shares.accounts(), NAS, xattrs=False)
    assert "streams_xattr" not in plain and "fruit:" not in plain
    # Nobody on: no shares at all
    assert "[Family]" not in shares.config_text({}, NAS, xattrs=True)


def test_logins_live_in_the_containers_own_passwd_without_a_shell(fresh):
    shares.new_password(ALICE)
    shares._write_config()
    shares.new_password(BOB)
    shares._write_config()
    lines = shares.PASSWD.read_text().splitlines()
    assert lines[:2] == ["root:x:0:0:root:/root:/bin/sh", "nobody:x:65534:65534:nobody:/:/sbin/nologin"]
    ours = [line for line in lines if ":NAS Assistant:" in line]
    assert len(ours) == 2 and all(line.endswith(":/nonexistent:/sbin/nologin") for line in ours)
    secret = shares.WORK / "smbpasswd"
    assert stat.S_IMODE(secret.stat().st_mode) == 0o600
    entry = [line for line in secret.read_text().splitlines() if line.startswith("alice:")][0].split(":")
    assert entry[2] == "X" * 32 and entry[3] == shares.accounts()["alice1"]["nt"] and entry[4] == "[U          ]"
    shares.forget(ALICE)
    shares.forget(BOB)
    shares._write_config()
    assert ":NAS Assistant:" not in shares.PASSWD.read_text()


def _deleted(login, space, rel, data=b"x", age=60):
    path = NAS / ".trash" / shares.INBOX / login / space / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    old = time.time() - age
    for p in [path] + list(path.parents)[:len(Path(rel).parts)]:
        os.utime(p, (old, old))
    return path


def test_what_a_computer_deletes_lands_in_recently_deleted(fresh):
    shares.new_password(ALICE)
    live = NAS / "users" / "alice1"
    (live / "Lavoro").mkdir(parents=True, exist_ok=True)
    # A whole folder deleted from the Finder: one item, put back as a folder
    _deleted("alice", "personal", "Lavoro/Progetto/a.pdf")
    _deleted("alice", "personal", "Lavoro/Progetto/sub/b.pdf")
    # One file, its folder still there
    _deleted("alice", "personal", "Lavoro/nota.txt")
    # From Family: into the trash of whoever deleted it
    _deleted("alice", "family", "Copy #1 of cena.jpg")
    # Still being deleted: waits
    _deleted("alice", "personal", "fresco.txt", age=0)
    assert shares.collect() == 3
    items = {i["name"]: i for i in storage.list_trash(ALICE)}
    assert items["Progetto"]["is_dir"] and items["Progetto"]["path"] == "Lavoro/Progetto"
    assert items["nota.txt"]["path"] == "Lavoro/nota.txt" and items["nota.txt"]["space"] == "personal"
    assert items["cena.jpg"]["space"] == "family"
    assert "fresco.txt" not in items
    back = storage.restore(ALICE, items["Progetto"]["id"])
    assert back["path"] == "Lavoro/Progetto" and (live / "Lavoro/Progetto/sub/b.pdf").exists()
    storage.empty_trash(ALICE)


def test_nothing_is_taken_for_someone_who_is_not_on(fresh):
    _deleted("ghost", "personal", "x.txt")
    assert shares.collect() == 0
    assert (NAS / ".trash" / shares.INBOX / "ghost" / "personal" / "x.txt").exists()


def test_status_gives_the_addresses(fresh, monkeypatch):
    shares.set_lan_ip("192.168.178.2")
    monkeypatch.setenv("NAS_PUBLIC_URL", "https://nas.example.com/")
    made = shares.new_password(ALICE)
    info = shares.status(ALICE)
    assert info["on"] and info["login"] == made["login"] and info["share"] == "Alice"
    assert info["smb"] == "smb://192.168.178.2" and info["windows"] == "\\\\192.168.178.2"
    assert info["webdav"] == "https://nas.example.com/dav/"
    shares.set_lan_ip("")


# --- The real server, when it is installed ----------------------------------------------------

def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.mark.skipif(not (shutil.which("smbd") and shutil.which("smbclient") and os.geteuid() == 0),
                    reason="needs smbd, smbclient and root")
def test_a_real_computer_reads_writes_and_deletes(fresh, monkeypatch, tmp_path):
    passwd = Path("/etc/passwd")
    saved = passwd.read_text()
    monkeypatch.setattr(shares, "PASSWD", passwd)  # smbd looks logins up there
    port = _free_port()
    monkeypatch.setattr(shares, "SMB_PORT", port)
    alice = shares.new_password(ALICE)
    bob = shares.new_password(BOB)
    conf = shares._write_config()
    # As in the add-on: its own session, input closed.
    server = subprocess.Popen(["smbd", "--foreground", "--no-process-group", "--debug-stdout", "-s", str(conf)],
                              stdin=subprocess.DEVNULL, stdout=open(tmp_path / "smbd.log", "w"),
                              stderr=subprocess.STDOUT, start_new_session=True)
    try:
        for _ in range(50):
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", port)) == 0:
                    break
            time.sleep(0.2)
        local = tmp_path / "hello.txt"
        local.write_text("ciao dal Mac")

        def smb(share, who, commands):
            return subprocess.run(["smbclient", f"//127.0.0.1/{share}", "-p", str(port), "-U",
                                   f"{who['login']}%{who['password']}", "-c", commands],
                                  capture_output=True, text=True, cwd=tmp_path, timeout=30)

        # The Mac first lists the shares (through Samba's RPC helper): one's own space and Family
        listing = subprocess.run(["smbclient", "-L", "127.0.0.1", "-p", str(port), "-m", "SMB3", "-U",
                                  f"{alice['login']}%{alice['password']}"], capture_output=True, text=True, timeout=30)
        assert listing.returncode == 0 and "Alice" in listing.stdout and "Family" in listing.stdout, listing.stdout
        out = smb("Alice", alice, "put hello.txt; mkdir Lavoro; ls")
        assert out.returncode == 0, out.stdout + out.stderr
        assert (NAS / "users/alice1/hello.txt").read_text() == "ciao dal Mac"
        assert smb("Family", bob, "put hello.txt cena.txt").returncode == 0
        assert (NAS / "family/cena.txt").exists()
        # Nobody gets into someone else's space, and a wrong password gets nothing
        assert smb("Alice", bob, "ls").returncode != 0
        assert smb("Alice", {**alice, "password": "wrong"}, "ls").returncode != 0
        # Deleting: into Recently deleted, not gone
        assert smb("Alice", alice, "rm hello.txt").returncode == 0
        assert not (NAS / "users/alice1/hello.txt").exists()
        kept = NAS / ".trash" / shares.INBOX / "alice" / "personal" / "hello.txt"
        assert kept.exists()
        os.utime(kept, (time.time() - 60, time.time() - 60))
        assert shares.collect() == 1
        assert [i["name"] for i in storage.list_trash(ALICE)] == ["hello.txt"]
    finally:
        server.terminate()
        server.wait(10)
        passwd.write_text(saved)
        storage.empty_trash(ALICE)
        for leftover in (NAS / "users/alice1/Lavoro", NAS / "family/cena.txt"):
            shutil.rmtree(leftover, ignore_errors=True) if leftover.is_dir() else leftover.unlink(missing_ok=True)
