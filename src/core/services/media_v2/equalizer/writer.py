from __future__ import annotations

import logging
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import replace
from typing import ClassVar

from PyQt6.QtCore import QCoreApplication, QObject, pyqtSignal

from core.services.media_v2.equalizer.audio_device import AudioOutputState, DefaultAudioOutputService
from core.services.media_v2.equalizer.config import EqualizerApoConfigManager
from core.services.media_v2.equalizer.state import (
    ApoAppliedState,
    ApoApplyResult,
    ApoTarget,
    ApoWriteOptions,
    ApoWriteRequest,
)
from core.services.media_v2.native.route import NativeApoRoute, NativeAudioState, NativeObservation
from core.services.media_v2.qobjects import is_valid_qobject

logger = logging.getLogger("EqualizerAPO")


class EqualizerApoWriter(QObject):
    """Application-owned scheduler with one state owner per canonical file.

    A single executor also serializes distinct targets. There are few tiny config
    files; retaining one worker is simpler than allocating a pool per popup/file.
    """

    changed = pyqtSignal(str)
    redirected = pyqtSignal(str, str)
    _job_finished = pyqtSignal(object, object)
    _state_finished = pyqtSignal(object)
    _shared: ClassVar[EqualizerApoWriter | None] = None
    _closing: ClassVar[bool] = False

    @classmethod
    def shared(cls) -> EqualizerApoWriter:
        if cls._shared is None or (not cls._closing and (not is_valid_qobject(cls._shared) or cls._shared._closed)):
            cls._shared = cls()
        return cls._shared

    @classmethod
    def shared_instance(cls) -> EqualizerApoWriter | None:
        return cls._shared

    @classmethod
    def close_shared(cls) -> None:
        writer = cls._shared
        if writer is None:
            return
        cls._closing = True
        writer.shutdown()
        writer._executor.shutdown(wait=True, cancel_futures=False)
        writer._running = None
        if cls._shared is writer:
            cls._shared = None
        cls._closing = False

    def __init__(self) -> None:
        super().__init__(QCoreApplication.instance())
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="yasb-equalizer-apo")
        self._targets: dict[str, ApoTarget] = {}
        self._native_routes: dict[str, NativeApoRoute] = {}
        self._pending: OrderedDict[str, ApoWriteRequest] = OrderedDict()
        self._running: ApoWriteRequest | None = None
        self._outputs: dict[DefaultAudioOutputService, Callable[[AudioOutputState], None]] = {}
        self._generation = 0
        self._closed = False
        self._job_finished.connect(self._on_job_finished)
        self._state_finished.connect(self._on_state)
        EqualizerApoConfigManager.subscribe(self._post_state)
        app = QCoreApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self._quit)

    def _quit(self) -> None:
        if type(self)._shared is self:
            type(self).close_shared()
        else:
            self.shutdown()
            self._executor.shutdown(wait=True, cancel_futures=False)

    @property
    def closed(self) -> bool:
        return self._closed

    def target(self, key: str) -> ApoTarget:
        if key not in self._targets:
            self._targets[key] = ApoTarget(applied=EqualizerApoConfigManager.applied_for(key))
        return self._targets[key]

    def _post_state(self, state: ApoAppliedState) -> None:
        try:
            self._state_finished.emit(state)
        except RuntimeError:
            pass

    def claim_draft(self, key: str, token: object, *, notify: bool = True) -> bool:
        target = self.target(key)
        if self._closed or target.draft_owner not in (None, token):
            return False
        target.draft_owner = token
        if notify:
            self.changed.emit(key)
        return True

    def release_draft(self, key: str, token: object) -> None:
        target = self.target(key)
        if target.draft_owner is token:
            target.draft_owner = None
            if not self._closed:
                self.changed.emit(key)

    def _on_state(self, state: ApoAppliedState) -> None:
        if self._closed:
            return
        target = self.target(state.target)
        if target.applied is None or state.revision > target.applied.revision:
            target.applied = state
            self.changed.emit(state.target)

    def queue(
        self,
        key: str,
        gains: tuple[float, ...],
        output: DefaultAudioOutputService,
        manager: EqualizerApoConfigManager,
        options: ApoWriteOptions,
        *,
        draft_target: str | None = None,
        draft_token: object | None = None,
        audio: NativeAudioState | None = None,
        restore: bool = False,
    ) -> bool:
        if self._closed:
            return False
        for stale, callback in tuple(self._outputs.items()):
            if type(stale) is not DefaultAudioOutputService or not stale.closed:
                continue
            try:
                stale.default_output_changed.disconnect(callback)
            except RuntimeError, TypeError:
                pass
            self._outputs.pop(stale, None)
        target = self.target(key)
        if (draft_target is not None or draft_token is not None) and (
            draft_target != key or draft_token is None or target.draft_owner is not draft_token
        ):
            return False
        if target.intent is not None and target.intent.restore and not restore:
            return False  # Restoration is an authoritative-base barrier, not a placeholder intent to edit.
        owner_options = (
            target.intent.options
            if target.intent is not None
            else target.applied.options
            if target.applied is not None
            else None
        )
        if owner_options is not None and (owner_options.processor, owner_options.native) != (
            options.processor,
            options.native,
        ):
            return False
        # Dynamic processing retains the committed manual curve, but manual
        # edits cannot alter it until an explicit Audio action disables learning.
        current_audio = (
            target.intent.audio
            if target.intent is not None
            else target.applied.audio
            if target.applied is not None
            else NativeAudioState()
        )
        if options.processor == "native" and audio is None and current_audio.adaptive and not restore:
            return False
        # Audio actions operate on committed EQ and do not consume its draft lease.
        if audio is None and target.draft_owner is not None and target.draft_owner is not draft_token:
            return False
        if audio is None:
            audio = (
                target.intent.audio
                if target.intent is not None
                else target.applied.audio
                if target.applied is not None
                else NativeAudioState()
            )
        else:
            if options.processor != "native":
                return False
            audio.parameters(gains, 0).pack()
            gains = (
                target.intent.gains
                if target.intent is not None
                else target.applied.gains
                if target.applied is not None
                else gains
            )
        if output not in self._outputs:

            def changed(state: AudioOutputState) -> None:
                self._retarget(output, state)

            self._outputs[output] = changed
            output.default_output_changed.connect(changed)
        self._generation += 1
        request = ApoWriteRequest(
            self._generation, self._generation, gains, output.state, options, manager, key, output, audio, restore
        )
        if draft_target is not None:
            target.draft_owner = None
        self._enqueue(request)
        return True

    def _enqueue(self, request: ApoWriteRequest) -> None:
        target = self.target(request.target)
        if target.intent is not None and target.intent.intent_revision > request.intent_revision:
            return  # A notification may have synchronously committed newer intent.
        request = replace(request, output=request.output_service.state)
        target.intent = request
        target.failed = False
        target.status, target.detail = "Applying…", ""
        self._pending[request.target] = request
        self._pending.move_to_end(request.target)
        self.changed.emit(request.target)
        self._submit_latest()

    def _retarget(self, output: DefaultAudioOutputService, state: AudioOutputState) -> None:
        if self._closed:
            return
        destinations: dict[str, list[ApoWriteRequest]] = {}
        for target in tuple(self._targets.values()):
            request = target.intent
            if request is not None:
                destinations.setdefault(request.manager.target_key(), []).append(request)
        for key, requests in destinations.items():
            if not any(request.output_service is output and request.output != state for request in requests):
                continue
            # Historical installations may now resolve to one file. Keep the
            # latest explicit intent, not whichever target was inserted last.
            request = max(requests, key=lambda item: item.intent_revision)
            target = self.target(key)
            pending = request.generation > target.completed
            for old in requests:
                queued = self._pending.get(old.target)
                if queued is not None and queued.intent_revision <= request.intent_revision:
                    self._pending.pop(old.target)
                if old.target != key:
                    self.target(old.target).intent = None
                    self.redirected.emit(old.target, key)
            request = replace(request, target=key)
            if target.intent is not None and target.intent.intent_revision > request.intent_revision:
                continue
            target.intent = request
            current_output = state if request.output_service is output else request.output_service.state
            if pending or request.output != current_output:
                self._generation += 1
                self._enqueue(replace(request, generation=self._generation, output=current_output))
            else:
                self.changed.emit(key)

    def _submit_latest(self) -> None:
        if self._closed or self._running is not None or not self._pending:
            return
        _key, request = self._pending.popitem(last=False)
        self._running = request
        future = self._executor.submit(self._execute, request)
        future.add_done_callback(lambda done: self._finish_worker(request, done))

    def _execute(self, request: ApoWriteRequest) -> ApoApplyResult:
        if request.options.processor == "native":
            if request.options.native is None:
                return ApoApplyResult("Native DSP unavailable", "Missing native binding options")
            key = request.manager.target_key()
            route = self._native_routes.get(key)
            if route is None:
                route = NativeApoRoute(key, request.options.native)
                self._native_routes[key] = route
            if route.options != request.options.native:
                return ApoApplyResult(
                    "Conflicting native route", "The canonical target already belongs to a different profile or DLL"
                )
            return request.manager.apply(
                request.gains,
                request.output,
                request.options,
                native=route,
                audio=request.audio,
                generation=request.generation,
                restore=request.restore,
            )
        if request.restore:
            return request.manager.apply(request.gains, request.output, request.options, restore=True)
        return request.manager.apply(request.gains, request.output, request.options)

    def observe_native(self, key: str) -> NativeObservation:
        target = self.target(key)
        route = self._native_routes.get(key)
        if self._closed or route is None or target.intent is None:
            return NativeObservation()
        return route.observe(target.intent.generation)

    def _retire_native(self, keep: frozenset[str]) -> None:
        for key in tuple(self._native_routes):
            if key not in keep:
                self._native_routes.pop(key).close()

    def _close_native(self) -> None:
        for route in self._native_routes.values():
            route.close()
        self._native_routes.clear()

    def _finish_worker(self, request: ApoWriteRequest, future: Future[ApoApplyResult]) -> None:
        try:
            result = future.result()
        except Exception as error:
            logger.exception("Equalizer APO update failed")
            result = ApoApplyResult("Equalizer APO — write failed", str(error))
        try:
            self._job_finished.emit(request, result)
        except RuntimeError:
            pass

    def _on_job_finished(self, request: ApoWriteRequest, result: ApoApplyResult) -> None:
        self._running = None
        if self._closed:
            return
        key = request.target
        repair: ApoWriteRequest | None = None
        if result.state is not None:
            self._on_state(result.state)
            if result.state.target != key:
                old = self.target(key)
                new = self.target(result.state.target)
                if old.intent is not None and old.intent.generation == request.generation:
                    old.intent = None
                    if new.intent is None or new.intent.intent_revision < request.intent_revision:
                        new.intent = replace(request, target=result.state.target)
                if new.intent is not None and new.intent.intent_revision > request.intent_revision:
                    # Discovery may move an in-flight older intent onto a file
                    # whose newer explicit intent already finished. Restore it.
                    repair = new.intent
                self.redirected.emit(key, result.state.target)
                key = result.state.target
        target = self.target(key)
        if (
            request.restore
            and result.state is not None
            and target.intent is not None
            and target.intent.generation == request.generation
        ):
            target.intent = replace(target.intent, gains=result.state.gains, audio=result.state.audio, restore=False)
        target.completed = max(target.completed, request.generation)
        if target.intent is not None and target.intent.generation == request.generation:
            target.failed = not result.applied
            target.status, target.detail = result.status, result.detail
        self.changed.emit(key)
        if repair is not None:
            self._generation += 1
            self._enqueue(replace(repair, generation=self._generation, output=repair.output_service.state))
        if self._native_routes:
            keep = frozenset(
                key
                for key, value in self._targets.items()
                if value.intent is not None and value.intent.options.processor == "native"
            )
            self._executor.submit(self._retire_native, keep)
        self._submit_latest()

    def _execute_final(self, request: ApoWriteRequest) -> None:
        try:
            self._execute(request)
        except Exception:
            logger.exception("Equalizer APO update failed during shutdown")

    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        pending = tuple(self._pending.values())
        self._pending.clear()
        EqualizerApoConfigManager.unsubscribe(self._post_state)
        for output, callback in self._outputs.items():
            try:
                output.default_output_changed.disconnect(callback)
            except RuntimeError, TypeError:
                pass
        self._outputs.clear()
        for request in pending:
            if not request.restore:
                self._executor.submit(self._execute_final, request)
        self._executor.submit(self._close_native)
        self._executor.shutdown(wait=False, cancel_futures=False)
        for key in tuple(self._targets):
            self.changed.emit(key)
