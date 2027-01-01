"""What Home Assistant sees of the add-on's permissions: its own AppArmor profile, no full
hardware access, and the security rating that follows (the Supervisor's own rules)."""

import re
from pathlib import Path

import yaml

ADDON = Path(__file__).resolve().parents[1] / "nas_assistant"
CONFIG = yaml.safe_load((ADDON / "config.yaml").read_text())
PROFILE = (ADDON / "apparmor.txt").read_text()

# The capabilities the Supervisor counts against an add-on (supervisor/apps/utils.py).
RISKY = {"BPF", "CHECKPOINT_RESTORE", "DAC_READ_SEARCH", "NET_ADMIN", "NET_RAW", "PERFMON",
         "SYS_ADMIN", "SYS_MODULE", "SYS_PTRACE", "SYS_RAWIO"}


def rating(config: dict, has_profile: bool) -> int:
    """Home Assistant's security rating, 1 to 8, as the Supervisor computes it."""
    score = 5
    if config.get("apparmor", True) is False:
        score -= 1
    elif has_profile:
        score += 1
    if config.get("ingress"):
        score += 2
    elif config.get("auth_api"):
        score += 1
    if RISKY & set(config.get("privileged", [])) or config.get("kernel_modules"):
        score -= 1
    score -= {"manager": 1, "admin": 2}.get(config.get("hassio_role", "default"), 0)
    if config.get("host_network"):
        score -= 1
    if config.get("host_pid"):
        score -= 2
    if config.get("docker_api") or config.get("full_access"):
        score = 1
    return max(1, min(8, score))


def test_no_full_hardware_access_and_its_own_profile():
    assert not CONFIG.get("full_access")  # it alone would force the rating down to 1
    assert CONFIG.get("apparmor") is True


def test_the_profile_is_one_profile_as_the_supervisor_wants():
    # The Supervisor reads the name from the only line starting with "profile " and renames it.
    assert len(re.findall(r"^profile ([^ ]+).*$", PROFILE, re.M)) == 1


def test_the_profile_mounts_only_its_own_disks():
    mounts = [line.strip() for line in PROFILE.splitlines()
              if re.match(r"\s*(mount|remount|umount)\b", line)]
    assert mounts, "mount rules"
    for rule in mounts:
        target = rule.split("->")[-1] if "->" in rule else rule.split()[-1]
        assert re.search(r"/\{?nas", target), rule  # /nas, /backup, /storage, /move and inside /nas only
    assert "mount," not in PROFILE.replace(" ", "")  # never "any mount"


def test_home_assistant_rates_it_5():
    # Ingress +2, own profile +1, SYS_ADMIN/SYS_RAWIO -1, manager role -1, host network -1.
    assert rating(CONFIG, has_profile=True) == 5


def test_mounts_use_the_classic_call_the_profile_allows():
    """util-linux's new mount API reaches AppArmor as a move with no source: refused."""
    assert "export LIBMOUNT_FORCE_MOUNT2=always" in (ADDON / "run.sh").read_text()
    assert "export LIBMOUNT_FORCE_MOUNT2=always" in (ADDON / "nas-mount").read_text()
    profile = (ADDON / "apparmor.txt").read_text()
    assert "mount options=(move) -> /{nas,backup,storage,move}/," in profile


def test_service_partitions_are_never_offered():
    from nas_assistant.app import diskadmin
    efi = {"parttype": "c12a7328-f81f-11d2-ba4b-00a0c93ec93b", "fstype": "vfat", "size": 209715200}
    assert diskadmin.is_service(efi, 2)
    assert diskadmin.is_service({"partlabel": "Microsoft reserved partition", "size": 16 << 20}, 2)
    # No udev details: a small FAT partition next to the data one
    assert diskadmin.is_service({"fstype": "vfat", "size": 209715200}, 2)
    data = {"parttype": "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7", "fstype": "exfat", "size": 511 << 30}
    assert not diskadmin.is_service(data, 2)
    assert not diskadmin.is_service({"fstype": "vfat", "size": 32 << 30}, 1)  # a FAT stick


def test_home_assistant_disk_is_never_the_nas_disk():
    """The Configuration tab lists every partition, Home Assistant's own too."""
    run = (ADDON / "run.sh").read_text()
    assert "grep -qi '^hassos'" in run and "DATA_NODE" in run
    assert run.index("SYSTEM_PART=1") < run.index('nas-mount "${DEVICE}"')
