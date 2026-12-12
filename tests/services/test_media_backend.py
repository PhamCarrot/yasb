# pyright: reportPrivateUsage=false

import asyncio
import threading
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest

from core.services.media import windows
from core.services.media.backend import MediaBackend
from core.services.media.model import Capabilities, Metadata, Playback, PlaybackState, Player, Timeline


class Source:
    def __init__(self, *, failure: str = "", gate: asyncio.Event | None = None) -> None:
        self.failure = failure
        self.gate = gate
        self.entered = asyncio.Event()
        self.emit: Callable[[str, str | None, Any], None] = self.ignore_event
        self.starts = 0
        self.closes = 0
        self.reads: list[str] = []
        self.refreshes: list[str] = []
        self.actions: list[tuple[str, str, Any]] = []

    @staticmethod
    def ignore_event(kind: str, session_id: str | None, payload: Any) -> None:
        pass

    async def start(self, emit: Callable[[str, str | None, Any], None]) -> None:
        self.starts += 1
        self.emit = emit
        self.entered.set()
        if self.gate is not None:
            await self.gate.wait()
        if self.failure:
            raise RuntimeError(self.failure)

    def populate(self) -> None:
        self.emit("sessions", None, (Player("same-id", "test.app", "Test player"),))
        self.emit(
            "playback", "same-id", Playback(PlaybackState.PLAYING, capabilities=Capabilities(can_play_pause=True))
        )
        self.emit("timeline", "same-id", Timeline(position=5, duration=100, known=True))
        self.emit("metadata", "same-id", None)

    async def metadata(self, session_id: str) -> Metadata:
        self.reads.append(session_id)
        return Metadata(title="Current track")

    async def invoke(self, session_id: str, action: str, value: Any = None) -> bool:
        self.actions.append((session_id, action, value))
        return True

    def refresh(self, session_id: str) -> None:
        self.refreshes.append(session_id)

    def close(self) -> None:
        self.closes += 1


@pytest.mark.parametrize("retry", ["refresh", "start"])
def test_default_source_is_replaced_after_startup_failure(monkeypatch: pytest.MonkeyPatch, retry: str) -> None:
    async def run() -> None:
        failed, replacement = Source(failure="manager unavailable"), Source()
        sources = iter((failed, replacement))
        monkeypatch.setattr(windows, "WindowsMediaSource", lambda: next(sources))
        backend = MediaBackend(autostart=False)
        try:
            await backend.start()
            assert not backend.state.ready
            assert backend.state.error == "manager unavailable"
            assert failed.closes == 1

            if retry == "refresh":
                backend.refresh()
            await backend.start()
            assert backend.state.ready
            assert backend.state.error == ""
            assert failed.starts == replacement.starts == 1
        finally:
            await backend.aclose()
        assert failed.closes == replacement.closes == 1

    asyncio.run(run())


def test_concurrent_start_and_refresh_share_startup_when_one_waiter_is_cancelled() -> None:
    async def run() -> None:
        gate = asyncio.Event()
        source = Source(gate=gate)
        backend = MediaBackend(source, autostart=False)
        waiters = [asyncio.create_task(backend.start()) for _ in range(10)]
        try:
            await asyncio.wait_for(source.entered.wait(), 2)
            waiters[0].cancel()
            with pytest.raises(asyncio.CancelledError):
                await waiters[0]
            for _ in range(20):
                backend.refresh()
            assert source.starts == 1
            assert not backend.state.ready
            gate.set()
            await asyncio.gather(*waiters[1:])
            assert backend.state.ready
        finally:
            await backend.aclose()
        assert source.closes == 1
        assert not backend._tasks

    asyncio.run(run())


def test_factory_failure_can_be_retried() -> None:
    async def run() -> None:
        source = Source()
        creations = 0

        def factory() -> Source:
            nonlocal creations
            creations += 1
            if creations == 1:
                raise RuntimeError("construction failed")
            return source

        backend = MediaBackend(source_factory=factory, autostart=False)
        try:
            await backend.start()
            assert backend.state.error == "construction failed"
            backend.refresh()
            await backend.start()
            assert backend.state.ready and not backend.state.error
            assert creations == 2
        finally:
            await backend.aclose()
        assert source.closes == 1

    asyncio.run(run())


def test_native_partial_subscription_failure_is_cleaned_before_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    async def run() -> None:
        class Manager:
            def __init__(self, fail: bool) -> None:
                self.fail = fail
                self.removed: list[tuple[str, int]] = []

            def add_sessions_changed(self, callback: Callable[..., Any]) -> int:
                return 1

            def add_current_session_changed(self, callback: Callable[..., Any]) -> int:
                if self.fail:
                    raise RuntimeError("subscription failed")
                return 2

            def remove_sessions_changed(self, token: int) -> None:
                self.removed.append(("sessions", token))

            def remove_current_session_changed(self, token: int) -> None:
                self.removed.append(("current", token))

            def get_sessions(self) -> tuple[()]:
                return ()

        failed, replacement = Manager(True), Manager(False)
        managers = iter((failed, replacement))

        class Request:
            @staticmethod
            async def request_async() -> Manager:
                return next(managers)

        monkeypatch.setattr(windows, "SessionManager", Request)
        backend = MediaBackend(autostart=False)
        try:
            await backend.start()
            assert backend.state.error == "subscription failed"
            assert failed.removed == [("sessions", 1)]
            backend.refresh()
            await backend.start()
            assert backend.state.ready
            assert not replacement.removed
        finally:
            await backend.aclose()
        assert failed.removed == [("sessions", 1)]
        assert replacement.removed == [("current", 2), ("sessions", 1)]
        assert not backend._tasks

    asyncio.run(run())


def test_injected_source_without_factory_preserves_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    async def run() -> None:
        def forbidden_factory() -> Source:
            pytest.fail("An injected source must not fall back to native Windows media")

        monkeypatch.setattr(windows, "WindowsMediaSource", forbidden_factory)
        source = Source(failure="injected failure")
        backend = MediaBackend(source, autostart=False)
        try:
            await backend.start()
            backend.refresh()
            await backend.start()
            assert not backend.state.ready
            assert backend.state.error == "injected failure"
            assert source.starts == source.closes == 1
        finally:
            await backend.aclose()
        assert source.closes == 1

    asyncio.run(run())


def test_retired_events_and_metadata_cannot_reach_reused_session_id() -> None:
    async def run() -> None:
        startup_gate, metadata_gate, reading = asyncio.Event(), asyncio.Event(), asyncio.Event()

        class DelayedMetadata(Source):
            async def metadata(self, session_id: str) -> Metadata:
                self.reads.append(session_id)
                reading.set()
                try:
                    await metadata_gate.wait()
                except asyncio.CancelledError:
                    await metadata_gate.wait()  # Simulate a native operation completing after cancellation.
                return Metadata(title="Retired track")

        failed = DelayedMetadata(failure="partial startup failed", gate=startup_gate)
        replacement = Source()
        backend = MediaBackend(failed, source_factory=lambda: replacement, autostart=False, clock=lambda: 0.0)
        errors: list[str] = []

        def on_error(sid: str, message: str) -> None:
            errors.append(message)

        backend.error_occurred.connect(on_error)
        startup = asyncio.create_task(backend.start())
        try:
            await asyncio.wait_for(failed.entered.wait(), 2)
            failed.populate()
            await asyncio.wait_for(reading.wait(), 2)
            old_read = backend._records["same-id"].metadata_task
            assert old_read is not None
            assert backend.select_session("same-id")
            assert backend._timer is not None
            startup_gate.set()
            await startup
            assert not backend.state.sessions
            assert backend.state.manual_session_id is None
            assert backend._timer is None
            backend.refresh()
            await backend.start()
            replacement.populate()
            await asyncio.sleep(0)
            current = backend.state

            failed.emit("sessions", None, (Player("retired-id", "old.app", "Retired"),))
            failed.emit("error", "same-id", "late source error")
            failed.emit("timeline", "same-id", Timeline(position=99, duration=100, known=True))
            failed.emit("metadata", "same-id", None)
            metadata_gate.set()
            await old_read
            assert backend.state == current
            assert backend.state.active is not None
            assert backend.state.active.metadata.title == "Current track"
            assert errors == ["partial startup failed"]
            assert failed.refreshes == []
            assert replacement.reads == replacement.refreshes == ["same-id"]
        finally:
            startup_gate.set()
            metadata_gate.set()
            await backend.aclose()
        assert failed.closes == replacement.closes == 1
        assert not backend._tasks

    asyncio.run(run())


def test_queued_work_from_failed_startup_never_dispatches_to_replacement() -> None:
    async def run() -> None:
        queued: list[asyncio.Task[bool]] = []

        class PublishingFailure(Source):
            async def start(self, emit: Callable[[str, str | None, Any], None]) -> None:
                await super().start(emit)
                self.populate()
                queued.append(backend.play_pause())
                raise RuntimeError("failed after initial inventory")

        failed, replacement = PublishingFailure(), Source()
        backend = MediaBackend(failed, source_factory=lambda: replacement, autostart=False)
        try:
            await backend.start()
            await backend.start()
            replacement.populate()
            await asyncio.sleep(0)
            assert len(queued) == 1
            assert queued[0].cancelled()
            assert failed.reads == failed.actions == []
            assert replacement.actions == []
            assert replacement.reads == ["same-id"]
            assert backend.state.ready
        finally:
            await backend.aclose()

    asyncio.run(run())


@pytest.mark.parametrize("action_fails", [False, True])
def test_late_action_result_or_error_does_not_notify_replacement(action_fails: bool) -> None:
    async def run() -> None:
        startup_gate, action_gate, invoked = asyncio.Event(), asyncio.Event(), asyncio.Event()

        class DelayedAction(Source):
            async def invoke(self, session_id: str, action: str, value: Any = None) -> bool:
                self.actions.append((session_id, action, value))
                invoked.set()
                try:
                    await action_gate.wait()
                except asyncio.CancelledError:
                    await action_gate.wait()
                if action_fails:
                    raise RuntimeError("retired action error")
                return True

        failed = DelayedAction(failure="startup failed", gate=startup_gate)
        replacement = Source()
        backend = MediaBackend(failed, source_factory=lambda: replacement, autostart=False)
        finished: list[tuple[str, str, bool]] = []

        def on_finished(sid: str, action: str, accepted: bool) -> None:
            finished.append((sid, action, accepted))

        backend.action_finished.connect(on_finished)
        startup = asyncio.create_task(backend.start())
        try:
            await asyncio.wait_for(failed.entered.wait(), 2)
            failed.populate()
            action = backend.play_pause()
            await asyncio.wait_for(invoked.wait(), 2)
            startup_gate.set()
            await startup
            await backend.start()
            replacement.populate()
            await asyncio.sleep(0)
            refreshes = list(replacement.refreshes)
            action_gate.set()
            assert await action is not action_fails
            assert not finished
            assert not backend.state.error
            assert replacement.refreshes == refreshes
            assert not replacement.actions
        finally:
            startup_gate.set()
            action_gate.set()
            await backend.aclose()
        assert not backend._tasks

    asyncio.run(run())


@pytest.mark.parametrize("fail_after_cancel", [False, True])
def test_close_during_startup_cannot_resurrect_backend(fail_after_cancel: bool) -> None:
    async def run() -> None:
        gate = asyncio.Event()

        class LateStartup(Source):
            async def start(self, emit: Callable[[str, str | None, Any], None]) -> None:
                try:
                    await super().start(emit)
                except asyncio.CancelledError:
                    await gate.wait()
                self.populate()
                if fail_after_cancel:
                    raise RuntimeError("late startup failure")

        source = LateStartup(gate=gate)
        backend = MediaBackend(source, autostart=False)
        waiter = asyncio.create_task(backend.start())
        await asyncio.wait_for(source.entered.wait(), 2)
        backend.close()
        gate.set()
        await asyncio.gather(waiter, return_exceptions=True)
        await backend.aclose()
        backend.refresh()
        await backend.start()
        assert not backend.state.ready
        assert not backend.state.sessions
        assert not backend.state.error
        assert source.starts == source.closes == 1
        assert not backend._tasks
        assert backend._timer is None

    asyncio.run(run())


def test_close_before_autostart_does_not_construct_source() -> None:
    async def run() -> None:
        def forbidden_factory() -> Source:
            pytest.fail("Shutdown must cancel the pending autostart")

        backend = MediaBackend(source_factory=forbidden_factory)
        await backend.aclose()
        assert not backend._tasks
        assert not backend.state.ready

    asyncio.run(run())


def test_healthy_refresh_preserves_source_and_manual_selection() -> None:
    async def run() -> None:
        source = Source()
        backend = MediaBackend(source, autostart=False)
        try:
            await backend.start()
            source.populate()
            await asyncio.sleep(0)
            assert backend.select_session("same-id")
            source.emit("error", "same-id", "transient sample error")
            backend.refresh()
            await backend.start()
            await asyncio.sleep(0)
            assert backend.state.ready and not backend.state.error
            assert backend.state.manual_session_id == "same-id"
            assert source.starts == 1 and source.closes == 0
            assert source.reads == ["same-id", "same-id"]
        finally:
            await backend.aclose()
        assert source.closes == 1

    asyncio.run(run())


def test_duplicate_metadata_refresh_preserves_timeline_until_timeline_event() -> None:
    async def run() -> None:
        class DuplicateMetadataSource(Source):
            def __init__(self) -> None:
                super().__init__()
                self.metadata_values = iter(
                    (
                        Metadata(title="Same song", artist="First artist", album="Album", track_number=1),
                        Metadata(title="Same song", artist="Second artist", album="Album", track_number=1),
                    )
                )

            async def metadata(self, session_id: str) -> Metadata:
                self.reads.append(session_id)
                return next(self.metadata_values)

        source = DuplicateMetadataSource()
        backend = MediaBackend(source, autostart=False, clock=lambda: 0.0)
        try:
            await backend.start()
            source.emit("sessions", None, (Player("same-id", "test.app", "Test player"),))
            source.emit("playback", "same-id", Playback(PlaybackState.PLAYING))
            source.emit("timeline", "same-id", Timeline(position=42, duration=100, known=True))
            source.emit("metadata", "same-id", None)
            await asyncio.sleep(0)
            assert backend.state.active is not None and backend.state.active.metadata_ready

            first = backend.state.active
            assert first is not None
            assert first.artist == "First artist"
            assert first.position == 42
            first_revision = first.seek_revision

            source.emit("metadata", "same-id", None)
            await asyncio.sleep(0)
            second = backend.state.active
            assert second is not None
            assert second.artist == "Second artist"
            assert second.seek_revision != first_revision
            assert second.position == 42

            source.emit("timeline", "same-id", Timeline(position=7, duration=100, known=True))
            assert backend.state.active is not None and backend.state.active.position == 7
        finally:
            await backend.aclose()

    asyncio.run(run())


def test_windows_source_post_snapshots_loop_before_concurrent_close() -> None:
    class Loop:
        def call_soon_threadsafe(self, callback: Callable[..., Any], *args: Any) -> None:
            callback(*args)

    class RaceSource(windows.WindowsMediaSource):
        def __init__(self) -> None:
            self._block_first_loop_read = True
            self.loop_read = threading.Event()
            self.release_loop_read = threading.Event()
            self.close_started = threading.Event()
            self.close_finished = threading.Event()
            super().__init__()

        def __getattribute__(self, name: str) -> Any:
            if name == "_loop" and object.__getattribute__(self, "_block_first_loop_read"):
                object.__setattr__(self, "_block_first_loop_read", False)
                object.__getattribute__(self, "loop_read").set()
                object.__getattribute__(self, "release_loop_read").wait(1)
                return object.__getattribute__(self, name)
            return object.__getattribute__(self, name)

        def close(self) -> None:
            self.close_started.set()
            super().close()
            self.close_finished.set()

    source = RaceSource()
    source._loop = Loop()  # type: ignore[assignment]
    errors: list[BaseException] = []

    def post() -> None:
        try:
            source._post(lambda: None)
        except BaseException as error:
            errors.append(error)

    worker = threading.Thread(target=post)
    worker.start()
    assert source.loop_read.wait(1)
    closer = threading.Thread(target=source.close)
    closer.start()
    assert source.close_started.wait(1)
    assert not source.close_finished.wait(0.1)
    source.release_loop_read.set()
    worker.join(1)
    closer.join(1)
    assert not worker.is_alive()
    assert not closer.is_alive()
    assert errors == []


class FakeSource:
    def __init__(self) -> None:
        self.emit: Callable[..., None] = lambda *_: None
        self.metadata_values = {"one": Metadata(title="First", artist="Artist"), "two": Metadata(title="Second")}
        self.calls: list[tuple[str, str, Any]] = []
        self.closed = 0

    async def start(self, emit: Callable[..., None]) -> None:
        self.emit = emit

    async def metadata(self, session_id: str) -> Metadata:
        return self.metadata_values[session_id]

    async def invoke(self, session_id: str, action: str, value: Any = None) -> bool:
        self.calls.append((session_id, action, value))
        return True

    def refresh(self, session_id: str) -> None:
        pass

    def close(self) -> None:
        self.closed += 1


async def populate(backend: MediaBackend, source: FakeSource) -> None:
    await backend.start()
    # Same application, two distinct native sessions: do not collapse by AUMID.
    source.emit("sessions", None, (Player("one", "same.app", "Player"), Player("two", "same.app", "Player")))
    for sid in ("one", "two"):
        source.emit(
            "playback",
            sid,
            Playback(PlaybackState.PAUSED, capabilities=Capabilities(can_play_pause=True, can_repeat=True)),
        )
        source.emit("metadata", sid, None)
    await asyncio.sleep(0)


def test_commands_keep_original_target_and_wait_for_observed_state() -> None:
    async def run() -> None:
        source = FakeSource()
        backend = MediaBackend(source, autostart=False)
        await populate(backend, source)
        assert backend.select_session("one")
        action = backend.play_pause()
        assert backend.select_session("two")
        assert await action
        assert source.calls == [("one", "play_pause", None)]
        assert all(not session.is_playing for session in backend.state.sessions)
        source.emit("timeline", "two", Timeline(position=1.0, duration=10.0, known=True))
        source.emit("playback", "two", Playback(PlaybackState.PLAYING))
        assert backend.state.active is not None and backend.state.active.is_playing
        await backend.aclose()
        await backend.aclose()
        assert source.closed == 1
        assert not backend._tasks
        assert backend._timer is None
        source.emit("sessions", None, (Player("late", "app", "Late"),))
        assert backend.state.sessions == ()

    asyncio.run(run())


def test_removed_session_cannot_publish_delayed_metadata() -> None:
    async def run() -> None:
        pending: asyncio.Future[Metadata] = asyncio.get_running_loop().create_future()

        class DelayedSource(FakeSource):
            async def metadata(self, session_id: str) -> Metadata:
                return await pending

        source = DelayedSource()
        backend = MediaBackend(source, autostart=False)
        await backend.start()
        source.emit("sessions", None, (Player("one", "app", "Player"),))
        source.emit("metadata", "one", None)
        await asyncio.sleep(0)
        source.emit("sessions", None, ())
        await asyncio.sleep(0)
        assert pending.cancelled()
        assert backend.state.sessions == ()
        await backend.aclose()

    asyncio.run(run())


class SeekSource(Source):
    def __init__(self) -> None:
        super().__init__()
        self.value = Metadata(title="Same title")
        self.pending: asyncio.Future[Metadata] | None = None

    async def metadata(self, session_id: str) -> Metadata:
        return await self.pending if self.pending is not None else self.value

    def populate(self) -> None:
        super().populate()
        self.emit("playback", "same-id", Playback(PlaybackState.PAUSED, capabilities=Capabilities(can_seek=True)))


def test_pending_and_failed_metadata_disable_seek_without_erasing_presentation() -> None:
    async def run() -> None:
        source = SeekSource()
        backend = MediaBackend(source, autostart=False)
        try:
            await backend.start()
            source.populate()
            await asyncio.sleep(0)
            original = backend.state.active
            assert original is not None and original.is_seekable
            assert await backend.seek(20)
            source.actions.clear()
            source.pending = asyncio.get_running_loop().create_future()
            source.emit("metadata", "same-id", None)
            pending = backend.state.active
            assert pending is not None and pending.metadata == original.metadata
            assert not pending.is_seekable
            assert not await backend.seek(30)
            source.pending.set_exception(RuntimeError("metadata unavailable"))
            await asyncio.sleep(0)
            source.emit("timeline", "same-id", Timeline(position=7, duration=100, known=True))
            source.emit("playback", "same-id", Playback(PlaybackState.PAUSED, capabilities=Capabilities(can_seek=True)))
            failed = backend.state.active
            assert failed is not None and failed.metadata_ready and not failed.artwork_pending
            assert failed.metadata == original.metadata and not failed.is_seekable
            assert not await backend.seek(40)
            assert source.actions == []
        finally:
            await backend.aclose()

    asyncio.run(run())


@pytest.mark.parametrize("replacement", ["progressive", "album", "artwork-error", "readd", "closed", "source"])
def test_seek_tokens_retire_queued_and_captured_gestures(replacement: str) -> None:
    async def run() -> None:
        source = SeekSource()
        if replacement == "album":
            source.value = replace(source.value, album="Original album")
        backend = MediaBackend(source, source_factory=lambda: source, autostart=False, clock=lambda: 0)
        try:
            await backend.start()
            source.populate()
            await asyncio.sleep(0)
            old = backend.state.active
            assert old is not None and old.seek_revision is not None
            queued = backend.seek(12)
            if replacement == "readd":
                source.emit("sessions", None, ())
                source.populate()
            elif replacement == "closed":
                source.emit("playback", "same-id", Playback(PlaybackState.CLOSED))
                source.populate()
            elif replacement == "source":
                backend._retire_source()
                await backend.start()
                source.populate()
            else:
                source.value = replace(
                    old.metadata,
                    track_number=1 if replacement == "progressive" else 0,
                    album="New album" if replacement == "album" else "",
                    artwork_error="thumbnail failed" if replacement == "artwork-error" else "",
                )
                source.emit("metadata", "same-id", None)
            await asyncio.sleep(0)
            assert queued.cancelled() if replacement == "source" else not await queued
            new = backend.state.active
            assert new is not None and new.seek_revision is not None and new.seek_revision != old.seek_revision
            if replacement == "album":
                assert new.duration is None  # Known album A -> B still resets the timeline.
            elif replacement in ("progressive", "artwork-error"):
                assert new.timeline == old.timeline
            assert not await backend.seek(20, expected_revision=old.seek_revision)
            source.emit("timeline", "same-id", Timeline(position=7, duration=100, known=True))
            assert await backend.seek(30, expected_revision=new.seek_revision)
            assert source.actions == [("same-id", "seek", 30)]
        finally:
            await backend.aclose()

    asyncio.run(run())


def test_failed_read_recovery_revalidates_only_new_gestures() -> None:
    async def run() -> None:
        source = SeekSource()
        backend = MediaBackend(source, autostart=False)
        try:
            await backend.start()
            source.populate()
            await asyncio.sleep(0)
            old = backend.state.active
            assert old is not None and old.seek_revision is not None
            source.pending = asyncio.get_running_loop().create_future()
            source.emit("metadata", "same-id", None)
            await asyncio.sleep(0)
            source.pending.set_exception(RuntimeError("read failed"))
            await asyncio.sleep(0)
            source.pending = None
            source.emit("metadata", "same-id", None)
            await asyncio.sleep(0)
            fresh = backend.state.active
            assert fresh is not None and fresh.is_seekable
            assert fresh.metadata == old.metadata and fresh.seek_revision != old.seek_revision
            assert not await backend.seek(60, expected_revision=old.seek_revision)
            assert await backend.seek(40)
            assert source.actions == [("same-id", "seek", 40)]
        finally:
            await backend.aclose()

    asyncio.run(run())


def test_selection_prefers_pin_then_playing_then_previous_then_controllable() -> None:
    async def run() -> None:
        source = Source()
        backend = MediaBackend(source, autostart=False)
        try:
            await backend.start()
            source.emit(
                "sessions",
                None,
                (Player("idle", "a.app", "A"), Player("control", "b.app", "B"), Player("music", "b.app", "B")),
            )
            assert backend.state.active_session_id == "idle"
            source.emit("playback", "control", Playback(PlaybackState.PAUSED, capabilities=Capabilities(can_next=True)))
            assert backend.state.active_session_id == "idle"
            source.emit("playback", "music", Playback(PlaybackState.PLAYING))
            assert backend.state.active_session_id == "music"
            source.emit("playback", "music", Playback(PlaybackState.PAUSED))
            assert backend.state.active_session_id == "music"
            assert backend.select_session("idle")
            source.emit(
                "playback", "control", Playback(PlaybackState.PLAYING, capabilities=Capabilities(can_next=True))
            )
            assert (backend.state.active_session_id, backend.state.manual_session_id) == ("idle", "idle")
            source.emit("playback", "idle", Playback(PlaybackState.CLOSED))
            assert (backend.state.active_session_id, backend.state.manual_session_id) == ("control", None)
            assert not backend.select_session("idle")
            assert backend.select_session("music")
            assert backend.select_session(None)
            assert (backend.state.active_session_id, backend.state.manual_session_id) == ("control", None)
            assert backend.switch_session(1)
            assert backend.state.manual_session_id == "music"
            source.emit("sessions", None, (Player("control", "b.app", "B"),))
            assert (backend.state.active_session_id, backend.state.manual_session_id) == ("control", None)
        finally:
            await backend.aclose()

    asyncio.run(run())


@pytest.mark.parametrize(("winerror", "reported"), [(-2147024875, False), (-2147467259, True)])
def test_a_player_still_starting_is_not_reported_as_an_error(winerror: int, reported: bool) -> None:
    async def run() -> None:
        class Starting(Source):
            async def metadata(self, session_id: str) -> Metadata:
                raise OSError(None, "not ready", None, winerror)

        source = Starting()
        backend = MediaBackend(source, autostart=False)
        errors: list[tuple[str, str]] = []

        def record(session_id: str, message: str) -> None:
            errors.append((session_id, message))

        backend.error_occurred.connect(record)
        try:
            await backend.start()
            source.populate()
            await asyncio.sleep(0)
            active = backend.state.active
            assert active is not None and not active.artwork_pending
            assert bool(errors) is reported
            assert bool(backend.state.error) is reported
        finally:
            await backend.aclose()

    asyncio.run(run())


def test_windows_adapter_prefers_current_session_when_two_sessions_play(monkeypatch: pytest.MonkeyPatch) -> None:
    async def run() -> None:
        class FakeTimeline:
            start_time = None
            end_time = None
            position = None
            min_seek_time = None
            max_seek_time = None
            last_updated_time = None

        class FakeControls:
            is_play_pause_toggle_enabled = True
            is_play_enabled = True
            is_pause_enabled = True
            is_next_enabled = True
            is_previous_enabled = True
            is_playback_position_enabled = False
            is_shuffle_enabled = False
            is_repeat_enabled = False

        class FakePlaybackInfo:
            def __init__(self, status: int) -> None:
                self.playback_status = status
                self.controls = FakeControls()
                self.playback_rate = 1.0
                self.is_shuffle_active = False
                self.auto_repeat_mode = 0

        class FakeSession:
            def __init__(self, app_id: str, title: str, playing: bool) -> None:
                self.source_app_user_model_id = app_id
                self._title = title
                self._playing = playing
                self._token = 0

            def add_media_properties_changed(self, _cb: Any) -> int:
                self._token += 1
                return self._token

            def add_playback_info_changed(self, _cb: Any) -> int:
                self._token += 1
                return self._token

            def add_timeline_properties_changed(self, _cb: Any) -> int:
                self._token += 1
                return self._token

            def remove_media_properties_changed(self, _token: int) -> None:
                pass

            def remove_playback_info_changed(self, _token: int) -> None:
                pass

            def remove_timeline_properties_changed(self, _token: int) -> None:
                pass

            def get_playback_info(self) -> FakePlaybackInfo:
                return FakePlaybackInfo(4 if self._playing else 5)

            def get_timeline_properties(self) -> FakeTimeline:
                return FakeTimeline()

            async def try_get_media_properties_async(self) -> Any:
                class Props:
                    title = self._title
                    artist = "Artist"
                    album_title = ""
                    album_artist = ""
                    subtitle = ""
                    track_number = 0
                    album_track_count = 0
                    genres: tuple[str, ...] = ()
                    thumbnail = None

                return Props()

        s1 = FakeSession("app1", "First", True)
        s2 = FakeSession("app2", "Second", True)

        class Manager:
            def add_sessions_changed(self, _cb: Any) -> int:
                return 1

            def add_current_session_changed(self, _cb: Any) -> int:
                return 2

            def remove_sessions_changed(self, _token: int) -> None:
                pass

            def remove_current_session_changed(self, _token: int) -> None:
                pass

            def get_sessions(self) -> tuple[FakeSession, FakeSession]:
                return (s1, s2)

            def get_current_session(self) -> FakeSession:
                return s2

        class Request:
            @staticmethod
            async def request_async() -> Manager:
                return Manager()

        def resolve_name(app_id: str) -> str:
            return app_id

        monkeypatch.setattr(windows, "SessionManager", Request)
        monkeypatch.setattr(windows, "resolve_source_app_name", resolve_name)
        backend = MediaBackend(autostart=False)
        try:
            await backend.start()
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            active = backend.state.active
            assert active is not None and active.player.app_id == "app2"
            first_sid = next(s.session_id for s in backend.state.sessions if s.player.app_id == "app1")
            assert backend.select_session(first_sid)
            assert backend.state.active_session_id == first_sid
            assert backend.select_session(None)
            unpinned = backend.state.active
            assert unpinned is not None and unpinned.player.app_id == "app2"
        finally:
            await backend.aclose()

    asyncio.run(run())
