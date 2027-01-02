"""Tailscale: recommended to administrators, installed only on a yes, and then the network drive
lets the family's Tailscale devices in."""

import asyncio

from nas_assistant.app import immich, shares, tailscale


def test_nobody_but_an_administrator_installs_it(client, alice):
    assert client.post("/api/tailscale/install", headers=alice).status_code == 403
    assert client.get("/api/tailscale", headers=alice).json() == {"address": "", "on": False}


def test_installing_means_the_add_on_is_installed_and_started(monkeypatch):
    calls = []
    state = {"installed": False, "started": False}

    async def sv(method, path, body=None, timeout=60):
        calls.append((method, path))
        if path == f"/store/addons/{tailscale.SLUG}":
            return {"installed": state["installed"]}
        if path == f"/addons/{tailscale.SLUG}/info":
            return {"version": "1.0" if state["installed"] else None, "state": "started" if state["started"] else "stopped"}
        if path.endswith("/start"):
            state["started"] = True
        return {}

    async def install(slug):
        assert slug == tailscale.SLUG
        state["installed"] = True
    monkeypatch.setattr(immich, "_sv", sv)
    monkeypatch.setattr(immich, "_install", install)

    async def go():
        await tailscale.install()
        await tailscale._installing
        return await tailscale.status(True)
    result = asyncio.run(go())
    assert result["installed"] and result["state"] == "started" and not result["error"]
    assert ("POST", f"/addons/{tailscale.SLUG}/options") in calls  # starts with Home Assistant
    assert result["panel"] == f"/hassio/ingress/{tailscale.SLUG}"


def test_the_drive_lets_tailscale_devices_in_only_when_it_is_on(monkeypatch):
    monkeypatch.setattr(tailscale, "address", lambda: "")
    assert "100.64.0.0/10" not in shares._networks()
    monkeypatch.setattr(tailscale, "address", lambda: "100.101.102.103")
    assert shares._networks().endswith("100.64.0.0/10")


def test_not_now(client, admin, monkeypatch):
    async def sv(method, path, body=None, timeout=60):
        raise immich.SetupError("not installed")
    monkeypatch.setattr(immich, "_sv", sv)
    assert client.get("/api/tailscale", headers=admin).json()["dismissed"] is False
    client.post("/api/tailscale/dismiss", headers=admin)
    assert client.get("/api/tailscale", headers=admin).json()["dismissed"] is True
