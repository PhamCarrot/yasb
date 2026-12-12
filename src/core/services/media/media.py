import asyncio
import contextlib
import logging
import threading
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QCoreApplication, QObject, Qt, pyqtSignal
from winrt.runtime import ApartmentType, init_apartment

from core.services.media.art import keep_art
from core.services.media.backend import MediaBackend, MediaSource
from core.services.media.model import MediaState
from core.utils.win32.aumid_process import get_process_name_for_aumid

logger = logging.getLogger("WindowsMedia")

NEXT_REPEAT_MODE = {0: 2, 2: 1, 1: 0}


def _windows_source() -> MediaSource:
    from core.services.media.windows import WindowsMediaSource

    return WindowsMediaSource()


class MediaService(QObject):
    """Watches the Windows media sessions on a thread of its own. Everything that touches WinRT runs there or
    on WinRT's callback threads; the UI only gets MediaState, which never changes once made."""

    changed = pyqtSignal(object)
    action_finished = pyqtSignal(str, str, bool)
    _instance: MediaService | None = None

    @classmethod
    def instance(cls) -> MediaService:
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(
        self,
        source_factory: Callable[[], MediaSource] = _windows_source,
        *,
        retry_delay: float = 1.0,
        max_retry_delay: float = 30.0,
    ) -> None:
        super().__init__()
        self.state = MediaState()
        self._source_factory = source_factory
        self._retry_delay = max(0.01, retry_delay)
        self._max_retry_delay = max(self._retry_delay, max_retry_delay)
        self._processes: dict[str, str] = {}
        self._loop = asyncio.new_event_loop()
        self._stop = asyncio.Event()
        self._backend: MediaBackend | None = None
        self._thread = threading.Thread(target=self._run, name="MediaService", daemon=True)
        self._thread.start()
        app = QCoreApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.stop)

    def stop(self) -> None:
        with contextlib.suppress(RuntimeError):
            self._loop.call_soon_threadsafe(self._stop.set)
        self._thread.join(2)

    def process(self, app_id: str) -> str:
        return self._processes.get(app_id, "")

    def play_pause(self, session_id: str) -> None:
        self._call(lambda backend: backend.play_pause(session_id))

    def previous(self, session_id: str) -> None:
        self._call(lambda backend: backend.previous(session_id))

    def next(self, session_id: str) -> None:
        self._call(lambda backend: backend.next(session_id))

    def seek(self, session_id: str, seconds: float, revision: int | None = None) -> None:
        self._call(lambda backend: backend.seek(seconds, expected_revision=revision, session_id=session_id))

    def toggle_shuffle(self, session_id: str) -> None:
        def toggle(backend: MediaBackend) -> None:
            session = next((s for s in backend.state.sessions if s.session_id == session_id), None)
            if session is not None:
                backend.set_shuffle(not session.playback.shuffle, session_id)

        self._call(toggle)

    def cycle_repeat(self, session_id: str) -> None:
        def cycle(backend: MediaBackend) -> None:
            session = next((s for s in backend.state.sessions if s.session_id == session_id), None)
            if session is not None:
                backend.set_repeat(NEXT_REPEAT_MODE.get(session.playback.repeat or 0, 0), session_id)

        self._call(cycle)

    def select_session(self, session_id: str | None) -> None:
        self._call(lambda backend: backend.select_session(session_id))

    def switch(self, direction: int) -> None:
        self._call(lambda backend: backend.switch_session(direction))

    def refresh(self) -> None:
        self._call(lambda backend: backend.refresh())

    def _call(self, action: Callable[[MediaBackend], Any]) -> None:
        def run() -> None:
            backend = self._backend
            if backend is not None and not backend.closed:
                if not backend.state.ready:
                    backend.refresh()
                action(backend)

        with contextlib.suppress(RuntimeError):
            self._loop.call_soon_threadsafe(run)

    def _run(self) -> None:
        asyncio.set_event_loop(self._loop)
        try:
            init_apartment(ApartmentType.MULTI_THREADED)
            self._loop.run_until_complete(self._watch())
        except Exception:
            logger.exception("The media service stopped")
        finally:
            self._loop.close()

    async def _watch(self) -> None:
        backend = MediaBackend(source_factory=self._source_factory, autostart=False)
        backend.state_changed.connect(self._publish, Qt.ConnectionType.DirectConnection)
        backend.action_finished.connect(self.action_finished.emit, Qt.ConnectionType.DirectConnection)
        self._backend = backend
        try:
            delay = self._retry_delay
            while not self._stop.is_set():
                await backend.start()
                if backend.state.ready or self._stop.is_set():
                    break
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(self._stop.wait(), timeout=delay)
                delay = min(self._max_retry_delay, delay * 2)
            if not self._stop.is_set():
                await self._stop.wait()
        finally:
            self._backend = None
            await backend.aclose()

    def _publish(self, state: MediaState) -> None:
        for session in state.sessions:
            app_id = session.player.app_id
            if app_id not in self._processes:
                try:
                    self._processes[app_id] = get_process_name_for_aumid(app_id) or ""
                except Exception:
                    logger.debug("Could not find the process of %s", app_id, exc_info=True)
                    self._processes[app_id] = ""
        keep_art({s.artwork.content_hash: s.artwork.data for s in state.sessions if s.artwork.content_hash})
        self.state = state
        self.changed.emit(state)
