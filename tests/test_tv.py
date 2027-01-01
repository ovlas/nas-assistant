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
    home = {"states": [], "registry": {}, "devices": {}}

    async def ha(method, path, body=None, timeout=20):
        assert (method, path) == ("GET", "/states")
        return home["states"]

    async def registry():
        return home["registry"]

    async def devices():
        return home["devices"]
    monkeypatch.setattr(tv, "_ha", ha)
    monkeypatch.setattr(tv, "_registry", registry)
    monkeypatch.setattr(tv, "_devices", devices)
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
    assert names(asyncio.run(tv.players())) == [("Kodi", "kodi"), ("Roku", "roku")]


def test_one_tv_known_as_two_devices_shows_once(house):
    house["states"] = [
        state("media_player.tv_camera_padronale", "TV camera padronale", "off"),     # Google Cast
        state("media_player.tv_camera_padronale_2", "TV camera padronale 2"),        # another integration
        state("media_player.tv_salotto", "TV salotto"),
        state("media_player.display", "Display Music Assistant"),                    # audio only
        state("media_player.tv_1", "TV 1"), state("media_player.tv_2", "TV 2"),     # two TVs, both Cast
    ]
    house["registry"] = {
        **entry("media_player.tv_camera_padronale", "cast", "d1"),
        **entry("media_player.tv_camera_padronale_2", "hisense_tv", "d2"),
        **entry("media_player.tv_salotto", "hisense_tv", "d3"),
        **entry("media_player.display", "music_assistant", "d4"),
        **entry("media_player.tv_1", "cast", "d5"), **entry("media_player.tv_2", "cast", "d6"),
    }
    assert names(asyncio.run(tv.players())) == [
        ("TV 1", "Google Cast"), ("TV 2", "Google Cast"), ("TV salotto", "hisense_tv"),
        ("TV camera padronale", "Google Cast")]


# --- Videos filmed with the phone upright reach the TV upright ---------------------

import shutil  # noqa: E402
import subprocess  # noqa: E402

from conftest import NAS  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="no ffmpeg")


def upright_video(name):
    """A small video stored on its side with a note to turn it, as an iPhone held upright makes."""
    folder = NAS / "users" / "alice1" / "tv"
    folder.mkdir(parents=True, exist_ok=True)
    plain, turned = folder / f"plain-{name}", folder / name
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=15",
                    "-t", "1", "-c:v", "libx264", "-preset", "ultrafast", str(plain)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-display_rotation", "90", "-i", str(plain), "-c", "copy",
                    str(turned)], check=True)
    return plain, turned


@needs_ffmpeg
def test_a_video_filmed_upright_reaches_the_tv_upright(monkeypatch):
    plain, turned = upright_video("IMG_0001.MOV")
    assert tv.rotation(plain) == 0 and tv.rotation(turned) in (90, 270)
    sent = []

    async def play(entity_id, url, src):
        sent.append(src)
    monkeypatch.setattr(tv, "_play", play)

    async def watch(files):
        await tv.play("media_player.tv", "http://192.168.1.10:8456", files)
        task = tv._shows.get("media_player.tv")
        if task:
            await task

    asyncio.run(watch([turned]))
    # Its still at once (upright), then the upright copy when it is ready.
    poster, video = sent
    assert poster.suffix == ".webp" and video.name.endswith(".tv.mp4")
    size = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                           "-of", "csv=p=0", str(video)], capture_output=True, text=True).stdout.strip()
    assert size == "180,320" and tv.rotation(video) == 0
    # The second time the copy is there: straight to the TV.
    sent.clear()
    asyncio.run(watch([turned]))
    assert sent == [video]
    # A video filmed sideways goes as it is.
    sent.clear()
    asyncio.run(watch([plain]))
    assert sent == [plain]


def test_an_airplay_speaker_is_not_a_tv(house):
    house["states"] = [state("media_player.apple_tv_salotto", "Apple TV Salotto", "unknown"),
                       state("media_player.homepod_mini", "HomePod Mini", "idle"),
                       state("media_player.cucina", "Cucina", "idle")]
    house["registry"] = {**entry("media_player.apple_tv_salotto", "apple_tv", "a1"),
                         **entry("media_player.homepod_mini", "apple_tv", "a2"),
                         **entry("media_player.cucina", "apple_tv", "a3")}
    house["devices"] = {"a1": {"model": "Apple TV 4K"}, "a2": {"model": "HomePod Mini"}, "a3": {"model": "HomePod (2nd generation)"}}
    assert names(asyncio.run(tv.players())) == [("Apple TV Salotto", "AirPlay")]


def test_the_page_hears_back_at_once_while_airplay_plays(monkeypatch):
    """Home Assistant answers an AirPlay play only when the video ends: the page doesn't wait,
    and the call stays open (closing it would stop the Apple TV) until the next file or Stop."""
    calls = []

    async def ha(method, path, body=None, timeout=20):
        calls.append((body or {}).get("media_content_id", path))
        if path.endswith("/play_media"):
            await asyncio.sleep(3600)  # the video plays for an hour
        return {}
    monkeypatch.setattr(tv, "_ha", ha)
    monkeypatch.setattr(tv, "START_SECONDS", 0.2)

    async def go():
        import time
        started = time.monotonic()
        await tv._play("media_player.apple_tv", "http://x/tv/a/film.mov", NAS / "film.mov")
        assert time.monotonic() - started < 1
        first = tv._playing["media_player.apple_tv"]
        assert not first.done()
        await tv._play("media_player.apple_tv", "http://x/tv/b/next.mov", NAS / "next.mov")
        await asyncio.sleep(0)
        assert first.cancelled()
        await tv.stop("media_player.apple_tv")
        assert "media_player.apple_tv" not in tv._playing
    asyncio.run(go())


def test_an_error_in_the_first_seconds_reaches_the_page(monkeypatch):
    async def ha(method, path, body=None, timeout=20):
        raise tv.HTTPException(502, "Home Assistant refused the request")
    monkeypatch.setattr(tv, "_ha", ha)
    with pytest.raises(tv.HTTPException):
        asyncio.run(tv._play("media_player.tv", "http://x/tv/a/photo.jpg", NAS / "p.jpg"))


@needs_ffmpeg
def test_an_apple_tv_gets_the_original_at_once(monkeypatch):
    plain, turned = upright_video("IMG_0002.MOV")
    sent = []

    async def play(entity_id, url, src):
        sent.append(src)
    monkeypatch.setattr(tv, "_play", play)
    monkeypatch.setitem(tv._platforms, "media_player.apple_tv_salotto", "apple_tv")
    asyncio.run(tv.play("media_player.apple_tv_salotto", "http://192.168.1.10:8456", [turned]))
    assert sent == [turned] and not tv._upright_path(turned).exists()  # nothing to make, nothing to wait for
