import hashlib
import os
import re
import subprocess
import sys
import threading
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from PyQt6 import sip
from PyQt6.QtCore import Q_ARG, QCoreApplication, QMetaObject, QtMsgType, QUrl, qInstallMessageHandler
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtQml import QQmlComponent, QQmlEngine
from PyQt6.QtQuick import QQuickItem

from core.app import log as app_log
from core.qml_types import register_qml_types
from core.services.media.model import Artwork
from core.services.media_v2.equalizer import EqualizerApoWriter
from core.services.media_v2.lyrics import LyricsService
from core.services.media_v2.popup_shell import MediaPopupShell
from core.widget_files import BUILTIN_WIDGETS_DIR
from settings import QML_IMPORT_PATH
from tests.services.media_v2.test_lyrics_rows import Owner
from tests.services.media_v2.test_media_v2_widget import media, open_popup, popup_item, popup_items, publish, session
from tests.services.test_audio_visualizer import FakeCaptureService
from tests.support.bar import make_bar
from tests.support.qt import wait

__all__ = ["media"]


def _is_ignored(message: str | None, *, offscreen: bool = False) -> bool:
    if not message:
        return True
    if message.startswith(getattr(app_log, "_QT_SUPPRESSED_PREFIXES")):
        return True
    if offscreen and message == "This plugin does not support setting window opacity":
        return True
    return "QFontDatabase: Cannot find font directory" in message


def test_builtin_qml_loads_without_warnings_on_any_thread(qapp: QGuiApplication, media: Any, monkeypatch: Any) -> None:
    from core.services.audio_visualizer import levels as levels_module

    fake = FakeCaptureService()

    class Capture:
        @staticmethod
        def instance(source: str = "auto") -> FakeCaptureService:
            return fake

    monkeypatch.setattr(levels_module, "AudioVisualizerCaptureService", Capture)

    recorded: list[tuple[str, QtMsgType, str]] = []
    previous = qInstallMessageHandler(
        lambda msg_type, _ctx, message: recorded.append((threading.current_thread().name, msg_type, message or ""))
    )
    try:
        register_qml_types()
        engine = QQmlEngine()
        engine.addImportPath(QML_IMPORT_PATH)

        for mode in (QQmlComponent.CompilationMode.PreferSynchronous, QQmlComponent.CompilationMode.Asynchronous):
            for name in ("MediaV2", "AudioVisualizer"):
                bar = make_bar(engine)
                url = QUrl.fromLocalFile(str(BUILTIN_WIDGETS_DIR / name / f"{name}.qml"))
                component = QQmlComponent(engine, url, mode)
                if mode == QQmlComponent.CompilationMode.Asynchronous:
                    deadline = 0
                    while component.isLoading() and deadline < 50:
                        wait(20)
                        deadline += 1
                assert not component.isError(), [error.toString() for error in component.errors()]
                widget = component.createWithInitialProperties({"bar": bar})
                assert isinstance(widget, QQuickItem), [error.toString() for error in component.errors()]
                bar.setParent(widget)
                wait(20)
                if name == "MediaV2":
                    publish(media, session("one"))
                    window = open_popup(widget)
                    assert window.isVisible()
                    window.hide()
                sip.delete(widget)
                wait(20)
            QCoreApplication.sendPostedEvents()
    finally:
        qInstallMessageHandler(previous)

    offscreen = qapp.platformName() == "offscreen"
    relevant = [
        (thread, msg_type, msg)
        for thread, msg_type, msg in recorded
        if not _is_ignored(msg, offscreen=offscreen)
        and msg_type in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg)
    ]
    assert not relevant


def test_hot_reload_destroys_media_v2_cleanly_across_recreations(
    qapp: QGuiApplication, media: Any, monkeypatch: Any
) -> None:
    from core.services.audio_visualizer import levels as levels_module
    from core.services.media_v2.lyrics import panel as lyrics_panel_module

    fake = FakeCaptureService()

    class Capture:
        @staticmethod
        def instance(source: str = "auto") -> FakeCaptureService:
            return fake

    owner = Owner()
    monkeypatch.setattr(levels_module, "AudioVisualizerCaptureService", Capture)
    monkeypatch.setattr(lyrics_panel_module.LyricsService, "shared", staticmethod(lambda: owner))
    monkeypatch.setattr(LyricsService, "_shared", owner)

    register_qml_types()
    engine = QQmlEngine()
    engine.addImportPath(QML_IMPORT_PATH)
    url = QUrl.fromLocalFile(str(BUILTIN_WIDGETS_DIR / "MediaV2" / "MediaV2.qml"))
    cover = Path("src/assets/images/cover.png").read_bytes()
    digest = hashlib.sha256(cover).hexdigest()
    track = session("one")
    track = replace(track, metadata=replace(track.metadata, artwork=Artwork(cover, "image/png", digest)))
    publish(media, track)

    try:
        for _ in range(2):
            bar = make_bar(engine)
            component = QQmlComponent(engine, url)
            widget = component.createWithInitialProperties({"bar": bar})
            assert isinstance(widget, QQuickItem), [error.toString() for error in component.errors()]
            bar.setParent(widget)
            settings = widget.property("settings")
            settings.setProperty("audioMeters", True)
            settings.property("disc").setProperty("visualizer", True)

            window = open_popup(widget)
            surf = popup_item(widget, "mediaV2Surface")
            for _step in range(40):
                if str(surf.property("current")).startswith("image://media-art/"):
                    break
                wait(25)
            assert str(surf.property("current")).startswith("image://media-art/")
            section = popup_item(widget, "mediaV2EqualizerArea").property("item")
            assert isinstance(section, QQuickItem)
            QMetaObject.invokeMethod(section, "select", Q_ARG(int, 1))
            wait(50)
            attaches = sum(1 for call in fake.calls if call[0] == "attach")
            detaches = sum(1 for call in fake.calls if call[0] == "detach")
            assert attaches > detaches
            QMetaObject.invokeMethod(section, "select", Q_ARG(int, 2))
            wait(50)
            assert owner.watched

            shell = window.findChild(MediaPopupShell)
            assert shell is not None
            attaches = sum(1 for call in fake.calls if call[0] == "attach")
            detaches = sum(1 for call in fake.calls if call[0] == "detach")
            assert attaches > detaches

            window.hide()
            sip.delete(widget)
            wait(50)
            QCoreApplication.sendPostedEvents()

            assert sip.isdeleted(window)
            assert not owner.watched
            attaches = sum(1 for call in fake.calls if call[0] == "attach")
            detaches = sum(1 for call in fake.calls if call[0] == "detach")
            assert attaches == detaches
            writer = getattr(EqualizerApoWriter, "_shared")
            assert writer is None or all(target.draft_owner is None for target in getattr(writer, "_targets").values())
    finally:
        EqualizerApoWriter.close_shared()


def test_shaders_compiled_and_wired(qapp: QGuiApplication, media: Any) -> None:
    from build_shaders import SHADERS_DIR
    from build_shaders import check as check_shaders

    compiled = check_shaders(SHADERS_DIR)
    assert len(compiled) == 4
    assert all(path.suffix == ".qsb" and path.stat().st_size > 0 for path in compiled)

    media_qml = list((BUILTIN_WIDGETS_DIR / "MediaV2").glob("*.qml"))
    assert all(not re.search(r"\bCanvas\b|useShaders", path.read_text(encoding="utf-8")) for path in media_qml)

    register_qml_types()
    engine = QQmlEngine()
    engine.addImportPath(QML_IMPORT_PATH)
    bar = make_bar(engine)
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(BUILTIN_WIDGETS_DIR / "MediaV2" / "MediaV2.qml")))
    widget = component.createWithInitialProperties({"bar": bar})
    assert isinstance(widget, QQuickItem), [error.toString() for error in component.errors()]
    bar.setParent(widget)
    try:
        window = open_popup(widget)
        by_name = {item.objectName(): item for item in popup_items(widget) if item.objectName()}
        progress = popup_item(widget, "mediaV2Progress")
        assert progress.property("useShaders") is None

        def _shader_text(item: QQuickItem) -> str:
            val = item.property("fragmentShader")
            if val is None:
                return ""
            return val.toString() if hasattr(val, "toString") else str(val)

        seek_shader = by_name["mediaV2SeekShader"]
        assert "seek_wave.frag.qsb" in _shader_text(seek_shader)

        border_ring = by_name["mediaV2BorderRing"]
        assert "border_ring.frag.qsb" in _shader_text(border_ring)
        border = border_ring.parentItem()
        assert border is not None and border.property("useShaders") is None

        disc_effects = by_name["mediaV2DiscEffects"]
        disc = disc_effects.parentItem()
        assert disc is not None and disc.property("useShaders") is None
        assert any("disc_effects.frag.qsb" in _shader_text(child) for child in disc_effects.childItems())

        effects = by_name["mediaV2EqualizerEffects"]
        assert effects.property("useShaders") is None
        eq_page = effects.property("equalizerPage")
        assert isinstance(eq_page, QQuickItem)
        QMetaObject.invokeMethod(eq_page, "trigger")
        wait(25)
        eq_shaders = [item for item in popup_items(widget) if "eq_effects.frag.qsb" in _shader_text(item)]
        assert eq_shaders
        assert isinstance(by_name["mediaV2EqCurve"], QQuickItem)
        window.hide()
    finally:
        sip.delete(widget)
        QCoreApplication.sendPostedEvents()


@pytest.mark.skipif(os.environ.get("YASB_GPU_SMOKE") != "1", reason="set YASB_GPU_SMOKE=1 for D3D11 shader smoke")
def test_shaders_render_on_d3d11_without_warnings(tmp_path: Path) -> None:
    script = tmp_path / "gpu_smoke.py"
    script.write_text(
        """
import sys
from pathlib import Path
from PyQt6.QtCore import Q_ARG, QCoreApplication, QMetaObject, QtMsgType, QUrl, qInstallMessageHandler
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtQml import QQmlComponent, QQmlEngine
from PyQt6.QtQuick import QQuickItem, QQuickWindow, QSGRendererInterface

import env

env.set_defaults()
app = QGuiApplication([sys.argv[0], "-style", "FluentWinUI3"])

from core.qml_types import register_qml_types
from core.services.audio_visualizer import levels as levels_module
from core.services.media import media as media_module
from core.services.media.media import MediaService
from core.services.volume import output as output_module
from core.widget_files import BUILTIN_WIDGETS_DIR
from settings import QML_IMPORT_PATH
from tests.services.media_v2 import test_media_v2_widget as t
from tests.services.test_audio_visualizer import FakeCaptureService
from tests.support.audio import FakeAudioService
from tests.support.bar import make_bar
from tests.support.qt import wait

import pytest

fake_capture = FakeCaptureService()
mp = pytest.MonkeyPatch()
mp.setattr(MediaService, "_run", t.no_thread)
mp.setattr(MediaService, "_instance", None)
mp.setattr(media_module, "get_process_name_for_aumid", t.no_process)
mp.setattr(output_module, "AudioOutputService", FakeAudioService)
mp.setattr(levels_module, "AudioVisualizerCaptureService", type("Cap", (), {"instance": staticmethod(lambda source="auto": fake_capture)}))

recorded: list[tuple[QtMsgType, str]] = []
previous = qInstallMessageHandler(lambda msg_type, _ctx, msg: recorded.append((msg_type, msg or "")))
media = MediaService.instance()
register_qml_types()
engine = QQmlEngine()
engine.addImportPath(QML_IMPORT_PATH)
bar = make_bar(engine)
comp = QQmlComponent(engine, QUrl.fromLocalFile(str(BUILTIN_WIDGETS_DIR / "MediaV2" / "MediaV2.qml")))
widget = comp.createWithInitialProperties({"bar": bar})
assert isinstance(widget, QQuickItem), [e.toString() for e in comp.errors()]
bar.setParent(widget)
try:
    t.publish(media, t.session("one"))
    settings = widget.property("settings")
    settings.property("border").setProperty("animated", True)
    window = t.open_popup(widget)
    renderer = window.rendererInterface()
    assert renderer is not None
    assert renderer.graphicsApi() == QSGRendererInterface.GraphicsApi.Direct3D11Rhi
    by_name = {item.objectName(): item for item in t.popup_items(widget) if item.objectName()}
    for name in ("mediaV2SeekShader", "mediaV2BorderRing", "mediaV2DiscEffects", "mediaV2EqCurve"):
        assert name in by_name
    effects = by_name["mediaV2EqualizerEffects"]
    eq_page = effects.property("equalizerPage")
    assert isinstance(eq_page, QQuickItem)
    QMetaObject.invokeMethod(eq_page, "trigger")
    wait(150)
    image = window.grabWindow()
    assert not image.isNull() and image.width() > 0 and image.height() > 0
    window.hide()
finally:
    qInstallMessageHandler(previous)
    t.sip.delete(widget)
    QCoreApplication.sendPostedEvents()

warnings = [
    m
    for msg_type, m in recorded
    if m and msg_type in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg)
]
assert not warnings, warnings
""",
        encoding="utf-8",
    )
    child_env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("QT_QPA_PLATFORM", "QT_QUICK_BACKEND", "QT_QUICK_CONTROLS_STYLE")
    }
    child_env["PYTHONPATH"] = f"{Path('src').resolve()}{os.pathsep}{Path('.').resolve()}"
    result = subprocess.run(
        [sys.executable, str(script)],
        env=child_env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr or result.stdout


def test_v3_native_static_hygiene_guards() -> None:
    media_qml_dir = BUILTIN_WIDGETS_DIR / "MediaV2"
    core_root = BUILTIN_WIDGETS_DIR.parents[2]
    media_py_dir = core_root / "services" / "media_v2"
    importer_dir = media_py_dir / "importer"

    for path in media_qml_dir.glob("*.qml"):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"\bCanvas\b|useShaders", text), path.name
        assert '"#' not in text, path.name

    for path in (*media_qml_dir.glob("*.qml"), *media_qml_dir.glob("*.js")):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"\b(pyRound|fontFamilySet|resolveFontFamily)\b|Qt\.fontFamilies", text), path.name

    for path in media_py_dir.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "QQuickPaintedItem" not in text, path
        assert not re.search(r"^\s*(?:from|import)\s+PIL\b", text, re.MULTILINE), path

    for path in core_root.rglob("*.py"):
        if path.is_relative_to(importer_dir):
            continue
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"\b(schema_v2|visualizer_schema_v2)\b", text), path


def test_equalizer_preset_motion_matches_serpantinum() -> None:
    widget = Path(__file__).parents[3] / "src" / "core" / "qml" / "Yasb" / "Widgets" / "MediaV2"
    sources = "\n".join(path.read_text(encoding="utf-8") for path in widget.glob("*.qml"))
    easing = (widget / "easing.js").read_text(encoding="utf-8")
    shader = (widget / "shaders" / "eq_effects.frag").read_text(encoding="utf-8")
    for name in ("motionStyle", "motionStaggerMs", "motionEasing", "effectSpeed", "travelShares"):
        assert name not in sources
    for name in ("ripple", "center_pulse", "scan", "spring", "cascade", "travelDelay"):
        assert name not in easing and name not in sources
    assert shader.count("mode ==") == 2 and "property int motionDurationMs: 400" in sources


def test_public_settings_stay_small_and_use_yasb_names() -> None:
    source = (
        Path(__file__).parents[3] / "src" / "core" / "qml" / "Yasb" / "Widgets" / "MediaV2" / "MediaV2.qml"
    ).read_text(encoding="utf-8")
    public = source[
        source.index("    component EqualizerSettings: QtObject {") : source.index("    component Style: QtObject {")
    ]
    names = re.findall(r"^\s+property \w+ (\w+)", public, re.MULTILINE)
    assert len(names) <= 95
    for old in ("sectionColors", "popupRoundCornersType", "layout", "artworkSize", "textWidth", "scrollingLabel"):
        assert old not in names and f" {old}:" not in public
    assert "component Settings: QtObject {" in public
