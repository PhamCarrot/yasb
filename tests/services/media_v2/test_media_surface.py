# pyright: reportPrivateUsage=false

import time
from typing import Any, cast

import pytest
from PyQt6 import sip
from PyQt6.QtCore import QBuffer, QByteArray, QCoreApplication, QEvent, QIODevice, QUrl
from PyQt6.QtGui import QColor, QGuiApplication, QImage
from PyQt6.QtQml import QQmlComponent, QQmlEngine
from PyQt6.QtQuick import QQuickItem

from core.qml_types import register_qml_types
from core.services.audio_visualizer import levels as levels_module
from core.services.media.art import MEDIA_ART_PROVIDER, MediaArtProvider, keep_art
from core.services.media_v2 import surface
from core.services.media_v2.surface import (
    DEFAULT_PALETTE,
    MediaBackground,
    adaptive_palette,
    artwork_palette,
    contrast_ratio,
)
from core.widget_files import BUILTIN_WIDGETS_DIR
from settings import QML_IMPORT_PATH
from tests.services.test_audio_visualizer import FakeCaptureService
from tests.support.qt import wait


def png(color: str) -> bytes:
    image = QImage(64, 64, QImage.Format.Format_RGBA8888)
    image.fill(QColor(color))
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data.data())


def settle(qapp: QGuiApplication, done: Any, timeout: float = 5) -> None:
    end = time.monotonic() + timeout
    while not done():
        assert time.monotonic() < end
        qapp.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        time.sleep(0.005)


def test_palette_reads_the_dominant_artwork_colours() -> None:
    assert artwork_palette(QImage()) == DEFAULT_PALETTE
    image = QImage(32, 32, QImage.Format.Format_RGBA8888)
    image.fill(QColor("#ff0000"))
    assert artwork_palette(image) == ["#f80808"] * 3


def test_background_loads_only_while_active_and_coalesces_to_the_latest(
    qapp: QGuiApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = {"red": png("#ff0000"), "blue": png("#0000ff")}

    def art_bytes(key: str) -> bytes:
        return store.get(key, b"")

    monkeypatch.setattr(surface, "art_bytes", art_bytes)
    background = MediaBackground()
    background.setProperty("artwork", "red")
    assert background.property("source") == "" and not background._loading
    background.setProperty("active", True)
    assert background._loading
    background.setProperty("artwork", "blue")
    settle(qapp, lambda: background.property("ready") and not background._loading)
    assert background.property("source") == "image://media-art/blue"
    assert background.property("palette") == ["#0808f8"] * 3
    background.setProperty("artwork", "")
    assert background.property("source") == "" and background.property("palette") == DEFAULT_PALETTE


def test_colour_mode_never_loads(monkeypatch: pytest.MonkeyPatch) -> None:
    def art_bytes(key: str) -> bytes:
        return png("#ff0000")

    monkeypatch.setattr(surface, "art_bytes", art_bytes)
    background = MediaBackground()
    background.setProperty("mode", "color")
    background.setProperty("active", True)
    background.setProperty("artwork", "red")
    assert not background._loading and background.property("source") == ""


class StereoFakeCapture(FakeCaptureService):
    def magnitudes(self, channel: str) -> list[float]:
        if not self.is_active:
            return [0.0] * 384
        return [0.25 if channel == "left" else 0.0] * 384


def test_js_rhythm_reactive_and_meter_levels(qapp: QGuiApplication) -> None:
    engine = QQmlEngine()
    qml_url = QUrl.fromLocalFile(str(BUILTIN_WIDGETS_DIR / "MediaV2" / "LogicHarness.qml"))
    comp = QQmlComponent(engine)
    comp.setData(
        b"""
        import QtQuick
        import "mediav2.js" as MediaV2Logic
        Item {
            function rhythm(b, k, s, sz) { return MediaV2Logic.rhythmTargets(b, k, s, sz) }
            function reactive(src, n) { return MediaV2Logic.reactiveLevels(src, n) }
            function meters(s, m, sw, b, p) { return MediaV2Logic.meterLevels(s, m, sw, b, p) }
        }
        """,
        qml_url,
    )
    root = comp.create()
    assert isinstance(root, QQuickItem), [e.toString() for e in comp.errors()]
    item: Any = root
    try:
        r0: dict[str, Any] = item.rhythm(0, 0, 1, 224).toVariant()
        assert (r0["scale"], r0["bounce"], r0["tilt"]) == (1.0, 0.0, 0.0)
        r1: dict[str, Any] = item.rhythm(0.5, 0.5, 2.0, 224).toVariant()
        assert r1["scale"] == pytest.approx(1 + 2 * (0.5 * 0.025 + 0.5 * 0.045))
        assert r1["bounce"] == pytest.approx(-2 * 0.5 * 224 * 0.012)
        assert r1["tilt"] == pytest.approx(0.75)

        zero: dict[str, Any] = item.reactive([0.0] * 24, 60).toVariant()
        assert zero["levels"] == [0.0] * 60 and zero["bass"] == 0 and zero["kick"] == 0
        full: dict[str, Any] = item.reactive([1.0] * 24, 60).toVariant()
        assert len(full["levels"]) == 60
        assert full["bass"] == pytest.approx(1.0)
        assert full["kick"] == pytest.approx(1.0)

        m_left: list[float] = item.meters([0.25] * 16 + [0.0] * 16, False, False, 0.0, [0.0, 0.0]).toVariant()
        assert m_left[0] == pytest.approx(0.8) and m_left[1] == 0.0
        m_swap: list[float] = item.meters([0.25] * 16 + [0.0] * 16, False, True, 0.0, [0.0, 0.0]).toVariant()
        assert m_swap == [0.0, pytest.approx(0.8)]
        m_mono: list[float] = item.meters([0.25] * 16 + [0.0] * 16, True, False, 0.5, [0.0, 0.0]).toVariant()
        assert m_mono[0] == pytest.approx(0.4) and m_mono[1] == pytest.approx(0.4)
        m_bal: list[float] = item.meters([0.25] * 16 + [0.0] * 16, False, False, 0.5, [0.0, 0.0]).toVariant()
        assert m_bal == [pytest.approx(0.4), 0.0]
        m_decay: list[float] = item.meters([0.0] * 32, False, False, 0.0, [1.0, 0.5]).toVariant()
        assert m_decay == [pytest.approx(0.86), pytest.approx(0.43)]
    finally:
        sip.delete(root)
        sip.delete(engine)


def test_disc_art_motion_and_audio_levels_lease(qapp: QGuiApplication, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeCaptureService()

    class Capture:
        @staticmethod
        def instance(source: str = "auto") -> FakeCaptureService:
            return fake

    monkeypatch.setattr(levels_module, "AudioVisualizerCaptureService", Capture)
    register_qml_types()
    engine = QQmlEngine()
    engine.addImportPath(QML_IMPORT_PATH)
    qml_url = QUrl.fromLocalFile(str(BUILTIN_WIDGETS_DIR / "MediaV2" / "DiscHarness.qml"))
    comp = QQmlComponent(engine)
    comp.setData(
        b"""
        import QtQuick
        Item {
            width: 240; height: 240
            property alias disc: discArt
            property alias opts: discOpts
            QtObject {
                id: discOpts
                property bool spin: true
                property bool visualizer: true
                property bool rhythm: true
                property real rhythmStrength: 1.0
                property bool glow: false
                property string visualizerColor: "accent"
                property int visualizerThickness: 4
                property string visualizerBlend: "screen"
            }
            DiscArt {
                id: discArt
                anchors.fill: parent
                options: discOpts
                live: true
                playing: false
            }
        }
        """,
        qml_url,
    )
    root = comp.create()
    assert isinstance(root, QQuickItem), [e.toString() for e in comp.errors()]
    try:
        disc = root.property("disc")
        assert isinstance(disc, QQuickItem)
        wait(40)
        assert sum(1 for c in fake.calls if c[0] == "attach") == 0

        disc.setProperty("playing", True)
        settle(qapp, lambda: sum(1 for c in fake.calls if c[0] == "attach") == 1)
        disc.setProperty("rhythmScale", 1.04)

        disc.setProperty("playing", False)
        settle(
            qapp,
            lambda: sum(1 for c in fake.calls if c[0] == "attach") == sum(1 for c in fake.calls if c[0] == "detach"),
        )
        assert disc.property("decaying") is True

        disc.setProperty("live", False)
        assert disc.property("rhythmScale") == pytest.approx(1.0)
        assert disc.property("decaying") is False
    finally:
        sip.delete(root)
        QCoreApplication.sendPostedEvents()
        wait(20)
        sip.delete(engine)


def test_audio_page_meters_loader_lease_and_balance(qapp: QGuiApplication, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = StereoFakeCapture()

    class Capture:
        @staticmethod
        def instance(source: str = "auto") -> StereoFakeCapture:
            return fake

    monkeypatch.setattr(levels_module, "AudioVisualizerCaptureService", Capture)
    register_qml_types()
    engine = QQmlEngine()
    engine.addImportPath(QML_IMPORT_PATH)
    qml_url = QUrl.fromLocalFile(str(BUILTIN_WIDGETS_DIR / "MediaV2" / "AudioHarness.qml"))
    comp = QQmlComponent(engine)
    comp.setData(
        b"""
        import QtQuick
        import Yasb
        Item {
            width: 340; height: 420
            property alias page: audioPage
            property alias opts: audioOpts
            MediaEqualizer { id: eq; backend: "visual" }
            QtObject {
                id: audioOpts
                property bool meters: true
                property string motion: "enhanced"
            }
            QtObject {
                id: audioColors
                property color audioCard: "#1e1e2e"
                property color audioCardHover: "#313244"
                property color audioCardPressed: "#45475a"
                property color audioText: "#cdd6f4"
                property color audioStatus: "#a6adc8"
                property color audioValue: "#cdd6f4"
                property color audioPercentage: "#a6adc8"
                property color balanceGroove: "#313244"
                property color balanceFill: "#cba6f7"
                property color balanceHandle: "#ffffff"
                property color balanceHandleDisabled: "#6c7086"
                property color switchOn: "#cba6f7"
                property color switchOff: "#45475a"
                property color tabsBackground: "#181825"
                property color tabSelected: "#313244"
                property color tabSelectedDisabled: "#1e1e2e"
                property color tabText: "#a6adc8"
                property color tabSelectedText: "#cdd6f4"
                property color tabDisabledText: "#6c7086"
                property color tabSelectedDisabledText: "#6c7086"
                property color tabFocus: "#cba6f7"
            }
            AudioPage {
                id: audioPage
                anchors.fill: parent
                eq: eq
                options: audioOpts
                colors: audioColors
                live: true
                active: true
                playing: true
                visible: true
            }
        }
        """,
        qml_url,
    )
    root = comp.create()
    assert isinstance(root, QQuickItem), [e.toString() for e in comp.errors()]
    try:
        page = root.property("page")
        opts = root.property("opts")
        assert isinstance(page, QQuickItem)
        settle(qapp, lambda: sum(1 for c in fake.calls if c[0] == "attach") == 1)
        fake.play(frames=3)
        levels_val: Any = page.property("levels")
        if hasattr(levels_val, "toVariant"):
            levels_val = levels_val.toVariant()
        levels = cast(list[float], levels_val)
        assert isinstance(levels, list) and len(levels) == 2 and levels[0] > 0

        opts.setProperty("meters", False)
        settle(
            qapp,
            lambda: sum(1 for c in fake.calls if c[0] == "attach") == sum(1 for c in fake.calls if c[0] == "detach"),
        )
        reset_levels = page.property("levels")
        if hasattr(reset_levels, "toVariant"):
            reset_levels = reset_levels.toVariant()
        assert reset_levels == [0, 0]
    finally:
        sip.delete(root)
        QCoreApplication.sendPostedEvents()
        wait(20)
        sip.delete(engine)


@pytest.mark.parametrize("background", ["#1e1e2e", "#eff1f5", "#000000", "#ffffff"])
@pytest.mark.parametrize(
    "palette",
    [
        ["#ff0000", "#00ff00", "#0000ff"],
        ["#111111", "#222222", "#333333"],
        ["#eeeeee", "#fafafa", "#d0d0d0"],
        ["#444466", "#555577", "#666688"],
    ],
)
def test_adaptive_palette_enforces_wcag_contrast(background: str, palette: list[str]) -> None:
    title, secondary, accent = adaptive_palette(palette, background)
    bg = QColor(background)
    assert contrast_ratio(QColor(title), bg) >= 7.0
    assert contrast_ratio(QColor(secondary), bg) >= 4.5
    assert contrast_ratio(QColor(accent), bg) >= 4.5


def test_colour_mode_extract_palette_skips_background_image(
    qapp: QGuiApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_art(_key: str) -> bytes:
        return png("#1020f0")

    monkeypatch.setattr(surface, "art_bytes", fake_art)
    background = MediaBackground()
    background.setProperty("mode", "color")
    background.setProperty("extractPalette", True)
    background.setProperty("backgroundColor", "#1e1e2e")
    background.setProperty("active", True)
    background.setProperty("artwork", "blue")
    settle(qapp, lambda: background.property("ready") and not background._loading)
    assert background.property("source") == ""
    assert background.property("palette") == ["#1828f8"] * 3
    assert contrast_ratio(QColor(background.property("adaptiveTitleColor")), QColor("#1e1e2e")) >= 7.0
    assert contrast_ratio(QColor(background.property("adaptiveAccentColor")), QColor("#1e1e2e")) >= 4.5


def test_image_mode_resolves_file_url_and_palette(qapp: QGuiApplication, tmp_path: Any) -> None:
    image_path = tmp_path / "bg.png"
    image_path.write_bytes(png("#20a040"))
    background = MediaBackground()
    background.setProperty("mode", "image")
    background.setProperty("image", str(image_path))
    background.setProperty("active", True)
    settle(qapp, lambda: background.property("ready") and not background._loading)
    assert background.property("source") == QUrl.fromLocalFile(str(image_path)).toString()
    assert background.property("palette") == ["#28a848"] * 3


def test_media_surface_qml_blur_mapping_and_identity_clear(qapp: QGuiApplication) -> None:
    register_qml_types()
    engine = QQmlEngine()
    engine.addImportPath(QML_IMPORT_PATH)
    engine.addImageProvider(MEDIA_ART_PROVIDER, MediaArtProvider())
    keep_art({"art1": png("#4060c0"), "art2": png("#c04060")})
    qml_url = QUrl.fromLocalFile(str(BUILTIN_WIDGETS_DIR / "MediaV2" / "SurfaceHarness.qml"))
    comp = QQmlComponent(engine)
    comp.setData(
        b"""
        import QtQuick
        Item {
            width: 300; height: 200
            property alias surface: surf
            property alias opts: bgOpts
            QtObject {
                id: bgOpts
                property string mode: "album_art"
                property string color: ""
                property string image: ""
                property int blurRadius: 18
                property bool ambientMotion: false
                property real ambientPausedOpacity: 0.01
                property real imageOpacity: 0.9
                property color overlayTop: "transparent"
                property color overlayMiddle: "transparent"
                property color overlayBottom: "transparent"
            }
            MediaSurface {
                id: surf
                anchors.fill: parent
                options: bgOpts
                artwork: "art1"
                identity: "id1"
                hasMedia: true
                live: true
            }
        }
        """,
        qml_url,
    )
    root = comp.create()
    assert isinstance(root, QQuickItem), [e.toString() for e in comp.errors()]
    try:
        surf = root.property("surface")
        opts = root.property("opts")
        assert isinstance(surf, QQuickItem)
        assert surf.property("blurAmount") == pytest.approx(1.0)
        opts.setProperty("blurRadius", 9)
        assert surf.property("blurAmount") == pytest.approx(0.5)
        opts.setProperty("blurRadius", 0)
        assert surf.property("blurAmount") == pytest.approx(0.0)
        settle(qapp, lambda: surf.property("current") == "image://media-art/art1")
        surf.setProperty("identity", "id2")
        assert surf.property("current") == ""
        assert surf.property("previous") == ""
    finally:
        keep_art({})
        sip.delete(root)
        sip.delete(engine)
