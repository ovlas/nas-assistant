"""Watch on the TV: the list of TVs shows each TV once, with the player that really plays a
link on it (Google Cast, DLNA, AirPlay), never the remote-control integrations that do
nothing with a photo (Samsung, LG webOS) or answer with an error (Android TV Remote)."""

import asyncio

import pytest

from nas_assistant.app import tv

PLAY = tv.PLAY_MEDIA | 1


def state(entity_id, name, value="idle", features=PLAY, **attrs):
    return {"entity_id": entity_id, "state": value,
            "attributes": {"friendly_name": name, "supported_features": features, **attrs}}


@pytest.fixture
def house(monkeypatch):
    home = {"states": [], "registry": {}}

    async def ha(method, path, body=None):
        assert (method, path) == ("GET", "/states")
        return home["states"]

    async def registry():
        return home["registry"]
    monkeypatch.setattr(tv, "_ha", ha)
    monkeypatch.setattr(tv, "_registry", registry)
    return home


def entry(entity_id, platform, device=None, **more):
    return {entity_id: {"entity_id": entity_id, "platform": platform, "device_id": device, **more}}


def names(found):
    return [(p["name"], p["detail"]) for p in found]


def test_each_tv_once_with_the_player_that_plays_links(house):
    house["states"] = [
        state("media_player.tv_camera_padronale", "TV camera padronale", "on"),      # Samsung: remote only
        state("media_player.tv_camera_padronale_2", "TV camera padronale 2", "off"),  # its DLNA renderer
        state("media_player.tv_salotto", "TV salotto", "on"),                         # LG webOS: remote only
        state("media_player.tv_salotto_cast", "TV salotto", "unknown"),               # Cast, not heard yet
        state("media_player.tv_salotto_dlna", "TV salotto", "idle"),                  # same TV, DLNA too
        state("media_player.tv_cucina", "TV cucina", "on"),                           # Android TV Remote
        state("media_player.vecchia", "TV vecchia", "unavailable"),                   # left over
        state("media_player.cucina_speaker", "Cucina", device_class="speaker"),
    ]
    house["registry"] = {
        **entry("media_player.tv_camera_padronale", "samsungtv", "d1"),
        **entry("media_player.tv_camera_padronale_2", "dlna_dmr", "d2"),
        **entry("media_player.tv_salotto", "webostv", "d3"),
        **entry("media_player.tv_salotto_cast", "cast", "d4"),
        **entry("media_player.tv_salotto_dlna", "dlna_dmr", "d4"),
        **entry("media_player.tv_cucina", "androidtv_remote", "d5"),
        **entry("media_player.vecchia", "cast", "d6"),
        **entry("media_player.cucina_speaker", "cast", "d7"),
    }
    found = asyncio.run(tv.players())
    assert names(found) == [("TV salotto", "Google Cast"), ("TV camera padronale 2", "DLNA")]
    assert [p["id"] for p in found] == ["media_player.tv_salotto_cast", "media_player.tv_camera_padronale_2"]


def test_hidden_and_disabled_players_are_left_out(house):
    house["states"] = [state("media_player.a", "A"), state("media_player.b", "B")]
    house["registry"] = {**entry("media_player.a", "cast", "d1", hidden_by="user"),
                         **entry("media_player.b", "dlna_dmr", "d2")}
    assert names(asyncio.run(tv.players())) == [("B", "DLNA")]


def test_without_the_registry_the_plain_list_as_before(house):
    house["states"] = [
        state("media_player.tv", "TV"), state("media_player.tv_2", "TV"),
        state("media_player.radio", "Radio", features=1),  # can't play a link
        state("media_player.unknown", "Nuova", "unknown"),
    ]
    found = asyncio.run(tv.players())
    assert names(found) == [("TV", "tv"), ("TV", "tv_2")]


def test_other_players_that_play_links_are_kept(house):
    house["states"] = [state("media_player.kodi", "Kodi"), state("media_player.roku", "Roku")]
    house["registry"] = {**entry("media_player.kodi", "kodi", "d1"), **entry("media_player.roku", "roku", "d2")}
    assert names(asyncio.run(tv.players())) == [("Kodi", ""), ("Roku", "")]
