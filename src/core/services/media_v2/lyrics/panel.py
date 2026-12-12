from __future__ import annotations

from typing import Any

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


class MediaLyrics(QObject):
    changed = pyqtSignal()
    playerChanged = pyqtSignal()
    optionsChanged = pyqtSignal()
    offsetChanged = pyqtSignal()
    documentReplaced = pyqtSignal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._rows = MediaLyricsRows(self)
        self._player: QObject | None = None
        self._service: LyricsService | None = None
        self._connected = False
        self._closed = False
        self._token = object()
        self._active = False
        self._shown = False
        self._leaving = False
        self._present = False
        self._candidate: LyricsQuery | None = None
        LyricsOffsets.shared().changed.connect(self._offset_changed)
        self._query: LyricsQuery | None = None
        self._association: tuple[str, int] | None = None
        self._watched_query: LyricsQuery | None = None
        self._rendered_query: LyricsQuery | None = None
        self._manual_query: LyricsQuery | None = None
        self._auto_lookup = True
        self._provider_order: list[str] = ["lrclib", "netease", "better_lyrics"]
        self._prefer_word_timed = True
        self._better_lyrics_enabled = True
        self._musixmatch_enabled = False
        self._musixmatch_api_key = ""
        self._request_spacing_ms = 250
        self._request_timeout_ms = 10000
        self._message = "Nothing playing"
        self._has_text = False
        self._retry_visible = False
        self._retry_enabled = False
        self._retry_text = "Retry"
        self._tooltip = ""
        self._description = ""
        self._seek_identity: list[Any] = []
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
        self._leaving = True
        self._watched_query = None
        self._manual_query = None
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
        if active:
            self._leaving = False
        elif self._active and self._shown:
            self._leaving = True
        self._active = active
        self._reconcile()

    active = pyqtProperty(bool, _get_active, _set_active, notify=changed)

    def _get_shown(self) -> bool:
        return self._shown

    def _set_shown(self, shown: bool) -> None:
        if shown == self._shown:
            return
        self._shown = shown
        if not shown:
            self._leaving = False
        self._reconcile()

    shown = pyqtProperty(bool, _get_shown, _set_shown, notify=changed)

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

    @pyqtProperty(int, notify=changed)
    def documentId(self) -> int:
        return self._rows.documentId

    @pyqtProperty(str, notify=changed)
    def message(self) -> str:
        return self._message

    @pyqtProperty(bool, notify=changed)
    def hasText(self) -> bool:
        return self._has_text

    @pyqtProperty(bool, notify=changed)
    def retryVisible(self) -> bool:
        return self._retry_visible

    @pyqtProperty(bool, notify=changed)
    def retryEnabled(self) -> bool:
        return self._retry_enabled

    @pyqtProperty(str, notify=changed)
    def retryText(self) -> str:
        return self._retry_text

    @pyqtProperty(str, notify=changed)
    def toolTip(self) -> str:
        return self._tooltip

    @pyqtProperty(str, notify=changed)
    def description(self) -> str:
        return self._description

    @pyqtProperty("QVariantList", notify=changed)
    def seekIdentity(self) -> list[Any]:
        return list(self._seek_identity)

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

    def _read(self, name: str) -> Any:
        player = self._player
        return player.property(name) if player is not None and not sip.isdeleted(player) else None

    def _offset_changed(self, key: str) -> None:
        if key == offset_key(self._candidate):
            self.offsetChanged.emit()

    @pyqtProperty(int, notify=offsetChanged)
    def offsetMs(self) -> int:
        return LyricsOffsets.shared().get(self._candidate)

    @pyqtSlot(int)
    def nudgeOffset(self, delta: int) -> None:
        offsets = LyricsOffsets.shared()
        offsets.set(self._candidate, offsets.get(self._candidate) + delta)

    @pyqtSlot()
    def resetOffset(self) -> None:
        LyricsOffsets.shared().set(self._candidate, 0)

    def _player_changed(self) -> None:
        if self._closed:
            return
        association, query, available = read_player_query(self._player)
        if association != self._association or query != self._candidate:
            self._manual_query = None
            if self._query is not None and self._service is not None:
                self._query = None
                self._watched_query = None
                self._service.unwatch(self._token)
        self._present = available
        offset_moved = offset_key(query) != offset_key(self._candidate)
        self._association, self._candidate = association, query
        if offset_moved:
            self.offsetChanged.emit()
        self._seek_identity = (
            [association[0], association[1]]
            if association is not None and available and bool(self._read("canSeek"))
            else []
        )
        self._reconcile()

    def _reconcile(self) -> None:
        if self._closed:
            return
        query = self._candidate if self._active and self._shown else None
        if query != self._query:
            self._query = query
        watched = query if (self._auto_lookup or query == self._manual_query) else None
        service_closed = self._service is None or self._service.closed
        if watched != self._watched_query or watched is not None and service_closed:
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
        if self._leaving or self._closed:
            return
        state = (
            self._service.state(self._query) if self._service is not None and self._query is not None else LyricsState()
        )
        document = state.document if state.status == "ready" else None
        previous_doc = self._rows.document
        replaced = (
            document is not None
            and document is not previous_doc
            and self._rendered_query == self._query
            and bool(document.lines)
            and previous_doc is not None
            and bool(previous_doc.lines)
        )
        changed = self._rows.set_document(document)
        self._rendered_query = self._query if document is not None else None
        self._has_text = bool(document and (document.lines or document.plain))
        manual_idle = self._active and not self._auto_lookup and self._query is not None and state.status == "idle"
        if document and document.instrumental:
            message = "Instrumental"
        elif self._candidate is None:
            message = "Reading track metadata…" if self._present else "Nothing playing"
        elif manual_idle:
            message = "Automatic lyrics lookup is off"
        else:
            message = {
                "idle": "Select Lyrics to look up this track",
                "loading": "Searching lyrics…",
                "missing": "No lyrics found",
                "error": "Could not load lyrics",
                "ready": "No lyrics found",
            }[state.status]
        if state.detail and state.status in ("missing", "error"):
            message += "\n" + state.detail[:256]
        self._message = message
        provenance = "\n".join((document.source, *document.warnings)) if document else state.detail
        self._tooltip = provenance
        self._description = ("Timed lyrics" if document and document.lines else "Plain lyrics") + "\n" + provenance
        can_query = self._query is not None and bool(self._query.artist)
        self._retry_text = "Search" if manual_idle else "Retry"
        self._retry_enabled = can_query and (manual_idle or state.status != "loading")
        self._retry_visible = self._active and (manual_idle or state.status in ("missing", "error"))
        self.changed.emit()
        if changed and replaced:
            self.documentReplaced.emit()

    @pyqtSlot()
    def retry(self) -> None:
        if self._query is not None:
            self._manual_query = self._query
            owner = self._owner()
            if self._watched_query is None:
                self._watched_query = self._query
                owner.watch(self._token, self._query)
            else:
                owner.retry(self._query)
