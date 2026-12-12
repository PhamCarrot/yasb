import ctypes
import logging
import sys

from PyQt6 import sip
from PyQt6.QtCore import QObject, QPoint, QRectF, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtQuick import QQuickWindow

from core.utils.win32.bindings.dwmapi import DwmSetWindowAttribute
from core.utils.win32.composition import BackdropWindow, host_backdrop_supported
from core.utils.win32.constants import (
    DWMWA_BORDER_COLOR,
    DWMWA_COLOR_DEFAULT,
    DWMWA_COLOR_NONE,
    DWMWA_WINDOW_CORNER_PREFERENCE,
    DWMWCP_ROUND,
    DWMWCP_ROUNDSMALL,
)

ROUND_RADIUS = {"normal": 8.0, "small": 4.0}


def border_color_value(color: str) -> int:
    if color == "None":
        return DWMWA_COLOR_NONE
    if color.lower() == "system":
        return DWMWA_COLOR_DEFAULT
    return int(color[7:] + color[5:7] + color[3:5] + color[1:3], base=16)


def corner_radius(blur: bool, round_corners: bool, round_corners_type: str) -> float:
    if not blur or not round_corners or sys.getwindowsversion().build < 22000:
        return 0.0
    return ROUND_RADIUS["normal" if round_corners_type == "normal" else "small"]


class MediaPopupShell(QObject):
    windowChanged = pyqtSignal()
    optionsChanged = pyqtSignal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._window: QQuickWindow | None = None
        self._blur = True
        self._round_corners = True
        self._round_corners_type = "normal"
        self._border_color = "System"
        self._backdrop: BackdropWindow | None = None
        self._backdrop_ref: list[BackdropWindow | None] = [None]
        backdrop_ref = self._backdrop_ref

        def release() -> None:
            if backdrop_ref[0] is not None:
                backdrop_ref[0].close()

        self.destroyed.connect(release)

    @pyqtSlot()
    def shutdown(self) -> None:
        self._close_backdrop()
        if self._window is not None and not sip.isdeleted(self._window):
            try:
                self._window.widthChanged.disconnect(self._follow)
                self._window.heightChanged.disconnect(self._follow)
            except RuntimeError, TypeError:
                pass
        self._window = None

    def _get_window(self) -> QQuickWindow | None:
        return self._window

    def _set_window(self, window: QQuickWindow | None) -> None:
        if window is self._window:
            return
        self._close_backdrop()
        if self._window is not None and not sip.isdeleted(self._window):
            try:
                self._window.widthChanged.disconnect(self._follow)
                self._window.heightChanged.disconnect(self._follow)
            except RuntimeError, TypeError:
                pass
        self._window = window
        if window is not None:
            window.widthChanged.connect(self._follow)
            window.heightChanged.connect(self._follow)
        self.windowChanged.emit()

    window = pyqtProperty(QQuickWindow, _get_window, _set_window, notify=windowChanged)

    def _get_blur(self) -> bool:
        return self._blur

    def _set_blur(self, value: bool) -> None:
        if value != self._blur:
            self._blur = value
            if not value:
                self._close_backdrop()
            self.optionsChanged.emit()

    blur = pyqtProperty(bool, _get_blur, _set_blur, notify=optionsChanged)

    def _get_round_corners(self) -> bool:
        return self._round_corners

    def _set_round_corners(self, value: bool) -> None:
        if value != self._round_corners:
            self._round_corners = value
            self.optionsChanged.emit()

    roundCorners = pyqtProperty(bool, _get_round_corners, _set_round_corners, notify=optionsChanged)

    def _get_round_corners_type(self) -> str:
        return self._round_corners_type

    def _set_round_corners_type(self, value: str) -> None:
        if value != self._round_corners_type:
            self._round_corners_type = value
            self.optionsChanged.emit()

    roundCornersType = pyqtProperty(str, _get_round_corners_type, _set_round_corners_type, notify=optionsChanged)

    def _get_border_color(self) -> str:
        return self._border_color

    def _set_border_color(self, value: str) -> None:
        if value != self._border_color:
            self._border_color = value
            self.optionsChanged.emit()

    borderColor = pyqtProperty(str, _get_border_color, _set_border_color, notify=optionsChanged)

    @pyqtProperty(float, notify=optionsChanged)
    def cornerRadius(self) -> float:
        return corner_radius(self._blur, self._round_corners, self._round_corners_type)

    @pyqtSlot(float, float, result="QRectF")
    def workArea(self, x: float, y: float) -> QRectF:
        screen = QGuiApplication.screenAt(QPoint(round(x), round(y)))
        if screen is None and self._window is not None:
            screen = self._window.screen()
        return QRectF(screen.availableGeometry()) if screen is not None else QRectF()

    @pyqtSlot(float, float, result="QRectF")
    def screenArea(self, x: float, y: float) -> QRectF:
        screen = QGuiApplication.screenAt(QPoint(round(x), round(y)))
        if screen is None and self._window is not None:
            screen = self._window.screen()
        return QRectF(screen.geometry()) if screen is not None else QRectF()

    @pyqtSlot(int, int, int, int, int, int, str, str, str, int, int, result="QPoint")
    def place(
        self,
        ax: int,
        ay: int,
        aw: int,
        ah: int,
        pw: int,
        ph: int,
        edge: str,
        alignment: str,
        direction: str,
        offset_top: int,
        offset_left: int,
    ) -> QPoint:
        cx, cy = ax + aw / 2, ay + ah / 2
        screen = self.screenArea(cx, cy).toRect()
        area = self.workArea(cx, cy).toRect()
        if edge == "left":
            x = ax + aw + offset_top
            y = ay + offset_left
            if alignment == "right":
                y += ah - ph
            elif alignment == "center":
                y += (ah - ph) // 2
        elif edge == "right":
            x = ax - pw - offset_top
            y = ay + offset_left
            if alignment == "right":
                y += ah - ph
            elif alignment == "center":
                y += (ah - ph) // 2
        else:
            x = ax + offset_left
            if alignment == "right":
                x += aw - pw
            elif alignment == "center":
                x += (aw - pw) // 2
            up = direction == "up" or edge == "bottom"
            y = ay - ph - offset_top if up else ay + ah + offset_top
        if screen.width() > 0 and screen.height() > 0:
            x = max(screen.x(), min(x, screen.x() + screen.width() - 1 - pw))
            y = max(screen.y(), min(y, screen.y() + screen.height() - 1 - ph))
        if area.width() > 0 and area.height() > 0:
            x = max(area.x(), min(x, area.x() + area.width() - pw))
            y = max(area.y(), min(y, area.y() + area.height() - ph))
        return QPoint(round(x), round(y))

    @pyqtSlot()
    def apply(self) -> None:
        window = self._window
        if window is None or not self._blur or QGuiApplication.platformName() == "offscreen":
            return
        if host_backdrop_supported() and self._backdrop is None:
            try:
                self._backdrop = BackdropWindow(window)
                self._backdrop_ref[0] = self._backdrop
            except OSError:
                logging.exception("Could not blur behind the Media V2 popup")
        self._follow()
        if self._round_corners and sys.getwindowsversion().build >= 22000:
            hwnd = int(window.winId())
            preference = ctypes.c_int(DWMWCP_ROUND if self._round_corners_type == "normal" else DWMWCP_ROUNDSMALL)
            color = ctypes.c_uint(border_color_value(self._border_color))
            try:
                DwmSetWindowAttribute(
                    hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(preference), ctypes.sizeof(preference)
                )
                DwmSetWindowAttribute(hwnd, DWMWA_BORDER_COLOR, ctypes.byref(color), ctypes.sizeof(color))
            except Exception as error:
                logging.debug("Failed to apply settings: %s", error)

    def _follow(self) -> None:
        window, backdrop = self._window, self._backdrop
        if window is None or backdrop is None or backdrop.closed:
            return
        area = QRectF(0, 0, window.width(), window.height())
        backdrop.set_shapes(area, [(area, self.cornerRadius)])

    def _close_backdrop(self) -> None:
        if self._backdrop is not None:
            self._backdrop.close()
            self._backdrop = None
            self._backdrop_ref[0] = None
