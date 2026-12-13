# pyright: reportPrivateUsage=false

from typing import Any, cast

import pytest
from PyQt6 import sip
from PyQt6.QtCore import Q_ARG, Q_RETURN_ARG, QByteArray, QMetaObject, QObject, QUrl, qInstallMessageHandler
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtQml import QQmlComponent, QQmlEngine
from PyQt6.QtQuick import QQuickItem

from core.bar.window import BarContext
from core.qml_types import register_qml_types
from core.services.media import media as media_module
from core.services.media.media import MediaService
from core.services.media.model import MediaSessionState, MediaState, Metadata, Playback, PlaybackState, Player
from core.services.process.process import Process
from core.utils.hotkey import Hotkey
from core.utils.win32 import system_function
from core.widget_files import BUILTIN_WIDGETS_DIR
from settings import QML_IMPORT_PATH
from tests.services.test_audio_visualizer import FakeCaptureService, capture, load_widget
from tests.support.bar import BarWindow
from tests.support.qt import wait

__all__ = ["capture"]


def no_thread(_service: MediaService) -> None:
    pass


def no_process(app_id: str) -> str:
    return ""


@pytest.fixture
def media(qapp: QGuiApplication, monkeypatch: pytest.MonkeyPatch) -> MediaService:
    monkeypatch.setattr(MediaService, "_run", no_thread)
    monkeypatch.setattr(MediaService, "_instance", None)
    monkeypatch.setattr(media_module, "get_process_name_for_aumid", no_process)
    return MediaService.instance()


def session(sid: str, title: str, artist: str = "") -> MediaSessionState:
    return MediaSessionState(
        Player(sid, "app.exe", "App"),
        metadata=Metadata(title=title, artist=artist),
        playback=Playback(PlaybackState.PLAYING),
        metadata_ready=True,
    )


def publish(media: MediaService, *sessions: MediaSessionState, active: str = "", manual: str | None = None) -> None:
    media._publish(MediaState(sessions, active or (sessions[0].session_id if sessions else None), manual, ready=True))
    wait(10)


def child(widget: QQuickItem, name: str) -> QQuickItem:
    found = widget.findChild(QQuickItem, name)
    assert found is not None
    return found


def settings_group(widget: QQuickItem, name: str) -> QObject:
    group = widget.property("settings").property(name)
    assert isinstance(group, QObject)
    return group


def instantiators(widget: QQuickItem) -> list[QObject]:
    return [
        item
        for item in widget.findChildren(QObject)
        if (meta := item.metaObject()) is not None and meta.className() == "QQmlInstantiator"
    ]


def unload(widget: QQuickItem, window: Any) -> None:
    sip.delete(widget)
    sip.delete(window)


@pytest.mark.parametrize(
    ("template", "separator", "title", "artist", "length", "scrolling", "expected"),
    [
        ("{title}", " - ", "Song", "Artist", 30, False, "Song"),
        ("{artist}{s}{title}", " | ", "Song", "Artist", 30, False, "Artist | Song"),
        ("{artist}{s}{title}", " | ", "Song", "", 30, False, "Song"),
        ("{artist}{s}{title}", " | ", "", "Artist", 30, False, "Artist"),
        ("{artist}{s}{title}", " | ", "", "", 30, False, ""),
        ("{title} [{album}]", " - ", "Song", "Artist", 30, False, "Song []"),
        ("{title", " - ", "Song", "Artist", 30, False, "Song"),
        ("title}", " - ", "Song", "Artist", 30, False, "Song"),
        ("{artist {title}", " - ", "Song", "Artist", 30, False, "Song"),
        ("{{ {title} }}", " - ", "Song", "Artist", 30, False, "Song }"),
        ("{title}}", " - ", "Song", "Artist", 30, False, "Song"),
        ("{artist}} {title}", " - ", "Song", "Artist", 30, False, "Song"),
        ("{artist} - {title}", " - ", "A long title", "Artist", 12, False, "Artist -..."),
        ("{title}", " - ", "Abcdefgh", "", 3, False, "Abc"),
        ("{title}", " - ", "Abcdefgh", "", 4, False, "A..."),
        ("{title}", " - ", "Abcdefgh", "", 0, False, "Abcdefgh"),
        ("{title}", " - ", "Abcdefgh", "", 4, True, "Abcdefgh"),
        ("  {title}  ", " - ", "  Song  ", "", 30, False, "Song"),
        ("{title}", " - ", "😀😀😀😀😀", "", 4, False, "😀..."),
    ],
)
def test_label_follows_the_v2_format_rules(
    capture: FakeCaptureService,
    media: MediaService,
    template: str,
    separator: str,
    title: str,
    artist: str,
    length: int,
    scrolling: bool,
    expected: str,
) -> None:
    widget, window, warnings, _engine = load_widget(
        showLabel=True, label=template, separator=separator, maxLabelLength=length
    )
    settings_group(widget, "scrollingLabel").setProperty("enabled", scrolling)
    publish(media, session("one", title, artist))
    assert widget.property("labelText") == expected
    assert widget.property("labelShown") is bool(expected)
    assert child(widget, "mediaLabel").property("visible") is bool(expected)
    assert not warnings
    unload(widget, window)


def test_label_follows_the_pinned_session_and_hides_without_media(
    capture: FakeCaptureService, media: MediaService
) -> None:
    widget, window, _warnings, _engine = load_widget(showLabel=True, label="{artist}{s}{title}")
    one, two = session("one", "First", "A"), session("two", "Second", "B")
    publish(media, one, two)
    assert widget.property("labelText") == "A - First"
    publish(media, one, two, active="two", manual="two")
    assert widget.property("labelText") == "B - Second"
    publish(media)
    assert widget.property("labelText") == "" and not widget.property("labelShown")
    unload(widget, window)


def test_without_show_label_no_media_service_is_needed(capture: FakeCaptureService, media: MediaService) -> None:
    widget, window, _warnings, _engine = load_widget()
    publish(media, session("one", "Song"))
    assert [item.property("count") for item in instantiators(widget)] == [0, 0]
    assert widget.property("labelText") == ""
    unload(widget, window)


def test_label_widens_the_widget_up_to_the_character_cap(capture: FakeCaptureService, media: MediaService) -> None:
    widget, window, _warnings, _engine = load_widget(showLabel=True, maxLabelLength=6, barCount=4)
    settings_group(widget, "scrollingLabel").setProperty("enabled", True)
    publish(media, session("one", "A very long title that has to scroll"))
    label = child(widget, "mediaLabel")
    average = widget.property("labelCap") / 6
    assert label.width() == pytest.approx(round(average * 6 + 0.49), abs=1)
    assert widget.property("implicitWidth") == max(24, label.width())
    assert label.property("scrollingNeeded")
    publish(media, session("one", "Hi"))
    assert not label.property("scrollingNeeded")
    assert widget.property("implicitWidth") == max(24, round(label.width()))
    unload(widget, window)


@pytest.mark.parametrize(
    ("style", "separated"), [("left", True), ("right", True), ("bounce", False), ("bounce-ease", False)]
)
def test_marquee_styles_holds_and_separator(
    capture: FakeCaptureService, media: MediaService, style: str, separated: bool
) -> None:
    widget, window, _warnings, _engine = load_widget(showLabel=True, maxLabelLength=4)
    scrolling = settings_group(widget, "scrollingLabel")
    for name, value in {"enabled": True, "style": style, "separator": " * ", "speed": 250, "delay": 60000}.items():
        scrolling.setProperty(name, value)
    publish(media, session("one", "A title much wider than four characters"))
    label = child(widget, "mediaLabel")
    assert label.property("scrollingNeeded") and label.property("holding")
    assert label.property("baseInterval") == 4
    assert str(label.property("displayText")).endswith(" * ") is separated
    scrolling.setProperty("delay", 0)
    scrolling.setProperty("speed", 1)
    publish(media, session("one", "Another title much wider than four characters"))
    assert not label.property("holding")
    for _ in range(3):
        label.setProperty("holding", False)
        QMetaObject.invokeMethod(label, "advance")
    offset = label.property("offset")
    if style == "left":
        assert offset == 3
    elif style == "right":
        assert offset == -3
    else:
        assert offset == 2
    unload(widget, window)


@pytest.mark.parametrize(("speed", "interval"), [(1, 1000), (30, 33), (100, 10), (250, 4)])
def test_marquee_speed_is_one_pixel_per_tick(
    capture: FakeCaptureService, media: MediaService, speed: int, interval: int
) -> None:
    widget, window, _warnings, _engine = load_widget(showLabel=True)
    scrolling = settings_group(widget, "scrollingLabel")
    scrolling.setProperty("enabled", True)
    scrolling.setProperty("speed", speed)
    assert child(widget, "mediaLabel").property("baseInterval") == interval
    unload(widget, window)


@pytest.mark.parametrize(("edge_fade", "width", "expected"), [(True, 12, 12), (True, 200, 200), (False, 12, 0)])
def test_edge_fade_width_reaches_the_marquee(
    capture: FakeCaptureService, media: MediaService, edge_fade: bool, width: int, expected: int
) -> None:
    widget, window, _warnings, _engine = load_widget(showLabel=True)
    scrolling = settings_group(widget, "scrollingLabel")
    scrolling.setProperty("edgeFade", edge_fade)
    scrolling.setProperty("fadeWidth", width)
    assert child(widget, "mediaLabel").property("fadeWidth") == expected
    unload(widget, window)


@pytest.mark.parametrize("opacity", [0.0, 0.35, 1.0])
def test_visualizer_opacity_leaves_the_label_alone(
    capture: FakeCaptureService, media: MediaService, opacity: float
) -> None:
    widget, window, _warnings, _engine = load_widget(showLabel=True, visualizerOpacity=opacity)
    publish(media, session("one", "Song"))
    assert child(widget, "graph").opacity() == pytest.approx(opacity)
    assert child(widget, "mediaLabel").opacity() == 1.0
    unload(widget, window)


def variant(value: Any) -> Any:
    return value.toVariant() if hasattr(value, "toVariant") else value


@pytest.mark.parametrize(
    ("fill", "angle", "stops"),
    [
        ("", None, None),
        (
            "linear-gradient(to top, #74c7ec, #89b4fa 50%, #cba6f7)",
            0,
            [(0, "#74c7ec"), (0.5, "#89b4fa"), (1, "#cba6f7")],
        ),
        ("linear-gradient(to right, red, blue)", 90, [(0, "red"), (1, "blue")]),
        ("linear-gradient(135deg, #ff0000 10%, #0000ff)", 135, [(0.1, "#ff0000"), (1, "#0000ff")]),
        (
            "linear-gradient(#111111, #222222, #333333, #444444)",
            180,
            [(0, "#111111"), (1 / 3, "#222222"), (2 / 3, "#333333"), (1, "#444444")],
        ),
        (
            "qlineargradient(x1: 0, y1: 1, x2: 0, y2: 0, stop: 0 #74c7ec, stop: 0.5 #89b4fa, stop: 1 #cba6f7)",
            0,
            [(0, "#74c7ec"), (0.5, "#89b4fa"), (1, "#cba6f7")],
        ),
        ("#89b4fa", 0, [(0, "#89b4fa"), (1, "#89b4fa")]),
        ("linear-gradient(to top, #ff000080, rgba(0, 0, 255, 0.5))", 0, [(0, "#80ff0000"), (1, "#800000ff")]),
    ],
)
def test_fill_accepts_the_styles_css_gradients(
    capture: FakeCaptureService, fill: str, angle: float | None, stops: list[tuple[float, str]] | None
) -> None:
    widget, window, warnings, _engine = load_widget(fill=fill, barCount=4)
    parsed = variant(widget.property("fillGradient"))
    if angle is None:
        assert parsed is None
    else:
        assert parsed["angle"] == pytest.approx(angle)
        assert [(pytest.approx(stop["position"]), stop["color"]) for stop in parsed["stops"]] == stops
        capture.play(frames=3)
        filled = [item for item in child(widget, "graph").childItems() if item.property("alpha") is not None]
        assert filled and all(item.property("visible") for item in filled)
    assert not warnings
    unload(widget, window)


def test_callbacks_and_keybindings_run_exec_actions(capture: FakeCaptureService, media: MediaService) -> None:
    widget, window, _warnings, engine = load_widget(onLeft="exec cmd.exe /c exit 0")
    binding = {"keys": "ctrl+alt+v", "action": "exec cmd.exe /c exit 3", "screen": "cursor"}
    widget.property("settings").setProperty("keybindings", engine.toScriptValue([binding]))
    wait(10)
    [process] = widget.findChildren(Process)
    QMetaObject.invokeMethod(widget, "runAction", Q_ARG(str, "do_nothing"))
    assert process.property("command") == ""
    QMetaObject.invokeMethod(widget, "runAction", Q_ARG(str, widget.property("settings").property("onLeft")))
    assert process.property("command") == "cmd.exe /c exit 0"
    created = [
        QMetaObject.invokeMethod(item, "objectAt", Q_RETURN_ARG("QObject*"), Q_ARG(int, 0))
        for item in instantiators(widget)
        if item.property("count")
    ]
    [hotkey] = [item for item in created if isinstance(item, Hotkey)]
    assert (hotkey.property("keys"), hotkey.property("screen")) == ("ctrl+alt+v", "cursor")
    hotkey.activated.emit()
    assert process.property("command") == "cmd.exe /c exit 3"
    unload(widget, window)


@pytest.mark.parametrize("fade", [[8, 4], [0, 6], 10])
def test_waves_with_a_fill_keep_the_edge_fade_in_sixteen_steps(capture: FakeCaptureService, fade: Any) -> None:
    fill = "linear-gradient(to top, #74c7ec, #cba6f7)"
    widget, window, warnings, engine = load_widget(style="waves", fill=fill, waveWidth=80)
    widget.property("settings").setProperty("edgeFade", engine.toScriptValue(fade))
    capture.play(frames=3)
    assert widget.property("slicedWave")
    left, right = (fade, fade) if isinstance(fade, int) else fade
    slices = [item for item in child(widget, "graph").childItems() if item.property("clip") and item.width() > 0]
    assert len(slices) == (16 if left else 0) + 1 + (16 if right else 0)
    assert sum(item.width() for item in slices) == pytest.approx(80)
    opacities = [item.opacity() for item in slices]
    if left:
        assert opacities[0] < opacities[15] < 1
    if right:
        assert opacities[-1] < opacities[-16] < 1
    assert max(opacities) == 1
    assert not warnings
    unload(widget, window)


def test_waves_without_fade_or_fill_draw_one_shape(capture: FakeCaptureService) -> None:
    widget, window, _warnings, _engine = load_widget(style="waves", fill="#89b4fa")
    assert not widget.property("slicedWave")
    unload(widget, window)
    widget, window, _warnings, _engine = load_widget(style="waves", edgeFade=8)
    assert not widget.property("slicedWave")
    unload(widget, window)


def test_exec_runs_the_v2_system_shortcuts_without_a_process(
    capture: FakeCaptureService, media: MediaService, monkeypatch: pytest.MonkeyPatch
) -> None:
    pressed: list[str] = []
    for name in ("quick_settings", "notification_center", "search", "widget", "start_menu", "launcher"):
        monkeypatch.setitem(system_function.function_map, name, lambda name=name: pressed.append(name))
    widget, window, _warnings, _engine = load_widget()
    [process] = widget.findChildren(Process)
    for action in ("exec start_menu", "exec notification_center extra", "exec quick_settings"):
        QMetaObject.invokeMethod(widget, "runAction", Q_ARG(str, action))
    assert pressed == ["start_menu", "notification_center", "quick_settings"]
    assert process.property("command") == ""
    unload(widget, window)


def test_theme_swap_and_bar_teardown_emit_no_warnings(capture: FakeCaptureService, media: MediaService) -> None:
    msgs: list[str] = []
    previous = qInstallMessageHandler(lambda _t, _c, msg: msgs.append(msg or ""))
    try:
        register_qml_types()
        engine = QQmlEngine()
        engine.addImportPath(QML_IMPORT_PATH)
        win = BarWindow(engine, "top")
        ctx = BarContext(cast(Any, win))
        bar_comp = QQmlComponent(engine)
        bar_comp.setData(QByteArray(b"import Yasb.Bar\nBarBase {}\n"), QUrl("bar.qml"))
        bar = bar_comp.createWithInitialProperties({"context": ctx})
        assert bar is not None
        comp = QQmlComponent(
            engine, QUrl.fromLocalFile(str(BUILTIN_WIDGETS_DIR / "AudioVisualizer" / "AudioVisualizer.qml"))
        )
        widget = comp.createWithInitialProperties({"bar": bar})
        assert isinstance(widget, QQuickItem)
        settings = widget.property("settings")
        settings.setProperty("showLabel", True)
        settings.setProperty("edgeFade", engine.toScriptValue([4, 4]))
        publish(media, session("one", "Track", "Artist"))
        msgs.clear()
        ctx.update_theme()
        wait(30)
        bar.deleteLater()
        ctx.deleteLater()
        wait(30)
    finally:
        qInstallMessageHandler(previous)
    relevant = [m for m in msgs if "QFontDatabase:" not in m and "QObject::disconnect" not in m]
    assert not relevant


@pytest.mark.parametrize("show", [False, True])
def test_playback_callbacks_and_hotkey_target_selected_session(
    capture: FakeCaptureService, media: MediaService, monkeypatch: pytest.MonkeyPatch, show: bool
) -> None:
    calls: list[tuple[str, str]] = []
    for name in ("play_pause", "next", "previous"):

        def record(sid: str, action: str = name) -> None:
            calls.append((action, sid))

        monkeypatch.setattr(media, name, record)
    widget, window, warnings, engine = load_widget(showLabel=show)
    try:
        widget.property("settings").setProperty(
            "keybindings", engine.toScriptValue([{"keys": "ctrl+alt+p", "action": "previous"}])
        )
        publish(media, session("a", "First"), session("b", "Second"), active="b", manual="b")
        [hotkey] = widget.findChildren(Hotkey)
        hotkey.activated.emit()
        widget.property("settings").setProperty("onLeft", "play_pause")
        widget.property("settings").setProperty("onRight", "next")
        for action in ("play_pause", "next"):
            QMetaObject.invokeMethod(widget, "runAction", Q_ARG(str, action))
        assert calls == [("previous", "b"), ("play_pause", "b"), ("next", "b")]
        selected: list[str | None] = []
        monkeypatch.setattr(media, "select_session", selected.append)
        widget.property("settings").setProperty("onMiddle", "automatic_selection")
        QMetaObject.invokeMethod(widget, "runAction", Q_ARG(str, "automatic_selection"))
        assert selected == [None]
        assert not warnings
    finally:
        unload(widget, window)
