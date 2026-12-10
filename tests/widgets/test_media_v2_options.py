# pyright: reportPrivateUsage=false

import math
from collections.abc import Callable, Iterator
from typing import Any, cast

import PyQt6.sip as sip
import pytest
from PyQt6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRect,
    QSize,
    Qt,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QConicalGradient, QImage, QMouseEvent, QPainter, QPixmap, QRegion
from PyQt6.QtWidgets import QApplication, QBoxLayout, QLayout, QStyleOptionViewItem, QWidget

from core.utils import utilities
from core.validation.widgets.yasb.media_v2 import (
    MediaBackgroundConfig,
    MediaBorderConfig,
    MediaDiscConfig,
    MediaEqualizerApoConfig,
    MediaEqualizerConfig,
    MediaLyricsConfig,
    MediaV2AudioConfig,
    MediaV2Config,
)
from core.widgets import base
from core.widgets.services.media.audio_device import AudioOutputState, DefaultAudioOutputService
from core.widgets.services.media.equalizer_apo import ApoWriteOptions
from core.widgets.services.media.lyrics import LyricsState
from core.widgets.services.media.lyrics_model import LyricLine, LyricsDocument, LyricWord, parse_lyrics
from core.widgets.services.media.model import (
    Capabilities,
    MediaSessionState,
    MediaState,
    Metadata,
    Playback,
    PlaybackState,
    Player,
    Timeline,
)
from core.widgets.services.media.native_route import NativeRouteOptions, canonical
from core.widgets.yasb import media_v2_border, media_v2_disc
from core.widgets.yasb.media_v2 import MediaWidgetV2
from core.widgets.yasb.media_v2_audio import MediaAudioPanel
from core.widgets.yasb.media_v2_background import MediaSurface, prepare_background
from core.widgets.yasb.media_v2_border import MediaBorder
from core.widgets.yasb.media_v2_components import format_time
from core.widgets.yasb.media_v2_disc import DiscArt
from core.widgets.yasb.media_v2_equalizer import PRESET_EFFECT_DURATIONS, PRESETS, EqualizerPanel
from core.widgets.yasb.media_v2_lyrics import MediaLyricsPanel
from core.widgets.yasb.media_v2_lyrics_view import CURRENT, LyricsPlayhead, LyricsView, ink_rect, resolve_looks
from core.widgets.yasb.media_v2_motion import FrameClock, FrameSubscription
from core.widgets.yasb.media_v2_popup import MediaPopup
from core.widgets.yasb.media_v2_styles import (
    media_section_fallbacks,
    media_section_key,
    media_section_styles,
    media_styles,
)
from tests.widgets.test_media_lyrics_ui import FakeClock, dispose_view, numbered
from tests.widgets.test_media_option_contract import owner_options
from tests.widgets.test_media_v2 import install_capture

FULL = Capabilities(
    can_play=True,
    can_pause=True,
    can_play_pause=True,
    can_next=True,
    can_previous=True,
    can_seek=True,
)
LONG_TITLE = "An exceptionally long track title that cannot fit in any configured media column at all"


def session(
    sid: str = "one",
    *,
    title: str = "Song",
    artist: str = "Artist",
    album: str = "Album",
    state: PlaybackState = PlaybackState.PLAYING,
    position: float = 30.0,
    duration: float | None = 200.0,
    caps: Capabilities = FULL,
    revision: int | None = 1,
) -> MediaSessionState:
    return MediaSessionState(
        Player(sid, "fixture.app", "Fixture"),
        metadata=Metadata(title=title, artist=artist, album=album),
        playback=Playback(state, capabilities=caps),
        timeline=Timeline(position=position, duration=duration, known=True),
        metadata_ready=True,
        seek_revision=revision,
    )


def media(*sessions: MediaSessionState, active: str | None = None, manual: str | None = None) -> MediaState:
    first = sessions[0].session_id if sessions else None
    return MediaState(sessions, active if active is not None else first, manual, ready=True)


class StubBackend(QObject):
    state_changed = pyqtSignal(object)
    action_finished = pyqtSignal(str, str, bool)

    def __init__(self, state: MediaState | None = None) -> None:
        super().__init__()
        self.state = state or MediaState(ready=True)
        self.closed = False
        self.calls: list[tuple[Any, ...]] = []

    def publish(self, state: MediaState) -> None:
        self.state = state
        self.state_changed.emit(state)

    def play_pause(self) -> None:
        self.calls.append(("play_pause",))

    def previous(self) -> None:
        self.calls.append(("previous",))

    def next(self) -> None:
        self.calls.append(("next",))

    def select_session(self, sid: str | None) -> bool:
        self.calls.append(("select", sid))
        return True

    def switch_session(self, direction: int) -> None:
        self.calls.append(("switch", direction))

    def seek(self, seconds: float, expected_revision: int | None = None) -> None:
        self.calls.append(("seek", seconds, expected_revision))


class Output(QObject):
    default_output_changed = pyqtSignal(object)
    default_output_refreshed = pyqtSignal(object)
    state = AudioOutputState("fixture-output", "", "Fixture output")
    closed = False

    def request_refresh(self, force: bool = False) -> None:
        pass


@pytest.fixture
def isolated(qapp: QApplication, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    install_capture(monkeypatch)
    output = Output()
    monkeypatch.setattr(DefaultAudioOutputService, "instance", staticmethod(lambda: output))

    def no_blur(*args: object, **kwargs: object) -> None:
        pass

    monkeypatch.setattr(utilities, "enable_blur", no_blur)
    yield


Bar = Callable[..., tuple[MediaWidgetV2, StubBackend]]
Popup = Callable[..., MediaPopup]


@pytest.fixture
def make_bar(isolated: None, qapp: QApplication) -> Iterator[Bar]:
    created: list[tuple[QWidget, MediaWidgetV2]] = []

    def make(
        options: dict[str, Any] | None = None, state: MediaState | None = None
    ) -> tuple[MediaWidgetV2, StubBackend]:
        backend = StubBackend(state)
        host = QWidget()
        widget = MediaWidgetV2(MediaV2Config.model_validate(options or {}), backend=cast(Any, backend))
        widget.setParent(host)
        created.append((host, widget))
        widget._connect_backend()
        return widget, backend

    yield make
    for host, widget in created:
        if widget.dialog is not None and hasattr(widget.dialog, "equalizer"):
            widget.dialog.equalizer.apo.shutdown()
        sip.delete(host)


@pytest.fixture
def make_popup(isolated: None, qapp: QApplication) -> Iterator[Popup]:
    created: list[tuple[QWidget, MediaPopup]] = []

    def make(options: dict[str, Any] | None = None, state: MediaState | None = None) -> MediaPopup:
        parent = QWidget()
        parent.setGeometry(400, 100, 300, 30)
        values: dict[str, Any] = {"popup": {"blur": False, "background": {"mode": "color"}}}
        for key, value in (options or {}).items():
            if key == "popup":
                values["popup"] = {**values["popup"], **value}
            else:
                values[key] = value
        popup = MediaPopup(parent, MediaV2Config.model_validate(values))
        created.append((parent, popup))
        popup.set_state(state or media(session()), QPixmap())
        return popup

    yield make
    for parent, popup in created:
        popup.hide()
        if hasattr(popup, "equalizer"):
            popup.equalizer.apo.shutdown()
        sip.delete(parent)


def motions(owner: QObject) -> dict[str, QPropertyAnimation]:
    return cast(dict[str, QPropertyAnimation], getattr(owner, "_motion", {}))


def classes(widget: QWidget) -> set[str]:
    return set(str(widget.property("class") or "").split())


def layout_widgets(layout: QLayout) -> list[QWidget]:
    found: list[QWidget] = []
    for index in range(layout.count()):
        item = layout.itemAt(index)
        if item is None:
            continue
        widget = item.widget()
        if widget is not None:
            found.append(widget)
        elif (child := item.layout()) is not None:
            found.extend(layout_widgets(child))
    return found


def render(widget: QWidget) -> QImage:
    image = QImage(widget.size(), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    widget.render(image, QPoint(), QRegion(), QWidget.RenderFlag(0))
    return image


def red_pixmap(size: int) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(QColor("#ff0000"))
    return pixmap


@pytest.mark.parametrize(
    ("scale", "artwork_size", "control_size", "layout", "compact"),
    [
        (1.0, 28, 30, "standard", False),
        (1.0, 25, 25, "minimal", False),
        (1.5, 40, 36, "standard", True),
        (0.75, 16, 20, "minimal", True),
        (2.0, 64, 96, "standard", False),
    ],
)
def test_bar_metrics_follow_scale_artwork_size_controls_size_layout_and_compact(
    make_bar: Bar, scale: float, artwork_size: int, control_size: int, layout: str, compact: bool
) -> None:
    widget, _ = make_bar(
        {
            "scale": scale,
            "artwork_size": artwork_size,
            "controls": {"size": control_size},
            "layout": layout,
            "compact": compact,
        }
    )
    c = float(compact)

    def s(value: float) -> int:
        return round(value * scale)

    art = s(max(8, artwork_size - 2 * c))
    info_gap = 0 if layout == "minimal" else s(10 - 2 * c)
    column = 0 if layout == "minimal" else s(120 - 4 * c)
    factor = control_size / 30
    button = round((30 - 2 * c) * factor * scale)
    assert widget.art.size().width() == widget.art.size().height() == art
    assert widget.art.radius == s(10 - c)
    assert widget.text_column.isHidden() == (layout == "minimal")
    assert widget.text_column.width() == column
    assert widget.info.width() == art + info_gap + column
    margins = widget._row.contentsMargins()
    assert (margins.left(), margins.right()) == (s(8 - 2 * c), s(8 - 2 * c))
    assert widget._row.spacing() == s(8 - 2 * c)
    assert widget._info_row.spacing() == info_gap
    for control in (widget.controls.previous, widget.controls.play, widget.controls.next):
        assert control.size().width() == control.size().height() == button
        assert control._shape_radius == s(10 - c)
    assert widget.controls.previous.icon_size == widget.controls.next.icon_size == round(16 * factor * scale)
    assert widget.controls.play.icon_size == round(18 * factor * scale)
    controls_layout = widget.controls.layout()
    assert controls_layout is not None
    assert controls_layout.spacing() == round((4 - c) * scale)
    assert widget._compact == c
    assert ("compact" in classes(widget._widget_frame)) == compact


def test_toggle_compact_switches_class_and_animates_compact_amount(make_bar: Bar) -> None:
    widget, _ = make_bar({"compact": False})
    widget._run_callback("toggle_compact")
    assert "compact" in classes(widget._widget_frame)
    assert motions(widget)["compactAmount"].endValue() == 1.0
    assert motions(widget)["compactAmount"].duration() == 600
    widget._run_callback("toggle_compact")
    assert "compact" not in classes(widget._widget_frame)
    assert motions(widget)["compactAmount"].endValue() == 0.0


def test_class_name_extends_widget_classes(make_bar: Bar) -> None:
    widget, _ = make_bar({"class_name": "themed second", "compact": True})
    assert str(widget._widget_frame.property("class")).split() == [
        "widget",
        "media-v2-widget",
        "themed",
        "second",
        "compact",
    ]


def test_hide_empty_reveals_with_a_session_and_collapses_without(make_bar: Bar, qapp: QApplication) -> None:
    widget, backend = make_bar({"hide_empty": True})
    assert widget.isHidden()
    assert widget._visibility == 0.0
    assert widget._opacity.opacity() == 0.0
    backend.publish(media(session()))
    assert not widget.isHidden()
    reveal = motions(widget)["reveal"]
    assert (reveal.endValue(), reveal.duration()) == (1.0, 600)
    reveal.setCurrentTime(reveal.duration())
    assert widget._visibility == 1.0
    backend.publish(MediaState(ready=True))
    reveal = motions(widget)["reveal"]
    assert reveal.endValue() == 0.0
    reveal.setCurrentTime(reveal.duration())
    qapp.processEvents()
    assert widget.isHidden()


def test_hide_empty_disabled_keeps_an_empty_presentation(make_bar: Bar) -> None:
    widget, _ = make_bar({"hide_empty": False})
    assert not widget.isHidden()
    assert widget._visibility == 1.0
    assert widget.title.text() == "Nothing playing"
    assert widget.time.isHidden()


@pytest.mark.parametrize("shape", ["square", "rounded", "circle"])
def test_artwork_shape_clips_the_bar_cover(make_bar: Bar, shape: str) -> None:
    widget, _ = make_bar({"artwork_shape": shape, "artwork_size": 64})
    assert widget.art.shape == shape
    widget.art.set_artwork(red_pixmap(64), clear_previous=True)
    image = render(widget.art)
    corner, inner, center = image.pixelColor(1, 1), image.pixelColor(6, 6), image.pixelColor(32, 32)
    assert center.red() > 200 and center.alpha() == 255
    assert (corner.alpha() == 255) == (shape == "square")
    assert (inner.alpha() == 255) == (shape != "circle")


@pytest.mark.parametrize("shape", ["square", "rounded", "circle"])
def test_controls_shape_applies_to_bar_and_popup_transport(make_bar: Bar, make_popup: Popup, shape: str) -> None:
    widget, _ = make_bar({"controls_shape": shape, "border_radius": 12})
    popup = make_popup({"controls_shape": shape, "border_radius": 12})
    for control in (*widget.controls.findChildren(QWidget), *popup.controls.findChildren(QWidget)):
        if control.objectName() in ("media-previous", "media-play", "media-pause", "media-next"):
            assert control.property("shape") == shape
            assert shape in classes(control)
    button = widget.controls.next
    assert button.hitButton(QPoint(0, 0)) == (shape == "square")
    assert button.hitButton(QPoint(button.width() // 2, button.height() // 2))
    assert popup.controls.play._shape_radius == 12


@pytest.mark.parametrize(("scale", "radius"), [(1.0, 8), (1.25, 10), (2.0, 0), (0.75, 32)])
def test_border_radius_scales_into_styles_popup_border_and_popup_controls(
    make_popup: Popup, scale: float, radius: int
) -> None:
    config = MediaV2Config.model_validate({"scale": scale, "border_radius": radius})
    scaled = round(radius * scale)
    styles = media_styles(config)
    assert f".media-v2-widget .widget-container {{\n    background: #1e1e2e; border-radius: {scaled}px;" in styles
    assert f"border-radius: {max(0, scaled - round(2 * scale))}px;" in styles
    popup = make_popup({"scale": scale, "border_radius": radius})
    assert popup.property("mediaSectionMetrics") == media_section_key(scale, scaled) == f"{scale:g}-{scaled}"
    assert popup.border.radius == scaled
    assert popup.border.content_radius == max(0.0, float(scaled - max(1, round(3 * scale))))
    assert popup.controls.play._shape_radius == scaled


@pytest.mark.parametrize(
    ("family", "expected"),
    [("Adwaita Mono", "Adwaita Mono"), ('Google "Sans" Flex', 'Google \\"Sans\\" Flex'), ("A\\B\nC", "A\\\\B C")],
)
def test_font_family_is_escaped_into_default_styles(family: str, expected: str) -> None:
    styles = media_styles(MediaV2Config.model_validate({"font_family": family}))
    assert f'font-family: "{expected}", "Cascadia Mono", "Consolas";' in styles


def test_use_default_styles_owns_widget_and_popup_stylesheets(make_bar: Bar, make_popup: Popup) -> None:
    themed, _ = make_bar({"use_default_styles": True})
    assert themed.styleSheet() == media_styles(themed.config)
    plain, _ = make_bar({"use_default_styles": False})
    assert plain.styleSheet() == ""
    assert make_popup({"use_default_styles": True}).styleSheet() == media_styles(
        MediaV2Config.model_validate(
            {"use_default_styles": True, "popup": {"blur": False, "background": {"mode": "color"}}}
        )
    )
    assert make_popup({"use_default_styles": False}).styleSheet() == ""


def test_use_default_styles_false_installs_scoped_section_fallbacks() -> None:
    entry = {"type": "yasb.media_v2.MediaWidgetV2", "options": {"use_default_styles": False, "scale": 1.5}}
    themed = {"type": "yasb.media_v2.MediaWidgetV2", "options": {"use_default_styles": True}}
    fallbacks = media_section_fallbacks({"plain": entry, "themed": themed, "other": "ignored"})
    assert '.media-v2-popup[mediaSectionMetrics="1.5-12"] .media-section-tabs' in fallbacks
    assert ".media-v2-popup .media-source { text-align: center; }" in fallbacks
    assert media_section_fallbacks({"themed": themed}) == ""
    no_sections = {
        "type": "yasb.media_v2.MediaWidgetV2",
        "options": {"use_default_styles": False, "popup": {"show_equalizer": False}},
    }
    assert "mediaSectionMetrics" not in media_section_fallbacks({"plain": no_sections})


@pytest.mark.parametrize(("enabled", "speed", "delay"), [(True, 40.0, 3000), (True, 5.0, 0), (False, 200.0, 10000)])
def test_bar_scrolling_label_controls_title_marquee(
    make_bar: Bar, qapp: QApplication, enabled: bool, speed: float, delay: int
) -> None:
    widget, _ = make_bar(
        {"scrolling_label": {"enabled": enabled, "speed": speed, "delay": delay}},
        media(session(title=LONG_TITLE)),
    )
    title = widget.title
    assert title._scrollable is enabled
    assert title.elide is (not enabled)
    assert (title._scroll_speed, title._scroll_delay) == (speed, delay)
    host = widget.parentWidget()
    assert host is not None
    host.show()
    qapp.processEvents()
    title.reset_scroll()
    if enabled:
        distance = title.fontMetrics().horizontalAdvance(LONG_TITLE) + title.fontMetrics().height() * 2.5
        assert title._scroll.state() == title._scroll.State.Running
        assert title._pause.duration() == delay
        assert title._travel.endValue() == distance
        assert title._travel.duration() == max(1, round(distance / speed * 1000))
    else:
        assert title._scroll.state() == title._scroll.State.Stopped
        assert title.display_text().endswith("…")
    host.hide()


def test_default_callbacks_and_every_callback_action(make_bar: Bar, monkeypatch: pytest.MonkeyPatch) -> None:
    widget, backend = make_bar({}, media(session("one"), session("two")))
    assert (widget.callback_left, widget.callback_middle, widget.callback_right) == (
        "toggle_media_menu",
        "play_pause",
        "automatic_selection",
    )
    launched: list[list[str] | str] = []

    def popen(args: list[str] | str, shell: bool = False) -> None:
        launched.append(args)

    monkeypatch.setattr(base.subprocess, "Popen", popen)
    for action in ("play_pause", "previous", "next", "automatic_selection", "do_nothing", "exec cmd.exe /c x"):
        widget._run_callback(action)
    assert backend.calls == [("play_pause",), ("previous",), ("next",), ("select", None)]
    assert launched == [["cmd.exe", "/c", "x"]]
    widget._run_callback("toggle_media_menu")
    assert widget.dialog is not None and widget.dialog.isVisible()
    widget._run_callback("toggle_media_menu")
    assert widget.dialog._is_closing


@pytest.mark.parametrize(
    ("button", "slot"),
    [
        (Qt.MouseButton.LeftButton, "on_left"),
        (Qt.MouseButton.MiddleButton, "on_middle"),
        (Qt.MouseButton.RightButton, "on_right"),
    ],
)
def test_mouse_buttons_dispatch_configured_callbacks(make_bar: Bar, button: Qt.MouseButton, slot: str) -> None:
    callbacks = {"on_left": "do_nothing", "on_middle": "do_nothing", "on_right": "do_nothing"}
    callbacks[slot] = "next"
    widget, backend = make_bar({"callbacks": callbacks}, media(session()))
    event = QMouseEvent(
        QEvent.Type.MouseButtonRelease, QPointF(2, 2), QPointF(2, 2), button, button, Qt.KeyboardModifier.NoModifier
    )
    widget.mouseReleaseEvent(event)
    assert backend.calls == [("next",)]


def test_info_button_activation_runs_the_left_callback(make_bar: Bar) -> None:
    widget, backend = make_bar({"callbacks": {"on_left": "previous"}}, media(session()))
    widget.info.click()
    assert backend.calls == [("previous",)]


def test_keybinding_actions_dispatch_through_the_widget_hotkey_route(make_bar: Bar) -> None:
    widget, backend = make_bar(
        {"keybindings": [{"keys": "ctrl+alt+m", "action": "play_pause", "screen": "active"}]}, media(session())
    )
    assert [binding.model_dump() for binding in widget.config.keybindings] == [
        {"keys": "ctrl+alt+m", "action": "play_pause", "screen": "active"}
    ]
    widget.widget_name, widget.screen_name = "media_v2", "DISPLAY1"
    widget._handle_hotkey_event("media_v2", "play_pause", "DISPLAY1")
    widget._handle_hotkey_event("other", "next", "DISPLAY1")
    widget._handle_hotkey_event("media_v2", "next", "DISPLAY2")
    widget.hotkey_enabled = False
    widget._handle_hotkey_event("media_v2", "previous", "DISPLAY1")
    assert backend.calls == [("play_pause",)]


def test_wheel_switches_sessions(make_bar: Bar) -> None:
    from PyQt6.QtGui import QWheelEvent

    widget, backend = make_bar({}, media(session("one"), session("two")))
    for delta in (120, -120):
        widget.wheelEvent(
            QWheelEvent(
                QPointF(2, 2),
                QPointF(2, 2),
                QPoint(),
                QPoint(0, delta),
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier,
                Qt.ScrollPhase.NoScrollPhase,
                False,
            )
        )
    assert backend.calls == [("switch", 1), ("switch", -1)]


@pytest.mark.parametrize("blur", [True, False])
@pytest.mark.parametrize("round_corners", [True, False])
@pytest.mark.parametrize(("corner_type", "border"), [("normal", "System"), ("small", "#ff00aa"), ("normal", "None")])
def test_popup_window_effects_forward_to_the_blur_shell(
    make_popup: Popup, monkeypatch: pytest.MonkeyPatch, blur: bool, round_corners: bool, corner_type: str, border: str
) -> None:
    calls: list[dict[str, Any]] = []

    def record_blur(hwnd: int, **kwargs: Any) -> None:
        calls.append(kwargs)

    monkeypatch.setattr(utilities, "enable_blur", record_blur)
    monkeypatch.setattr(utilities, "is_windows_10", lambda: False)
    popup = make_popup(
        {
            "popup": {
                "blur": blur,
                "round_corners": round_corners,
                "round_corners_type": corner_type,
                "border_color": border,
            }
        }
    )
    assert (popup._blur, popup._round_corners, popup._round_corners_type, popup._border_color) == (
        blur,
        round_corners,
        corner_type,
        border,
    )
    popup.open_at_parent()
    assert calls == (
        [{"DarkMode": False, "RoundCorners": round_corners, "RoundCornersType": corner_type, "BorderColor": border}]
        if blur
        else []
    )


@pytest.mark.parametrize("alignment", ["left", "right", "center"])
@pytest.mark.parametrize("direction", ["up", "down"])
@pytest.mark.parametrize(("offset_left", "offset_top", "scale"), [(0, 6, 1.0), (8, -4, 1.5), (-20, 30, 0.75)])
def test_popup_position_uses_alignment_direction_and_scaled_offsets(
    make_popup: Popup,
    monkeypatch: pytest.MonkeyPatch,
    alignment: str,
    direction: str,
    offset_left: int,
    offset_top: int,
    scale: float,
) -> None:
    recorded: list[tuple[Any, ...]] = []
    original = utilities.PopupWidget.setPosition

    def spy(
        self: utilities.PopupWidget,
        alignment: str = "left",
        direction: str = "down",
        offset_left: int = 0,
        offset_top: int = 0,
    ) -> None:
        recorded.append((alignment, direction, offset_left, offset_top))
        original(self, alignment, direction, offset_left, offset_top)

    monkeypatch.setattr(utilities.PopupWidget, "setPosition", spy)
    popup = make_popup(
        {
            "scale": scale,
            "popup": {
                "alignment": alignment,
                "direction": direction,
                "offset_left": offset_left,
                "offset_top": offset_top,
            },
        }
    )
    popup.open_at_parent()
    assert recorded
    assert set(recorded) == {(alignment, direction, round(offset_left * scale), round(offset_top * scale))}
    sign = 1 if direction == "up" else -1
    expected = popup._bounded_position(QPoint(popup._open_pos.x(), popup._open_pos.y() + round(12 * scale) * sign))
    assert popup._closed_pos == expected


@pytest.mark.parametrize("show_equalizer", [True, False])
@pytest.mark.parametrize("show_separator", [True, False])
@pytest.mark.parametrize("position", ["left", "right", "top", "hidden"])
@pytest.mark.parametrize("scale", [1.0, 1.5])
def test_popup_natural_height_follows_artwork_equalizer_and_separator(
    make_popup: Popup, show_equalizer: bool, show_separator: bool, position: str, scale: float
) -> None:
    popup = make_popup(
        {
            "scale": scale,
            "popup": {"show_equalizer": show_equalizer, "show_separator": show_separator, "artwork_position": position},
        }
    )

    def s(value: float) -> int:
        return round(value * scale)

    top = 464 if position == "top" else 224
    expected = s(top + 42 + (303 if show_equalizer else 0))
    if show_equalizer and not show_separator:
        expected -= s(34)
    assert popup._natural_height == expected
    assert popup.border.width() == s(625)
    assert hasattr(popup, "equalizer") is show_equalizer
    assert hasattr(popup, "sections") is show_equalizer
    if show_equalizer:
        separator = next(w for w in popup.surface.findChildren(QWidget) if w.objectName() == "media-v2-separator")
        assert separator.isHidden() is (not show_separator)


@pytest.mark.parametrize("position", ["left", "right", "top", "hidden"])
def test_artwork_position_orders_disc_and_details(make_popup: Popup, position: str) -> None:
    popup = make_popup({"popup": {"artwork_position": position}})
    top = popup.art.parentWidget()
    assert top is not None and top.objectName() == "media-main"
    row = cast(QBoxLayout, top.layout())
    direction = row.direction()
    assert (direction == QBoxLayout.Direction.TopToBottom) == (position == "top")
    order = [w.objectName() for w in layout_widgets(row)]
    expected = {
        "left": ["media-art", "media-details"],
        "top": ["media-art", "media-details"],
        "right": ["media-details", "media-art"],
        "hidden": ["media-details"],
    }[position]
    assert order == expected
    assert popup.art.isHidden() is (position == "hidden")
    assert top.height() == (464 if position == "top" else 224)


@pytest.mark.parametrize(
    "order",
    [
        ["title", "artist", "output", "timeline", "controls"],
        ["controls", "timeline", "title"],
        ["artist"],
        ["timeline", "output", "artist", "title", "controls"],
    ],
)
def test_detail_order_selects_and_orders_details(make_popup: Popup, order: list[str]) -> None:
    popup = make_popup({"popup": {"detail_order": order}})
    names = {
        "media-v2-title": "title",
        "media-v2-artist": "artist",
        "media-v2-output": "output",
        "media-v2-timeline": "timeline",
        "media-controls": "controls",
    }
    details = popup.title.parentWidget()
    assert details is not None
    layout = details.layout()
    assert layout is not None
    present = [names[w.objectName()] for w in layout_widgets(layout) if w.objectName() in names]
    assert present == order
    for widget in (popup.title, popup.artist, popup.controls):
        assert widget.isHidden() is (names[widget.objectName()] not in order)


@pytest.mark.parametrize("timestamps", ["above", "below", "inline", "hidden"])
def test_timestamps_place_elapsed_and_duration(make_popup: Popup, timestamps: str) -> None:
    popup = make_popup({"popup": {"timestamps": timestamps}})
    timeline = popup.progress.parentWidget()
    assert timeline is not None
    layout = cast(QBoxLayout, timeline.layout())
    order = [w.objectName() for w in layout_widgets(layout)]
    expected = {
        "above": ["media-v2-elapsed", "media-v2-duration", "media-progress"],
        "below": ["media-progress", "media-v2-elapsed", "media-v2-duration"],
        "inline": ["media-v2-elapsed", "media-progress", "media-v2-duration"],
        "hidden": ["media-progress", "media-v2-elapsed", "media-v2-duration"],
    }[timestamps]
    assert order == expected
    assert (layout.direction() == QBoxLayout.Direction.LeftToRight) == (timestamps == "inline")
    assert popup.elapsed.isHidden() is popup.duration.isHidden() is (timestamps == "hidden")
    if timestamps == "inline":
        assert popup.elapsed.width() == popup.duration.width() == 55


@pytest.mark.parametrize(
    ("display", "position", "duration", "expected"),
    [
        ("total", 30.0, 200.0, "03:20"),
        ("remaining", 30.0, 200.0, "−02:50"),
        ("remaining", 250.0, 200.0, "−00:00"),
        ("remaining", 30.0, None, "--:--"),
        ("total", 30.0, None, "--:--"),
    ],
)
def test_time_display_formats_the_duration_label(
    make_popup: Popup, display: str, position: float, duration: float | None, expected: str
) -> None:
    popup = make_popup({"popup": {"time_display": display}}, media(session(position=position, duration=duration)))
    assert popup.elapsed.text() == format_time(position)
    assert popup.duration.text() == expected


@pytest.mark.parametrize("position", ["top", "bottom"])
def test_equalizer_position_places_sections_above_or_below_the_player(make_popup: Popup, position: str) -> None:
    popup = make_popup({"popup": {"equalizer_position": position}})
    main = popup.surface.layout()
    assert main is not None
    order = [w.objectName() for w in layout_widgets(main)]
    if position == "top":
        assert order[:3] == ["media-equalizer-section", "media-v2-separator", "media-main"]
    else:
        assert order[0] == "media-main"
        assert order.index("media-v2-separator") + 1 == order.index("media-equalizer-section")


@pytest.mark.parametrize(
    ("scroll_title", "scroll_artist"), [(True, False), (False, True), (True, True), (False, False)]
)
@pytest.mark.parametrize(("speed", "delay"), [(40.0, 3000), (16.0, 0), (200.0, 10000)])
def test_popup_scroll_title_artist_and_scrolling_label(
    make_popup: Popup, scroll_title: bool, scroll_artist: bool, speed: float, delay: int
) -> None:
    popup = make_popup(
        {
            "popup": {
                "scroll_title": scroll_title,
                "scroll_artist": scroll_artist,
                "scrolling_label": {"speed": speed, "delay": delay},
            }
        }
    )
    for text, enabled in ((popup.title, scroll_title), (popup.artist, scroll_artist)):
        assert text._scrollable is enabled
        assert text.elide is (not enabled)
        assert (text._scroll_speed, text._scroll_delay) == (speed, delay)
    assert popup.artist.text() == "By Artist"


@pytest.mark.parametrize("smoothing_ms", [0, 250, 2000])
def test_progress_smoothing_projects_the_playhead(make_popup: Popup, qapp: QApplication, smoothing_ms: int) -> None:
    popup = make_popup(
        {"popup": {"progress": {"smoothing_ms": smoothing_ms}}}, media(session(position=50, duration=200))
    )
    popup.open_at_parent()
    qapp.processEvents()
    assert popup.progress._smoothing_ms == smoothing_ms
    popup.set_state(media(session(position=60, duration=200)), QPixmap())
    motion = motions(popup.progress).get("visualProgress")
    if smoothing_ms:
        assert motion is not None and motion.state() == motion.State.Running
        assert motion.duration() == smoothing_ms
        assert motion.endValue() == pytest.approx(min(1.0, 0.3 + (1.0 / 200) * smoothing_ms / 1000))
    else:
        assert motion is None or motion.state() != motion.State.Running
        assert popup.progress.visualProgress == pytest.approx(0.3)


@pytest.mark.parametrize("show_handle", [True, False])
def test_progress_show_handle_controls_the_seek_thumb(make_popup: Popup, qapp: QApplication, show_handle: bool) -> None:
    popup = make_popup({"popup": {"progress": {"show_handle": show_handle}}})
    popup.open_at_parent()
    qapp.processEvents()
    progress = popup.progress
    assert progress._show_handle is show_handle
    progress.enterEvent(None)
    running = motions(progress)
    assert ("handleScale" in running) is show_handle
    assert ("handleTint" in running) is show_handle
    if show_handle:
        assert running["handleScale"].endValue() == 1.15


@pytest.mark.parametrize(("size", "scale"), [(43, 1.0), (30, 1.0), (60, 1.5), (20, 0.75)])
def test_popup_controls_size_scales_transport(make_popup: Popup, size: int, scale: float) -> None:
    popup = make_popup({"scale": scale, "popup": {"controls": {"size": size}}})
    factor = size / 43
    side, play = round(32 * factor * scale), round(43 * factor * scale)
    assert popup.controls.previous.width() == popup.controls.next.width() == side
    assert popup.controls.play.width() == play
    assert popup.controls.play.icon_size == round(32 * factor * scale)
    assert popup.controls.previous.icon_size == round(21 * factor * scale)
    layout = popup.controls.layout()
    assert layout is not None and layout.spacing() == round(18 * scale)


def lyrics_view(qapp: QApplication, document: Any = None, scale: float = 1.0, **options: object) -> LyricsView:
    parent = QWidget()
    view = LyricsView(scale, parent, MediaLyricsConfig.model_validate(options))
    view.resize(590, 235)
    view.set_document(document if document is not None else numbered(8))
    view.accept_input = True
    parent.show()
    view.show()
    qapp.processEvents()
    cast(Any, view).doItemsLayout()
    setattr(view, "owned_parent", parent)
    return view


@pytest.mark.parametrize("center", [0.0, 0.44, 1.0])
@pytest.mark.parametrize("scale", [1.0, 1.5])
def test_lyrics_center_position_sizes_the_leading_and_trailing_space(
    qapp: QApplication, center: float, scale: float
) -> None:
    view = lyrics_view(qapp, scale=scale, center_position=center)
    try:
        height = view.canvas.height()
        top = view.delegate.sizeHint(QStyleOptionViewItem(), view.rows.index(0)).height()
        bottom = view.delegate.sizeHint(QStyleOptionViewItem(), view.rows.index(view.rows.rowCount() - 1)).height()
        assert top == max(0, round(height * center - 15 * scale))
        assert bottom == max(0, round(height * (1 - center) - 15 * scale))
    finally:
        dispose_view(view)


@pytest.mark.parametrize(("before", "after"), [(-1, -1), (0, 0), (2, 1), (100, 3)])
def test_lyrics_lines_before_and_after_hide_distant_rows(qapp: QApplication, before: int, after: int) -> None:
    view = lyrics_view(qapp, document=numbered(12), lines_before=before, lines_after=after)
    try:
        view.set_position(5100, ("session", 1))
        view.finish_line_motion()
        assert view.current_line == 5
        for row in range(12):
            distance = row - 5
            hidden = (before >= 0 and distance < 0 and -distance > before) or (
                after >= 0 and distance > 0 and distance > after
            )
            assert (view.line_appearance(row) == (0.8, 0.0, 0.0)) is hidden
    finally:
        dispose_view(view)


@pytest.mark.parametrize("opacity", [-1.0, 0.0, 0.25, 1.0])
def test_lyrics_inactive_opacity_flattens_or_keeps_distance_fade(qapp: QApplication, opacity: float) -> None:
    view = lyrics_view(qapp, document=numbered(12), inactive_opacity=opacity)
    try:
        view.set_position(5100, ("session", 1))
        view.finish_line_motion()
        far, near = view.line_appearance(10)[1], view.line_appearance(6)[1]
        if opacity >= 0:
            assert far == near == opacity
        else:
            assert far < near < 1.0
        assert view.line_appearance(5)[1] == 1.0
    finally:
        dispose_view(view)


@pytest.mark.parametrize(("family", "size", "weight", "scale"), [("", 18, 700, 1.0), ("Consolas", 12, 300, 1.5)])
def test_lyrics_font_options(qapp: QApplication, family: str, size: int, weight: int, scale: float) -> None:
    view = lyrics_view(qapp, scale=scale, font_family=family, font_size=size, font_weight=weight)
    try:
        if family:
            assert view.font().family() == family
        assert view.font().pixelSize() == round(size * scale)
        assert view.font().weight() == weight
        styles = media_section_styles(scale, 8, lyrics=view.options)
        assert f"font-size: {round(size * scale)}px; font-weight: {weight};" in styles
        assert (f'font-family: "{family}";' in styles) is bool(family)
    finally:
        dispose_view(view)


@pytest.mark.parametrize(("horizontal", "alignment"), [(0, "left"), (4, "left"), (20, "right"), (10, "center")])
def test_lyrics_horizontal_margin_and_alignment_place_rows(qapp: QApplication, horizontal: int, alignment: str) -> None:
    view = lyrics_view(qapp, margins={"horizontal": horizontal}, alignment=alignment)
    try:
        assert view.delegate._line_width() == max(1, view.canvas.width() - 2 * horizontal)
        layout = view.delegate.layout_for(0)
        expected_alignment = {
            "left": Qt.AlignmentFlag.AlignLeft,
            "center": Qt.AlignmentFlag.AlignHCenter,
            "right": Qt.AlignmentFlag.AlignRight,
        }[alignment]
        assert layout.textOption().alignment() == expected_alignment
        rect = QRect(0, 0, view.canvas.width(), 40)
        center, origin = view.delegate.placement(rect, layout)
        width = layout.boundingRect().width()
        left = center.x() + origin.x()
        if alignment == "left":
            assert left == horizontal
        elif alignment == "right":
            assert left == pytest.approx(rect.right() - horizontal - width)
        else:
            assert left == pytest.approx((rect.width() - width) / 2)
    finally:
        dispose_view(view)


@pytest.mark.parametrize(("vertical", "placeholder", "spacing", "scale"), [(0, 8, 6, 1.0), (12, 0, 20, 1.5)])
def test_lyrics_panel_margins_and_placeholder_spacing(
    qapp: QApplication, vertical: int, placeholder: int, spacing: int, scale: float
) -> None:
    parent = QWidget()
    options = MediaLyricsConfig.model_validate(
        {"margins": {"vertical": vertical, "placeholder": placeholder}, "line_spacing": spacing}
    )
    panel = MediaLyricsPanel(scale, parent, options=options, service=cast(Any, LyricsOwner()))
    try:
        layout = panel.layout()
        assert layout is not None
        margins = layout.contentsMargins()
        assert (margins.top(), margins.bottom(), margins.left(), margins.right()) == (
            round(vertical * scale),
            round(vertical * scale),
            0,
            0,
        )
        idle = panel.placeholder.layout()
        assert idle is not None
        idle_margins = idle.contentsMargins()
        assert (idle_margins.left(), idle_margins.right()) == (round(placeholder * scale),) * 2
        assert idle.spacing() == round(spacing * scale)
    finally:
        sip.delete(parent)


@pytest.mark.parametrize(("line_height", "line_spacing", "scale"), [(30, 6, 1.0), (80, 0, 1.0), (0, 20, 1.5)])
def test_lyrics_line_height_and_spacing_size_rows(
    qapp: QApplication, line_height: int, line_spacing: int, scale: float
) -> None:
    view = lyrics_view(qapp, scale=scale, line_height=line_height, line_spacing=line_spacing)
    try:
        layout = view.delegate.layout_for(0)
        text = sum(layout.lineAt(i).height() for i in range(layout.lineCount()))
        expected = max(round(line_height * scale), round(text)) + round(line_spacing * scale)
        assert view.delegate.row_height(0) == expected
    finally:
        dispose_view(view)


@pytest.mark.parametrize(("duration", "browse"), [(0, 0), (320, 4000), (5000, 60000)])
def test_lyrics_animation_duration_and_browse_return(qapp: QApplication, duration: int, browse: int) -> None:
    view = lyrics_view(qapp, animation_duration_ms=duration, browse_return_ms=browse)
    try:
        assert view._line_motion.duration() == duration
        assert view._return.interval() == browse
    finally:
        dispose_view(view)


@pytest.mark.parametrize(("threshold", "scale"), [(4, 1.0), (10, 1.0), (4, 2.0)])
def test_lyrics_drag_threshold_separates_click_from_drag(qapp: QApplication, threshold: int, scale: float) -> None:
    view = lyrics_view(qapp, document=numbered(40), scale=scale, drag_threshold=threshold)
    try:
        view.set_position(10100, ("session", 1))
        start = view.visualRect(view.rows.index(12)).center()
        limit = round(threshold * scale)

        def press_move(distance: int) -> bool:
            origin = QPointF(start)
            press = QMouseEvent(
                QEvent.Type.MouseButtonPress,
                origin,
                origin,
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )
            view.mousePressEvent(press)
            point = QPointF(start.x(), start.y() + distance)
            move = QMouseEvent(
                QEvent.Type.MouseMove,
                point,
                point,
                Qt.MouseButton.NoButton,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )
            view.mouseMoveEvent(move)
            dragging = view._dragging
            view.cancel_interaction()
            view._gesture_start = None
            view._dragging = False
            return dragging

        assert not press_move(limit)
        assert press_move(limit + 1)
    finally:
        dispose_view(view)


def test_lyrics_style_blocks_resolve_variants_decorations_opacity_and_scale(qapp: QApplication) -> None:
    style = {
        "before": {"bold": False, "italic": True, "underline": True, "opacity": 0.3, "scale": 0.8},
        "current": {"bold": True, "strikethrough": True, "scale": 1.4},
        "after": {"italic": True, "bold": False},
    }
    looks, variants = resolve_looks(MediaLyricsConfig.model_validate({"style": style}))
    assert variants == ((None, False), (False, True), (True, False))
    assert [(look.variant, look.underline, look.strikethrough, look.opacity, look.scale) for look in looks] == [
        (1, True, False, 0.3, 0.8),
        (2, False, True, None, 1.4),
        (1, False, False, None, None),
    ]
    view = lyrics_view(qapp, style=style, font_weight=500)
    try:
        assert view.row_geometry()[1] == 1.4
        assert view.delegate.font_for(1).italic() and view.delegate.font_for(1).weight() == 400
        assert view.delegate.font_for(2).weight() == 700
        view.set_position(3100, ("session", 1))
        view.finish_line_motion()
        assert view.line_appearance(3)[0] == 1.4
        assert view.line_appearance(1)[1] == 0.3
    finally:
        dispose_view(view)


@pytest.mark.parametrize(("radius", "padding", "scale"), [(6, 4, 1.0), (0, 0, 1.0), (32, 16, 1.5)])
def test_lyrics_background_radius_and_padding(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch, radius: int, padding: int, scale: float
) -> None:
    view = lyrics_view(qapp, scale=scale, style={"background_radius": radius, "background_padding": padding})
    try:
        assert view.row_geometry()[2] == 0
        view.setStyleSheet(".media-lyrics-view { qproperty-currentBackground: #ff0000; }")
        qapp.processEvents()
        assert view.row_geometry()[2] == round(padding * scale)
        view.set_position(100, ("session", 1))
        view.finish_line_motion()
        radii: list[tuple[float, float]] = []
        original = QPainter.drawRoundedRect

        def spy(painter: QPainter, *args: Any) -> None:
            radii.append((args[1], args[2]))
            original(painter, *args)

        monkeypatch.setattr(QPainter, "drawRoundedRect", spy)
        view.grab()
        assert (radius * scale, radius * scale) in radii
    finally:
        dispose_view(view)


@pytest.mark.parametrize(
    ("enabled", "radius", "strength", "target"),
    [(False, 8, 0.6, "line"), (True, 10, 0.7, "sung"), (True, 0, 1.0, "line"), (True, 8, 0.0, "line")],
)
def test_lyrics_glow_options(qapp: QApplication, enabled: bool, radius: int, strength: float, target: str) -> None:
    glow = {"enabled": enabled, "radius": radius, "strength": strength, "target": target}
    view = lyrics_view(qapp, scale=1.5, glow=glow, word_highlight="sweep", line_sweep=True)
    try:
        extent = math.ceil(radius * 1.5 * 1.5 * view.row_geometry()[1]) + 1 if enabled else 0
        assert view.glow_extent() == extent
        assert view._glow_active() is (enabled and radius > 0 and strength > 0)
        layout = view.delegate.layout_for(0)
        spread = radius * 1.5 * 1.5 if enabled and target == "sung" else 2.0
        assert view.delegate.sweep_region(layout) == ink_rect(layout).adjusted(-spread, -spread, spread, spread)
    finally:
        dispose_view(view)


@pytest.mark.parametrize(
    ("highlight", "line_sweep"), [("step", False), ("sweep", False), ("step", True), ("sweep", True)]
)
@pytest.mark.parametrize("fps", [10, 30, 60])
def test_lyrics_word_highlight_line_sweep_and_sweep_fps(
    qapp: QApplication, highlight: str, line_sweep: bool, fps: int
) -> None:
    words = (LyricWord(1000, 2000, "alpha "), LyricWord(2000, 3000, "beta"))
    document = LyricsDocument((LyricLine(1000, 3000, "alpha beta", words), LyricLine(4000, 9000, "plain")))
    view = lyrics_view(qapp, document=document, word_highlight=highlight, line_sweep=line_sweep, sweep_fps=fps)
    try:
        assert view._sweep_enabled is (highlight == "sweep" or line_sweep)
        assert view._sweep_frames.interval == pytest.approx(1 / fps)
        view.playhead = LyricsPlayhead(FakeClock())
        view.set_position(1500, ("session", 1))
        assert (view.sweep_segments(0) is not None) is (highlight == "sweep")
        view.set_position(5000, ("session", 1))
        assert (view.sweep_segments(1) is not None) is line_sweep
    finally:
        dispose_view(view)


@pytest.mark.parametrize("unsung", [0.0, 0.4, 1.0])
def test_lyrics_unsung_opacity_dims_future_words(qapp: QApplication, unsung: float) -> None:
    words = (LyricWord(1000, 2000, "alpha "), LyricWord(2000, 3000, "beta"))
    document = LyricsDocument((LyricLine(1000, 3000, "alpha beta", words),))
    view = lyrics_view(qapp, document=document, unsung_opacity=unsung)
    try:
        view.setStyleSheet(".media-lyrics-view { qproperty-afterColor: #ff00ff00; }")
        qapp.processEvents()
        view.set_position(1500, ("session", 1))
        future = view.delegate.formats(0, 1.0, CURRENT)[-1].format.foreground().color()
        assert future.alphaF() == pytest.approx(unsung, abs=0.01)
    finally:
        dispose_view(view)


@pytest.mark.parametrize("softness", [0.0, 0.5, 3.0])
def test_lyrics_sweep_softness_widens_the_sung_edge(qapp: QApplication, softness: float) -> None:
    words = (LyricWord(1000, 3000, "alpha beta gamma"),)
    document = LyricsDocument((LyricLine(1000, 3000, "alpha beta gamma", words),))
    view = lyrics_view(qapp, document=document, word_highlight="sweep", sweep_softness=softness)
    try:
        view.playhead = LyricsPlayhead(FakeClock())
        view.set_position(2000, ("session", 1))
        segments = view.sweep_segments(0)
        assert segments is not None
        layout = view.delegate.layout_for(0)
        region = view.delegate.sweep_region(layout)
        mask = view.delegate.sung_mask(segments, region, 1.0)
        row = mask.height() // 2
        partial = sum(1 for x in range(mask.width()) if 0 < mask.pixelColor(x, row).alpha() < 255)
        soft = softness * view.delegate.base_font().pixelSize()
        if soft == 0:
            assert partial <= 2
        else:
            assert partial >= soft * 0.5
    finally:
        dispose_view(view)


@pytest.mark.parametrize("cap", [500, 2000, 30000])
def test_lyrics_line_sweep_max_ms_caps_untimed_lines(qapp: QApplication, cap: int) -> None:
    document = parse_lyrics("[00:01.00]plain line\n[00:20.00]later")
    view = lyrics_view(qapp, document=document, line_sweep=True, line_sweep_max_ms=cap)
    try:
        parts = view.delegate.sweep_parts(0, view.looks[CURRENT].variant)
        assert [(start, end) for start, end, _, _ in parts] == [(1000, min(20000, 1000 + cap))]
    finally:
        dispose_view(view)


class LyricsOwner(QObject):
    changed = pyqtSignal(object)

    def __init__(self) -> None:
        super().__init__()
        self.closed = False
        self.configured: list[dict[str, Any]] = []
        self.watched: list[Any] = []

    def configure(self, **kwargs: Any) -> None:
        self.configured.append(kwargs)

    def watch(self, token: object, query: Any) -> None:
        self.watched.append(query)

    def unwatch(self, token: object) -> None:
        pass

    def state(self, query: Any) -> LyricsState:
        return LyricsState()

    def retry(self, query: Any) -> None:
        pass


@pytest.mark.parametrize("auto_lookup", [True, False])
def test_lyrics_auto_lookup_and_provider_configuration(qapp: QApplication, auto_lookup: bool) -> None:
    options = MediaLyricsConfig.model_validate(
        {
            "auto_lookup": auto_lookup,
            "provider_order": ["musixmatch", "netease", "better_lyrics"],
            "prefer_word_timed": False,
            "better_lyrics_enabled": False,
            "musixmatch_enabled": True,
            "musixmatch_api_key": "  fixture-key  ",
            "request_spacing_ms": 900,
            "request_timeout_ms": 30000,
        }
    )
    owner = LyricsOwner()
    parent = QWidget()
    parent.resize(600, 235)
    panel = MediaLyricsPanel(1, parent, options=options, service=cast(Any, owner))
    try:
        panel.setGeometry(parent.rect())
        panel.set_state(session())
        parent.show()
        panel.set_active(True)
        qapp.processEvents()
        assert bool(owner.watched) is auto_lookup
        panel.retry()
        assert owner.watched
        assert owner.configured[-1] == {
            "providers": ("musixmatch", "netease"),
            "spacing_ms": 900,
            "timeout_ms": 30000,
            "credentials": {"musixmatch": "fixture-key"},
            "prefer_word_timed": False,
        }
    finally:
        sip.delete(parent)


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        ({}, ["lrclib", "netease", "better_lyrics"]),
        ({"provider_order": ["better_lyrics", "lrclib"], "better_lyrics_enabled": False}, ["lrclib"]),
        ({"provider_order": ["musixmatch"], "musixmatch_enabled": True}, ["lrclib", "netease", "better_lyrics"]),
        (
            {"provider_order": ["musixmatch", "lrclib"], "musixmatch_enabled": True, "musixmatch_api_key": "k"},
            ["musixmatch", "lrclib"],
        ),
        (
            {"provider_order": ["musixmatch"], "musixmatch_enabled": False, "better_lyrics_enabled": False},
            ["lrclib", "netease"],
        ),
    ],
)
def test_lyrics_active_provider_order(options: dict[str, Any], expected: list[str]) -> None:
    assert MediaLyricsConfig.model_validate(options).active_provider_order() == expected


def disc(qapp: QApplication, **options: Any) -> tuple[QWidget, DiscArt]:
    parent = QWidget()
    art = DiscArt(MediaDiscConfig.model_validate(options), parent, clock=FrameClock(parent))
    art.setGeometry(0, 0, 224, 224)
    parent.resize(224, 224)
    parent.show()
    qapp.processEvents()
    return parent, art


@pytest.mark.parametrize("framerate", [15, 30, 60])
def test_disc_framerate_drives_clock_and_capture(isolated: None, qapp: QApplication, framerate: int) -> None:
    parent, art = disc(qapp, framerate=framerate)
    try:
        assert art._clock.interval == pytest.approx(1 / framerate)
        assert art._lease.fps == framerate
    finally:
        sip.delete(parent)


@pytest.mark.parametrize(
    ("visualizer", "rhythm", "glow", "spin"),
    [(True, True, True, True), (False, False, False, True), (False, False, False, False), (True, False, False, False)],
)
def test_disc_effects_select_capture_and_clock(
    isolated: None, qapp: QApplication, visualizer: bool, rhythm: bool, glow: bool, spin: bool
) -> None:
    parent, art = disc(qapp, visualizer=visualizer, rhythm=rhythm, glow=glow, spin=spin)
    try:
        art.set_artwork(red_pixmap(64), True, clear_previous=True)
        assert art._lease.attached is (visualizer or rhythm or glow)
        assert art._clock.isActive() is (spin or visualizer or rhythm or glow)
        before = art._angle
        art._last_tick -= 1.0
        art._tick()
        assert (art._angle != before) is spin
        if spin:
            assert art._angle == pytest.approx((before + 0.25 * 360 / 25) % 360, abs=0.05)
    finally:
        sip.delete(parent)


@pytest.mark.parametrize(("rhythm", "strength"), [(True, 0.0), (True, 1.0), (True, 3.0), (False, 3.0)])
def test_disc_rhythm_strength_scales_motion_targets(
    isolated: None, qapp: QApplication, monkeypatch: pytest.MonkeyPatch, rhythm: bool, strength: float
) -> None:
    seen: list[float] = []
    original = media_v2_disc.rhythm_targets

    def spy(bass: float, kick: float, value: float = 1.0, size: float = 224.0) -> tuple[float, float, float]:
        seen.append(value)
        return original(bass, kick, value, size)

    monkeypatch.setattr(media_v2_disc, "rhythm_targets", spy)
    parent, art = disc(qapp, rhythm=rhythm, rhythm_strength=strength)
    try:
        art.set_artwork(red_pixmap(64), True, clear_previous=True)
        art._tick()
        assert seen and set(seen) == {strength if rhythm else 0.0}
    finally:
        sip.delete(parent)


@pytest.mark.parametrize(("glow", "strength", "visible"), [(True, 3.0, True), (True, 0.0, False), (False, 3.0, False)])
def test_disc_glow_and_glow_strength_paint_a_halo(
    isolated: None, qapp: QApplication, glow: bool, strength: float, visible: bool
) -> None:
    parent, art = disc(qapp, glow=glow, glow_strength=strength, visualizer=False, rhythm=False, spin=False)
    try:
        art.set_artwork(QPixmap(), True, clear_previous=True)
        art.discScale = 1.0
        image = render(art)
        assert (image.pixelColor(112 + 99, 112).alpha() > 0) is visible
    finally:
        sip.delete(parent)


@pytest.mark.parametrize("visualizer", [True, False])
def test_disc_visualizer_paints_radial_bars(isolated: None, qapp: QApplication, visualizer: bool) -> None:
    parent, art = disc(qapp, glow=False, visualizer=visualizer, rhythm=False, spin=False)
    try:
        art.set_artwork(QPixmap(), True, clear_previous=True)
        art.discScale = 1.0
        radius = (224 - 1) / 2 * 0.86
        image = render(art)
        assert (image.pixelColor(112, round(112 - radius - 2)).alpha() > 0) is visualizer
    finally:
        sip.delete(parent)


def equalizer(qapp: QApplication, **options: Any) -> tuple[QWidget, EqualizerPanel]:
    parent = QWidget()
    panel = EqualizerPanel(MediaEqualizerConfig.model_validate(options), 1, parent)
    parent.resize(600, 300)
    panel.setGeometry(parent.rect())
    parent.show()
    qapp.processEvents()
    return parent, panel


@pytest.mark.parametrize("preset", ["Flat", "Bass", "Treble", "Vocal", "Pop", "Rock", "Jazz", "Classic", "Custom"])
def test_equalizer_preset_and_custom_bands_set_the_initial_curve(
    isolated: None, qapp: QApplication, preset: str
) -> None:
    custom = [12, -12, 6, -6, 3, -3, 0, 1, -1, 2]
    parent, panel = equalizer(qapp, preset=preset, custom_bands=custom)
    try:
        expected = tuple(float(v) for v in (custom if preset == "Custom" else PRESETS[preset]))
        assert panel.preset == preset
        assert panel.current.text() == preset
        assert tuple(slider.gain for slider in panel.bands.sliders) == expected
        if preset in panel.buttons:
            assert panel.buttons[preset].isChecked()
    finally:
        panel.apo.shutdown()
        sip.delete(parent)


@pytest.mark.parametrize("effect", ["lightning", "ripple", "center_pulse", "curve", "glow", "scan", "random", "none"])
@pytest.mark.parametrize("speed", [0.4, 1.0, 3.0])
def test_equalizer_preset_effect_and_effect_speed(
    isolated: None, qapp: QApplication, effect: str, speed: float
) -> None:
    parent, panel = equalizer(qapp, preset_effect=effect, effect_speed=speed)
    try:
        assert panel.effect_mode == effect
        assert panel.bands.travel.travel == max(1.0, 350 * speed)
        panel.select_preset("Rock")
        animation = motions(panel.bands).get("lightningPhase")
        if effect == "none":
            assert animation is None
        else:
            assert animation is not None
            chosen = panel.bands.effect_mode
            if effect == "random":
                assert chosen in PRESET_EFFECT_DURATIONS
            else:
                assert chosen == effect
            assert animation.duration() == max(1, round(PRESET_EFFECT_DURATIONS[chosen] * speed))
    finally:
        panel.apo.shutdown()
        sip.delete(parent)


@pytest.mark.parametrize("style", ["together", "cascade", "center_out", "edges_in", "wave", "spring"])
@pytest.mark.parametrize("easing", ["out_quart", "out_cubic", "out_back", "in_out_sine"])
def test_equalizer_preset_motion_configures_band_travel(
    isolated: None, qapp: QApplication, style: str, easing: str
) -> None:
    motion = {"style": style, "duration_ms": 500, "stagger_ms": 40, "easing": easing}
    parent, panel = equalizer(qapp, preset_motion=motion, effect_speed=1.5)
    try:
        travel = panel.bands.travel
        assert (travel.style, travel.travel, travel.stagger) == (style, 750.0, 60.0)
        order = {
            "together": [0] * 10,
            "spring": [0] * 10,
            "cascade": list(range(10)),
            "wave": list(range(10)),
            "center_out": [4, 3, 2, 1, 0, 0, 1, 2, 3, 4],
            "edges_in": [0, 1, 2, 3, 4, 4, 3, 2, 1, 0],
        }[style]
        assert [travel.delay(index) for index in range(10)] == [step * 60.0 for step in order]
        if style == "spring":
            assert travel.ease(0.5) == pytest.approx(1 - math.exp(-3) * math.cos(5))
        elif style == "wave":
            assert travel.curve.type() == QEasingCurve.Type.OutBack and travel.curve.overshoot() == 1.0
        else:
            expected = {
                "out_quart": QEasingCurve.Type.OutQuart,
                "out_cubic": QEasingCurve.Type.OutCubic,
                "out_back": QEasingCurve.Type.OutBack,
                "in_out_sine": QEasingCurve.Type.InOutSine,
            }[easing]
            assert travel.curve.type() == expected
    finally:
        panel.apo.shutdown()
        sip.delete(parent)


@pytest.mark.parametrize(("backend", "enabled"), [("visual", False), ("visual", True), ("equalizer_apo", False)])
def test_equalizer_backend_and_apo_enabled_gate_system_writes(
    isolated: None, qapp: QApplication, backend: str, enabled: bool
) -> None:
    parent, panel = equalizer(qapp, backend=backend, apo={"enabled": enabled})
    try:
        assert panel.apo.enabled is False
        assert panel.apo._writer is None
        assert panel.status.text() == "Visual only — Equalizer APO disabled"
    finally:
        panel.apo.shutdown()
        sip.delete(parent)


def test_equalizer_apo_options_snapshot_into_write_options() -> None:
    graphic = MediaEqualizerApoConfig.model_validate(
        {"auto_preamp": False, "preamp_db": -6.5, "manage_include": True, "processor": "graphic_eq"}
    )
    assert ApoWriteOptions.snapshot(graphic) == ApoWriteOptions(False, -6.5, True, "graphic_eq", None)
    native = MediaEqualizerApoConfig.model_validate(
        {"processor": "native", "native_library": "C:/dsp/YASB.dll", "native_sha256": "ABCDEF"}
    )
    snapshot = ApoWriteOptions.snapshot(native, native_profile="C:/profile")
    assert snapshot.processor == "native"
    assert snapshot.native == NativeRouteOptions(canonical("C:/profile"), "C:/dsp/YASB.dll", "abcdef")
    assert (snapshot.auto_preamp, snapshot.preamp_db, snapshot.manage_include) == (True, 0.0, False)
    ignored = MediaEqualizerApoConfig.model_validate({"write_debounce_ms": 500, "target_device": "default"})
    assert ApoWriteOptions.snapshot(ignored) == ApoWriteOptions.snapshot(MediaEqualizerApoConfig())


@pytest.mark.parametrize("motion", ["reference", "enhanced"])
@pytest.mark.parametrize("meters", [True, False])
def test_audio_motion_and_meters_options(isolated: None, qapp: QApplication, motion: str, meters: bool) -> None:
    parent, panel = equalizer(qapp)
    audio = MediaAudioPanel(
        panel.apo, 1, parent, MediaV2AudioConfig.model_validate({"motion": motion, "meters": meters})
    )
    try:
        assert (audio.property("audioMotion") == "enhanced") is (motion == "enhanced")
        assert (audio._lease is not None) is meters
        if audio._lease is not None:
            assert (audio._lease.fps, audio._lease.channels) == (30, frozenset({"left", "right"}))
    finally:
        panel.apo.shutdown()
        sip.delete(parent)


def surface(qapp: QApplication, **options: Any) -> tuple[QWidget, MediaSurface]:
    parent = QWidget()
    widget = MediaSurface(MediaBackgroundConfig.model_validate(options), 12, parent, clock=FrameClock(parent))
    parent.resize(200, 120)
    widget.setGeometry(parent.rect())
    parent.show()
    qapp.processEvents()
    return parent, widget


@pytest.mark.parametrize(
    ("options", "playing", "has_media", "expected"),
    [
        ({"mode": "album_art"}, True, True, 0.025),
        ({"mode": "album_art"}, False, True, 0.01),
        ({"mode": "album_art", "ambient_paused_opacity": 0.08}, False, True, 0.08),
        ({"mode": "album_art", "ambient_paused_opacity": 0.0}, False, True, 0.0),
        ({"mode": "album_art", "ambient_motion": False}, True, True, 0.0),
        ({"mode": "album_art"}, False, False, 0.0),
        ({"mode": "image", "image": "C:/missing.png"}, True, True, 0.025),
        ({"mode": "color"}, True, True, 0.0),
    ],
)
def test_background_ambient_motion_and_paused_opacity(
    qapp: QApplication, options: dict[str, Any], playing: bool, has_media: bool, expected: float
) -> None:
    parent, widget = surface(qapp, **options)
    try:
        widget.set_media_state(has_media, playing)
        assert widget._ambient_target() == expected
        motion = motions(widget).get("ambientOpacity")
        if motion is not None:
            motion.setCurrentTime(motion.duration())
        assert widget.ambientOpacity == pytest.approx(expected)
    finally:
        sip.delete(parent)


@pytest.mark.parametrize(
    ("options", "key"),
    [
        ({"mode": "album_art", "blur_radius": 0}, "pixmap"),
        ({"mode": "album_art", "blur_radius": 64}, "pixmap"),
        ({"mode": "image", "image": "~/cover.png", "blur_radius": 7}, "image"),
        ({"mode": "color", "blur_radius": 7}, None),
    ],
)
def test_background_mode_image_and_blur_radius_key_the_worker(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch, options: dict[str, Any], key: str | None
) -> None:
    parent, widget = surface(qapp, **options)
    monkeypatch.setattr(widget, "_request", lambda: None)
    try:
        pixmap = red_pixmap(32)
        widget.set_artwork(pixmap)
        if key is None:
            assert widget._key is None
        else:
            source = options["image"] if key == "image" else pixmap.cacheKey()
            assert widget._key == (source, options["blur_radius"])
            assert widget._source.isNull() is (key == "image")
    finally:
        sip.delete(parent)


def test_background_blur_radius_blurs_prepared_artwork() -> None:
    image = QImage(64, 64, QImage.Format.Format_RGBA8888)
    image.fill(QColor("#000000"))
    for y in range(64):
        for x in range(32, 64):
            image.setPixelColor(x, y, QColor("#ffffff"))
    sharp = prepare_background(image, "", 0)
    blurred = prepare_background(image, "", 8)
    assert sharp.size() == blurred.size() == QSize(640, 640)

    def transition(prepared: QImage) -> int:
        return sum(1 for x in range(prepared.width()) if 10 < prepared.pixelColor(x, 320).red() < 245)

    assert transition(blurred) > transition(sharp) + 10


@pytest.mark.parametrize("color", [None, "#80ff0000", "#00ff00"])
def test_background_color_fills_the_surface_in_color_mode(qapp: QApplication, color: str | None) -> None:
    parent, widget = surface(qapp, mode="color", color=color)
    try:
        pixel = render(widget).pixelColor(100, 60)
        if color is None:
            assert pixel.alpha() == 0
        else:
            expected = QColor(color)
            assert pixel.alpha() == pytest.approx(expected.alpha(), abs=2)
            assert pixel.green() > 200 if expected.green() else pixel.red() > 100
    finally:
        sip.delete(parent)


@pytest.mark.parametrize("framerate", [15, 60, 61, 120])
def test_border_framerate_selects_clock(qapp: QApplication, framerate: int) -> None:
    border = MediaBorder(10, 1.0, options=MediaBorderConfig(framerate=framerate), clock=FrameClock())
    try:
        if framerate > 60:
            assert isinstance(border._timer, QTimer)
            assert border._timer.interval() == max(8, 1000 // framerate)
        else:
            assert isinstance(border._timer, FrameSubscription)
            assert border._timer.interval == pytest.approx(1 / framerate)
    finally:
        sip.delete(border)


@pytest.mark.parametrize(("charge", "rotation", "elapsed"), [(1.2, 5.0, 0.6), (0.2, 1.0, 0.25), (5.0, 30.0, 40.0)])
def test_border_charge_and_rotation_durations(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch, charge: float, rotation: float, elapsed: float
) -> None:
    border = MediaBorder(
        12, 1.0, options=MediaBorderConfig(charge_duration=charge, rotation_duration=rotation), clock=FrameClock()
    )
    angles: list[float] = []
    dashes: list[float] = []
    real_gradient, real_pen = media_v2_border.QConicalGradient, media_v2_border.QPen

    def gradient(center: QPointF, angle: float) -> QConicalGradient:
        angles.append(angle)
        return real_gradient(center, angle)

    class Pen(real_pen):
        def setDashOffset(self, doffset: float) -> None:
            dashes.append(doffset)
            super().setDashOffset(doffset)

    monkeypatch.setattr(media_v2_border, "QConicalGradient", gradient)
    monkeypatch.setattr(media_v2_border, "QPen", Pen)
    try:
        border.resize(200, 100)
        border._started = 1000.0
        monkeypatch.setattr(media_v2_border.time, "monotonic", lambda: 1000.0 + elapsed)
        border.grab()
        assert angles[-1] == pytest.approx(-((elapsed % rotation) / rotation * 360.0))
        progress = QEasingCurve(QEasingCurve.Type.OutCubic).valueForProgress(min(1.0, elapsed / charge))
        assert bool(dashes) is (progress < 1)
    finally:
        sip.delete(border)


def test_owner_fixture_renders_the_bar_and_a_visual_only_popup(make_bar: Bar, make_popup: Popup) -> None:
    options = owner_options("media_v2")
    options["popup"]["equalizer"]["backend"] = "visual"
    widget, _ = make_bar(options, media(session()))
    assert widget.text_column.isHidden()
    assert widget.art.width() == 25 and widget.controls.play.width() == 25
    assert widget.info.width() == 25
    assert widget.styleSheet() == ""
    popup = make_popup(options)
    assert popup.equalizer.apo.enabled is False
    assert popup.title._scrollable and popup.artist._scrollable
    assert (popup.title._scroll_speed, popup.title._scroll_delay) == (16.0, 3000)
    assert popup.progress._smoothing_ms == 2000
    assert popup.sections.lyrics.view.options.word_highlight == "sweep"
    assert popup.sections.lyrics.view._sweep_frames.interval == pytest.approx(1 / 60)
    assert popup.art.options.glow_strength == 3
    assert popup.surface.options.mode == "album_art"
    assert popup.border.rotation_duration == 5.0
