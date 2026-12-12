import time
from dataclasses import replace

from PyQt6.QtCore import QObject, QTimer, pyqtProperty, pyqtSignal, pyqtSlot

from core.services.media.art import art_url
from core.services.media.media import MediaService
from core.services.media.model import MediaSessionState, MediaState, Timeline
from core.utils.qml import qml_property
from core.utils.win32.aumid import activate_app_by_aumid

MIN_POSITION_INTERVAL_MS = 50
REPEAT_NAMES = {0: "none", 1: "track", 2: "list"}


def _presentation(session: MediaSessionState | None) -> object:
    if session is None:
        return None
    return (
        session.player,
        session.metadata,
        session.playback,
        session.metadata_ready,
        session.seek_revision,
        session.duration,
        session.is_seekable,
    )


def _sample(timeline: Timeline) -> Timeline:
    return replace(timeline, position=0.0)


class NowPlaying(QObject):
    """The player Windows shows as current, or the one picked with switchSession()."""

    playerChanged = pyqtSignal()
    positionChanged = pyqtSignal()
    positionIntervalChanged = pyqtSignal()
    sessionsChanged = pyqtSignal()
    actionFinished = pyqtSignal(str, str, bool)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._service = MediaService.instance()
        self._state = MediaState()
        self._player: MediaSessionState | None = None
        self._presented: object = None
        self._sessions_key: object = None
        self._anchor = (0.0, 0.0)
        self._ticker = QTimer(self)
        self._ticker.setInterval(1000)
        self._ticker.timeout.connect(self.positionChanged)
        self._service.changed.connect(self._on_changed)
        self._service.action_finished.connect(self.actionFinished)
        self._on_changed(self._service.state)

    @pyqtSlot(object)
    def _on_changed(self, state: MediaState) -> None:
        predicted = self.position
        self._state = state
        player = state.active
        previous = self._player
        position_jumped = False
        if player is not None and previous is not None and player.session_id == previous.session_id:
            if not player.is_playing:
                position_jumped = player.position != previous.position
            else:
                position_jumped = abs(player.position - predicted) > 0.5
        timeline_moved = (
            player is None
            or previous is None
            or _sample(player.timeline) != _sample(previous.timeline)
            or position_jumped
        )
        self._player = player
        self._anchor = (player.position if player else 0.0, time.monotonic())
        sessions_key = (
            tuple(
                (
                    s.player,
                    s.metadata.title,
                    s.metadata.artist,
                    s.metadata.album,
                    s.metadata.subtitle,
                    s.playback.state,
                )
                for s in state.usable_sessions
            ),
            state.manual_session_id,
        )
        if sessions_key != self._sessions_key:
            self._sessions_key = sessions_key
            self.sessionsChanged.emit()
        presented = (_presentation(player), len(state.usable_sessions), state.manual_session_id, state.error)
        if presented != self._presented:
            self._presented = presented
            self.playerChanged.emit()
            self.positionChanged.emit()
        elif timeline_moved:
            self.positionChanged.emit()
        if player is not None and player.is_playing and player.timeline.known:
            if not self._ticker.isActive():
                self._ticker.start()
        else:
            self._ticker.stop()

    def _get_position_interval(self) -> int:
        return self._ticker.interval()

    def _set_position_interval(self, value: int) -> None:
        value = max(value, MIN_POSITION_INTERVAL_MS)
        if value != self._ticker.interval():
            self._ticker.setInterval(value)
            self.positionIntervalChanged.emit()

    positionInterval = pyqtProperty(int, _get_position_interval, _set_position_interval, notify=positionIntervalChanged)

    @qml_property(bool, notify=playerChanged)
    def available(self) -> bool:
        return self._player is not None

    @qml_property(int, notify=playerChanged)
    def sessionCount(self) -> int:
        return len(self._state.usable_sessions)

    @qml_property(str, notify=playerChanged)
    def sessionId(self) -> str:
        return self._player.session_id if self._player else ""

    @qml_property(str, notify=playerChanged)
    def trackIdentity(self) -> str:
        player = self._player
        if player is None:
            return ""
        return f"{player.session_id}{player.metadata.title.strip()}{player.metadata.track_number or ''}"

    @qml_property(str, notify=playerChanged)
    def error(self) -> str:
        return self._state.error

    @qml_property(str, notify=playerChanged)
    def appId(self) -> str:
        return self._player.player.app_id if self._player else ""

    @qml_property(str, notify=playerChanged)
    def appName(self) -> str:
        return self._player.player.application_name if self._player else ""

    @qml_property(str, notify=playerChanged)
    def process(self) -> str:
        return self._service.process(self._player.player.app_id) if self._player else ""

    @qml_property(str, notify=playerChanged)
    def title(self) -> str:
        return self._player.title if self._player else ""

    @qml_property(str, notify=playerChanged)
    def artist(self) -> str:
        return self._player.artist if self._player else ""

    @qml_property(str, notify=playerChanged)
    def albumTitle(self) -> str:
        return self._player.album if self._player else ""

    @qml_property(str, notify=playerChanged)
    def thumbnail(self) -> str:
        return art_url(self._player.artwork.content_hash) if self._player else ""

    @qml_property(bool, notify=playerChanged)
    def playing(self) -> bool:
        return self._player.is_playing if self._player else False

    @qml_property(str, notify=playerChanged)
    def playbackState(self) -> str:
        return self._player.playback.state.value if self._player else ""

    @qml_property(bool, notify=playerChanged)
    def metadataReady(self) -> bool:
        return self._player.metadata_ready if self._player else False

    @qml_property(int, notify=playerChanged)
    def seekRevision(self) -> int:
        revision = self._player.seek_revision if self._player else None
        return -1 if revision is None else revision

    @qml_property(float, notify=positionChanged)
    def position(self) -> float:
        player = self._player
        if player is None:
            return 0.0
        position, at = self._anchor
        if player.is_playing and player.timeline.known:
            position += (time.monotonic() - at) * player.playback.rate
        position = max(position, 0.0)
        return min(position, player.duration) if player.duration else position

    @qml_property(bool, notify=positionChanged)
    def timelineKnown(self) -> bool:
        return self._player.timeline.known if self._player else False

    @qml_property(float, notify=playerChanged)
    def playbackRate(self) -> float:
        return self._player.playback.rate if self._player else 1.0

    @qml_property(float, notify=playerChanged)
    def duration(self) -> float:
        return (self._player.duration or 0.0) if self._player else 0.0

    @qml_property(bool, notify=playerChanged)
    def canPlayPause(self) -> bool:
        return self._player.capabilities.can_play_pause if self._player else False

    @qml_property(bool, notify=playerChanged)
    def canPrevious(self) -> bool:
        return self._player.capabilities.can_previous if self._player else False

    @qml_property(bool, notify=playerChanged)
    def canNext(self) -> bool:
        return self._player.capabilities.can_next if self._player else False

    @qml_property(bool, notify=playerChanged)
    def canSeek(self) -> bool:
        return self._player.is_seekable if self._player else False

    @qml_property(bool, notify=playerChanged)
    def canShuffle(self) -> bool:
        return self._player.capabilities.can_shuffle if self._player else False

    @qml_property(bool, notify=playerChanged)
    def canRepeat(self) -> bool:
        return self._player.capabilities.can_repeat if self._player else False

    @qml_property(bool, notify=playerChanged)
    def shuffle(self) -> bool:
        return bool(self._player.playback.shuffle) if self._player else False

    @qml_property(str, notify=playerChanged)
    def repeat(self) -> str:
        return REPEAT_NAMES.get(self._player.playback.repeat or 0, "none") if self._player else "none"

    @qml_property(str, notify=sessionsChanged)
    def manualSessionId(self) -> str:
        return self._state.manual_session_id or ""

    @qml_property(bool, notify=sessionsChanged)
    def pinned(self) -> bool:
        return self._state.manual_session_id is not None

    @qml_property("QVariantList", notify=sessionsChanged)
    def sessions(self) -> list[dict[str, object]]:
        return [
            {
                "sessionId": session.session_id,
                "appId": session.player.app_id,
                "appName": session.player.application_name,
                "title": session.title,
                "artist": session.artist,
                "album": session.album,
                "subtitle": session.metadata.subtitle,
                "playing": session.is_playing,
            }
            for session in self._state.usable_sessions
        ]

    @pyqtSlot()
    def playPause(self) -> None:
        if self._player:
            self._service.play_pause(self._player.session_id)
        elif not self._state.ready:
            self._service.refresh()

    @pyqtSlot()
    def previous(self) -> None:
        if self._player:
            self._service.previous(self._player.session_id)
        elif not self._state.ready:
            self._service.refresh()

    @pyqtSlot()
    def next(self) -> None:
        if self._player:
            self._service.next(self._player.session_id)
        elif not self._state.ready:
            self._service.refresh()

    @pyqtSlot(float)
    def seek(self, seconds: float) -> None:
        player = self._player
        if player and player.is_seekable:
            self._service.seek(player.session_id, seconds, player.seek_revision)

    @pyqtSlot()
    def toggleShuffle(self) -> None:
        if self._player:
            self._service.toggle_shuffle(self._player.session_id)

    @pyqtSlot()
    def cycleRepeat(self) -> None:
        if self._player:
            self._service.cycle_repeat(self._player.session_id)

    @pyqtSlot(int)
    def switchSession(self, direction: int) -> None:
        if not self._state.ready:
            self._service.refresh()
        self._service.switch(direction)

    @pyqtSlot(str)
    def selectSession(self, session_id: str) -> None:
        self._service.select_session(session_id or None)

    @pyqtSlot()
    def automaticSelection(self) -> None:
        if not self._state.ready:
            self._service.refresh()
        self._service.select_session(None)

    @pyqtSlot()
    def refresh(self) -> None:
        self._service.refresh()

    @pyqtSlot()
    def openApp(self) -> None:
        if self._player:
            app_id = self._player.player.app_id
            activate_app_by_aumid(app_id, fallback_process_name=self._service.process(app_id) or None)
