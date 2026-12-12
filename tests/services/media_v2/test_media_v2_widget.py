# pyright: reportPrivateUsage=false

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, cast

import pytest
from PyQt6 import sip
from PyQt6.QtCore import (
    Q_ARG,
    QBuffer,
    QByteArray,
    QIODevice,
    QMetaObject,
    QObject,
    QPoint,
    QPointF,
    QRect,
    Qt,
    QUrl,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QGuiApplication, QImage
from PyQt6.QtQml import QQmlComponent, QQmlEngine, QQmlError, QQmlProperty
from PyQt6.QtQuick import QQuickItem, QQuickWindow
from PyQt6.QtTest import QTest

from core.qml_types import register_qml_types
from core.services.media import media as media_module
from core.services.media.art import MEDIA_ART_PROVIDER, MediaArtProvider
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
from core.services.media_v2 import popup_shell
from core.services.media_v2.equalizer import view as eq_view_module
from core.services.media_v2.equalizer.audio_device import AudioOutputState
from core.services.media_v2.lyrics import line as line_module
from core.services.media_v2.lyrics.model import parse_lyrics
from core.services.media_v2.lyrics.provider import LyricsQuery
from core.services.media_v2.lyrics.service import LyricsState
from core.services.media_v2.popup_shell import border_color_value, corner_radius
from core.services.media_v2.popup_state import MediaPopupState
from core.services.media_v2.stereo_test import StereoTestState
from core.services.volume import output as output_module
from core.utils.win32.constants import DWMWA_COLOR_DEFAULT, DWMWA_COLOR_NONE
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


def load(edge: str = "top", **options: Any) -> tuple[QQuickItem, list[str]]:
    register_qml_types()
    engine = QQmlEngine()
    engine.addImportPath(QML_IMPORT_PATH)
    warnings: list[str] = []

    def collect(errors: list[QQmlError]) -> None:
        warnings.extend(error.toString() for error in errors)

    engine.warnings.connect(collect)
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(BUILTIN_WIDGETS_DIR / "MediaV2" / "MediaV2.qml")))
    bar = make_bar(engine, edge=edge)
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
    window = widget.findChild(QQuickWindow, "mediaV2PopupRoot")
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
def test_bar_layout_invariants(
    media: MediaService, scale: float, artwork: int, control: int, layout: str, compact: bool
) -> None:
    widget, warnings = load(scale=scale, thumbnailSize=artwork, controlSize=control, barStyle=layout)
    if compact:
        QMetaObject.invokeMethod(widget, "runAction", Q_ARG(str, "toggle_compact"))
        wait(700)
    art = find(widget, "mediaV2Art")
    info = find(widget, "mediaV2Info")
    text = find(widget, "mediaV2Text")
    prev = find(widget, "mediaV2previous")
    play = find(widget, "mediaV2play")
    nxt = find(widget, "mediaV2next")

    assert art.width() > 0 and art.height() == art.width()
    assert text.property("visible") is (layout != "minimal")
    if layout == "minimal":
        assert info.width() == art.width()
    else:
        assert info.width() > art.width()
        assert text.x() >= art.x() + art.width()

    assert prev.width() == play.width() == nxt.width() > 0
    assert prev.x() + prev.width() <= play.x()
    assert play.x() + play.width() <= nxt.x()
    assert play.property("iconSize") > nxt.property("iconSize") > 0

    implicit_w = widget.property("implicitWidth")
    implicit_h = widget.property("implicitHeight")
    assert implicit_w > info.width() + play.width() * 3
    assert implicit_h >= max(art.height(), play.height())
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
    widget.property("settings").setProperty("detailOrder", engine.toScriptValue(order))
    publish(media, session("one"), session("two", app="Player"))
    sections = [item.objectName() for item in popup_items(widget) if item.objectName().startswith("mediaV2Section_")]
    assert sections == [f"mediaV2Section_{name}" for name in order]
    assert not warnings
    sip.delete(widget)


def popup_window(widget: QQuickItem) -> QQuickWindow:
    window = widget.findChild(QQuickWindow, "mediaV2PopupRoot")
    assert window is not None
    return window


def popup_item(widget: QQuickItem, name: str) -> QQuickItem:
    matches = [item for item in popup_items(widget) if item.objectName() == name and item.isVisible()]
    assert matches, name
    return matches[-1]


def geometry(widget: QQuickItem, name: str) -> tuple[int, int, int, int]:
    item = popup_item(widget, name)
    point = item.mapToItem(popup_item(widget, "mediaV2Border"), QPointF(0, 0))
    return round(point.x()), round(point.y()), round(item.width()), round(item.height())


def open_popup(widget: QQuickItem, wait_ms: int = 900) -> QQuickWindow:
    QMetaObject.invokeMethod(widget, "runAction", Q_ARG(str, "toggle_media_menu"))
    wait(wait_ms)
    return popup_window(widget)


def set_list(widget: QQuickItem, name: str, value: list[str]) -> None:
    engine = getattr(widget, "owned_engine")
    widget.property("settings").setProperty(name, engine.toScriptValue(value))


@pytest.mark.parametrize(
    ("options", "mode"),
    [
        ({}, "default"),
        ({"scale": 0.75, "popupControlSize": 30}, "scaled"),
        ({"artworkPosition": "top"}, "art_top"),
        ({"timestamps": "inline"}, "inline"),
        ({"equalizerPosition": "top", "showDivider": False}, "eq_top"),
    ],
)
def test_popup_layout_invariants(media: MediaService, options: dict[str, Any], mode: str) -> None:
    widget, warnings = load(**options)
    publish(media, session("one"), session("two"))
    window = open_popup(widget)
    assert window.isVisible()
    border = popup_item(widget, "mediaV2Border")
    bw, bh = round(border.width()), round(border.height())
    assert bw > 0 and bh > 0

    for name in (
        "mediaV2Disc",
        "mediaV2Section_title",
        "mediaV2Device",
        "mediaV2Selector",
        "mediaV2Progress",
        "mediaV2Elapsed",
        "mediaV2Duration",
        "mediaV2Popupplay",
        "mediaV2Popupnext",
        "mediaV2EqualizerArea",
    ):
        x, y, w, h = geometry(widget, name)
        assert w > 0 and h > 0, name
        assert x >= 0 and y >= 0 and x + w <= bw and y + h <= bh, (name, (x, y, w, h), (bw, bh))

    disc = geometry(widget, "mediaV2Disc")
    title = geometry(widget, "mediaV2Section_title")
    device = geometry(widget, "mediaV2Device")
    selector = geometry(widget, "mediaV2Selector")
    progress = geometry(widget, "mediaV2Progress")
    elapsed = geometry(widget, "mediaV2Elapsed")
    duration = geometry(widget, "mediaV2Duration")
    play = geometry(widget, "mediaV2Popupplay")
    nxt = geometry(widget, "mediaV2Popupnext")
    eq = geometry(widget, "mediaV2EqualizerArea")

    assert device[0] + device[2] <= selector[0]
    assert play[2] > nxt[2] and play[0] + play[2] <= nxt[0]

    if mode == "default":
        sep = geometry(widget, "mediaV2Separator")
        assert disc[0] + disc[2] <= title[0]
        assert elapsed[0] + elapsed[2] <= duration[0]
        assert eq[1] >= sep[1] + sep[3] > disc[1] + disc[3]
    elif mode == "scaled":
        assert bw < 500 and disc[2] < 224 and eq[2] < 583
    elif mode == "art_top":
        assert abs((disc[0] + disc[2] / 2) - bw / 2) <= 4
        assert title[1] >= disc[1] + disc[3]
    elif mode == "inline":
        assert elapsed[0] + elapsed[2] <= progress[0]
        assert abs((elapsed[1] + elapsed[3] / 2) - (progress[1] + progress[3] / 2)) <= 12
    elif mode == "eq_top":
        assert eq[1] + eq[3] <= disc[1]
        assert nxt[1] >= eq[1] + eq[3]
        assert not [
            item for item in popup_items(widget) if item.objectName() == "mediaV2Separator" and item.isVisible()
        ]

    assert not warnings
    window.hide()
    sip.delete(widget)


def test_popup_opens_slides_and_closes_with_its_motion(media: MediaService) -> None:
    widget, warnings = load()
    publish(media, session("one"))
    dismissed: list[bool] = []
    window = popup_window(widget)
    cast(Any, window).dismissed.connect(dismissed.append)
    QMetaObject.invokeMethod(widget, "runAction", Q_ARG(str, "toggle_media_menu"))
    wait(30)
    assert window.isVisible() and window.opacity() < 1
    assert popup_item(widget, "mediaV2Section_title").property("progress") < 1
    wait(900)
    assert window.opacity() == 1
    origin = widget.mapToGlobal(QPointF(0, 0))
    assert window.y() == round(origin.y()) + round(widget.height()) + 6
    assert popup_item(widget, "mediaV2Section_title").property("progress") == 1
    assert info_description(widget) == "Expanded media player"
    QMetaObject.invokeMethod(widget, "runAction", Q_ARG(str, "toggle_media_menu"))
    wait(30)
    assert window.isVisible() and window.property("closing")
    wait(600)
    assert not window.isVisible()
    assert dismissed == [True]
    assert info_description(widget) == "Collapsed media player"
    assert not warnings
    sip.delete(widget)


def info_description(widget: QQuickItem) -> str:
    info = find(widget, "mediaV2Info")
    for child in info.children():
        meta = child.metaObject()
        if meta is not None and (meta.className() or "").startswith("QQuickAccessibleAttached"):
            return child.property("description")
    return ""


def test_reopening_while_closing_resumes_instead_of_flashing(media: MediaService) -> None:
    widget, _ = load()
    publish(media, session("one"))
    window = open_popup(widget)
    QMetaObject.invokeMethod(widget, "runAction", Q_ARG(str, "toggle_media_menu"))
    wait(150)
    assert window.property("closing")
    QMetaObject.invokeMethod(widget, "runAction", Q_ARG(str, "toggle_media_menu"))
    wait(900)
    assert window.isVisible() and not window.property("closing") and window.opacity() == 1
    window.hide()
    sip.delete(widget)


def test_hide_empty_closes_the_popup(media: MediaService) -> None:
    widget, _ = load(hideEmpty=True)
    publish(media, session("one"))
    window = open_popup(widget)
    publish(media)
    wait(600)
    assert not window.isVisible()
    sip.delete(widget)


def test_popup_seek_requires_the_revision_it_started_with(media: MediaService, monkeypatch: pytest.MonkeyPatch) -> None:
    seeks: list[tuple[str, float, int | None]] = []

    def seek(sid: str, seconds: float, revision: int | None) -> None:
        seeks.append((sid, seconds, revision))

    monkeypatch.setattr(media, "seek", seek)
    widget, _ = load()
    publish(media, session("one"))
    open_popup(widget)
    slider: Any = popup_item(widget, "mediaV2Progress")
    slider.interactionStarted.emit()
    slider.seekRequested.emit(0.5)
    assert seeks == [("one", 100.0, 1)]
    slider.interactionStarted.emit()
    publish(media, session("one", revision=2))
    slider.seekRequested.emit(0.25)
    assert seeks == [("one", 100.0, 1)]
    popup_window(widget).hide()
    sip.delete(widget)


def ignore_seek(sid: str, seconds: float, revision: int | None) -> None:
    pass


def test_rejected_seek_snaps_the_playhead_back(media: MediaService, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(media, "seek", ignore_seek)
    widget, _ = load(seekSmoothingMs=0)
    publish(media, session("one"))
    open_popup(widget)
    slider = popup_item(widget, "mediaV2Progress")
    assert slider.property("visualProgress") == pytest.approx(0.15, abs=0.01)
    QMetaObject.invokeMethod(slider, "begin")
    QMetaObject.invokeMethod(slider, "commit", Q_ARG(float, 0.8))
    slider.setProperty("visualProgress", 0.8)
    assert slider.property("pending") == pytest.approx(0.8)
    media.action_finished.emit("one", "seek", False)
    wait(20)
    assert slider.property("pending") == -1
    assert slider.property("visualProgress") == pytest.approx(0.15, abs=0.01)
    assert info_description(widget) == "Player did not accept seek"
    popup_window(widget).hide()
    sip.delete(widget)


def test_pending_seek_holds_until_the_player_catches_up(media: MediaService, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(media, "seek", ignore_seek)
    widget, _ = load(seekSmoothingMs=0)
    publish(media, session("one"))
    open_popup(widget)
    slider = popup_item(widget, "mediaV2Progress")
    QMetaObject.invokeMethod(slider, "begin")
    QMetaObject.invokeMethod(slider, "commit", Q_ARG(float, 0.8))
    slider.setProperty("visualProgress", 0.8)
    QMetaObject.invokeMethod(slider, "setProgress", Q_ARG(float, 0.15), Q_ARG(bool, False), Q_ARG(float, 0.0))
    assert slider.property("visualProgress") == pytest.approx(0.8)
    QMetaObject.invokeMethod(slider, "setProgress", Q_ARG(float, 0.795), Q_ARG(bool, False), Q_ARG(float, 0.0))
    assert slider.property("pending") == -1 and slider.property("visualProgress") == pytest.approx(0.795)
    QMetaObject.invokeMethod(slider, "begin")
    QMetaObject.invokeMethod(slider, "commit", Q_ARG(float, 0.9))
    assert slider.property("pending") == pytest.approx(0.9)
    wait(1100)
    assert slider.property("pending") == -1
    popup_window(widget).hide()
    sip.delete(widget)


def test_small_work_area_bounds_the_popup_and_scrolls(media: MediaService, monkeypatch: pytest.MonkeyPatch) -> None:
    class Screen:
        def availableGeometry(self) -> QRect:
            return QRect(0, 0, 500, 300)

        def geometry(self) -> QRect:
            return QRect(0, 0, 500, 340)

    class Application:
        @staticmethod
        def screenAt(point: object) -> Screen:
            return Screen()

        @staticmethod
        def platformName() -> str:
            return "offscreen"

    monkeypatch.setattr(popup_shell, "QGuiApplication", Application)
    widget, _ = load()
    publish(media, session("one"))
    window = open_popup(widget)
    assert (window.width(), window.height()) == (500, 300)
    assert (window.x(), window.y()) == (0, 0)
    viewport = popup_item(widget, "mediaV2Viewport")
    assert viewport.property("contentHeight") == 569
    window.hide()
    sip.delete(widget)


def test_popup_shell_maps_v2_border_and_corner_options() -> None:
    assert border_color_value("None") == DWMWA_COLOR_NONE
    assert border_color_value("System") == border_color_value("system") == DWMWA_COLOR_DEFAULT
    assert border_color_value("#112233") == 0x332211
    assert border_color_value("#11223344") == 0x44332211
    assert corner_radius(True, True, "normal") == 8
    assert corner_radius(True, True, "small") == 4
    assert corner_radius(False, True, "normal") == 0
    assert corner_radius(True, False, "normal") == 0


def test_keyboard_open_focuses_the_first_enabled_control(media: MediaService) -> None:
    widget, _ = load()
    publish(media, session("one", playback=Playback(PlaybackState.PAUSED, capabilities=Capabilities(can_next=True))))
    open_popup(widget)
    assert popup_item(widget, "mediaV2Popupnext").hasActiveFocus()
    popup_window(widget).hide()
    sip.delete(widget)


def test_equalizer_section_presets_tabs_and_effect(media: MediaService) -> None:
    widget, warnings = load()
    publish(media, session("one"))
    open_popup(widget)
    section = popup_item(widget, "mediaV2EqualizerArea")
    assert geometry(widget, "mediaV2SectionTabs")[2:] == (224, 26)
    assert popup_item(widget, "mediaV2PresetSlot").width() > 0
    assert popup_item(widget, "mediaV2ActionSlot").width() == 0
    bass = popup_item(widget, "mediaV2Preset_Bass")
    QMetaObject.invokeMethod(bass, "clicked")
    wait(50)
    page = popup_item(widget, "mediaV2EqualizerPage")
    assert page.property("phase") < 1600
    assert popup_item(widget, "mediaV2PresetCaption").property("text") == "Bass"
    wait(1800)
    assert [round(value) for value in page.property("gains").toVariant()] == [5, 7, 5, 2, 1, 0, 0, 0, 1, 2]
    holder = section.childItems()[0]
    QMetaObject.invokeMethod(holder, "select", Q_ARG(int, 1))
    wait(500)
    assert popup_item(widget, "mediaV2ActionSlot").width() > 0
    assert popup_item(widget, "mediaV2PresetSlot").width() == 0
    assert (
        popup_item(widget, "mediaV2AudioStatus").property("text") == "Audio processing requires the native processor."
    )
    assert not warnings
    popup_window(widget).hide()
    sip.delete(widget)


def test_equalizer_section_finish_settles_behaviors_without_warnings(media: MediaService) -> None:
    widget, warnings = load()
    publish(media, session("one"))
    open_popup(widget)
    section = popup_item(widget, "mediaV2EqualizerArea")
    holder = section.childItems()[0]
    QMetaObject.invokeMethod(holder, "select", Q_ARG(int, 1))
    QMetaObject.invokeMethod(holder, "finish")
    assert popup_item(widget, "mediaV2ActionSlot").width() > 0
    assert popup_item(widget, "mediaV2PresetSlot").width() == 0
    eq_page_content = next(item for item in popup_items(widget) if item.objectName() == "mediaV2EqualizerPage")
    eq_page = eq_page_content.parentItem()
    audio_page = popup_item(widget, "mediaV2AudioPage").parentItem()
    assert eq_page is not None and audio_page is not None
    assert not eq_page.isVisible()
    assert eq_page.property("offset") == -1
    assert eq_page.property("fade") == 0
    assert audio_page.property("offset") == 0
    assert audio_page.property("fade") == 1
    assert not warnings
    popup_window(widget).hide()
    sip.delete(widget)


def test_theme_defaults_follow_light_and_dark_theme(media: MediaService) -> None:
    hints = QGuiApplication.styleHints()
    assert hints is not None
    previous = hints.colorScheme()
    try:
        hints.setColorScheme(Qt.ColorScheme.Light)
        widget, warnings = load()
        settings = widget.property("settings")
        theme = widget.property("theme")
        assert theme.property("dark") is False
        assert settings.property("backgroundColor") == theme.property("colors").property("background")
        assert settings.property("textColor") == theme.property("colors").property("text")
        assert settings.property("popupColor") == theme.property("popup").property("background")
        assert settings.property("popupTextColor") == theme.property("colors").property("text")
        assert settings.property("popupSecondaryTextColor") == theme.property("colors").property("textSecondary")
        assert settings.property("fontFamily") == ""
        style = widget.property("style")
        assert style.property("sectionColors").property("eqFill") == theme.property("colors").property("accent")
        assert style.property("sectionColors").property("applyText") == QColor("#FFFFFF")
        assert not warnings
        sip.delete(widget)
    finally:
        hints.setColorScheme(previous)


def test_vertical_bar_stacks_controls_and_places_popup_beside_edges(
    media: MediaService, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Screen:
        def availableGeometry(self) -> QRect:
            return QRect(0, 0, 1920, 1040)

        def geometry(self) -> QRect:
            return QRect(0, 0, 1920, 1080)

    class Application:
        @staticmethod
        def screenAt(point: object) -> Screen:
            return Screen()

        @staticmethod
        def platformName() -> str:
            return "offscreen"

    monkeypatch.setattr(popup_shell, "QGuiApplication", Application)
    shell = popup_shell.MediaPopupShell()
    assert shell.place(10, 100, 35, 160, 625, 569, "left", "left", "down", 6, 0) == QPoint(51, 100)
    assert shell.place(10, 100, 35, 160, 625, 569, "left", "center", "down", 6, 0) == QPoint(51, 0)
    assert shell.place(1875, 100, 35, 160, 625, 569, "right", "left", "down", 6, 0) == QPoint(1244, 100)
    assert shell.place(500, 1000, 200, 35, 625, 569, "bottom", "right", "down", 6, 0) == QPoint(75, 425)
    assert shell.place(500, 10, 200, 35, 625, 569, "top", "right", "down", 6, 0) == QPoint(75, 51)

    for edge in ("left", "right"):
        widget, warnings = load(edge=edge)
        publish(media, session("one"))
        assert widget.property("vertical") is True
        assert find(widget, "mediaV2Text").property("visible") is False
        assert widget.property("implicitHeight") > widget.property("implicitWidth")
        prev_btn = find(widget, "mediaV2previous")
        play_btn = find(widget, "mediaV2play")
        next_btn = find(widget, "mediaV2next")
        assert prev_btn.y() < play_btn.y() < next_btn.y()
        assert prev_btn.x() == play_btn.x() == next_btn.x()
        window = open_popup(widget)
        assert window.isVisible()
        assert not warnings
        window.hide()
        sip.delete(widget)


def test_bar_uses_label_and_resolves_theme_or_configured_font(media: MediaService) -> None:
    widget, warnings = load()
    publish(media, session("one"))
    theme = widget.property("theme")
    assert widget.property("barFontFamily") == theme.property("bar").property("font").family()
    assert widget.property("fontFamily") == theme.property("popup").property("font").family()
    title_slot = find(widget, "mediaV2Title")
    time_label = find(widget, "mediaV2Time")
    time_meta = time_label.metaObject()
    assert time_meta is not None and (time_meta.className() or "").startswith(("Label", "QQuickLabel"))
    child_classes = [
        meta.className() or "" for child in title_slot.childItems() if (meta := child.metaObject()) is not None
    ]
    assert any(name.startswith(("Label", "QQuickLabel")) for name in child_classes)
    assert not warnings
    sip.delete(widget)

    custom, custom_warnings = load(fontFamily="Consolas")
    assert custom.property("barFontFamily") == "Consolas"
    assert custom.property("fontFamily") == "Consolas"
    assert not custom_warnings
    sip.delete(custom)

    missing, missing_warnings = load(fontFamily="__NonexistentFontFamily__")
    assert missing.property("barFontFamily") == "__NonexistentFontFamily__"
    assert missing.property("fontFamily") == "__NonexistentFontFamily__"
    assert not missing_warnings
    sip.delete(missing)


def test_popup_timing_scales_with_theme_and_supports_instant(media: MediaService) -> None:
    default_widget, warnings = load()
    settings = default_widget.property("settings")
    theme = default_widget.property("theme")
    assert settings.property("popupOpenDuration") == theme.property("popup").property("openDuration") == 180
    assert settings.property("popupCloseDuration") == theme.property("popup").property("closeDuration") == 140
    window = popup_window(default_widget)
    assert window.property("openScale") == pytest.approx(1.0)
    assert window.property("closeScale") == pytest.approx(1.0)
    assert not warnings
    sip.delete(default_widget)

    scaled_widget, scaled_warnings = load()
    scaled_settings = scaled_widget.property("settings")
    scaled_settings.setProperty("popupOpenDuration", 360)
    scaled_settings.setProperty("popupCloseDuration", 280)
    scaled_window = popup_window(scaled_widget)
    assert scaled_window.property("openScale") == pytest.approx(2.0)
    assert scaled_window.property("closeScale") == pytest.approx(2.0)
    assert not scaled_warnings
    sip.delete(scaled_widget)

    instant_widget, instant_warnings = load()
    instant_settings = instant_widget.property("settings")
    instant_settings.setProperty("popupOpenDuration", 0)
    instant_settings.setProperty("popupCloseDuration", 0)
    publish(media, session("one"))
    dismissed: list[bool] = []
    instant_win = popup_window(instant_widget)
    cast(Any, instant_win).dismissed.connect(dismissed.append)
    QMetaObject.invokeMethod(instant_widget, "runAction", Q_ARG(str, "toggle_media_menu"))
    wait(10)
    assert instant_win.isVisible() and instant_win.opacity() == 1
    assert popup_item(instant_widget, "mediaV2Section_title").property("progress") == 1
    QMetaObject.invokeMethod(instant_widget, "runAction", Q_ARG(str, "toggle_media_menu"))
    wait(10)
    assert not instant_win.isVisible()
    assert dismissed == [True]
    assert not instant_warnings
    sip.delete(instant_widget)


class QmlStereoTestFake(QObject):
    changed = pyqtSignal()
    closed = False

    def __init__(self) -> None:
        super().__init__()
        self._states: dict[int, StereoTestState] = {}

    def active(self, token: object) -> bool:
        return self.state_for(token).status in ("preparing", "playing")

    def state_for(self, token: object) -> StereoTestState:
        return self._states.get(id(token), StereoTestState())

    def start(self, token: object, output: AudioOutputState) -> bool:
        self._states[id(token)] = StereoTestState("playing", f"Testing {output.friendly_name or 'speakers'}.")
        self.changed.emit()
        return True

    def cancel(self, token: object) -> None:
        if id(token) not in self._states:
            return
        self._states.pop(id(token), None)
        self.changed.emit()


def test_audio_header_stereo_test_button_toggles_and_cancels_on_tab_or_hide(
    media: MediaService, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = QmlStereoTestFake()
    shared_calls = 0

    def get_shared() -> QmlStereoTestFake:
        nonlocal shared_calls
        shared_calls += 1
        return fake

    monkeypatch.setattr(eq_view_module.StereoTestService, "shared", staticmethod(get_shared))

    widget, warnings = load()
    try:
        publish(media, session("one"))
        window = open_popup(widget)
        area = popup_item(widget, "mediaV2EqualizerArea")
        section = cast(QQuickItem, area.property("item"))
        assert section is not None
        assert shared_calls == 0

        QMetaObject.invokeMethod(section, "select", Q_ARG(int, 1))
        wait(200)
        button = popup_item(widget, "mediaV2StereoTestButton")
        status = popup_item(widget, "mediaV2AudioStatus")
        assert button.property("text") == "Test"

        QMetaObject.invokeMethod(button, "clicked")
        wait(50)
        assert shared_calls == 1
        assert button.property("text") == "Stop"
        assert str(status.property("shown")).startswith("Testing ")

        QMetaObject.invokeMethod(section, "select", Q_ARG(int, 0))
        wait(200)
        QMetaObject.invokeMethod(section, "select", Q_ARG(int, 1))
        wait(200)
        assert button.property("text") == "Test"

        QMetaObject.invokeMethod(button, "clicked")
        wait(50)
        assert button.property("text") == "Stop"
        assert fake._states
        window.hide()
        wait(200)
        assert not fake._states
        open_popup(widget)
        section = cast(QQuickItem, popup_item(widget, "mediaV2EqualizerArea").property("item"))
        QMetaObject.invokeMethod(section, "select", Q_ARG(int, 1))
        wait(200)
        assert popup_item(widget, "mediaV2StereoTestButton").property("text") == "Test"
        assert not warnings
    finally:
        sip.delete(widget)


def test_bar_styles_info_mode_and_visibility_toggles(media: MediaService) -> None:
    default_widget, default_warnings = load()
    standard_widget, standard_warnings = load(barStyle="standard")
    try:
        publish(media, session("one"))
        assert default_widget.property("implicitWidth") == standard_widget.property("implicitWidth")
        assert find(default_widget, "mediaV2Time").property("text") == "00:30 / 03:20"
        assert find(default_widget, "mediaV2Text").property("width") == 120
        assert find(default_widget, "mediaV2BarAmbient").property("active") is False
        assert not default_warnings and not standard_warnings
    finally:
        sip.delete(default_widget)
        sip.delete(standard_widget)

    minimal_widget, minimal_warnings = load(barStyle="minimal")
    try:
        publish(media, session("one"))
        assert find(minimal_widget, "mediaV2Text").property("visible") is False
        assert find(minimal_widget, "mediaV2BarAmbient").property("active") is False
        assert not minimal_warnings
    finally:
        sip.delete(minimal_widget)

    mini_widget, mini_warnings = load(barStyle="mini", infoMode="artist", maxLabelWidth=160)
    try:
        publish(media, session("one"))
        assert find(mini_widget, "mediaV2Title").property("visible") is False
        assert find(mini_widget, "mediaV2Controls").property("visible") is False
        assert find(mini_widget, "mediaV2Text").property("width") == 84
        assert find(mini_widget, "mediaV2Time").property("visible") is True
        assert find(mini_widget, "mediaV2Time").property("text") == "Artist"
        assert mini_widget.property("implicitWidth") < 160
        assert not mini_warnings
    finally:
        sip.delete(mini_widget)

    publish(media)
    ambient_widget, ambient_warnings = load(
        barStyle="ambient", maxLabelWidth=180, showThumbnail=False, showControls=False
    )
    try:
        loader = find(ambient_widget, "mediaV2BarAmbient")
        assert loader.property("active") is True
        surface = cast(QQuickItem, loader.property("item"))
        assert surface is not None
        assert surface.property("live") is False
        publish(media, session("one"))
        assert surface.property("live") is True
        assert find(ambient_widget, "mediaV2Art").property("visible") is False
        assert find(ambient_widget, "mediaV2Controls").property("visible") is False
        assert find(ambient_widget, "mediaV2Text").property("x") == 0
        assert find(ambient_widget, "mediaV2Text").property("width") == 180
        ambient_widget.setProperty("visible", False)
        wait(10)
        assert surface.property("live") is False
        assert not ambient_warnings
    finally:
        sip.delete(ambient_widget)

    vertical_widget, vertical_warnings = load(edge="left", showThumbnail=False, showControls=False)
    try:
        publish(media, session("one"))
        assert find(vertical_widget, "mediaV2Art").property("visible") is False
        assert find(vertical_widget, "mediaV2Controls").property("visible") is False
        assert not vertical_warnings
    finally:
        sip.delete(vertical_widget)


def _solid_png(color: str) -> bytes:
    image = QImage(32, 32, QImage.Format.Format_RGBA8888)
    image.fill(QColor(color))
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data.data())


def test_adaptive_colors_opt_in_and_default_preservation(media: MediaService) -> None:
    def make_art_session() -> MediaSessionState:
        return MediaSessionState(
            Player("one", "Player.exe", "Player"),
            metadata=Metadata(
                title="Song",
                artist="Artist",
                artwork=Artwork(data=_solid_png("#2050c0"), content_type="image/png", content_hash="art1"),
            ),
            playback=Playback(PlaybackState.PLAYING, capabilities=FULL),
            timeline=Timeline(position=30.0, duration=200.0, known=True),
            metadata_ready=True,
            seek_revision=1,
        )

    default_widget, default_warnings = load()
    getattr(default_widget, "owned_engine").addImageProvider(MEDIA_ART_PROVIDER, MediaArtProvider())
    try:
        default_settings = default_widget.property("settings")
        default_settings.setProperty("popupTextColor", QColor("#abcdef"))
        default_settings.setProperty("popupSecondaryTextColor", QColor("#99aabb"))
        default_settings.setProperty("accentColor", QColor("#ff5500"))
        publish(media, make_art_session())
        open_popup(default_widget)
        assert QColor(popup_item(default_widget, "mediaV2PopupTitle").property("color")).name() == "#abcdef"
        assert QColor(popup_item(default_widget, "mediaV2Elapsed").property("color")).name() == "#99aabb"
        assert QColor(popup_item(default_widget, "mediaV2Progress").property("fillColor")).name() == "#ff5500"
        assert not default_warnings
    finally:
        sip.delete(default_widget)

    adaptive_widget, adaptive_warnings = load(adaptiveColors=True)
    getattr(adaptive_widget, "owned_engine").addImageProvider(MEDIA_ART_PROVIDER, MediaArtProvider())
    try:
        adaptive_settings = adaptive_widget.property("settings")
        adaptive_settings.setProperty("popupTextColor", QColor("#abcdef"))
        adaptive_settings.setProperty("popupSecondaryTextColor", QColor("#99aabb"))
        adaptive_settings.setProperty("accentColor", QColor("#ff5500"))
        publish(media, make_art_session())
        open_popup(adaptive_widget)
        surf = popup_item(adaptive_widget, "mediaV2Surface")
        assert surf.property("extractPalette") is True
        expected_title = str(surf.property("adaptiveTitleColor"))
        expected_secondary = str(surf.property("adaptiveSecondaryColor"))
        expected_accent = str(surf.property("adaptiveAccentColor"))
        assert QColor(popup_item(adaptive_widget, "mediaV2PopupTitle").property("color")).name() == expected_title
        assert QColor(popup_item(adaptive_widget, "mediaV2Elapsed").property("color")).name() == expected_secondary
        assert QColor(popup_item(adaptive_widget, "mediaV2Progress").property("fillColor")).name() == expected_accent
        assert expected_title != "#abcdef"
        assert not adaptive_warnings
    finally:
        sip.delete(adaptive_widget)


class FakeLyricsOwner(QObject):
    changed = pyqtSignal(object)

    def __init__(self) -> None:
        super().__init__()
        self.closed = False
        self.states: dict[LyricsQuery, LyricsState] = {}
        self.watched: dict[object, LyricsQuery] = {}

    def configure(self, **_: object) -> None:
        pass

    def state(self, query: LyricsQuery) -> LyricsState:
        return self.states.get(query, LyricsState("loading"))

    def watch(self, token: object, query: LyricsQuery) -> None:
        self.watched[token] = query

    def unwatch(self, token: object) -> None:
        self.watched.pop(token, None)

    def retry(self, query: LyricsQuery) -> None:
        pass


def test_eq_curve_edge_fade_and_lyrics_on_bar(media: MediaService, monkeypatch: pytest.MonkeyPatch) -> None:
    owner = FakeLyricsOwner()
    shared_calls = 0
    doc = parse_lyrics("[00:25.00]Active lyric line\n[00:40.00]Next lyric line")

    def get_shared() -> FakeLyricsOwner:
        nonlocal shared_calls
        shared_calls += 1
        return owner

    monkeypatch.setattr(line_module.LyricsService, "shared", staticmethod(get_shared))
    query = LyricsQuery("Song", "Artist", "", 200000).normalized()
    owner.states[query] = LyricsState("ready", doc)

    widget, warnings = load()
    try:
        publish(media, session("one"))
        assert shared_calls == 0
        assert find(widget, "mediaV2Title").property("text") == "Song"
        open_popup(widget)
        hidden_curves = [item for item in popup_items(widget) if item.objectName() == "mediaV2EqCurve"]
        assert hidden_curves and not hidden_curves[0].isVisible()

        settings = widget.property("settings")
        settings.property("equalizer").setProperty("showCurve", True)
        wait(50)
        curve = popup_item(widget, "mediaV2EqCurve")
        assert curve.isVisible()
        area = popup_item(widget, "mediaV2EqualizerArea")
        section = cast(QQuickItem, area.property("item"))
        settings.property("equalizer").setProperty("preset", "Bass")
        wait(50)
        assert shared_calls == 0
        QMetaObject.invokeMethod(section, "select", Q_ARG(int, 2))
        wait(200)
        fade_item = popup_item(widget, "mediaV2LyricsEdgeFade")
        assert QQmlProperty.read(fade_item, "layer.enabled") is False
        settings.property("lyrics").setProperty("edgeFade", 24)
        wait(50)
        assert QQmlProperty.read(fade_item, "layer.enabled") is True
        assert shared_calls == 1
        assert not warnings
    finally:
        sip.delete(widget)

    publish(media)
    host = QQuickWindow()
    fallback_widget, fallback_warnings = load(lyricsOnBar="fallback", hideEmpty=True)
    fallback_widget.setParentItem(host.contentItem())
    host.show()
    wait(20)
    try:
        before = shared_calls
        assert fallback_widget.property("visible") is False
        assert shared_calls == before
        publish(media, session("one"))
        for _ in range(40):
            if fallback_widget.property("visible"):
                break
            wait(50)
        assert fallback_widget.property("visible") is True
        wait(50)
        assert shared_calls > before
        assert find(fallback_widget, "mediaV2Title").property("text") == "Active lyric line"
        win = open_popup(fallback_widget)
        wait(50)
        assert find(fallback_widget, "mediaV2Title").property("text") == "Song"
        win.hide()
        wait(50)
        assert find(fallback_widget, "mediaV2Title").property("text") == "Active lyric line"
        assert not fallback_warnings
    finally:
        sip.delete(fallback_widget)
        host.hide()
        sip.delete(host)

    replace_widget, replace_warnings = load(lyricsOnBar="replace")
    try:
        owner.states[query] = LyricsState("missing")
        owner.changed.emit(query)
        publish(media, session("one"))
        wait(50)
        assert find(replace_widget, "mediaV2Title").property("text") == "Song"
        owner.states[query] = LyricsState("ready", doc)
        owner.changed.emit(query)
        wait(50)
        assert find(replace_widget, "mediaV2Title").property("text") == "Active lyric line"
        open_popup(replace_widget)
        wait(50)
        assert find(replace_widget, "mediaV2Title").property("text") == "Active lyric line"
        assert not replace_warnings
    finally:
        sip.delete(replace_widget)


def test_manual_lyrics_search_minimal_entry_and_hidden_bar_lyrics_gating(
    media: MediaService, monkeypatch: pytest.MonkeyPatch, popup_state_file: Path
) -> None:
    owner = FakeLyricsOwner()
    shared_calls = 0

    def get_shared() -> FakeLyricsOwner:
        nonlocal shared_calls
        shared_calls += 1
        return owner

    monkeypatch.setattr(line_module.LyricsService, "shared", staticmethod(get_shared))

    manual_widget, manual_warnings = load()
    try:
        manual_widget.property("settings").property("lyrics").setProperty("autoLookup", False)
        publish(media, session("one"))
        open_popup(manual_widget)
        section = cast(QQuickItem, popup_item(manual_widget, "mediaV2EqualizerArea").property("item"))
        QMetaObject.invokeMethod(section, "select", Q_ARG(int, 2))
        wait(200)
        retry_btn = popup_item(manual_widget, "mediaV2LyricsRetry")
        assert retry_btn.property("text") == "Search"
        assert shared_calls == 0
        QMetaObject.invokeMethod(retry_btn, "clicked")
        wait(50)
        assert shared_calls == 1
        assert not manual_warnings
    finally:
        sip.delete(manual_widget)
    popup_state_file.write_text('{"tab": 0}', encoding="utf-8")

    host = QQuickWindow()
    host.resize(400, 60)
    minimal_no_art, minimal_warnings = load(barStyle="minimal", showThumbnail=False)
    minimal_no_art.setParentItem(host.contentItem())
    host.show()
    wait(50)
    try:
        publish(media, session("one"))
        info = find(minimal_no_art, "mediaV2Info")
        glyph = find(minimal_no_art, "mediaV2MenuGlyph")
        assert info.width() >= 24 and info.height() >= 24
        assert glyph.isVisible()
        assert shared_calls == 1
        center = info.mapToScene(QPointF(info.width() / 2, info.height() / 2)).toPoint()
        cast(Any, QTest).mouseClick(host, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center)
        wait(50)
        assert popup_window(minimal_no_art).isVisible()
        assert not minimal_warnings
    finally:
        sip.delete(minimal_no_art)
        host.hide()
        sip.delete(host)

    for opts in ({"barStyle": "minimal"}, {"barStyle": "mini"}, {"edge": "left"}):
        hidden_lyrics, hidden_warnings = load(lyricsOnBar="replace", **opts)
        try:
            publish(media, session("one"))
            wait(50)
            assert shared_calls == 1
            assert not hidden_warnings
        finally:
            sip.delete(hidden_lyrics)


def test_equalizer_band_shows_its_gain_while_held_and_resets_on_double_click(media: MediaService) -> None:
    widget, warnings = load()
    publish(media, session("one"))
    open_popup(widget)
    QMetaObject.invokeMethod(popup_item(widget, "mediaV2Preset_Bass"), "clicked")
    wait(1800)
    page = popup_item(widget, "mediaV2EqualizerPage")
    band = popup_item(widget, "mediaV2EqBand_63")
    labels = [item for item in cast(QQuickItem, band.parentItem()).childItems() if item is not band]
    assert [item.property("text") for item in labels] == ["63"]
    band.setProperty("pointerHeld", True)
    assert labels[0].property("text") == "+7.0"
    band.setProperty("pointerHeld", False)
    assert labels[0].property("text") == "63"
    assert band.isEnabled()
    center = band.mapToScene(QPointF(band.width() / 2, band.height() * 0.9)).toPoint()
    cast(Any, QTest).mouseDClick(
        popup_window(widget), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center
    )
    wait(100)
    assert round(page.property("gains").toVariant()[1], 2) == 0
    assert not warnings
    popup_window(widget).hide()
    sip.delete(widget)


def test_popup_opens_on_the_last_tab(media: MediaService, popup_state_file: Path) -> None:
    popup_state_file.write_text('{"tab": 2}', encoding="utf-8")
    widget, warnings = load()
    publish(media, session("one"))
    open_popup(widget)
    section = popup_item(widget, "mediaV2EqualizerArea").childItems()[0]
    assert section.property("activeIndex") == 2
    QMetaObject.invokeMethod(section, "select", Q_ARG(int, 1))
    wait(100)
    assert json.loads(popup_state_file.read_text(encoding="utf-8")) == {"tab": 1}
    assert popup_item(widget, "mediaV2ActionSlot").width() > 0
    assert not warnings
    popup_window(widget).hide()
    sip.delete(widget)
    popup_state_file.write_text("broken", encoding="utf-8")
    assert MediaPopupState().property("tab") == 0
