# pyright: reportPrivateUsage=false

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from PyQt6 import sip
from PyQt6.QtCore import Q_ARG, QMetaObject, QObject, QUrl
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtQml import QQmlComponent, QQmlEngine, QQmlError
from PyQt6.QtQuick import QQuickItem, QQuickWindow

from core.qml_types import register_qml_types
from core.services.media import media as media_module
from core.services.media.media import MediaService
from core.services.media.model import (
    Capabilities,
    MediaSessionState,
    MediaState,
    Metadata,
    Playback,
    PlaybackState,
    Player,
    Timeline,
)
from core.services.volume import output as output_module
from core.widget_files import BUILTIN_WIDGETS_DIR
from settings import QML_IMPORT_PATH
from tests.support.audio import FakeAudioService
from tests.support.bar import make_bar
from tests.support.qt import wait

FULL = Capabilities(can_play_pause=True, can_next=True, can_previous=True, can_seek=True)


def no_thread(_service: MediaService) -> None:
    pass


def no_process(app_id: str) -> str:
    return ""


@pytest.fixture
def media(qapp: QGuiApplication, monkeypatch: pytest.MonkeyPatch) -> Iterator[MediaService]:
    monkeypatch.setattr(MediaService, "_run", no_thread)
    monkeypatch.setattr(MediaService, "_instance", None)
    monkeypatch.setattr(media_module, "get_process_name_for_aumid", no_process)
    monkeypatch.setattr(output_module, "AudioOutputService", FakeAudioService)
    yield MediaService.instance()


def session(sid: str, title: str = "Song", app: str = "Player", **changes: Any) -> MediaSessionState:
    return MediaSessionState(
        Player(sid, f"{app}.exe", app),
        metadata=Metadata(title=title, artist="Artist"),
        playback=changes.get("playback", Playback(PlaybackState.PLAYING, capabilities=FULL)),
        timeline=Timeline(position=30.0, duration=200.0, known=True),
        metadata_ready=True,
        seek_revision=changes.get("revision", 1),
    )


def publish(media: MediaService, *sessions: MediaSessionState, manual: str | None = None) -> None:
    media._publish(MediaState(sessions, sessions[0].session_id if sessions else None, manual, ready=True))
    wait(10)


def load(**options: Any) -> tuple[QQuickItem, list[str]]:
    register_qml_types()
    engine = QQmlEngine()
    engine.addImportPath(QML_IMPORT_PATH)
    warnings: list[str] = []

    def collect(errors: list[QQmlError]) -> None:
        warnings.extend(error.toString() for error in errors)

    engine.warnings.connect(collect)
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(BUILTIN_WIDGETS_DIR / "MediaV2" / "MediaV2.qml")))
    bar = make_bar(engine)
    widget = component.beginCreate(engine.rootContext())
    assert isinstance(widget, QQuickItem), [error.toString() for error in component.errors()]
    component.setInitialProperties(widget, {"bar": bar})
    settings = widget.property("settings")
    for name, value in options.items():
        settings.setProperty(name, engine.toScriptValue(value) if isinstance(value, list) else value)
    component.completeCreate()
    bar.setParent(widget)
    setattr(widget, "owned_engine", engine)
    wait(10)
    return widget, warnings


def walk(item: QQuickItem) -> list[QQuickItem]:
    found = [item]
    for child in item.childItems():
        found.extend(walk(child))
    return found


def find(widget: QQuickItem, name: str) -> QQuickItem:
    matches = [item for item in walk(widget) if item.objectName() == name]
    assert matches, name
    return matches[0]


def popup_items(widget: QQuickItem) -> list[QQuickItem]:
    popup = widget.findChild(QObject, "mediaV2PopupRoot")
    assert popup is not None
    window = popup.findChild(QQuickWindow)
    assert window is not None
    content = window.contentItem()
    assert content is not None
    return walk(content)


@pytest.mark.parametrize(
    ("scale", "artwork", "control", "layout", "compact"),
    [
        (1.0, 28, 30, "standard", False),
        (1.0, 25, 25, "minimal", False),
        (1.5, 40, 36, "standard", True),
        (0.75, 16, 20, "minimal", True),
        (2.0, 64, 96, "standard", False),
    ],
)
def test_bar_metrics_match_v2(
    media: MediaService, scale: float, artwork: int, control: int, layout: str, compact: bool
) -> None:
    widget, warnings = load(scale=scale, artworkSize=artwork, controlSize=control, layout=layout, compact=compact)
    c = float(compact)

    def s(value: float) -> int:
        return round(value * scale)

    art = s(max(8, artwork - 2 * c))
    info_gap = 0 if layout == "minimal" else s(10 - 2 * c)
    column = 0 if layout == "minimal" else s(120 - 4 * c)
    button = round((30 - 2 * c) * control / 30 * scale)
    spacing = round((4 - c) * scale)
    assert find(widget, "mediaV2Art").width() == art
    assert find(widget, "mediaV2Info").width() == art + info_gap + column
    assert find(widget, "mediaV2Text").property("visible") is (layout != "minimal")
    assert find(widget, "mediaV2play").width() == button
    assert find(widget, "mediaV2play").property("iconSize") == round(18 * control / 30 * scale)
    assert find(widget, "mediaV2next").property("iconSize") == round(16 * control / 30 * scale)
    side = s(8 - 2 * c)
    expected = side * 2 + art + info_gap + column + s(8 - 2 * c) + button * 3 + spacing * 2
    assert widget.property("implicitWidth") == expected
    assert not warnings
    sip.delete(widget)


def test_hide_empty_and_titles(media: MediaService) -> None:
    widget, _ = load(hideEmpty=True)
    assert widget.property("implicitWidth") == 0 and not widget.property("visible")
    publish(media, session("one", title=""))
    wait(700)
    assert widget.property("implicitWidth") > 0
    assert find(widget, "mediaV2Title").property("text") == "Media playing"
    publish(media, session("one"))
    assert find(widget, "mediaV2Title").property("text") == "Song"
    assert find(widget, "mediaV2Time").property("text") == "00:30 / 03:20"
    publish(media)
    wait(700)
    assert widget.property("implicitWidth") == 0
    sip.delete(widget)
    widget, _ = load()
    assert find(widget, "mediaV2Title").property("text") == "Nothing playing"
    sip.delete(widget)


def test_callbacks_drive_the_player(media: MediaService, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, Any]] = []

    def recorder(name: str) -> Callable[[str | None], None]:
        def record(sid: str | None) -> None:
            calls.append((name, sid))

        return record

    for name in ("play_pause", "next", "previous"):
        monkeypatch.setattr(media, name, recorder(name))
    monkeypatch.setattr(media, "select_session", recorder("select"))
    widget, _ = load()
    publish(media, session("one"))
    for action in ("play_pause", "next", "previous", "automatic_selection", "do_nothing"):
        QMetaObject.invokeMethod(widget, "runAction", Q_ARG(str, action))
    assert calls == [("play_pause", "one"), ("next", "one"), ("previous", "one"), ("select", None)]
    QMetaObject.invokeMethod(widget, "runAction", Q_ARG(str, "toggle_compact"))
    wait(700)
    assert widget.property("compactAmount") == 1
    sip.delete(widget)


def test_transport_follows_capabilities(media: MediaService) -> None:
    widget, _ = load()
    publish(media, session("one", playback=Playback(PlaybackState.PAUSED, capabilities=Capabilities(can_next=True))))
    assert not find(widget, "mediaV2play").property("enabled")
    assert find(widget, "mediaV2next").property("enabled")
    assert not find(widget, "mediaV2previous").property("enabled")
    sip.delete(widget)


@pytest.mark.parametrize("order", [["title", "artist", "output", "timeline", "controls"], ["controls", "title"]])
def test_popup_detail_order(media: MediaService, order: list[str]) -> None:
    widget, warnings = load()
    engine = getattr(widget, "owned_engine")
    widget.property("settings").setProperty("popupDetailOrder", engine.toScriptValue(order))
    publish(media, session("one"), session("two", app="Player"))
    sections = [item.objectName() for item in popup_items(widget) if item.objectName().startswith("mediaV2Section_")]
    assert sections == [f"mediaV2Section_{name}" for name in order]
    assert not warnings
    sip.delete(widget)
