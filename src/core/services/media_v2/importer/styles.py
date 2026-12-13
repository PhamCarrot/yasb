import re
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from PyQt6.QtGui import QColor

Rows = list[tuple[str, Any]]


def read_styles(path: Path, report: list[str]) -> str:
    """YASB 2 resolves imports from the main stylesheet directory."""
    root = path.parent.resolve()
    seen: set[Path] = set()

    def expand(file: Path) -> str:
        try:
            file = file.resolve()
            if file in seen or not file.is_relative_to(root):
                report.append(f"Skipped repeated or external stylesheet {file}")
                return ""
            seen.add(file)
            text = re.sub(r"/\*.*?\*/", "", file.read_text(encoding="utf-8-sig"), flags=re.S)
        except (OSError, ValueError) as error:
            report.append(f"Skipped stylesheet {file} ({error})")
            return ""

        def include(match: re.Match[str]) -> str:
            name = match[1].strip()
            if name.lower().startswith("url(") and name.endswith(")"):
                name = name[4:-1].strip()
            name = name.strip("'\"")
            if not name or ":" in name or Path(name).anchor:
                report.append(f"Skipped non-local stylesheet {name}")
                return ""
            return expand(root / name)

        return re.sub(r"@import\s+([^;{}]+);", include, text, flags=re.I)

    return expand(path)


class StyleSheet:
    def __init__(self, text: str) -> None:
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        self.rules: list[tuple[str, dict[str, str]]] = []
        variables: dict[str, str] = {}
        for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", text):
            declarations: dict[str, str] = {}
            for part in body.split(";"):
                name, _, value = part.partition(":")
                if value.strip():
                    # CSS uses RRGGBBAA. QML and the YAML options use AARRGGBB.
                    declarations[name.strip().lower()] = re.sub(
                        r"#([0-9a-fA-F]{6})([0-9a-fA-F]{2})\b", r"#\2\1", value.strip()
                    )
            for selector in selectors.split(","):
                normal = " ".join(selector.split())
                if normal == ":root":
                    variables.update({key: value for key, value in declarations.items() if key.startswith("--")})
                if normal:
                    self.rules.append((normal, declarations))
        self.variables = variables

    def value(self, selectors: Iterable[str], *properties: str) -> str | None:
        wanted = {" ".join(selector.split()) for selector in selectors}
        found = None
        for selector, declarations in self.rules:
            if selector in wanted:
                for name in properties:
                    if name in declarations:
                        found = declarations[name]
        if found is None:
            return None
        for _ in range(5):
            found = re.sub(r"var\((--[\w-]+)\)", lambda match: self.variables.get(match[1], match[0]), found)
        return found.removesuffix("!important").strip()


def color(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip()
    if value.lower() == "transparent":
        return "#00000000"
    match = re.fullmatch(r"rgba?\(([^)]*)\)", value.replace(" ", ""), re.I)
    if match:
        parts = match[1].split(",")
        if len(parts) not in (3, 4):
            return None
        try:
            channels = [int(float(part)) for part in parts[:3]]
            alpha = 255
            if len(parts) > 3:
                raw = parts[3]
                alpha = (
                    round(float(raw[:-1]) * 2.55)
                    if raw.endswith("%")
                    else round(float(raw) * 255)
                    if float(raw) <= 1 and "." in raw
                    else int(float(raw))
                )
        except ValueError, OverflowError:
            return None
        if any(not 0 <= channel <= 255 for channel in channels):
            return None
        parsed = QColor(channels[0], channels[1], channels[2], max(0, min(255, alpha)))
    else:
        word = value.split()[-1] if value.split() else value
        parsed = QColor(word if word.startswith("#") or word.isalpha() else value)
    return parsed.name(QColor.NameFormat.HexArgb) if parsed.isValid() else None


def border_color(value: str | None) -> str | None:
    if not value:
        return None
    for token in value.split():
        if (parsed := color(token)) is not None:
            return parsed
    return None


def first_family(value: str | None) -> str | None:
    if not value:
        return None
    return value.split(",")[0].strip().strip("\"'") or None


def pixels(value: str | None) -> int | None:
    match = re.fullmatch(r"(\d+(?:\.\d+)?)px", value.replace(" ", "")) if value else None
    return round(float(match[1])) if match else None


def both(*selectors: str) -> list[str]:
    result: list[str] = []
    for selector in selectors:
        result += [selector, selector.replace(".btn.transport", ".btn")]
    return result


W, P = ".media-v2-widget", ".media-v2-popup"
MEDIA_STYLES: list[tuple[str, list[str], tuple[str, ...], Callable[[str | None], Any]]] = [
    ("barBackground", [f"{W} .widget-container"], ("background", "background-color"), color),
    ("titleColor", [f"{W} .media-title", "#media-v2-title"], ("color",), color),
    ("timeColor", [f"{W} .media-time"], ("color",), color),
    ("artworkColor", [f"{W} .media-art"], ("background", "background-color"), color),
    ("accentColor", [f"{W} .media-art"], ("color",), color),
    ("hoverColor", [f"{W} .btn.media-info:hover"], ("background", "background-color"), color),
    ("controlColor", both(f"{W} .media-controls .btn.transport"), ("background", "background-color"), color),
    ("controlIconColor", both(f"{W} .media-controls .btn.transport"), ("color",), color),
    ("controlHoverColor", both(f"{W} .media-controls .btn.transport:hover"), ("background", "background-color"), color),
    ("controlHoverIconColor", both(f"{W} .media-controls .btn.transport:hover"), ("color",), color),
    (
        "controlPressedColor",
        both(f"{W} .media-controls .btn.transport:pressed"),
        ("background", "background-color"),
        color,
    ),
    (
        "controlDisabledColor",
        both(f"{W} .media-controls .btn.transport:disabled"),
        ("background", "background-color"),
        color,
    ),
    ("controlDisabledIconColor", both(f"{W} .media-controls .btn.transport:disabled"), ("color",), color),
    ("playIconColor", [f"{W} .media-controls .btn.play"], ("color",), color),
    ("playHoverIconColor", [f"{W} .media-controls .btn.play:hover"], ("color",), color),
    ("popupPlayHoverIconColor", [f"{P} .media-controls .btn.play:hover"], ("color",), color),
    (
        "popupBackground",
        [f"{P} .media-surface", "#media-v2-popup #media-surface"],
        ("background", "background-color"),
        color,
    ),
    ("popupArtworkColor", [f"{P} .media-art"], ("background", "background-color"), color),
    ("popupTitleColor", [f"{P} .media-title"], ("color",), color),
    ("popupSecondaryColor", [f"{P} .media-artist"], ("color",), color),
    (
        "popupChipColor",
        [f"{P} .media-source", f"{P} .media-player-selector", f"{P} .media-output-label"],
        ("background", "background-color"),
        color,
    ),
    ("popupChipTextColor", [f"{P} .media-source", f"{P} .media-player-selector"], ("color",), color),
    (
        "popupChipHoverColor",
        [f"{P} .media-source:hover", f"{P} .media-player-selector:hover"],
        ("background", "background-color"),
        color,
    ),
    ("popupChipHoverTextColor", [f"{P} .media-source:hover", f"{P} .media-player-selector:hover"], ("color",), color),
    ("popupMenuColor", [".media-player-menu"], ("background", "background-color"), color),
    ("popupMenuTextColor", [".media-player-menu"], ("color",), color),
    ("popupMenuBorderColor", [".media-player-menu"], ("border",), border_color),
    ("popupMenuSelectedColor", [".media-player-menu::item:selected"], ("background", "background-color"), color),
    ("popupMenuSelectedTextColor", [".media-player-menu::item:selected"], ("color",), color),
    ("popupTrackColor", [f"{P} .media-progress-track"], ("background", "background-color"), color),
    ("popupFillColor", [f"{P} .media-progress-fill"], ("background", "background-color"), color),
    ("popupHandleColor", [f"{P} .media-progress-handle"], ("background", "background-color"), color),
    (
        "popupDisabledColor",
        [f"{P} .media-progress-fill:disabled", f"{P} .media-progress-handle:disabled"],
        ("background", "background-color"),
        color,
    ),
    ("popupSeparatorColor", [f"{P} .media-separator"], ("background", "background-color"), color),
    ("fontFamily", [W, P, "#media-v2", "#media-v2-popup"], ("font-family",), first_family),
]
SECTION_STYLES: list[tuple[str, list[str], tuple[str, ...], Callable[[str | None], Any]]] = [
    ("tabsBackground", [f"{P} .media-section-tabs"], ("background", "background-color"), color),
    ("tabText", [f"{P} .media-section-tabs::tab"], ("color",), color),
    ("tabSelected", [f"{P} .media-section-tabs::tab:selected"], ("background", "background-color"), color),
    ("tabSelectedText", [f"{P} .media-section-tabs::tab:selected"], ("color",), color),
    ("tabFocus", [f"{P} .media-section-tabs::tab:focus"], ("border",), border_color),
    ("currentText", [f"{P} .equalizer-current"], ("color",), color),
    ("applyText", [f"{P} .equalizer-apply"], ("color",), color),
    ("applyBackground", [f"{P} .equalizer-apply"], ("background", "background-color"), color),
    ("applyHover", [f"{P} .equalizer-apply:hover"], ("background", "background-color"), color),
    ("applyPressed", [f"{P} .equalizer-apply:pressed"], ("background", "background-color"), color),
    ("applyDisabledText", [f"{P} .equalizer-apply:disabled"], ("color",), color),
    ("resetText", [f"{P} .audio-reset"], ("color",), color),
    ("resetBackground", [f"{P} .audio-reset"], ("background", "background-color"), color),
    ("resetHover", [f"{P} .audio-reset:hover"], ("background", "background-color"), color),
    ("resetDisabledText", [f"{P} .audio-reset:disabled"], ("color",), color),
    ("eqGroove", [f"{P} .eq-band::groove:vertical"], ("background", "background-color"), color),
    ("eqFill", [f"{P} .eq-band::add-page:vertical"], ("background", "background-color"), color),
    ("eqHandle", [f"{P} .eq-band::handle:vertical"], ("background", "background-color"), color),
    ("eqHandleHover", [f"{P} .eq-band::handle:vertical:hover"], ("background", "background-color"), color),
    ("eqHandlePressed", [f"{P} .eq-band::handle:vertical:pressed"], ("background", "background-color"), color),
    ("eqLabel", [f"{P} .equalizer QLabel"], ("color",), color),
    ("eqAccent", [f"{P} .equalizer"], ("color",), color),
    ("presetText", [f"{P} .presets .btn.preset"], ("color",), color),
    ("presetBackground", [f"{P} .presets .btn.preset"], ("background", "background-color"), color),
    ("presetHover", [f"{P} .presets .btn.preset:hover"], ("background", "background-color"), color),
    ("presetHoverText", [f"{P} .presets .btn.preset:hover"], ("color",), color),
    ("presetPressed", [f"{P} .presets .btn.preset:pressed"], ("background", "background-color"), color),
    ("presetChecked", [f"{P} .presets .btn.preset:checked"], ("background", "background-color"), color),
    ("presetCheckedText", [f"{P} .presets .btn.preset:checked"], ("color",), color),
    ("adaptiveText", [f"{P} .equalizer-adaptive-overlay"], ("color",), color),
    ("switchText", [f"{P} #media-audio-adaptive"], ("color",), color),
    ("switchOn", [f"{P} #media-audio-adaptive"], ("selection-background-color",), color),
    ("audioText", [f"{P} .media-audio QLabel"], ("color",), color),
    ("audioStatus", [f"{P} .media-audio .audio-status"], ("color",), color),
    ("audioCard", [f"{P} .media-audio .audio-card"], ("background", "background-color"), color),
    ("audioPercentage", [f"{P} .media-audio .audio-percentage"], ("color",), color),
    ("audioValue", [f"{P} .media-audio .audio-value"], ("color",), color),
    ("balanceGroove", [f"{P} .media-audio QSlider::groove:horizontal"], ("background", "background-color"), color),
    ("balanceHandle", [f"{P} .media-audio QSlider::handle:horizontal"], ("background", "background-color"), color),
    (
        "balanceHandleDisabled",
        [f"{P} .media-audio QSlider::handle:horizontal:disabled"],
        ("background", "background-color"),
        color,
    ),
    ("balanceFill", [f"{P} .media-audio QSlider"], ("selection-background-color",), color),
    ("lyricsText", [f"{P} .media-lyrics-view", f"{P} .media-lyrics"], ("color",), color),
    ("lyricsActive", [f"{P} .media-lyrics-view", f"{P} .media-lyrics"], ("selection-background-color",), color),
    ("lyricsBefore", [f"{P} .media-lyrics-view"], ("-qproperty-beforecolor", "qproperty-beforecolor"), color),
    ("lyricsCurrent", [f"{P} .media-lyrics-view"], ("-qproperty-currentcolor", "qproperty-currentcolor"), color),
    ("lyricsAfter", [f"{P} .media-lyrics-view"], ("-qproperty-aftercolor", "qproperty-aftercolor"), color),
    (
        "lyricsBeforeBackground",
        [f"{P} .media-lyrics-view"],
        ("-qproperty-beforebackground", "qproperty-beforebackground"),
        color,
    ),
    (
        "lyricsCurrentBackground",
        [f"{P} .media-lyrics-view"],
        ("-qproperty-currentbackground", "qproperty-currentbackground"),
        color,
    ),
    (
        "lyricsAfterBackground",
        [f"{P} .media-lyrics-view"],
        ("-qproperty-afterbackground", "qproperty-afterbackground"),
        color,
    ),
    ("lyricsGlow", [f"{P} .media-lyrics-view"], ("-qproperty-glowcolor", "qproperty-glowcolor"), color),
    ("lyricsStatus", [f"{P} .media-lyrics-status"], ("color",), color),
    (
        "lyricsScrollHandle",
        [f"{P} .media-lyrics-view .media-lyrics-scrollbar::handle:vertical"],
        ("background", "background-color"),
        color,
    ),
    (
        "lyricsScrollHandleHover",
        [f"{P} .media-lyrics-view .media-lyrics-scrollbar::handle:vertical:hover"],
        ("background", "background-color"),
        color,
    ),
    (
        "lyricsScrollHandlePressed",
        [f"{P} .media-lyrics-view .media-lyrics-scrollbar::handle:vertical:pressed"],
        ("background", "background-color"),
        color,
    ),
    ("retryText", [f"{P} .lyrics-action"], ("color",), color),
    ("retryBackground", [f"{P} .lyrics-action"], ("background", "background-color"), color),
    ("retryHover", [f"{P} .lyrics-action:hover"], ("background", "background-color"), color),
    ("retryDisabledText", [f"{P} .lyrics-action:disabled"], ("color",), color),
]
BORDER_STYLES = [
    ("firstColor", "qproperty-firstcolor"),
    ("secondColor", "qproperty-secondcolor"),
    ("thirdColor", "qproperty-thirdcolor"),
    ("artworkColors", "qproperty-artworkcolors"),
    ("animated", "qproperty-animated"),
]
SURFACE_STYLES = [
    ("overlayTop", "qproperty-overlaytop"),
    ("overlayMiddle", "qproperty-overlaymiddle"),
    ("overlayBottom", "qproperty-overlaybottom"),
    ("imageOpacity", "qproperty-imageopacity"),
]


def styled_rows(
    sheet: StyleSheet | None, table: list[tuple[str, list[str], tuple[str, ...], Callable[[str | None], Any]]]
) -> Rows:
    if sheet is None:
        return []
    rows: Rows = []
    for name, selectors, properties, convert in table:
        value = convert(sheet.value(selectors, *properties))
        if value is not None:
            rows.append((name, value))
    return rows


def qproperty_rows(sheet: StyleSheet | None, selectors: list[str], table: list[tuple[str, str]]) -> Rows:
    rows: Rows = []
    for name, prop in table if sheet is not None else []:
        raw = sheet.value(selectors, f"-{prop}", prop) if sheet is not None else None
        if raw is None:
            continue
        if raw.lower() in ("true", "false"):
            rows.append((name, raw.lower() == "true"))
        elif re.fullmatch(r"\d+(\.\d+)?", raw):
            rows.append((name, float(raw)))
        elif (parsed := color(raw)) is not None:
            rows.append((name, parsed))
    return rows
