import logging
import os
from collections import Counter, OrderedDict
from collections.abc import Sequence
from typing import Any, cast

from PyQt6.QtCore import QObject, Qt, QUrl, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QColor, QImage, QImageReader

from core.services.media.art import art_bytes, art_url
from core.services.media_v2.qobjects import is_valid_qobject, option_property
from core.utils.worker import run_in_worker

DEFAULT_PALETTE = ["#cba6f7", "#89b4fa", "#f38ba8"]


def artwork_palette(image: QImage) -> list[str]:
    if image.isNull():
        return list(DEFAULT_PALETTE)
    sample = image.scaled(32, 32, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    colors: Counter[tuple[int, int, int]] = Counter()
    for y in range(sample.height()):
        for x in range(sample.width()):
            color = sample.pixelColor(x, y)
            if color.alpha() > 128:
                colors[(color.red() // 16, color.green() // 16, color.blue() // 16)] += 1
    result = [QColor(*(min(255, v * 16 + 8) for v in rgb)).name() for rgb, _ in colors.most_common(3)]
    if not result:
        return list(DEFAULT_PALETTE)
    return (result * 3)[:3]


def _palette_from_file(filename: str) -> list[str]:
    expanded = os.path.expandvars(os.path.expanduser(filename))
    reader = QImageReader(expanded)
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isEmpty() or size.width() * size.height() > 100_000_000:
        raise ValueError("Background image is missing, unsupported or too large")
    reader.setScaledSize(size.scaled(32, 32, Qt.AspectRatioMode.KeepAspectRatio))
    return artwork_palette(reader.read())


def relative_luminance(color: QColor) -> float:
    channels = (color.redF(), color.greenF(), color.blueF())
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(first: QColor, second: QColor) -> float:
    l1 = relative_luminance(first)
    l2 = relative_luminance(second)
    return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)


def _blend_color(first: QColor, second: QColor, weight: float) -> QColor:
    w = max(0.0, min(1.0, weight))
    return QColor.fromRgbF(
        first.redF() * (1.0 - w) + second.redF() * w,
        first.greenF() * (1.0 - w) + second.greenF() * w,
        first.blueF() * (1.0 - w) + second.blueF() * w,
    )


def _adjust_contrast(candidate: QColor, background: QColor, minimum: float) -> str:
    if contrast_ratio(QColor(candidate.name()), background) >= minimum:
        return candidate.name()
    white, black = QColor("#ffffff"), QColor("#000000")
    target = white if contrast_ratio(white, background) >= contrast_ratio(black, background) else black
    low, high = 0.0, 1.0
    for _ in range(24):
        mid = (low + high) / 2.0
        stepped = QColor(_blend_color(candidate, target, mid).name())
        if contrast_ratio(stepped, background) >= minimum:
            high = mid
        else:
            low = mid
    resolved = QColor(_blend_color(candidate, target, high).name())
    if contrast_ratio(resolved, background) < minimum:
        return target.name()
    return resolved.name()


def adaptive_palette(colors: Sequence[str], background: str) -> tuple[str, str, str]:
    bg = QColor(background)
    if not bg.isValid() or bg.alpha() == 0:
        bg = QColor("#1e1e2e")
    parsed = [QColor(item) for item in colors if QColor(item).isValid()]
    if not parsed:
        parsed = [QColor(DEFAULT_PALETTE[0])]
    accent_seed = max(parsed, key=lambda c: c.hslSaturationF() * (1.0 - abs(c.lightnessF() - 0.5)))
    dark = relative_luminance(bg) < 0.5
    title_base = _blend_color(QColor("#ffffff") if dark else QColor("#11111b"), accent_seed, 0.12)
    secondary_base = _blend_color(QColor("#d8dce8") if dark else QColor("#313244"), accent_seed, 0.25)
    return (
        _adjust_contrast(title_base, bg, 7.0),
        _adjust_contrast(secondary_base, bg, 4.5),
        _adjust_contrast(accent_seed, bg, 4.5),
    )


class MediaBackground(QObject):
    changed = pyqtSignal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.values: dict[str, Any] = {
            "mode": "album_art",
            "image": "",
            "artwork": "",
            "active": False,
            "extract_palette": False,
            "background_color": "#1e1e2e",
        }
        self._key: tuple[object, ...] | None = None
        self._loaded_key: tuple[object, ...] | None = None
        self._loading = False
        self._cache: OrderedDict[tuple[object, ...], tuple[str, list[str]]] = OrderedDict()
        self._source = ""
        self._palette = list(DEFAULT_PALETTE)
        self._adaptive = adaptive_palette(self._palette, "#1e1e2e")
        self._closed = False

    @pyqtSlot()
    def shutdown(self) -> None:
        self._closed = True

    mode = option_property("mode", str)
    image = option_property("image", str)
    artwork = option_property("artwork", str)
    active = option_property("active", bool)
    extractPalette = option_property("extract_palette", bool)
    backgroundColor = option_property("background_color", str)

    @pyqtProperty(str, notify=changed)
    def source(self) -> str:
        return self._source

    @pyqtProperty("QVariantList", notify=changed)
    def palette(self) -> list[str]:
        return list(self._palette)

    @pyqtProperty(str, notify=changed)
    def adaptiveTitleColor(self) -> str:
        return self._adaptive[0]

    @pyqtProperty(str, notify=changed)
    def adaptiveSecondaryColor(self) -> str:
        return self._adaptive[1]

    @pyqtProperty(str, notify=changed)
    def adaptiveAccentColor(self) -> str:
        return self._adaptive[2]

    @pyqtProperty(bool, notify=changed)
    def ready(self) -> bool:
        return self._key == self._loaded_key

    def optionChanged(self, name: str) -> None:
        if name == "background_color":
            self._adaptive = adaptive_palette(self._palette, self.values["background_color"])
            self.changed.emit()
            return
        self._sync()

    def _sync(self) -> None:
        mode = self.values["mode"]
        extract = bool(self.values["extract_palette"])
        if mode == "color" and not extract:
            return
        if mode == "image":
            image_path = str(self.values["image"] or "")
            key: tuple[object, ...] = (image_path, mode)
            if key != self._key:
                self._key = key
                if not image_path:
                    self._loaded_key = key
                    self._source, self._palette = "", list(DEFAULT_PALETTE)
                    self._adaptive = adaptive_palette(self._palette, self.values["background_color"])
                    self.changed.emit()
                    return
        else:
            artwork_key = str(self.values["artwork"] or "")
            key = (artwork_key, "color_palette" if mode == "color" else mode)
            if key != self._key:
                self._key = key
                if not artwork_key:
                    self._loaded_key = key
                    self._source, self._palette = "", list(DEFAULT_PALETTE)
                    self._adaptive = adaptive_palette(self._palette, self.values["background_color"])
                    self.changed.emit()
                    return
        self._request()

    def _request(self) -> None:
        key = self._key
        if not self.values["active"] or key is None or key == self._loaded_key or self._loading:
            return
        cached = self._cache.get(key)
        if cached is not None:
            self._install(key, *cached)
            return
        self._loading = True
        mode, image, artwork, extract = (
            self.values["mode"],
            self.values["image"],
            self.values["artwork"],
            bool(self.values["extract_palette"]),
        )
        data = art_bytes(artwork) if (mode == "album_art" or (mode == "color" and extract)) else b""

        def work() -> object:
            if mode == "image":
                expanded = os.path.expandvars(os.path.expanduser(image))
                url = QUrl.fromLocalFile(expanded).toString()
                return url, _palette_from_file(image)
            source = QImage.fromData(data) if data else QImage()
            url = art_url(artwork) if (mode == "album_art" and data and not source.isNull()) else ""
            return url, artwork_palette(source)

        run_in_worker(
            work, lambda result, failure: self._loaded(key, result, failure), "Unable to load media background"
        )

    def _loaded(self, key: tuple[object, ...], result: object, failure: str) -> None:
        if self._closed or not is_valid_qobject(self):
            return
        self._loading = False
        if isinstance(result, tuple):
            url, palette = cast(tuple[str, list[str]], result)
            self._remember(key, str(url), list(palette))
        else:
            if failure:
                logging.warning("Unable to load media background; using the colour fallback")
            self._remember(key, "", list(DEFAULT_PALETTE))
        if key == self._key:
            cached = self._cache[key]
            self._install(key, *cached)
        else:
            self._request()

    def _remember(self, key: tuple[object, ...], url: str, palette: list[str]) -> None:
        self._cache[key] = (url, palette)
        self._cache.move_to_end(key)
        while len(self._cache) > 8:
            self._cache.popitem(last=False)

    def _install(self, key: tuple[object, ...], url: str, palette: list[str]) -> None:
        if self._closed or not is_valid_qobject(self):
            return
        self._loaded_key = key
        self._source, self._palette = url, list(palette)
        self._adaptive = adaptive_palette(self._palette, self.values["background_color"])
        self.changed.emit()
