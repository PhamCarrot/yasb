# pyright: reportPrivateUsage=false

import threading
from collections.abc import Callable, Iterator
from dataclasses import replace
from typing import Any, cast

import pytest
from PyQt6 import sip
from PyQt6.QtCore import QBuffer, QIODevice, QPointF, QSize, Qt, QUrl
from PyQt6.QtGui import QColor, QGuiApplication, QImage
from PyQt6.QtQml import QQmlComponent, QQmlEngine
from PyQt6.QtQuick import QQuickItem, QQuickWindow
from PyQt6.QtTest import QTest

from core.qml_types import register_qml_types
from core.services.media import media as media_module
from core.services.media.art import MEDIA_ART_PROVIDER, MediaArtProvider, art_url, keep_art
from core.services.media.backend import MediaBackend
from core.services.media.media import MediaService
from core.services.media.model import (
    Artwork,
    Capabilities,
    MediaSessionState,
    MediaState,
    Metadata,
    Playback,
    PlaybackState,
    Player,
    Timeline,
)
from core.services.media.now_playing import NowPlaying
from core.services.volume import output as output_module
from core.widget_files import BUILTIN_WIDGETS_DIR
from settings import QML_IMPORT_PATH
from tests.support.audio import FakeAudioService
from tests.support.bar import create_with_bar
from tests.support.qt import wait

qt_test = cast(Any, QTest)
FULL = Capabilities(
    can_play=True,
    can_pause=True,
    can_play_pause=True,
    can_next=True,
    can_previous=True,
    can_seek=True,
    can_shuffle=True,
    can_repeat=True,
)


def no_thread(_service: MediaService) -> None:
    pass


def exe_name(app_id: str) -> str:
    return f"{app_id}.exe"


def no_process(app_id: str) -> str:
    return ""


def no_aumid(_pid: int) -> str:
    return ""


def png(width: int, height: int) -> bytes:
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor("red"))
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data().data())


def session(
    sid: str,
    app_id: str = "spotify",
    *,
    title: str = "Song",
    artist: str = "Band",
    state: PlaybackState = PlaybackState.PLAYING,
    position: float = 5.0,
    duration: float | None = 200.0,
    art: bytes = b"",
    revision: int | None = 1,
) -> MediaSessionState:
    artwork = Artwork(art, "image/png", f"hash-{sid}") if art else Artwork()
    return MediaSessionState(
        Player(sid, app_id, app_id.title()),
        metadata=Metadata(title=title, artist=artist, artwork=artwork),
        playback=Playback(state, capabilities=FULL, shuffle=False, repeat=0),
        timeline=Timeline(position=position, duration=duration, known=True),
        metadata_ready=True,
        seek_revision=revision,
    )


@pytest.fixture
def service(qapp: QGuiApplication, monkeypatch: pytest.MonkeyPatch) -> MediaService:
    """A service whose thread never reaches Windows; the tests publish its states themselves."""
    monkeypatch.setattr(MediaService, "_run", no_thread)
    monkeypatch.setattr(MediaService, "_instance", None)
    monkeypatch.setattr(media_module, "get_process_name_for_aumid", exe_name)
    return MediaService.instance()


def test_now_playing_shows_the_current_player_and_ticks_only_while_playing(service: MediaService):
    now_playing = NowPlaying()
    assert now_playing.property("available") is False
    service._publish(MediaState((session("one", art=png(8, 8)),), "one", ready=True))
    wait(10)
    assert (now_playing.property("title"), now_playing.property("artist")) == ("Song", "Band")
    assert now_playing.property("thumbnail") == art_url("hash-one")
    assert now_playing.property("process") == "spotify.exe"
    assert now_playing.property("canSeek") and now_playing._ticker.isActive()
    assert 5 <= now_playing.property("position") < 6

    service._publish(MediaState((session("one", state=PlaybackState.PAUSED),), "one", ready=True))
    wait(10)
    assert not now_playing._ticker.isActive()
    assert now_playing.property("playbackState") == "paused"

    now_playing.setProperty("positionInterval", 10)
    assert now_playing.property("positionInterval") == 50


def test_two_sessions_of_one_app_stay_distinct_and_pinnable(service: MediaService, monkeypatch: pytest.MonkeyPatch):
    commands: list[tuple[str, Any]] = []

    def select(sid: str | None) -> None:
        commands.append(("select", sid))

    def play_pause(sid: str) -> None:
        commands.append(("play_pause", sid))

    def seek(sid: str, seconds: float, revision: int | None) -> None:
        commands.append(("seek", (sid, seconds, revision)))

    monkeypatch.setattr(service, "select_session", select)
    monkeypatch.setattr(service, "play_pause", play_pause)
    monkeypatch.setattr(service, "seek", seek)
    now_playing = NowPlaying()
    first = session("one", title="First")
    second = session("two", title="Second", state=PlaybackState.PAUSED, revision=7)
    service._publish(MediaState((first, second), "two", "two", ready=True))
    wait(10)
    assert now_playing.property("sessionCount") == 2
    assert [entry["sessionId"] for entry in now_playing.property("sessions")] == ["one", "two"]
    assert {entry["appId"] for entry in now_playing.property("sessions")} == {"spotify"}
    assert (now_playing.property("sessionId"), now_playing.property("title")) == ("two", "Second")
    assert now_playing.property("pinned") and now_playing.property("manualSessionId") == "two"
    assert now_playing.property("seekRevision") == 7
    now_playing.playPause()
    now_playing.seek(42.0)
    now_playing.selectSession("one")
    now_playing.automaticSelection()
    assert commands == [("play_pause", "two"), ("seek", ("two", 42.0, 7)), ("select", "one"), ("select", None)]


def test_seek_is_not_sent_without_a_current_metadata_read(service: MediaService, monkeypatch: pytest.MonkeyPatch):
    sent: list[Any] = []

    def seek(*args: object) -> None:
        sent.append(args)

    monkeypatch.setattr(service, "seek", seek)
    now_playing = NowPlaying()
    service._publish(MediaState((session("one", revision=None),), "one", ready=True))
    wait(10)
    assert not now_playing.property("canSeek") and now_playing.property("seekRevision") == -1
    now_playing.seek(10.0)
    assert sent == []


def test_the_art_provider_serves_the_kept_art_scaled():
    provider = MediaArtProvider()
    keep_art({"abc": png(64, 32)})
    image, size = provider.requestImage("abc", QSize(16, 16))
    assert (size, image.size()) == (QSize(64, 32), QSize(16, 8))
    keep_art({})
    image, _size = provider.requestImage("abc", QSize(16, 16))
    assert image.isNull()
    assert art_url("") == ""


def test_the_widget_shows_the_title_and_finds_the_players_audio(service: MediaService, monkeypatch: pytest.MonkeyPatch):
    audio = FakeAudioService()
    monkeypatch.setattr(output_module, "AudioOutputService", lambda: audio)
    monkeypatch.setattr(output_module, "get_aumid_for_process", no_aumid)
    service._publish(MediaState((session("one"),), "one", ready=True))

    register_qml_types()
    engine = QQmlEngine()
    engine.addImportPath(QML_IMPORT_PATH)
    engine.addImageProvider(MEDIA_ART_PROVIDER, MediaArtProvider())
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(BUILTIN_WIDGETS_DIR / "Media" / "Media.qml")))
    widget = create_with_bar(component)
    assert isinstance(widget, QQuickItem), [error.toString() for error in component.errors()]
    wait(10)
    settings = widget.property("settings")
    settings.setProperty("showArtist", False)
    assert widget.property("label") == "Song"

    settings.setProperty("showArtist", True)
    assert widget.property("label") == "Song - Band"

    [audio_output] = [child for child in widget.children() if isinstance(child, output_module.AudioOutput)]
    audio_output.refreshApps()
    app = widget.property("app")
    app = app.toVariant() if hasattr(app, "toVariant") else app
    assert app["name"] == "Spotify"
    sip.delete(widget)


def test_the_widget_takes_no_space_without_a_player(service: MediaService, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(output_module, "AudioOutputService", FakeAudioService)
    register_qml_types()
    engine = QQmlEngine()
    engine.addImportPath(QML_IMPORT_PATH)
    engine.addImageProvider(MEDIA_ART_PROVIDER, MediaArtProvider())
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(BUILTIN_WIDGETS_DIR / "Media" / "Media.qml")))
    widget = create_with_bar(component)
    assert isinstance(widget, QQuickItem), [error.toString() for error in component.errors()]
    widget.property("settings").setProperty("hideEmpty", True)
    wait(10)
    # So the bar leaves no gap where it would be
    assert not widget.property("shown") and widget.property("implicitWidth") == 0
    sip.delete(widget)


class ThreadSource:
    def __init__(self) -> None:
        self.emit: Callable[[str, str | None, Any], None] = self.ignore
        self.started = threading.Event()
        self.calls: list[tuple[str, str, Any, str]] = []
        self.closed_on: list[str] = []

    @staticmethod
    def ignore(kind: str, session_id: str | None, payload: Any) -> None:
        pass

    async def start(self, emit: Callable[[str, str | None, Any], None]) -> None:
        self.emit = emit
        self.started.set()

    def populate(self) -> None:
        self.emit("sessions", None, (Player("one", "same.app", "Same"), Player("two", "same.app", "Same")))
        for sid in ("one", "two"):
            self.emit("playback", sid, Playback(PlaybackState.PAUSED, capabilities=FULL, shuffle=True, repeat=0))
            self.emit("timeline", sid, Timeline(position=1.0, duration=100.0, known=True))
            self.emit("metadata", sid, None)

    async def metadata(self, session_id: str) -> Metadata:
        return Metadata(title=f"Track {session_id}")

    async def invoke(self, session_id: str, action: str, value: Any = None) -> bool:
        self.calls.append((session_id, action, value, threading.current_thread().name))
        return action != "next"

    def refresh(self, session_id: str) -> None:
        pass

    def close(self) -> None:
        self.closed_on.append(threading.current_thread().name)


@pytest.fixture
def threaded(qapp: QGuiApplication, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[MediaService, ThreadSource]]:
    monkeypatch.setattr(media_module, "get_process_name_for_aumid", no_process)
    source = ThreadSource()
    service = MediaService(lambda: source)
    assert source.started.wait(5)
    yield service, source
    service.stop()


def until(condition: Callable[[], bool], timeout_ms: int = 3000) -> bool:
    for _ in range(timeout_ms // 10):
        if condition():
            return True
        wait(10)
    return condition()


def test_the_service_runs_sessions_and_commands_on_its_own_thread(threaded: tuple[MediaService, ThreadSource]):
    service, source = threaded
    finished: list[tuple[str, str, bool]] = []

    def record(sid: str, action: str, accepted: bool) -> None:
        finished.append((sid, action, accepted))

    service.action_finished.connect(record)
    service._loop.call_soon_threadsafe(source.populate)
    assert until(lambda: len(service.state.sessions) == 2 and all(s.metadata_ready for s in service.state.sessions))
    assert [s.session_id for s in service.state.sessions] == ["one", "two"]
    service.select_session("two")
    assert until(lambda: service.state.manual_session_id == "two")
    service.play_pause("one")
    service.next("two")
    service.toggle_shuffle("two")
    service.cycle_repeat("one")
    assert until(lambda: len(finished) == 4)
    assert [(sid, action, value) for sid, action, value, _ in source.calls] == [
        ("one", "play_pause", None),
        ("two", "next", None),
        ("two", "shuffle", False),
        ("one", "repeat", 2),
    ]
    assert {thread for *_, thread in source.calls} == {"MediaService"}
    assert finished == [
        ("one", "play_pause", True),
        ("two", "next", False),
        ("two", "shuffle", True),
        ("one", "repeat", True),
    ]
    revision = service.state.sessions[1].seek_revision
    service.seek("two", 30.0, revision)
    service.seek("two", 31.0, (revision or 0) + 100)
    assert until(lambda: len(finished) == 6)
    assert source.calls[-1][:3] == ("two", "seek", 30.0)
    assert finished[-2:] == [("two", "seek", True), ("two", "seek", False)]


def test_stopping_closes_the_source_on_the_media_thread(threaded: tuple[MediaService, ThreadSource]):
    service, source = threaded
    service.stop()
    assert source.closed_on == ["MediaService"]
    assert not service._thread.is_alive()
    service.play_pause("one")
    assert source.calls == []


def test_a_backend_built_outside_the_media_loop_is_refused() -> None:
    with pytest.raises(RuntimeError):
        MediaBackend(ThreadSource(), autostart=False)


def test_a_right_click_on_the_pinned_media_widget_returns_to_automatic(
    service: MediaService, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(output_module, "AudioOutputService", FakeAudioService)
    selected: list[str | None] = []

    def select(sid: str | None) -> None:
        selected.append(sid)

    monkeypatch.setattr(service, "select_session", select)
    service._publish(MediaState((session("one"), session("two")), "two", ready=True))
    register_qml_types()
    engine = QQmlEngine()
    engine.addImportPath(QML_IMPORT_PATH)
    engine.addImageProvider(MEDIA_ART_PROVIDER, MediaArtProvider())
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(BUILTIN_WIDGETS_DIR / "Media" / "Media.qml")))
    widget = create_with_bar(component)
    assert isinstance(widget, QQuickItem), [error.toString() for error in component.errors()]
    wait(10)
    [area] = [
        child
        for child in widget.childItems()
        if (meta := child.metaObject()) is not None and meta.className() == "QQuickMouseArea"
    ]
    assert area.property("acceptedButtons") == Qt.MouseButton.LeftButton
    service._publish(MediaState((session("one"), session("two")), "two", "two", ready=True))
    wait(10)
    assert area.property("acceptedButtons") == Qt.MouseButton.LeftButton | Qt.MouseButton.RightButton
    window = QQuickWindow()
    window.resize(400, 60)
    widget.setParentItem(window.contentItem())
    window.show()
    wait(50)
    center = area.mapToScene(QPointF(area.width() / 2, area.height() / 2)).toPoint()
    qt_test.mouseClick(window, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, center)
    wait(10)
    assert selected == [None]
    sip.delete(widget)
    sip.delete(window)


def test_bar_clock_advances_without_timer_starvation(service: MediaService):
    now_playing = NowPlaying()
    ticks: list[float] = []
    now_playing.positionChanged.connect(lambda: ticks.append(float(now_playing.property("position"))))
    base = session("one", position=5.0, duration=200.0)
    service._publish(MediaState((base,), "one", ready=True))
    ticks.clear()
    for step in range(1, 13):
        wait(220)
        pos = 5.0 + step * 0.22
        updated = replace(base, timeline=replace(base.timeline, position=pos))
        service._publish(MediaState((updated,), "one", ready=True))
    wait(10)
    assert len(ticks) >= 2
    assert now_playing.property("position") >= 7.0


def test_late_duration_update_enables_seeking(service: MediaService):
    now_playing = NowPlaying()
    player_signals: list[bool] = []
    now_playing.playerChanged.connect(lambda: player_signals.append(True))
    service._publish(MediaState((session("one", duration=None, revision=1),), "one", ready=True))
    wait(10)
    assert now_playing.property("duration") == 0.0
    assert now_playing.property("canSeek") is False
    player_signals.clear()

    service._publish(MediaState((session("one", duration=200.0, revision=1),), "one", ready=True))
    wait(10)
    assert player_signals
    assert now_playing.property("duration") == 200.0
    assert now_playing.property("canSeek") is True


def test_paused_position_only_seek_updates_timestamp(service: MediaService):
    now_playing = NowPlaying()
    position_signals: list[float] = []
    now_playing.positionChanged.connect(lambda: position_signals.append(float(now_playing.property("position"))))
    paused = session("one", state=PlaybackState.PAUSED, position=30.0, duration=200.0)
    service._publish(MediaState((paused,), "one", ready=True))
    wait(10)
    position_signals.clear()

    moved = replace(paused, timeline=replace(paused.timeline, position=90.0))
    service._publish(MediaState((moved,), "one", ready=True))
    wait(10)
    assert position_signals
    assert now_playing.property("position") == pytest.approx(90.0)


def test_session_labels_update_on_subtitle_and_album_changes(service: MediaService):
    now_playing = NowPlaying()
    session_signals: list[bool] = []
    now_playing.sessionsChanged.connect(lambda: session_signals.append(True))
    s1 = MediaSessionState(
        Player("one", "browser.exe", "Browser"),
        metadata=Metadata(title="", subtitle="First Tab", album=""),
        playback=Playback(PlaybackState.PAUSED),
    )
    s2 = MediaSessionState(
        Player("two", "browser.exe", "Browser"),
        metadata=Metadata(title="", subtitle="Second Tab", album=""),
        playback=Playback(PlaybackState.PAUSED),
    )
    service._publish(MediaState((s1, s2), "one", ready=True))
    wait(10)
    session_signals.clear()

    s1_sub = replace(s1, metadata=replace(s1.metadata, subtitle="Updated Tab"))
    service._publish(MediaState((s1_sub, s2), "one", ready=True))
    wait(10)
    assert session_signals
    assert now_playing.property("sessions")[0]["subtitle"] == "Updated Tab"

    session_signals.clear()
    s1_album = replace(s1_sub, metadata=replace(s1_sub.metadata, album="New Album"))
    service._publish(MediaState((s1_album, s2), "one", ready=True))
    wait(10)
    assert session_signals
    assert now_playing.property("sessions")[0]["album"] == "New Album"


def test_media_service_recovers_after_transient_startup_failure(qapp: QGuiApplication, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(media_module, "get_process_name_for_aumid", no_process)

    class FailingOnce(ThreadSource):
        async def start(self, emit: Callable[[str, str | None, Any], None]) -> None:
            raise RuntimeError("transient startup failure")

    healthy = ThreadSource()
    sources = iter((FailingOnce(), healthy))
    auto_service = MediaService(lambda: next(sources), retry_delay=0.05, max_retry_delay=0.1)
    try:
        assert until(lambda: auto_service.state.ready)
        assert not auto_service.state.error
    finally:
        auto_service.stop()

    manual_healthy = ThreadSource()
    manual_sources = iter((FailingOnce(), manual_healthy))
    manual_service = MediaService(lambda: next(manual_sources), retry_delay=10.0, max_retry_delay=10.0)
    try:
        assert until(lambda: bool(manual_service.state.error))
        manual_service.refresh()
        assert until(lambda: manual_service.state.ready)
        assert not manual_service.state.error
    finally:
        manual_service.stop()
