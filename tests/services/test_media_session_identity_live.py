import asyncio
import importlib.util
import os
import struct
import threading
import wave
from pathlib import Path
from typing import Any

import pytest

LIVE = os.environ.get("YASB_LIVE_MEDIA") == "1"
PLAYBACK = all(importlib.util.find_spec(name) for name in ("winrt.windows.media.playback", "winrt.windows.media.core"))

pytestmark = [
    pytest.mark.skipif(not LIVE, reason="publishes two muted system media sessions; set YASB_LIVE_MEDIA=1"),
    pytest.mark.skipif(
        not PLAYBACK,
        reason="needs winrt.windows.media.playback and winrt.windows.media.core, version 4!10.0.28000.2957",
    ),
]


def silent_wav(path: Path) -> None:
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(struct.pack("<h", 0) * 8000 * 30)


async def publish(path: Path, title: str) -> Any:
    from winrt.windows.media import MediaPlaybackType
    from winrt.windows.media.core import MediaSource
    from winrt.windows.media.playback import MediaPlaybackItem, MediaPlayer
    from winrt.windows.storage import StorageFile

    player = MediaPlayer()
    player.is_muted = True
    player.volume = 0.0
    file = await StorageFile.get_file_from_path_async(str(path))
    item = MediaPlaybackItem(MediaSource.create_from_storage_file(file))
    properties = item.get_display_properties()
    properties.type = MediaPlaybackType.MUSIC
    properties.music_properties.title = title
    properties.music_properties.artist = "YASB identity gate"
    item.apply_display_properties(properties)
    player.source = item
    player.play()
    return player


async def observe(path: Path) -> dict[str, Any]:
    from winrt.runtime import ApartmentType, init_apartment
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as SessionManager

    init_apartment(ApartmentType.MULTI_THREADED)
    players = [await publish(path, "YASB Identity One"), await publish(path, "YASB Identity Two")]
    try:
        manager = await SessionManager.request_async()
        found: list[tuple[Any, str]] = []
        for _ in range(40):
            await asyncio.sleep(0.25)
            found = []
            for session in manager.get_sessions():
                properties = await session.try_get_media_properties_async()
                if properties is not None and properties.title.startswith("YASB Identity"):
                    found.append((session, session.source_app_user_model_id))
            if len(found) == 2:
                break
        assert len(found) == 2, "Windows did not publish both sessions"
        (first, first_app), (second, second_app) = found
        rounds: list[tuple[int, int]] = []
        for _ in range(5):
            await asyncio.sleep(0.1)
            sessions = list(manager.get_sessions())
            rounds.append((sum(value == first for value in sessions), sum(value == second for value in sessions)))
        again = next(value for value in manager.get_sessions() if value == first)
        return {
            "same_app": first_app == second_app,
            "distinct": first != second,
            "rounds": rounds,
            "stable_hash": hash(again) == hash(first),
        }
    finally:
        for player in players:
            player.close()


def test_two_sessions_of_one_app_keep_distinct_stable_identities(tmp_path: Path) -> None:
    audio = tmp_path / "silence.wav"
    silent_wav(audio)
    result: dict[str, Any] = {}
    failure: list[BaseException] = []

    def run() -> None:
        try:
            result.update(asyncio.run(observe(audio)))
        except BaseException as error:
            failure.append(error)

    worker = threading.Thread(target=run, name="media-identity-gate")
    worker.start()
    worker.join(60)
    assert not worker.is_alive()
    if failure:
        raise failure[0]
    assert result == {"same_app": True, "distinct": True, "rounds": [(1, 1)] * 5, "stable_hash": True}
