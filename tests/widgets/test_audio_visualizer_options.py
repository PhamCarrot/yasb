# pyright: reportPrivateUsage=false

from collections.abc import Callable, Iterator
from typing import Any, cast

import PyQt6.sip as sip
import pytest
from PyQt6.QtCore import QObject, QPoint, QPointF, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QImage, QLinearGradient, QRegion
from PyQt6.QtWidgets import QApplication, QGraphicsOpacityEffect, QGridLayout, QLabel, QWidget

from core.validation.widgets.yasb.audio_visualizer import AudioVisualizerConfig
from core.widgets import base
from core.widgets.services.audio_visualizer.paint import AudioVizCanvas
from core.widgets.services.audio_visualizer.spectrum import layout_mono, layout_stereo
from core.widgets.services.media.model import (
    MediaSessionState,
    MediaState,
    Metadata,
    Playback,
    PlaybackState,
    Player,
)
from core.widgets.yasb import audio_visualizer
from core.widgets.yasb.audio_visualizer import AudioVisualizerWidget, _MarqueeLabel, format_media_label
from tests.widgets.test_media_option_contract import owner_options
from tests.widgets.test_media_v2 import FakeCapture, install_capture


def session(sid: str = "one", title: str = "Song", artist: str = "Artist") -> MediaSessionState:
    return MediaSessionState(
        Player(sid, "fixture.app", "Fixture"),
        metadata=Metadata(title=title, artist=artist),
        playback=Playback(PlaybackState.PLAYING),
        metadata_ready=True,
    )


def media(*sessions: MediaSessionState, active: str | None = None) -> MediaState:
    first = sessions[0].session_id if sessions else None
    return MediaState(sessions, active if active is not None else first, ready=True)


class StubMedia(QObject):
    state_changed = pyqtSignal(object)

    def __init__(self, state: MediaState | None = None) -> None:
        super().__init__()
        self.state = state or MediaState(ready=True)
        self.closed = False

    def publish(self, state: MediaState) -> None:
        self.state = state
        self.state_changed.emit(state)


Make = Callable[..., tuple[AudioVisualizerWidget, StubMedia, FakeCapture]]


@pytest.fixture
def make(qapp: QApplication, monkeypatch: pytest.MonkeyPatch) -> Iterator[Make]:
    capture = install_capture(monkeypatch)
    hosts: list[QWidget] = []

    def build(
        options: dict[str, Any] | None = None, state: MediaState | None = None
    ) -> tuple[AudioVisualizerWidget, StubMedia, FakeCapture]:
        backend = StubMedia(state)
        monkeypatch.setattr(audio_visualizer.MediaBackend, "shared", staticmethod(lambda: backend))
        monkeypatch.setattr(audio_visualizer.MediaBackend, "shared_instance", staticmethod(lambda: backend))
        host = QWidget()
        widget = AudioVisualizerWidget(AudioVisualizerConfig.model_validate(options or {}))
        widget.setParent(host)
        hosts.append(host)
        if widget._label is not None:
            widget._connect_media()
        return widget, backend, capture

    yield build
    for host in hosts:
        sip.delete(host)


def render(widget: QWidget) -> QImage:
    image = QImage(widget.size(), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    widget.render(image, QPoint(), QRegion(), QWidget.RenderFlag(0))
    return image


def canvas(**options: Any) -> AudioVizCanvas:
    values: dict[str, Any] = {
        "style": "bars",
        "height": 20,
        "columns": 4,
        "canvas_width": 24,
        "item_width": 2,
        "item_gap": 4,
        "mirror": False,
        "stereo": False,
        "edge_fade_left": 0,
        "edge_fade_right": 0,
    }
    values.update(options)
    surface = AudioVizCanvas(**values)
    surface.fillbrush = QBrush(QColor("#ff0000"))
    return surface


def lit_rows(image: QImage, x: int) -> list[int]:
    return [y for y in range(image.height()) if image.pixelColor(x, y).alpha() > 0]


@pytest.mark.parametrize(
    ("options", "columns", "size", "item"),
    [
        ({}, 24, (144, 14), (2, 4)),
        ({"style": "bars", "height": 30, "bars": {"count": 12, "width": 3, "gap": 1}}, 12, (48, 30), (3, 1)),
        ({"style": "dots", "dots": {"count": 10, "size": 3, "gap": 2}}, 10, (50, 14), (3, 2)),
        ({"style": "dots", "dots": {"count": 4, "size": 1, "gap": 0}}, 4, (8, 14), (1, 0)),
        ({"style": "waves", "waves": {"width": 100}}, 20, (100, 14), (1, 0)),
        ({"style": "waves", "waves": {"width": 16}}, 4, (16, 14), (1, 0)),
        ({"style": "waves", "waves": {"width": 512}}, 102, (512, 14), (1, 0)),
        ({"height": 4, "bars": {"count": 4, "width": 1, "gap": 0}}, 4, (8, 4), (1, 0)),
    ],
)
def test_style_height_and_shape_options_size_the_canvas(
    make: Make, options: dict[str, Any], columns: int, size: tuple[int, int], item: tuple[int, int]
) -> None:
    widget, _, _ = make(options)
    surface = widget._canvas
    assert surface.style_name == options.get("style", "bars")
    assert len(surface.samples) == columns
    assert (surface.width(), surface.height()) == size
    assert (surface.item_width, surface.item_gap) == item


@pytest.mark.parametrize("channels", ["mono", "stereo"])
@pytest.mark.parametrize("mono_option", ["average", "left", "right"])
def test_channels_and_mono_option_select_captured_spectra(make: Make, channels: str, mono_option: str) -> None:
    widget, _, capture = make({"channels": channels, "mono_option": mono_option, "bars": {"count": 9}})
    widget._token.attach()
    expected = frozenset({"left", "right"}) if channels == "stereo" else frozenset({mono_option})
    assert capture.readers == [(60, expected)]
    if channels == "stereo":
        assert widget._analyzer_r is not None
        assert (widget._analyzer_l.bands, widget._analyzer_r.bands) == (5, 4)
    else:
        assert widget._analyzer_r is None and widget._analyzer_l.bands == 9
    requested: list[str] = []
    monkey_magnitudes = capture.magnitudes

    def record(channel: str) -> list[float]:
        requested.append(channel)
        return monkey_magnitudes(channel)

    setattr(capture, "magnitudes", record)
    widget._render()
    assert requested == (["left", "right"] if channels == "stereo" else [mono_option])


@pytest.mark.parametrize("reverse", [False, True])
def test_reverse_orders_mono_and_stereo_bands(reverse: bool) -> None:
    assert layout_mono([1, 2, 3], reverse) == ([3, 2, 1] if reverse else [1, 2, 3])
    assert layout_stereo([1, 2], [3, 4], reverse) == ([1, 2, 4, 3] if reverse else [2, 1, 3, 4])


@pytest.mark.parametrize(
    ("smoothness", "sensitivity", "auto_gain", "freq_min", "freq_max"),
    [(55, 50, True, 50, 12000), (0, 0, False, 20, 24000), (100, 100, True, 1000, 2000)],
)
def test_analyzer_options(
    make: Make, smoothness: int, sensitivity: int, auto_gain: bool, freq_min: int, freq_max: int
) -> None:
    widget, _, _ = make(
        {
            "smoothness": smoothness,
            "sensitivity": sensitivity,
            "auto_gain": auto_gain,
            "freq_min": freq_min,
            "freq_max": freq_max,
        }
    )
    analyzer = widget._analyzer_l
    assert analyzer.sensitivity == max(0.1, min(2.0, sensitivity / 50))
    assert analyzer.auto_gain is auto_gain
    assert (analyzer.f_min, analyzer.f_max) == (float(freq_min), float(freq_max))
    t = smoothness / 100
    assert analyzer.attack_tau == audio_visualizer.SpectrumAnalyzer(smoothness=t).attack_tau
    assert analyzer.decay_tau == audio_visualizer.SpectrumAnalyzer(smoothness=t).decay_tau


@pytest.mark.parametrize("framerate", [1, 30, 60, 120])
def test_framerate_limits_rendering_fade_ticks_and_reader_claims(make: Make, framerate: int) -> None:
    widget, _, capture = make({"framerate": framerate})
    assert widget._frame_interval_ns == 1_000_000_000 // framerate
    assert widget._fade_timer.interval() == max(8, 1000 // framerate)
    widget._token.attach()
    assert capture.readers[-1][0] == framerate


def test_hide_idle_collapses_until_audio_and_watches_idle_timeout(make: Make, monkeypatch: pytest.MonkeyPatch) -> None:
    watched: list[tuple[str, int]] = []
    widget, _, capture = make({"hide_idle": True, "hide_idle_after": 750})

    def watch(name: str, delay: int) -> None:
        watched.append((name, delay))

    monkeypatch.setattr(capture, "watch_idle", watch)
    widget.widget_name = "viz"
    assert widget._idle_hidden and widget.isHidden()
    assert widget.maximumWidth() == 0
    assert capture.readers == [(60, frozenset({"average"}))]
    widget._on_audio_started()
    assert not widget._idle_hidden and not widget.isHidden()
    assert widget._collapse_animation.endValue() == widget.sizeHint().width()
    assert widget._collapse_animation.duration() == 150
    widget._on_audio_stopped()
    assert watched == [("viz", 750)]
    widget._on_idle_timeout("other")
    assert not widget._idle_hidden
    widget._on_idle_timeout("viz")
    assert widget._idle_hidden
    assert widget._collapse_animation.endValue() == 0


def test_hide_idle_disabled_never_collapses(make: Make, monkeypatch: pytest.MonkeyPatch) -> None:
    watched: list[tuple[str, int]] = []
    widget, _, capture = make({"hide_idle": False})

    def watch(name: str, delay: int) -> None:
        watched.append((name, delay))

    monkeypatch.setattr(capture, "watch_idle", watch)
    assert not widget._idle_hidden and not widget.isHidden()
    assert capture.readers == []
    widget._on_audio_stopped()
    assert watched == []
    assert widget._fade_timer.isActive()


@pytest.mark.parametrize("mirror", [False, True])
def test_bars_paint_floor_or_centre_anchored_columns(qapp: QApplication, mirror: bool) -> None:
    surface = canvas(mirror=mirror)
    surface.set_samples([0.0, 0.5, 1.0, 2.0])
    image = render(surface)
    xs = [2 + i * 6 for i in range(4)]
    assert [x for x in range(24) if lit_rows(image, x)] == [x for start in xs for x in (start, start + 1)]
    heights = [len(lit_rows(image, x)) for x in xs]
    assert heights == [1, 10, 20, 20]
    tops = [lit_rows(image, x)[0] for x in xs]
    assert tops == ([9, 5, 0, 0] if mirror else [19, 10, 0, 0])
    sip.delete(surface)


@pytest.mark.parametrize("mirror", [False, True])
def test_dots_light_slots_from_the_floor_or_centre(qapp: QApplication, mirror: bool) -> None:
    surface = canvas(style="dots", item_width=2, item_gap=2, canvas_width=16, columns=4, height=14)
    surface.mirror = mirror
    surface.set_samples([0.0, 0.25, 0.5, 1.0])
    image = render(surface)
    slots = (14 - 2) // 4 + 1
    pitch = max(4, 16 // 4)
    xs = [i * pitch + (pitch - 2) // 2 for i in range(4)]
    for x, sample in zip(xs, (0.0, 0.25, 0.5, 1.0)):
        lit = max(1, min(slots, round(sample * slots)))
        start = (slots - lit) // 2 if mirror else 0
        expected = sorted(y for s in range(start, start + lit) for y in (14 - 2 - s * 4, 14 - 2 - s * 4 + 1))
        assert lit_rows(image, x) == expected
    sip.delete(surface)


@pytest.mark.parametrize("mirror", [False, True])
@pytest.mark.parametrize("stereo", [False, True])
def test_waves_fill_a_floor_or_centre_anchored_curve(qapp: QApplication, mirror: bool, stereo: bool) -> None:
    surface = canvas(style="waves", item_width=1, item_gap=0, canvas_width=40, columns=8, height=20)
    surface.mirror, surface.stereo = mirror, stereo
    surface.set_samples([1.0] * 8)
    image = render(surface)
    assert lit_rows(image, 20) == list(range(20))
    surface.set_samples([0.5] * 8)
    image = render(surface)
    rows = lit_rows(image, 20)
    assert rows[0] in ((4, 5, 6) if mirror else (9, 10, 11))
    assert rows[-1] in ((13, 14, 15) if mirror else (19,))
    sip.delete(surface)


@pytest.mark.parametrize(("edge_fade", "expected"), [(0, (0, 0)), (6, (6, 6)), ([4, 0], (4, 0)), ([0, 9], (0, 9))])
def test_edge_fade_fades_columns_at_each_side(
    make: Make, edge_fade: int | list[int], expected: tuple[int, int]
) -> None:
    widget, _, _ = make({"edge_fade": edge_fade, "bars": {"count": 8, "width": 2, "gap": 2}})
    surface = widget._canvas
    assert (surface.edge_fade_left, surface.edge_fade_right) == expected
    assert surface.faded is any(expected)
    _, opacities = surface._columns(8)
    left, right = expected
    width = surface.width()
    for index, opacity in enumerate(opacities):
        x = 1 + index * 4 + 1.0
        if left and x <= min(left, width / 2 if right else width):
            t = x / left
            assert opacity == pytest.approx(t * t * (3 - 2 * t))
        elif right and x >= width - right:
            t = (width - x) / right
            assert opacity == pytest.approx(t * t * (3 - 2 * t))
        else:
            assert opacity == 1.0


def test_edge_fade_rejects_lists_without_two_values_and_clamps_negatives() -> None:
    assert AudioVisualizerConfig.model_validate({"edge_fade": [-3, 5]}).edge_fade == [0, 5]
    assert AudioVisualizerConfig.model_validate({"edge_fade": -3}).edge_fade == 0
    with pytest.raises(ValueError):
        AudioVisualizerConfig.model_validate({"edge_fade": [1, 2, 3]})
    with pytest.raises(ValueError):
        AudioVisualizerConfig.model_validate({"freq_min": 500, "freq_max": 500})


def test_object_bounding_gradient_spans_the_whole_strip(qapp: QApplication) -> None:
    surface = canvas(height=20)
    gradient = QLinearGradient(0, 1, 0, 0)
    gradient.setCoordinateMode(QLinearGradient.CoordinateMode.ObjectBoundingMode)
    gradient.setColorAt(0, QColor("#ff0000"))
    gradient.setColorAt(1, QColor("#0000ff"))
    surface.fillbrush = QBrush(gradient)
    surface.set_samples([0.25, 1.0, 1.0, 1.0])
    image = render(surface)
    bottom, top = image.pixelColor(8, 19), image.pixelColor(8, 0)
    assert bottom.red() > 200 and bottom.blue() < 60
    assert top.blue() > 200 and top.red() < 60
    short_top = image.pixelColor(2, 15)
    assert short_top.red() > 150 and short_top.blue() < 110
    sip.delete(surface)


def test_default_fill_is_white(qapp: QApplication) -> None:
    surface = AudioVizCanvas(
        style="bars",
        height=8,
        columns=2,
        canvas_width=12,
        item_width=2,
        item_gap=4,
        mirror=False,
        stereo=False,
        edge_fade_left=0,
        edge_fade_right=0,
    )
    assert surface.fillbrush.color() == QColor("white")
    assert surface.property("class") == "audio-visualizer-canvas"
    sip.delete(surface)


def test_class_name_extends_widget_classes(make: Make) -> None:
    widget, _, _ = make({"class_name": "themed"})
    assert str(widget._widget_frame.property("class")) == "widget audio-visualizer-widget themed"


@pytest.mark.parametrize(
    ("callbacks", "expected"),
    [
        ({}, ("do_nothing", "do_nothing", "do_nothing")),
        ({"on_left": "exec a", "on_right": "default"}, ("exec a", "do_nothing", "default")),
    ],
)
def test_callbacks_and_keybindings_route_through_the_base_widget(
    make: Make, monkeypatch: pytest.MonkeyPatch, callbacks: dict[str, str], expected: tuple[str, str, str]
) -> None:
    launched: list[Any] = []

    def popen(args: list[str] | str, shell: bool = False) -> None:
        launched.append(args)

    monkeypatch.setattr(base.subprocess, "Popen", popen)
    widget, _, _ = make(
        {"callbacks": callbacks, "keybindings": [{"keys": "ctrl+v", "action": "exec hotkey", "screen": "cursor"}]}
    )
    assert (widget.callback_left, widget.callback_middle, widget.callback_right) == expected
    assert widget.config.keybindings[0].model_dump() == {"keys": "ctrl+v", "action": "exec hotkey", "screen": "cursor"}
    widget._run_callback(widget.callback_left)
    widget.widget_name, widget.screen_name = "viz", "DISPLAY1"
    widget._handle_hotkey_event("viz", "exec hotkey", "DISPLAY1")
    assert launched == ([["a"]] if callbacks else []) + [["hotkey"]]


@pytest.mark.parametrize("opacity", [0.0, 0.35, 0.99, 1.0])
@pytest.mark.parametrize("show_label", [False, True])
def test_visualizer_opacity_dims_only_the_graph(make: Make, opacity: float, show_label: bool) -> None:
    widget, _, _ = make({"visualizer_opacity": opacity, "show_label": show_label})
    effect = widget._canvas.graphicsEffect()
    if opacity < 1.0:
        assert isinstance(effect, QGraphicsOpacityEffect) and effect.opacity() == pytest.approx(opacity)
    else:
        assert effect is None
    if widget._label is not None:
        label_effect = widget._label.graphicsEffect()
        assert label_effect is None or label_effect is not effect


def test_show_label_disabled_keeps_a_plain_canvas(make: Make) -> None:
    widget, _, _ = make({"show_label": False})
    assert widget._label is None
    assert widget._widget_container_layout.indexOf(widget._canvas) == 0


@pytest.mark.parametrize("scrolling", [False, True])
def test_show_label_stacks_a_click_through_label_over_the_canvas(make: Make, scrolling: bool) -> None:
    widget, backend, _ = make({"show_label": True, "scrolling_label": {"enabled": scrolling}}, media(session()))
    label = widget._label
    assert label is not None
    assert isinstance(label, _MarqueeLabel) is scrolling
    assert type(label) is (_MarqueeLabel if scrolling else QLabel)
    assert label.property("class") == "media-label"
    assert label.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    assert label.alignment() == Qt.AlignmentFlag.AlignCenter
    stack = widget._widget_container_layout.itemAt(0)
    assert stack is not None
    grid = cast(QGridLayout, stack.layout())
    assert (
        grid.getItemPosition(grid.indexOf(widget._canvas)) == grid.getItemPosition(grid.indexOf(label)) == (0, 0, 1, 1)
    )
    label_item = grid.itemAt(grid.indexOf(label))
    assert label_item is not None
    assert label_item.alignment() == (Qt.AlignmentFlag.AlignCenter if scrolling else Qt.AlignmentFlag(0))
    assert label.text() == "Song" and not label.isHidden()
    backend.publish(MediaState(ready=True))
    assert label.text() == "" and label.isHidden()


def test_label_follows_the_selected_session_and_metadata(make: Make) -> None:
    widget, backend, _ = make(
        {"show_label": True, "label": "{artist}{s}{title}"},
        media(session("one", "First", "A"), session("two", "Second", "B")),
    )
    label = widget._label
    assert label is not None
    assert label.text() == "A - First"
    backend.publish(media(session("one", "First", "A"), session("two", "Second", "B"), active="two"))
    assert label.text() == "B - Second"
    backend.publish(media(session("one", "First", "A"), session("two", "Third", ""), active="two"))
    assert label.text() == "Third"
    backend.publish(media(session("one", "First", "A"), session("two", "", ""), active="two"))
    assert label.text() == "" and label.isHidden()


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
        ("{title}}", " - ", "Song", "Artist", 30, False, "Song"),
        ("{artist}} {title}", " - ", "Song", "Artist", 30, False, "Song"),
        ("{artist} - {title}", " - ", "A long title", "Artist", 12, False, "Artist -..."),
        ("{title}", " - ", "Abcdefgh", "", 3, False, "Abc"),
        ("{title}", " - ", "Abcdefgh", "", 4, False, "A..."),
        ("{title}", " - ", "Abcdefgh", "", 0, False, "Abcdefgh"),
        ("{title}", " - ", "Abcdefgh", "", 4, True, "Abcdefgh"),
        ("  {title}  ", " - ", "  Song  ", "", 30, False, "Song"),
    ],
)
def test_label_template_separator_and_max_label_length(
    template: str, separator: str, title: str, artist: str, length: int, scrolling: bool, expected: str
) -> None:
    assert (
        format_media_label(
            session(title=title, artist=artist), template, separator, max_length=length, scrolling=scrolling
        )
        == expected
    )


@pytest.mark.parametrize(("max_length", "scrolling"), [(0, True), (22, True), (200, True), (22, False)])
def test_max_label_length_caps_the_marquee_width(make: Make, max_length: int, scrolling: bool) -> None:
    widget, _, _ = make(
        {"show_label": True, "max_label_length": max_length, "scrolling_label": {"enabled": scrolling}},
        media(session(title="x" * 300)),
    )
    label = widget._label
    assert label is not None
    if scrolling and max_length:
        assert label.maximumWidth() == label.fontMetrics().averageCharWidth() * max_length
    elif scrolling:
        assert label.maximumWidth() == 16777215
    else:
        assert len(label.text()) == max_length


@pytest.mark.parametrize(("speed", "interval"), [(1, 1000), (30, 33), (100, 10), (250, 4)])
def test_scrolling_speed_sets_the_one_pixel_tick(make: Make, speed: int, interval: int) -> None:
    widget, _, _ = make({"show_label": True, "scrolling_label": {"enabled": True, "speed": speed}})
    label = cast(_MarqueeLabel, widget._label)
    assert label._update_interval == interval


def marquee(
    qapp: QApplication, style: str = "left", delay: int = 0, separator: str = "   ", fade: int = 0
) -> tuple[QWidget, _MarqueeLabel]:
    host = QWidget()
    label = _MarqueeLabel(
        max_chars=None,
        options={
            "update_interval_ms": 10,
            "style": style,
            "separator": separator,
            "always_scroll": False,
            "label_padding": 0,
        },
        delay_ms=delay,
        fade_width=fade,
    )
    label.setParent(host)
    label.setFixedWidth(60)
    host.show()
    qapp.processEvents()
    return host, label


@pytest.mark.parametrize("style", ["left", "right", "bounce", "bounce-ease"])
def test_scrolling_styles_advance_one_pixel_per_tick(qapp: QApplication, style: str) -> None:
    host, label = marquee(qapp, style=style, separator=" * ")
    try:
        label.setText("A label much wider than sixty pixels for sure")
        assert label._scrolling_needed
        assert label._text.endswith(" * ") is (style in ("left", "right"))
        start = label._offset
        label._scroll_text()
        step = label._offset - start
        if style == "left":
            assert step == 1
        elif style == "right":
            assert step == -1
        else:
            assert abs(step) == 1
            label._offset = label._text_width - 60
            label._bounce_direction = 1
            label._scroll_text()
            assert label._bounce_direction == -1
        if style == "bounce-ease":
            assert label._scroll_timer.interval() >= 10
    finally:
        sip.delete(host)


def test_short_text_does_not_scroll_and_has_no_separator(qapp: QApplication) -> None:
    host, label = marquee(qapp, separator=" * ", fade=12)
    try:
        label.setText("Hi")
        assert not label._scrolling_needed
        assert label._text == "Hi"
        assert not label._scroll_timer.isActive()
        stops = cast(QGraphicsOpacityEffect, label.graphicsEffect()).opacityMask().gradient()
        assert stops is not None and [stop[1].alpha() for stop in stops.stops()] == [255, 255]
    finally:
        sip.delete(host)


@pytest.mark.parametrize("delay", [0, 1500])
def test_scrolling_delay_holds_before_each_pass(qapp: QApplication, delay: int) -> None:
    host, label = marquee(qapp, delay=delay)
    try:
        label.setText("A label much wider than sixty pixels for sure")
        assert label._holding is bool(delay)
        if delay:
            assert label._hold_timer is not None and label._hold_timer.interval() == delay
            assert not label._scroll_timer.isActive()
            label._release_hold()
        assert label._scroll_timer.isActive()
        label._offset = label._text_width - 1
        label._scroll_text()
        assert label._offset == 0
        assert label._holding is bool(delay)
        label.setText("Another label much wider than sixty pixels")
        assert label._offset == 0 and label._holding is bool(delay)
    finally:
        sip.delete(host)


@pytest.mark.parametrize(("edge_fade", "fade_width"), [(True, 12), (True, 200), (False, 12)])
def test_edge_fade_masks_only_scrolling_text(make: Make, qapp: QApplication, edge_fade: bool, fade_width: int) -> None:
    widget, _, _ = make(
        {"show_label": True, "scrolling_label": {"enabled": True, "edge_fade": edge_fade, "fade_width": fade_width}},
        media(session(title="A label much wider than the visualizer strip for certain")),
    )
    label = cast(_MarqueeLabel, widget._label)
    effect = label.graphicsEffect()
    if not edge_fade:
        assert effect is None and label._fade_effect is None
        return
    assert isinstance(effect, QGraphicsOpacityEffect)
    label.setFixedWidth(100)
    label.setText("A label much wider than one hundred pixels for certain, really")
    assert label._scrolling_needed
    label._refresh_fade()
    gradient = effect.opacityMask().gradient()
    assert gradient is not None
    ratio = min(0.45, fade_width / 100)
    assert [(round(pos, 4), color.alpha()) for pos, color in gradient.stops()] == [
        (0.0, 0),
        (round(ratio, 4), 255),
        (round(1 - ratio, 4), 255),
        (1.0, 0),
    ]


def test_hidden_marquee_stops_timers_and_restarts_on_show(qapp: QApplication) -> None:
    host, label = marquee(qapp, delay=500)
    try:
        label.setText("A label much wider than sixty pixels for sure")
        label._release_hold()
        label._offset = 7
        host.hide()
        assert not label._scroll_timer.isActive() and not label._holding
        host.show()
        qapp.processEvents()
        assert label._offset == 0 and label._holding
    finally:
        sip.delete(host)


def test_label_does_not_change_capture_or_visualizer_metrics(make: Make) -> None:
    plain, _, _ = make({"bars": {"count": 28, "width": 2, "gap": 3}, "height": 18})
    labelled, _, _ = make(
        {"bars": {"count": 28, "width": 2, "gap": 3}, "height": 18, "show_label": True},
        media(session(title="Long " * 30)),
    )
    assert plain._canvas.size() == labelled._canvas.size()
    assert plain._canvas.samples == labelled._canvas.samples
    assert QPointF(plain._canvas.width(), plain._canvas.height()) == QPointF(140, 18)


@pytest.mark.parametrize("source", ["auto", "Speakers (Realtek)"])
def test_source_selects_the_shared_capture_service(make: Make, source: str) -> None:
    _, _, capture = make({"source": source})
    assert capture.sources[-1] == source


@pytest.mark.parametrize("channels", ["mono", "stereo"])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("mirror", [False, True])
def test_reverse_and_mirror_reach_layout_and_canvas(
    make: Make, monkeypatch: pytest.MonkeyPatch, channels: str, reverse: bool, mirror: bool
) -> None:
    seen: list[bool] = []

    def mono(bands: list[float], flag: bool = False) -> list[float]:
        seen.append(flag)
        return list(bands)

    def stereo(left: list[float], right: list[float], flag: bool = False) -> list[float]:
        seen.append(flag)
        return list(left) + list(right)

    monkeypatch.setattr(audio_visualizer, "layout_mono", mono)
    monkeypatch.setattr(audio_visualizer, "layout_stereo", stereo)
    widget, _, _ = make({"channels": channels, "reverse": reverse, "mirror": mirror})
    widget._render()
    assert seen == [reverse]
    assert widget._canvas.mirror is mirror
    assert widget._canvas.stereo is (channels == "stereo")


@pytest.mark.parametrize(
    ("scrolling", "interval"),
    [
        ({"speed": 1, "delay": 0, "style": "left", "separator": "", "edge_fade": False, "fade_width": 1}, 1000),
        ({"speed": 30, "delay": 1500, "style": "right", "separator": " • ", "edge_fade": True, "fade_width": 12}, 33),
        ({"speed": 250, "delay": 60000, "style": "bounce", "separator": "~", "edge_fade": True, "fade_width": 200}, 4),
        ({"speed": 45, "delay": 10, "style": "bounce-ease", "separator": "~", "edge_fade": True, "fade_width": 3}, 22),
    ],
)
def test_scrolling_options_reach_the_marquee(make: Make, scrolling: dict[str, Any], interval: int) -> None:
    widget, _, _ = make({"show_label": True, "scrolling_label": {"enabled": True, **scrolling}})
    label = cast(_MarqueeLabel, widget._label)
    assert label._update_interval == interval
    assert label._delay_ms == scrolling["delay"]
    assert label._style == scrolling["style"]
    bounce = scrolling["style"] in ("bounce", "bounce-ease")
    assert label._separator_str == ("" if bounce else scrolling["separator"])
    assert label._label_padding_chars == ""
    assert label._fade_width == (scrolling["fade_width"] if scrolling["edge_fade"] else 0)
    assert (label._fade_effect is not None) is scrolling["edge_fade"]


def test_owner_fixture_builds_the_labelled_visualizer(make: Make) -> None:
    widget, backend, capture = make(owner_options("audio_visualizer"), media(session(title="Song", artist="Artist")))
    assert widget._label is not None and widget._label.text() == "Artist - Song"
    assert (widget._canvas.width(), widget._canvas.height()) == (140, 18)
    assert widget._canvas.mirror and widget._canvas.stereo
    assert (widget._canvas.edge_fade_left, widget._canvas.edge_fade_right) == (4, 4)
    effect = widget._canvas.graphicsEffect()
    assert isinstance(effect, QGraphicsOpacityEffect) and effect.opacity() == pytest.approx(0.35)
    assert cast(_MarqueeLabel, widget._label)._update_interval == 50
    assert widget._label.maximumWidth() == widget._label.fontMetrics().averageCharWidth() * 22
    widget._token.attach()
    assert capture.readers == [(60, frozenset({"left", "right"}))]
    backend.publish(MediaState(ready=True))
    assert widget._label.isHidden()
