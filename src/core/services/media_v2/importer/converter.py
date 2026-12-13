import argparse
import json
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, cast

import yaml
from pydantic import BaseModel

from core.services.media_v2.importer.schema_v2 import MediaV2Config
from core.services.media_v2.importer.settings_v3 import media_v2_v3
from core.services.media_v2.importer.styles import (
    BORDER_STYLES,
    MEDIA_STYLES,
    SECTION_STYLES,
    SURFACE_STYLES,
    P,
    Rows,
    StyleSheet,
    color,
    first_family,
    pixels,
    qproperty_rows,
    read_styles,
    styled_rows,
)
from core.services.media_v2.importer.visualizer_schema_v2 import AudioVisualizerConfig

MEDIA_V2_TYPE = "yasb.media_v2.MediaWidgetV2"
VISUALIZER_TYPE = "yasb.audio_visualizer.AudioVisualizerWidget"
WIDGETS = {MEDIA_V2_TYPE: "MediaV2", VISUALIZER_TYPE: "AudioVisualizer"}


def literal(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, BaseModel):
        return json.dumps(value.model_dump(), ensure_ascii=False)
    return json.dumps(value, ensure_ascii=False)


def media_v2_settings(options: dict[str, Any], sheet: StyleSheet | None) -> tuple[Rows, dict[str, Rows], list[str]]:
    rows, groups, notes = _media_v2_rows(options, sheet)
    rows, groups, redesigned = media_v2_v3(rows, groups)
    return rows, groups, notes + redesigned


def _media_v2_rows(options: dict[str, Any], sheet: StyleSheet | None) -> tuple[Rows, dict[str, Rows], list[str]]:
    config = MediaV2Config.model_validate(options)
    popup = config.popup
    notes: list[str] = []
    rows: Rows = [
        ("hideEmpty", config.hide_empty),
        ("compact", config.compact),
        ("layout", config.layout),
        ("artworkShape", config.artwork_shape),
        ("controlsShape", config.controls_shape),
        ("scale", config.scale),
        ("artworkSize", config.artwork_size),
        ("borderRadius", config.border_radius),
        ("fontFamily", config.font_family),
        ("controlSize", config.controls.size),
        ("onLeft", config.callbacks.on_left),
        ("onMiddle", config.callbacks.on_middle),
        ("onRight", config.callbacks.on_right),
        ("keybindings", [binding.model_dump() for binding in config.keybindings]),
        ("popupBlur", popup.blur),
        ("popupRoundCorners", popup.round_corners),
        ("popupRoundCornersType", popup.round_corners_type),
        ("popupBorderColor", popup.border_color),
        ("popupAlignment", popup.alignment),
        ("popupDirection", popup.direction),
        ("popupOffsetTop", popup.offset_top),
        ("popupOffsetLeft", popup.offset_left),
        ("popupScrollTitle", popup.scroll_title),
        ("popupScrollArtist", popup.scroll_artist),
        ("popupScrollSpeed", popup.scrolling_label.speed),
        ("popupScrollDelay", popup.scrolling_label.delay),
        ("popupProgressSmoothingMs", popup.progress.smoothing_ms),
        ("popupProgressShowHandle", popup.progress.show_handle),
        ("popupControlSize", popup.controls.size),
        ("popupArtworkPosition", popup.artwork_position),
        ("popupDetailOrder", list(popup.detail_order)),
        ("popupTimestamps", popup.timestamps),
        ("popupTimeDisplay", popup.time_display),
        ("popupShowEqualizer", popup.show_equalizer),
        ("popupEqualizerPosition", popup.equalizer_position),
        ("popupShowSeparator", popup.show_separator),
    ]
    if not config.use_default_styles:
        styled = dict(styled_rows(sheet, MEDIA_STYLES))
        rows = [(name, styled.pop(name, value)) for name, value in rows] + list(styled.items())
    if config.class_name:
        notes.append(
            f"class_name '{config.class_name}' has no YASB 3 equivalent; its styles.css rules were not applied"
        )
    lyrics, eq, disc, background = popup.lyrics, popup.equalizer, popup.disc, popup.background
    raw_popup = cast(dict[str, Any], options.get("popup") or {})
    raw_lyrics = cast(dict[str, Any], raw_popup.get("lyrics") or {})
    raw_disc = cast(dict[str, Any], raw_popup.get("disc") or {})
    raw_border = cast(dict[str, Any], raw_popup.get("border") or {})
    dropped = [
        label
        for raw, key, label in (
            (raw_lyrics, "sweep_fps", "popup.lyrics.sweep_fps"),
            (raw_disc, "framerate", "popup.disc.framerate"),
            (raw_border, "framerate", "popup.border.framerate"),
        )
        if key in raw
    ]
    if dropped:
        notes.append(f"{', '.join(dropped)}: dropped; YASB 3 drives these animations natively at display vsync")
    raw_eq = cast(dict[str, Any], raw_popup.get("equalizer") or {})
    motion = cast(dict[str, Any], raw_eq.get("preset_motion") or {})
    simplified = [f"popup.equalizer.{key}" for key in ("effect_speed",) if key in raw_eq] + [
        f"popup.equalizer.preset_motion.{key}" for key in ("style", "stagger_ms", "easing") if key in motion
    ]
    if eq.preset_effect not in ("lightning", "none"):
        simplified.append(f"popup.equalizer.preset_effect ({eq.preset_effect})")
    if simplified:
        notes.append(f"{', '.join(simplified)}: dropped; presets now glide together with the lightning effect")
    lyrics_font_family = lyrics.font_family
    lyrics_font_size = lyrics.font_size
    if not config.use_default_styles and sheet is not None:
        if not lyrics_font_family:
            css_family = first_family(sheet.value([f"{P} .media-lyrics-view", f"{P} .media-lyrics"], "font-family"))
            if css_family:
                lyrics_font_family = css_family
        if "font_size" not in raw_lyrics:
            css_size = pixels(sheet.value([f"{P} .media-lyrics-view", f"{P} .media-lyrics"], "font-size"))
            if css_size is not None:
                lyrics_font_size = css_size
    lyrics_rows: Rows = [
        ("alignment", lyrics.alignment),
        ("centerPosition", lyrics.center_position),
        ("linesBefore", lyrics.lines_before),
        ("linesAfter", lyrics.lines_after),
        ("inactiveOpacity", lyrics.inactive_opacity),
        ("fontFamily", lyrics_font_family),
        ("fontSize", lyrics_font_size),
        ("fontWeight", lyrics.font_weight),
        ("marginHorizontal", lyrics.margins.horizontal),
        ("marginVertical", lyrics.margins.vertical),
        ("marginPlaceholder", lyrics.margins.placeholder),
        ("lineHeight", lyrics.line_height),
        ("lineSpacing", lyrics.line_spacing),
        ("animationDurationMs", lyrics.animation_duration_ms),
        ("browseReturnMs", lyrics.browse_return_ms),
        ("dragThreshold", lyrics.drag_threshold),
        *[
            (f"{side}{key.title()}", getattr(getattr(lyrics.style, side), key))
            for side in ("before", "current", "after")
            for key in ("bold", "italic", "underline", "strikethrough", "opacity", "scale")
        ],
        ("backgroundRadius", lyrics.style.background_radius),
        ("backgroundPadding", lyrics.style.background_padding),
        ("glowEnabled", lyrics.glow.enabled),
        ("glowRadius", lyrics.glow.radius),
        ("glowStrength", lyrics.glow.strength),
        ("glowTarget", lyrics.glow.target),
        ("wordHighlight", lyrics.word_highlight),
        ("sweepSoftness", lyrics.sweep_softness),
        ("unsungOpacity", lyrics.unsung_opacity),
        ("lineSweep", lyrics.line_sweep),
        ("lineSweepMaxMs", lyrics.line_sweep_max_ms),
        ("autoLookup", lyrics.auto_lookup),
        ("providerOrder", list(lyrics.provider_order)),
        ("preferWordTimed", lyrics.prefer_word_timed),
        ("betterLyricsEnabled", lyrics.better_lyrics_enabled),
        ("musixmatchEnabled", lyrics.musixmatch_enabled),
        ("musixmatchApiKey", lyrics.musixmatch_api_key),
        ("requestSpacingMs", lyrics.request_spacing_ms),
        ("requestTimeoutMs", lyrics.request_timeout_ms),
    ]
    groups: dict[str, Rows] = {
        "scrollingLabel": [
            ("enabled", config.scrolling_label.enabled),
            ("speed", config.scrolling_label.speed),
            ("delay", config.scrolling_label.delay),
        ],
        "equalizer": [
            ("preset", eq.preset),
            ("customBands", list(eq.custom_bands)),
            ("presetEffect", eq.preset_effect if eq.preset_effect in ("lightning", "none") else "lightning"),
            ("motionDurationMs", eq.preset_motion.duration_ms),
            ("backend", eq.backend),
            ("apoEnabled", eq.apo.enabled),
            ("apoTargetDevice", eq.apo.target_device),
            ("apoProcessor", eq.apo.processor),
            ("apoNativeLibrary", eq.apo.native_library),
            ("apoNativeSha256", eq.apo.native_sha256),
            ("apoAutoPreamp", eq.apo.auto_preamp),
            ("apoPreampDb", eq.apo.preamp_db),
            ("apoWriteDebounceMs", eq.apo.write_debounce_ms),
            ("apoManageInclude", eq.apo.manage_include),
        ],
        "audio": [("motion", popup.audio.motion), ("meters", popup.audio.meters)],
        "disc": [
            ("spin", disc.spin),
            ("visualizer", disc.visualizer),
            ("rhythm", disc.rhythm),
            ("glow", disc.glow),
            ("rhythmStrength", disc.rhythm_strength),
            ("glowStrength", disc.glow_strength),
        ],
        "background": [
            ("mode", background.mode),
            ("color", color(background.color) or ""),
            ("image", background.image),
            ("blurRadius", background.blur_radius),
            ("ambientMotion", background.ambient_motion),
            ("ambientPausedOpacity", background.ambient_paused_opacity),
            *qproperty_rows(sheet, [f"{P} .media-surface", "#media-surface", ".media-surface"], SURFACE_STYLES),
        ],
        "border": [
            ("chargeDuration", popup.border.charge_duration),
            ("rotationDuration", popup.border.rotation_duration),
            *qproperty_rows(
                sheet, [f"{P} #media-border", "#media-border", ".media-border", f"{P} .media-border"], BORDER_STYLES
            ),
        ],
        "lyrics": lyrics_rows,
    }
    if not config.use_default_styles:
        section = styled_rows(sheet, SECTION_STYLES)
        if section:
            groups["sectionColors"] = section
    return rows, groups, notes


def visualizer_settings(options: dict[str, Any], sheet: StyleSheet | None) -> tuple[Rows, dict[str, Rows], list[str]]:
    config = AudioVisualizerConfig.model_validate(options)
    notes: list[str] = []
    rows: Rows = [
        ("source", config.source),
        ("style", config.style),
        ("graphHeight", config.height),
        ("smoothness", config.smoothness),
        ("sensitivity", config.sensitivity),
        ("autoGain", config.auto_gain),
        ("framerate", config.framerate),
        ("freqMin", config.freq_min),
        ("freqMax", config.freq_max),
        ("hideIdle", config.hide_idle),
        ("hideIdleAfter", config.hide_idle_after),
        ("channels", config.channels),
        ("monoChannel", config.mono_option),
        ("reverse", config.reverse),
        ("mirror", config.mirror),
        ("edgeFade", config.edge_fade),
        ("barCount", config.bars.count),
        ("barWidth", config.bars.width),
        ("barGap", config.bars.gap),
        ("dotCount", config.dots.count),
        ("dotSize", config.dots.size),
        ("dotGap", config.dots.gap),
        ("waveWidth", config.waves.width),
        ("showLabel", config.show_label),
        ("label", config.label),
        ("separator", config.separator),
        ("maxLabelLength", config.max_label_length),
        ("visualizerOpacity", config.visualizer_opacity),
        ("onLeft", config.callbacks.on_left),
        ("onMiddle", config.callbacks.on_middle),
        ("onRight", config.callbacks.on_right),
        ("keybindings", [binding.model_dump() for binding in config.keybindings]),
    ]
    if sheet is not None:
        widget = ".audio-visualizer-widget"
        fill = sheet.value([f"{widget} .audio-visualizer-canvas"], "-qproperty-fillbrush", "qproperty-fillbrush")
        bar_color = color(sheet.value([f"{widget} .audio-visualizer-canvas", widget], "color"))
        label_selectors = [f"{widget} .media-label", f"{widget} .audio-label", f"{widget} .label"]
        label_color = color(sheet.value(label_selectors, "color"))
        label_background = color(sheet.value(label_selectors, "background", "background-color"))
        family = first_family(sheet.value([*label_selectors, widget], "font-family"))
        size = pixels(sheet.value(label_selectors, "font-size"))
        rows += [
            (name, value)
            for name, value in (
                ("fill", fill),
                ("color", bar_color),
                ("labelColor", label_color),
                ("labelBackground", label_background),
            )
            if value
        ]
        rows += [
            (name, value) for name, value in (("labelFont.family", family), ("labelFont.pixelSize", size)) if value
        ]
    if config.class_name:
        notes.append(f"class_name '{config.class_name}' has no YASB 3 equivalent")
    scrolling = config.scrolling_label
    groups: dict[str, Rows] = {
        "scrollingLabel": [
            ("enabled", scrolling.enabled),
            ("speed", scrolling.speed),
            ("delay", scrolling.delay),
            ("style", scrolling.style),
            ("separator", scrolling.separator),
            ("edgeFade", scrolling.edge_fade),
            ("fadeWidth", scrolling.fade_width),
        ]
    }
    return rows, groups, notes


def settings_file(widget: str, rows: Rows, groups: dict[str, Rows]) -> str:
    lines = [f"        {name}: {literal(value)}" for name, value in rows]
    for name, members in groups.items():
        lines.append(f"        {name} {{")
        lines += [f"            {key}: {literal(value)}" for key, value in members]
        lines.append("        }")
    return "import Yasb.Widgets\n\n" + f"{widget} {{\n    settings {{\n" + "\n".join(lines) + "\n    }\n}\n"


def _mapping(value: object) -> dict[str, Any]:
    return cast(dict[str, Any], value) if isinstance(value, dict) else {}


def placements(config: dict[str, Any], names: set[str]) -> list[str]:
    found: list[str] = []
    for bar_name, bar in _mapping(config.get("bars")).items():
        for slot, widgets in _mapping(_mapping(bar).get("widgets")).items():
            for widget in cast(list[object], widgets or []):
                if widget in names:
                    found.append(f"{bar_name}.{slot}: {widget}")
    return found


def convert(config_dir: Path) -> tuple[dict[str, str], list[str]]:
    config = _mapping(yaml.safe_load((config_dir / "config.yaml").read_text(encoding="utf-8")))
    styles = config_dir / "styles.css"
    report: list[str] = []
    sheet = StyleSheet(read_styles(styles, report)) if styles.is_file() else None
    files: dict[str, str] = {}
    candidates: list[tuple[str, str, dict[str, Any], list[str]]] = []
    for name, value in _mapping(config.get("widgets")).items():
        entry = _mapping(value)
        if entry.get("type") not in WIDGETS:
            continue
        widget = WIDGETS[str(entry["type"])]
        candidates.append((name, widget, entry, placements(config, {name})))
    candidates.sort(key=lambda item: not item[3])
    for name, widget, entry, placed in candidates:
        if widget in files:
            report.append(f"{name}: a second {widget} cannot share YASB 3's single {widget} settings file; skipped")
            continue
        build = media_v2_settings if widget == "MediaV2" else visualizer_settings
        rows, groups, notes = build(_mapping(entry.get("options")), sheet)
        files[widget] = settings_file(widget, rows, groups)
        report.append(f"{name} -> widgets/{widget}/{widget}.qml")
        report += [f"  {note}" for note in notes]
        report += [f"  placed in v2 {place}; add {widget} to that slot in config.yaml" for place in placed]
    return files, report


def _check_settings(files: dict[str, str]) -> None:
    from PyQt6.QtCore import QUrl
    from PyQt6.QtGui import QGuiApplication
    from PyQt6.QtQml import QQmlComponent, QQmlEngine

    from core.qml_types import register_qml_types
    from settings import QML_IMPORT_PATH

    app = QGuiApplication.instance() or QGuiApplication([])
    register_qml_types()
    engine = QQmlEngine(app)
    engine.addImportPath(QML_IMPORT_PATH)
    try:
        for widget, text in files.items():
            component = QQmlComponent(engine)
            component.setData(text.encode(), QUrl(f"{widget}.qml"))
            if not component.isReady():
                errors = ", ".join(error.toString() for error in component.errors())
                raise ValueError(f"Invalid {widget} settings: {errors}")
    finally:
        engine.deleteLater()


def write(files: dict[str, str], output: Path) -> list[Path]:
    from core.addons.operations import write_manifest
    from core.widget_files import MANIFEST, builtin_manifests

    if not files:
        return []
    _check_settings(files)
    manifests = builtin_manifests()
    output.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    with TemporaryDirectory(dir=output) as tmp:
        replacements: list[tuple[Path, Path]] = []
        for widget, text in files.items():
            folder, stage = output / widget, Path(tmp) / widget
            stage.mkdir()
            target = folder / f"{widget}.qml"
            (stage / target.name).write_text(text, encoding="utf-8")
            write_manifest(stage, manifests[widget])
            if target.exists():
                backup = target.with_suffix(".qml.bak")
                shutil.copy2(target, stage / backup.name)
                replacements.append((stage / backup.name, backup))
            replacements.extend([(stage / MANIFEST, folder / MANIFEST), (stage / target.name, target)])
            written.append(target)

        # The active files stay in place through staging. Keep rollback copies
        # of older backups and manifests as well as both widgets.
        replaced: list[tuple[Path, Path | None]] = []
        try:
            for staged, destination in replacements:
                destination.parent.mkdir(parents=True, exist_ok=True)
                previous = None
                if destination.exists():
                    previous = staged.with_suffix(staged.suffix + ".previous")
                    shutil.copy2(destination, previous)
                staged.replace(destination)
                replaced.append((destination, previous))
        except OSError:
            for destination, previous in reversed(replaced):
                if previous is None:
                    destination.unlink(missing_ok=True)
                else:
                    previous.replace(destination)
            raise
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Import the fork's YASB 2 Media V2 and audio visualizer options")
    parser.add_argument("config_dir", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    files, report = convert(args.config_dir)
    print("\n".join(report) or "No Media V2 or audio visualizer widgets found")
    if args.output is not None:
        for path in write(files, args.output):
            print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
