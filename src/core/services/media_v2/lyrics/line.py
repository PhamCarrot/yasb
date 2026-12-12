from __future__ import annotations

from PyQt6 import sip
from PyQt6.QtCore import QObject, pyqtProperty, pyqtSignal, pyqtSlot

from core.services.media_v2.lyrics.offsets import LyricsOffsets, offset_key
from core.services.media_v2.lyrics.provider import LyricsQuery
from core.services.media_v2.lyrics.rows import (
    MediaLyricsRows,
    read_player_query,
    resolve_credentials,
    resolve_providers,
)
from core.services.media_v2.lyrics.service import LyricsService, LyricsState
from core.services.media_v2.qobjects import is_valid_qobject


class MediaLyricsLine(QObject):
    changed = pyqtSignal()
    playerChanged = pyqtSignal()
    optionsChanged = pyqtSignal()
    offsetChanged = pyqtSignal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._rows = MediaLyricsRows(self)
        self._player: QObject | None = None
        self._service: LyricsService | None = None
        self._connected = False
        self._closed = False
        self._token = object()
        self._active = False
        self._candidate: LyricsQuery | None = None
        LyricsOffsets.shared().changed.connect(self._offset_changed)
        self._query: LyricsQuery | None = None
        self._association: tuple[str, int] | None = None
        self._watched_query: LyricsQuery | None = None
        self._auto_lookup = True
        self._provider_order: list[str] = ["lrclib", "netease", "better_lyrics"]
        self._prefer_word_timed = True
        self._better_lyrics_enabled = True
        self._musixmatch_enabled = False
        self._musixmatch_api_key = ""
        self._request_spacing_ms = 250
        self._request_timeout_ms = 10000
        self._ready = False
        self._service_ref: list[LyricsService | None] = [None]
        service_ref = self._service_ref
        token = self._token

        def release() -> None:
            if service_ref[0] is not None:
                service_ref[0].unwatch(token)

        self.destroyed.connect(release)

    @pyqtSlot()
    def shutdown(self) -> None:
        self._closed = True
        self._watched_query = None
        self._query = None
        if self._player is not None and not sip.isdeleted(self._player):
            try:
                getattr(self._player, "playerChanged").disconnect(self._player_changed)
            except RuntimeError, TypeError:
                pass
        if self._service is not None:
            self._service.unwatch(self._token)
            if self._connected and is_valid_qobject(self._service):
                try:
                    self._service.changed.disconnect(self._changed)
                except RuntimeError, TypeError:
                    pass
            self._connected = False
        self._rows.set_document(None)
        self._set_ready(False)

    def _get_player(self) -> QObject | None:
        return self._player

    def _set_player(self, player: QObject | None) -> None:
        if player is self._player:
            return
        if self._player is not None and not sip.isdeleted(self._player):
            try:
                getattr(self._player, "playerChanged").disconnect(self._player_changed)
            except RuntimeError, TypeError:
                pass
        if player is not None:
            getattr(player, "playerChanged").connect(self._player_changed)
        self._player = player
        self.playerChanged.emit()
        self._player_changed()

    player = pyqtProperty(QObject, _get_player, _set_player, notify=playerChanged)

    @pyqtProperty(QObject, constant=True)
    def rows(self) -> MediaLyricsRows:
        return self._rows

    def _get_active(self) -> bool:
        return self._active

    def _set_active(self, active: bool) -> None:
        if active == self._active:
            return
        self._active = active
        self._reconcile()

    active = pyqtProperty(bool, _get_active, _set_active, notify=changed)

    def _get_auto_lookup(self) -> bool:
        return self._auto_lookup

    def _set_auto_lookup(self, value: bool) -> None:
        if bool(value) != self._auto_lookup:
            self._auto_lookup = bool(value)
            self.optionsChanged.emit()
            self._reconcile()

    autoLookup = pyqtProperty(bool, _get_auto_lookup, _set_auto_lookup, notify=optionsChanged)

    def _get_provider_order(self) -> list[str]:
        return list(self._provider_order)

    def _set_provider_order(self, value: list[str]) -> None:
        items = [str(item) for item in (value or ())]
        if items != self._provider_order:
            self._provider_order = items
            self._reconfigure_service()
            self.optionsChanged.emit()

    providerOrder = pyqtProperty("QStringList", _get_provider_order, _set_provider_order, notify=optionsChanged)

    def _get_prefer_word_timed(self) -> bool:
        return self._prefer_word_timed

    def _set_prefer_word_timed(self, value: bool) -> None:
        if bool(value) != self._prefer_word_timed:
            self._prefer_word_timed = bool(value)
            self._reconfigure_service()
            self.optionsChanged.emit()

    preferWordTimed = pyqtProperty(bool, _get_prefer_word_timed, _set_prefer_word_timed, notify=optionsChanged)

    def _get_better_lyrics_enabled(self) -> bool:
        return self._better_lyrics_enabled

    def _set_better_lyrics_enabled(self, value: bool) -> None:
        if bool(value) != self._better_lyrics_enabled:
            self._better_lyrics_enabled = bool(value)
            self._reconfigure_service()
            self.optionsChanged.emit()

    betterLyricsEnabled = pyqtProperty(
        bool, _get_better_lyrics_enabled, _set_better_lyrics_enabled, notify=optionsChanged
    )

    def _get_musixmatch_enabled(self) -> bool:
        return self._musixmatch_enabled

    def _set_musixmatch_enabled(self, value: bool) -> None:
        if bool(value) != self._musixmatch_enabled:
            self._musixmatch_enabled = bool(value)
            self._reconfigure_service()
            self.optionsChanged.emit()

    musixmatchEnabled = pyqtProperty(bool, _get_musixmatch_enabled, _set_musixmatch_enabled, notify=optionsChanged)

    def _get_musixmatch_api_key(self) -> str:
        return self._musixmatch_api_key

    def _set_musixmatch_api_key(self, value: str) -> None:
        text = str(value or "")
        if text != self._musixmatch_api_key:
            self._musixmatch_api_key = text
            self._reconfigure_service()
            self.optionsChanged.emit()

    musixmatchApiKey = pyqtProperty(str, _get_musixmatch_api_key, _set_musixmatch_api_key, notify=optionsChanged)

    def _get_request_spacing_ms(self) -> int:
        return self._request_spacing_ms

    def _set_request_spacing_ms(self, value: int) -> None:
        clamped = max(200, min(5000, int(value)))
        if clamped != self._request_spacing_ms:
            self._request_spacing_ms = clamped
            self._reconfigure_service()
            self.optionsChanged.emit()

    requestSpacingMs = pyqtProperty(int, _get_request_spacing_ms, _set_request_spacing_ms, notify=optionsChanged)

    def _get_request_timeout_ms(self) -> int:
        return self._request_timeout_ms

    def _set_request_timeout_ms(self, value: int) -> None:
        clamped = max(1000, min(60000, int(value)))
        if clamped != self._request_timeout_ms:
            self._request_timeout_ms = clamped
            self._reconfigure_service()
            self.optionsChanged.emit()

    requestTimeoutMs = pyqtProperty(int, _get_request_timeout_ms, _set_request_timeout_ms, notify=optionsChanged)

    @pyqtProperty(bool, notify=changed)
    def ready(self) -> bool:
        return self._ready

    def _configure_service(self, service: LyricsService) -> None:
        service.configure(
            providers=resolve_providers(
                self._provider_order,
                self._better_lyrics_enabled,
                self._musixmatch_enabled,
                self._musixmatch_api_key,
            ),
            spacing_ms=self._request_spacing_ms,
            timeout_ms=self._request_timeout_ms,
            credentials=resolve_credentials(self._musixmatch_api_key),
            prefer_word_timed=self._prefer_word_timed,
        )

    def _reconfigure_service(self) -> None:
        if self._service is not None and not self._service.closed:
            self._configure_service(self._service)

    def _owner(self) -> LyricsService:
        if self._service is None or self._service.closed:
            previous = self._service
            if previous is not None and self._connected:
                try:
                    previous.changed.disconnect(self._changed)
                except RuntimeError, TypeError:
                    pass
                self._connected = False
            self._service = LyricsService.shared()
        self._service_ref[0] = self._service
        self._configure_service(self._service)
        if not self._connected:
            self._service.changed.connect(self._changed)
            self._connected = True
        return self._service

    def _offset_changed(self, key: str) -> None:
        if key == offset_key(self._candidate):
            self.offsetChanged.emit()

    @pyqtProperty(int, notify=offsetChanged)
    def offsetMs(self) -> int:
        return LyricsOffsets.shared().get(self._candidate)

    def _player_changed(self) -> None:
        if self._closed:
            return
        association, query, _available = read_player_query(self._player)
        if association != self._association or query != self._candidate:
            if self._query is not None and self._service is not None:
                self._query = None
                self._watched_query = None
                self._service.unwatch(self._token)
        offset_moved = offset_key(query) != offset_key(self._candidate)
        self._association, self._candidate = association, query
        if offset_moved:
            self.offsetChanged.emit()
        self._reconcile()

    def _reconcile(self) -> None:
        if self._closed:
            self._rows.set_document(None)
            self._set_ready(False)
            return
        query = self._candidate if self._active else None
        self._query = query
        watched = query if self._auto_lookup else None
        service_closed = self._service is None or self._service.closed
        if watched != self._watched_query or (watched is not None and service_closed):
            if self._watched_query is not None and self._service is not None:
                self._service.unwatch(self._token)
            self._watched_query = watched
            if watched is not None:
                self._owner().watch(self._token, watched)
        self._render()

    def _changed(self, query: LyricsQuery) -> None:
        if query == self._query:
            self._render()

    def _render(self) -> None:
        if self._closed or not self._active or self._query is None or self._service is None:
            self._rows.set_document(None)
            self._set_ready(False)
            return
        state = self._service.state(self._query) if is_valid_qobject(self._service) else LyricsState()
        document = state.document if state.status == "ready" else None
        timed_doc = document if (document is not None and document.lines) else None
        self._rows.set_document(timed_doc)
        self._set_ready(timed_doc is not None)

    def _set_ready(self, ready: bool) -> None:
        if ready == self._ready:
            return
        self._ready = ready
        self.changed.emit()
