from pathlib import Path
from typing import Any

import pytest
import yaml
from PyQt6 import sip
from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QColor, QGuiApplication
from PyQt6.QtQml import QQmlComponent, QQmlEngine, QQmlError

from core.qml_types import register_qml_types
from core.services.media.media import MediaService
from core.services.media_v2 import importer
from settings import QML_IMPORT_PATH
from tests.services.media_v2.test_media_v2_widget import media as media_fixture
from tests.support.bar import make_bar

media = media_fixture

FIXTURE = Path(__file__).with_name("fixtures") / "sample_media_widgets.yaml"
STYLES = """
:root { --text: #cdd6f4; }
/* a user's rules */
.media-v2-widget, .media-v2-popup { font-family: "Cascadia Mono", "Consolas"; }
.media-v2-widget .widget-container { background-color: transparent; }
.media-v2-widget .media-title { color: var(--text); font-weight: 900; }
.media-v2-widget .media-controls .btn:hover { color: #89b4fa; background: #45475a; }
.media-player-menu { background: #181825; border: 1px solid #585b70; }
.media-v2-popup .media-lyrics-view { color: #cdd6f4; selection-background-color: rgba(203, 166, 247, 200); qproperty-currentColor: #f5c2e7; }
.audio-visualizer-widget .audio-visualizer-canvas { -qproperty-fillbrush: linear-gradient(to top, #74c7ec, #cba6f7); }
.audio-visualizer-widget .media-label { color: #cdd6f4; background: transparent; font-size: 13px; }
"""


@pytest.fixture
def config_dir(tmp_path: Path) -> Path:
    widgets = yaml.safe_load(FIXTURE.read_text(encoding="utf-8"))
    config = {"bars": {"status-bar": {"widgets": {"left": ["media_v2", "audio_visualizer"]}}}, "widgets": widgets}
    (tmp_path / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    (tmp_path / "styles.css").write_text(STYLES, encoding="utf-8")
    return tmp_path


def load(path: Path) -> tuple[Any, list[str]]:
    register_qml_types()
    engine = QQmlEngine()
    engine.addImportPath(QML_IMPORT_PATH)
    warnings: list[str] = []

    def on_warnings(errors: list[QQmlError]) -> None:
        warnings.extend(error.toString() for error in errors)

    engine.warnings.connect(on_warnings)
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(path)))
    bar = make_bar(engine)
    widget = component.createWithInitialProperties({"bar": bar})
    assert widget is not None, [error.toString() for error in component.errors()]
    bar.setParent(widget)
    setattr(widget, "owned_engine", engine)
    return widget, warnings


def test_sample_widgets_import_with_effective_values_and_styles(
    config_dir: Path, qapp: QGuiApplication, media: MediaService
) -> None:
    files, report = importer.convert(config_dir)
    assert set(files) == {"MediaV2", "AudioVisualizer"}
    assert "  placed in v2 status-bar.left: media_v2; add MediaV2 to that slot in config.yaml" in report
    written = importer.write(files, config_dir / "widgets")
    paths = {path.stem: path for path in written}
    widget, widget_warnings = load(paths["MediaV2"])
    assert not widget_warnings
    settings = widget.property("settings")
    assert settings.property("barStyle") == "minimal"
    assert settings.property("popupOffsetX") == 8
    assert settings.property("seekSmoothingMs") == 2000
    assert settings.property("popupScroll") == "both"
    assert settings.property("fontFamily") == "Cascadia Mono"
    assert settings.property("textColor") == QColor("#cdd6f4")
    assert settings.property("backgroundColor").alpha() == 0
    equalizer = settings.property("equalizer")
    assert equalizer.property("apoProcessor") == "native"
    assert equalizer.property("apoNativeSha256").startswith("01234567")
    assert equalizer.property("backend") == "equalizer_apo"
    lyrics = settings.property("lyrics")
    assert lyrics.property("wordHighlight") == "sweep" and lyrics.property("glowTarget") == "sung"
    assert lyrics.property("activeColor") == QColor(203, 166, 247, 200)
    assert lyrics.property("providers").toVariant() == ["lrclib", "netease", "better_lyrics"]
    assert widget.property("style").property("sectionColors").property("lyricsActive") == QColor(203, 166, 247, 200)
    assert any("now follow the theme" in line for line in report)
    assert settings.property("disc").property("glowStrength") == 3
    visualizer, visualizer_warnings = load(paths["AudioVisualizer"])
    assert not visualizer_warnings
    vsettings = visualizer.property("settings")
    assert vsettings.property("graphHeight") == 18 and vsettings.property("visualizerOpacity") == pytest.approx(0.35)
    assert vsettings.property("fill").startswith("linear-gradient")
    assert vsettings.property("labelFont").pixelSize() == 13
    assert vsettings.property("scrollingLabel").property("speed") == 20
    sip.delete(widget)
    sip.delete(visualizer)


def test_legacy_v2_options_are_migrated(tmp_path: Path) -> None:
    rows, groups, notes = importer.media_v2_settings(
        {
            "bar_scrolling": {"speed": 12},
            "popup": {
                "scrolling": {"speed": 9},
                "lyrics": {"center_ratio": 0.3, "sweep_fps": 60},
                "disc": {"framerate": 30},
                "border": {"framerate": 45},
            },
        },
        None,
    )
    assert dict(rows)["scrollSpeed"] == 12
    assert "popupScrollSpeed" not in dict(rows) and "centerPosition" not in dict(groups["lyrics"])
    assert "sweepFps" not in dict(groups["lyrics"])
    assert "framerate" not in dict(groups["disc"])
    assert "framerate" not in dict(groups["border"])
    assert any(
        "popup.lyrics.sweep_fps" in n and "popup.disc.framerate" in n and "popup.border.framerate" in n for n in notes
    )


def test_colour_parsing_handles_qss_forms() -> None:
    assert importer.color("rgba(255,255,255,26)") == "#1affffff"
    assert importer.color("rgba(0, 0, 0, 0.5)") == "#80000000"
    assert importer.color("#cba6f7") == "#ffcba6f7"
    assert importer.color("transparent") == "#00000000"
    assert importer.border_color("1px solid #585b70") == "#ff585b70"


def test_importer_maps_lyrics_font_qproperty_and_visualizer_label_selectors() -> None:
    sheet = importer.StyleSheet(
        """
        .media-v2-popup .media-lyrics-view {
            font-family: "Inter", sans-serif;
            font-size: 20px;
            -qproperty-beforeColor: #a6adc8;
        }
        .audio-visualizer-widget .audio-label {
            color: #f5c2e7;
            background: #181825;
            font-family: "JetBrains Mono";
            font-size: 14px;
        }
        """
    )
    _, groups, _ = importer.media_v2_settings({"use_default_styles": False}, sheet)
    lyrics = dict(groups["lyrics"])
    assert lyrics["fontFamily"] == "Inter"
    assert lyrics["fontSize"] == 20
    assert "sectionColors" not in groups

    _, explicit_groups, _ = importer.media_v2_settings(
        {"use_default_styles": False, "popup": {"lyrics": {"font_family": "Consolas", "font_size": 15}}}, sheet
    )
    explicit_lyrics = dict(explicit_groups["lyrics"])
    assert explicit_lyrics["fontFamily"] == "Consolas"
    assert explicit_lyrics["fontSize"] == 15

    vrows, _, _ = importer.visualizer_settings({}, sheet)
    vmap = dict(vrows)
    assert vmap["labelColor"] == "#fff5c2e7"
    assert vmap["labelBackground"] == "#ff181825"
    assert vmap["labelFont.family"] == "JetBrains Mono"
    assert vmap["labelFont.pixelSize"] == 14


def test_importer_prefers_bar_placed_widget_over_unused_duplicate(tmp_path: Path) -> None:
    config = {
        "bars": {"status-bar": {"widgets": {"left": ["media_v2_bar"]}}},
        "widgets": {
            "media_v2_unused": {"type": "yasb.media_v2.MediaWidgetV2", "options": {"scale": 1}},
            "media_v2_bar": {"type": "yasb.media_v2.MediaWidgetV2", "options": {"scale": 2}},
        },
    }
    (tmp_path / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    files, report = importer.convert(tmp_path)
    assert "scale: 2" in files["MediaV2"]
    assert any("media_v2_unused" in line and "skipped" in line for line in report)


def test_preset_motion_extras_fold_into_lightning() -> None:
    _, groups, notes = importer.media_v2_settings(
        {
            "popup": {
                "equalizer": {
                    "preset_effect": "ripple",
                    "effect_speed": 1.5,
                    "preset_motion": {"style": "cascade", "duration_ms": 420, "stagger_ms": 20, "easing": "out_back"},
                }
            }
        },
        None,
    )
    equalizer = dict(groups["equalizer"])
    assert equalizer["presetEffect"] == "lightning" and equalizer["motionDurationMs"] == 420
    assert not {"effectSpeed", "motionStyle", "motionStaggerMs", "motionEasing"} & set(equalizer)
    assert any("presets now glide together with the lightning effect" in note for note in notes)


def test_yasb_2_options_fold_into_the_yasb_3_settings() -> None:
    rows, groups, notes = importer.media_v2_settings(
        {
            "layout": "minimal",
            "artwork_shape": "circle",
            "controls_shape": "square",
            "popup": {
                "round_corners": True,
                "round_corners_type": "small",
                "scroll_title": False,
                "scroll_artist": False,
                "equalizer": {"backend": "equalizer_apo", "apo": {"enabled": False}},
                "lyrics": {"provider_order": ["netease", "musixmatch", "lrclib"], "musixmatch_enabled": False},
            },
        },
        None,
    )
    top = dict(rows)
    assert top["barStyle"] == "minimal" and top["shape"] == "circle"
    assert top["popupCorners"] == "small" and top["popupScroll"] == "none"
    assert "layout" not in top and "controlsShape" not in top and "popupRoundCorners" not in top
    assert dict(groups["equalizer"])["backend"] == "visual" and "apoEnabled" not in dict(groups["equalizer"])
    assert dict(groups["lyrics"])["providers"] == ["netease", "lrclib"]
    assert set(groups) == {"equalizer", "disc", "background", "border", "lyrics"}
    assert any("buttons now take the album art's shape" in note for note in notes)
    assert any("only draws the bands" in note for note in notes)


def test_import_compact_and_css_alpha_in_loaded_widgets(
    config_dir: Path, qapp: QGuiApplication, media: MediaService
) -> None:
    config = config_dir / "config.yaml"
    config.write_text(config.read_text("utf-8").replace("compact: false", "compact: true"), encoding="utf-8")
    (config_dir / "palette.css").write_text('@import "styles.css"; :root { --tone: #cba6f733; }')
    (config_dir / "styles.css").write_text("""
        @import url("palette.css");
        .media-v2-widget .media-title { color: var(--tone); }
        @import "missing.css";
        .audio-visualizer-widget .media-label { color: #cba6f733; }
    """)
    files, report = importer.convert(config_dir)
    paths = importer.write(files, config_dir / "widgets")
    for path in paths:
        widget, warnings = load(path)
        try:
            assert not warnings
            name = "textColor" if path.stem == "MediaV2" else "labelColor"
            assert widget.property("settings").property(name) == QColor(203, 166, 247, 51)
            if path.stem == "MediaV2":
                assert widget.property("compactTarget") is True
        finally:
            sip.delete(widget)
    assert any("missing.css" in line for line in report)
    assert importer.color("#33cba6f7") == "#33cba6f7"


@pytest.mark.parametrize("failure", ["invalid", "replace", "success"])
def test_import_preserves_last_working_widget_and_backup(
    config_dir: Path, qapp: QGuiApplication, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    files, _ = importer.convert(config_dir)
    output = config_dir / "widgets"
    folder = output / "MediaV2"
    folder.mkdir(parents=True)
    target = folder / "MediaV2.qml"
    backup = folder / "MediaV2.qml.bak"
    manifest = folder / "manifest.json"
    target.write_bytes(b"original")
    backup.write_bytes(b"earlier backup")
    manifest.write_bytes(b"{}")
    if failure == "invalid":
        files["AudioVisualizer"] = "not valid QML"
    if failure == "replace":
        replace = Path.replace

        def denied(self: Path, destination: Path) -> Path:
            if destination == target:
                raise PermissionError("injected")
            return replace(self, destination)

        monkeypatch.setattr(Path, "replace", denied)
    if failure == "success":
        importer.write(files, output)
        assert target.read_text("utf-8") == files["MediaV2"]
        assert backup.read_bytes() == b"original"
        assert manifest.read_bytes() != b"{}"
    else:
        with pytest.raises((ValueError, PermissionError)):
            importer.write(files, output)
        assert target.read_bytes() == b"original" and backup.read_bytes() == b"earlier backup"
        assert manifest.read_bytes() == b"{}"


@pytest.mark.parametrize("bad", ["rgba(1,2)", "rgb(foo,0,1)", "rgba(3,4,5,bad)", "rgb(1e999,1,1)"])
def test_bad_css_color_does_not_abort_import(bad: str) -> None:
    assert importer.color(bad) is None
