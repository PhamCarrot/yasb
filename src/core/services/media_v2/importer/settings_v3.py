from typing import Any

Rows = list[tuple[str, Any]]

TOP = {
    "hideEmpty": "hideEmpty",
    "compact": "compact",
    "infoMode": "infoMode",
    "textWidth": "maxLabelWidth",
    "showArtwork": "showThumbnail",
    "artworkSize": "thumbnailSize",
    "showControls": "showControls",
    "controlSize": "controlSize",
    "artworkShape": "shape",
    "borderRadius": "radius",
    "scale": "scale",
    "fontFamily": "fontFamily",
    "lyricsOnBar": "lyricsOnBar",
    "onLeft": "onLeft",
    "onMiddle": "onMiddle",
    "onRight": "onRight",
    "keybindings": "keybindings",
    "barBackground": "backgroundColor",
    "titleColor": "textColor",
    "timeColor": "secondaryTextColor",
    "accentColor": "accentColor",
    "controlColor": "controlColor",
    "popupBlur": "popupBlur",
    "popupBorderColor": "popupBorderColor",
    "popupAlignment": "popupAlignment",
    "popupDirection": "popupDirection",
    "popupOffsetLeft": "popupOffsetX",
    "popupOffsetTop": "popupOffsetY",
    "popupOpenDuration": "popupOpenDuration",
    "popupCloseDuration": "popupCloseDuration",
    "popupBackground": "popupColor",
    "popupTitleColor": "popupTextColor",
    "popupSecondaryColor": "popupSecondaryTextColor",
    "popupSeparatorColor": "popupDividerColor",
    "adaptiveColors": "adaptiveColors",
    "popupArtworkPosition": "artworkPosition",
    "popupDetailOrder": "detailOrder",
    "popupTimestamps": "timestamps",
    "popupTimeDisplay": "timeDisplay",
    "popupProgressSmoothingMs": "seekSmoothingMs",
    "popupShowEqualizer": "showEqualizer",
    "popupEqualizerPosition": "equalizerPosition",
    "popupShowSeparator": "showDivider",
}
EQUALIZER = (
    "preset",
    "customBands",
    "presetEffect",
    "motionDurationMs",
    "apoTargetDevice",
    "apoProcessor",
    "apoNativeLibrary",
    "apoNativeSha256",
    "apoAutoPreamp",
    "apoPreampDb",
    "apoManageInclude",
    "showCurve",
)
DISC = ("spin", "visualizer", "rhythm", "glow", "rhythmStrength", "glowStrength")
LYRICS = {
    "alignment": "alignment",
    "fontFamily": "fontFamily",
    "fontSize": "fontSize",
    "lineHeight": "lineHeight",
    "glowEnabled": "glow",
    "glowTarget": "glowTarget",
    "wordHighlight": "wordHighlight",
    "lineSweep": "lineSweep",
    "sweepSoftness": "sweepSoftness",
    "unsungOpacity": "unsungOpacity",
    "edgeFade": "edgeFade",
    "autoLookup": "autoLookup",
    "preferWordTimed": "preferWordTimed",
    "musixmatchApiKey": "musixmatchApiKey",
}


def media_v2_v3(rows: Rows, groups: dict[str, Rows]) -> tuple[Rows, dict[str, Rows], list[str]]:
    old = dict(rows)
    old_groups = {name: dict(members) for name, members in groups.items()}
    used: set[str] = set()

    def take(name: str) -> Any:
        used.add(name)
        return old[name]

    out: Rows = []
    for name, _ in rows:
        if name in TOP:
            out.append((TOP[name], take(name)))
    style = old.get("barStyle") or old.get("layout")
    used.update({"barStyle", "layout"})
    if style:
        out.insert(1, ("barStyle", style))
    if "controlsShape" in old:
        used.add("controlsShape")
    if "popupRoundCorners" in old or "popupRoundCornersType" in old:
        rounded = take("popupRoundCorners") if "popupRoundCorners" in old else True
        kind = take("popupRoundCornersType") if "popupRoundCornersType" in old else "normal"
        out.append(("popupCorners", "square" if not rounded else "small" if kind == "small" else "round"))
    if "popupScrollTitle" in old or "popupScrollArtist" in old:
        title = take("popupScrollTitle") if "popupScrollTitle" in old else True
        artist = take("popupScrollArtist") if "popupScrollArtist" in old else False
        out.append(("popupScroll", "both" if title and artist else "title" if title else "none"))
    scrolling = old_groups.pop("scrollingLabel", {})
    if scrolling or "popupScrollSpeed" in old:
        out.append(("scrollLabel", scrolling.get("enabled", True)))
        out.append(("scrollSpeed", scrolling.get("speed", old.get("popupScrollSpeed", 40))))
        out.append(("scrollDelay", scrolling.get("delay", old.get("popupScrollDelay", 3000))))
    used.update({"popupScrollSpeed", "popupScrollDelay"})
    audio = old_groups.pop("audio", {})
    if "meters" in audio:
        out.append(("audioMeters", audio["meters"]))

    new_groups: dict[str, Rows] = {}
    equalizer = old_groups.pop("equalizer", {})
    if equalizer:
        apo = equalizer.get("backend") == "equalizer_apo" and equalizer.get("apoEnabled", False)
        members: Rows = [(name, equalizer[name]) for name in EQUALIZER if name in equalizer]
        members.insert(4, ("backend", "equalizer_apo" if apo else "visual"))
        new_groups["equalizer"] = members
    disc = old_groups.pop("disc", {})
    if disc:
        new_groups["disc"] = [(name, disc[name]) for name in DISC if name in disc]
    background = old_groups.pop("background", {})
    if background:
        renamed = {"mode": "mode", "color": "color", "image": "image", "blurRadius": "blur", "ambientMotion": "motion"}
        new_groups["background"] = [(new, background[name]) for name, new in renamed.items() if name in background]
    border = old_groups.pop("border", {})
    if border:
        members = [(name, border[name]) for name in ("animated", "artworkColors", "rotationDuration") if name in border]
        colors = [border[name] for name in ("firstColor", "secondColor", "thirdColor") if border.get(name)]
        if colors:
            members.append(("colors", colors))
        new_groups["border"] = members
    lyrics = old_groups.pop("lyrics", {})
    section = old_groups.pop("sectionColors", {})
    if lyrics or section:
        members = [(new, lyrics[name]) for name, new in LYRICS.items() if name in lyrics]
        if "providerOrder" in lyrics:
            enabled = {
                "better_lyrics": lyrics.get("betterLyricsEnabled", True),
                "musixmatch": lyrics.get("musixmatchEnabled", False),
            }
            members.append(("providers", [name for name in lyrics["providerOrder"] if enabled.get(name, True)]))
        if section.get("lyricsText"):
            members.append(("color", section["lyricsText"]))
        if section.get("lyricsActive"):
            members.append(("activeColor", section["lyricsActive"]))
        new_groups["lyrics"] = members

    notes: list[str] = []
    if old.get("controlsShape", old.get("artworkShape")) != old.get("artworkShape"):
        notes.append(f"controls_shape '{old['controlsShape']}': the buttons now take the album art's shape")
    if equalizer.get("backend") == "equalizer_apo" and not equalizer.get("apoEnabled", False):
        notes.append("popup.equalizer.apo.enabled is false: the equalizer only draws the bands (backend 'visual')")
    carried = len(out) + sum(len(members) for members in new_groups.values())
    if len(rows) + sum(len(members) for members in groups.values()) > carried:
        notes.append(
            "the colours of each control, lyric line styles, margins and timings now follow the theme "
            "and YASB 3's defaults"
        )
    return out, new_groups, notes
