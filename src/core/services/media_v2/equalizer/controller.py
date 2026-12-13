from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from PyQt6.QtCore import QObject, pyqtSignal

from core.services.media_v2.equalizer.audio_device import AudioOutputState, DefaultAudioOutputService
from core.services.media_v2.equalizer.config import EqualizerApoConfigManager, validate_gains
from core.services.media_v2.equalizer.state import (
    FREQUENCIES,
    ApoAppliedState,
    ApoTarget,
    ApoWriteOptions,
)
from core.services.media_v2.equalizer.writer import EqualizerApoWriter
from core.services.media_v2.native.route import NativeAudioState, NativeObservation, canonical, native_parameters
from core.services.media_v2.qobjects import is_valid_qobject

logger = logging.getLogger("EqualizerAPO")


class EqualizerApoController(QObject):
    """A view's editing state and lease on the application's shared APO writer."""

    status_changed = pyqtSignal(str, str)
    committed_changed = pyqtSignal(object)
    applied_changed = pyqtSignal(object)
    draft_changed = pyqtSignal()

    def __init__(
        self,
        options: Any,
        parent: QObject | None = None,
        *,
        output_service: DefaultAudioOutputService | None = None,
        manager: Any = None,
    ) -> None:
        super().__init__(parent)
        self.options = options
        self.apo_options = getattr(
            options,
            "apo",
            SimpleNamespace(
                enabled=False,
                auto_preamp=True,
                preamp_db=0.0,
                write_debounce_ms=100,
                manage_include=False,
            ),
        )
        self.enabled = getattr(options, "backend", "visual") == "equalizer_apo" and bool(self.apo_options.enabled)
        self._native_profile: str | None = None
        if self.enabled and getattr(self.apo_options, "processor", "graphic_eq") == "native":
            from core.config import get_config_dir

            self._native_profile = canonical(get_config_dir())
        self._manager: EqualizerApoConfigManager = manager or EqualizerApoConfigManager()
        self._output = output_service or DefaultAudioOutputService.instance()
        self._ensure_output_service()
        self._writer = EqualizerApoWriter.shared() if self.enabled else None
        self._target = ""
        self._editing_gains = (0.0,) * len(FREQUENCIES)
        self._applied: ApoAppliedState | None = None
        self._dirty = False
        self._draft_token = object()
        self._draft_target: str | None = None
        self._draft_writer: EqualizerApoWriter | None = None
        self._draft_base: ApoAppliedState | None = None
        self._visual_committed = self._editing_gains
        self._write_failed = False
        self._closed = False
        if self._writer is not None and is_valid_qobject(self._writer) and not self._writer.closed:
            self._writer.changed.connect(self._on_owner_changed)
            self._writer.redirected.connect(self._redirected)
            self._output.request_refresh()

    @property
    def output_state(self) -> AudioOutputState:
        self._ensure_output_service()
        return self._output.state

    @property
    def gains(self) -> tuple[float, ...]:
        return self._editing_gains

    @property
    def editing_gains(self) -> tuple[float, ...]:
        return self._editing_gains

    @property
    def applied_gains(self) -> tuple[float, ...] | None:
        return self._applied.gains if self._applied is not None else None

    @property
    def applied_state(self) -> ApoAppliedState | None:
        return self._applied

    @property
    def pending(self) -> bool:
        writer = self._ensure_writer()
        if writer is None:
            return self._dirty
        target = writer.target(self._target)
        intent, applied = target.intent, target.applied
        same_values = False
        if intent is not None and applied is not None:
            if intent.options.processor == "native":
                try:
                    wanted = native_parameters(
                        intent.gains, intent.audio, intent.options.auto_preamp, intent.options.preamp_db
                    )
                    saved = native_parameters(
                        applied.gains, applied.audio, applied.options.auto_preamp, applied.options.preamp_db
                    )
                    same_values = wanted.pack()[16:] == saved.pack()[16:]
                except ValueError:
                    pass
            else:
                same_values = intent.gains == applied.gains
        return (
            self._dirty
            or target.failed
            or bool(
                intent
                and (
                    intent.generation > target.completed
                    or applied is None
                    or not same_values
                    or (intent.output, intent.options) != (applied.output, applied.options)
                )
            )
        )

    @property
    def write_failed(self) -> bool:
        return self._write_failed

    @property
    def has_draft(self) -> bool:
        return self._dirty

    @property
    def draft_identity(self) -> object | None:
        return self._draft_token if self._dirty else None

    @property
    def writer_available(self) -> bool:
        return not self.enabled or self._ensure_writer() is not None

    @property
    def draft_available(self) -> bool:
        writer = self._ensure_writer()
        if writer is None:
            return not self.enabled
        target = writer.target(self._target)
        requested = ApoWriteOptions.snapshot(self.apo_options, native_profile=self._native_profile)
        owner = (
            target.intent.options
            if target.intent is not None
            else target.applied.options
            if target.applied is not None
            else None
        )
        return target.draft_owner in (None, self._draft_token) and (
            owner is None or (owner.processor, owner.native) == (requested.processor, requested.native)
        )

    @staticmethod
    def _settled_base(target: ApoTarget) -> ApoAppliedState | None:
        applied, intent = target.applied, target.intent
        if applied is None or target.failed:
            return None
        if intent is not None and (
            intent.generation > target.completed
            or (intent.gains, intent.options, intent.output, intent.audio)
            != (applied.gains, applied.options, applied.output, applied.audio)
        ):
            return None
        return applied

    @property
    def draft_needs_review(self) -> bool:
        writer = self._ensure_writer()
        key = self._draft_target
        if writer is None or key is None or key != self._manager.target_key():
            return False
        target = writer.target(key)
        if writer is self._draft_writer and target.draft_owner is self._draft_token:
            return False
        base = self._draft_base
        return base is None or self._settled_base(target) != base or EqualizerApoConfigManager.applied_for(key) != base

    def _ensure_output_service(self) -> None:
        if type(self._output) is DefaultAudioOutputService and (
            not is_valid_qobject(self._output) or self._output.closed
        ):
            self._output = DefaultAudioOutputService.instance()

    def _disconnect_writer(self, writer: EqualizerApoWriter) -> None:
        if not is_valid_qobject(writer):
            return
        try:
            writer.changed.disconnect(self._on_owner_changed)
            writer.redirected.disconnect(self._redirected)
        except RuntimeError, TypeError:
            pass

    def _ensure_writer(self) -> EqualizerApoWriter | None:
        if not self.enabled or self._closed:
            return None
        writer = self._writer
        shared = EqualizerApoWriter.shared_instance()
        if writer is not None and writer is shared and is_valid_qobject(writer) and not writer.closed:
            return writer
        if writer is not None:
            self._disconnect_writer(writer)
        if shared is None or not is_valid_qobject(shared) or shared.closed:
            self._writer = None
            return None
        self._writer = shared
        shared.changed.connect(self._on_owner_changed)
        shared.redirected.connect(self._redirected)
        return shared

    def reconnect_writer(self) -> None:
        if self._closed or not self.enabled:
            return
        EqualizerApoWriter.shared()
        if self._ensure_writer() is None:
            self.status_changed.emit("Equalizer APO writer unavailable", "Retry when the current writer has drained.")
        elif self._dirty:
            self.status_changed.emit("", "")
        else:
            self._on_owner_changed(self._target, force=True)
        self.draft_changed.emit()

    def review_custom(self) -> None:
        if self.draft_needs_review:
            self.discard_custom()
            self.status_changed.emit("Review the current curve", "Edit again to create a fresh draft.")

    def _bind(self) -> None:
        self._ensure_output_service()
        self._target = self._manager.target_key()

    def _authorize_destination(self) -> bool:
        key = self._manager.target_key()
        writer = self._ensure_writer()
        if self.enabled and writer is None:
            return False
        if writer is not None:
            target = writer.target(key)
            owner = (
                target.intent.options
                if target.intent is not None
                else target.applied.options
                if target.applied is not None
                else None
            )
            requested = ApoWriteOptions.snapshot(self.apo_options, native_profile=self._native_profile)
            if owner is not None and (owner.processor, owner.native) != (requested.processor, requested.native):
                return False
            current_audio = (
                target.intent.audio
                if target.intent is not None
                else target.applied.audio
                if target.applied is not None
                else NativeAudioState()
            )
            if (
                target.draft_owner not in (None, self._draft_token)
                or (target.intent is not None and target.intent.restore)
                or self._requires_restore(target)
                or (requested.processor == "native" and current_audio.adaptive)
            ):
                return False
        self._target = key
        return True

    def start(self, gains: Sequence[float]) -> None:
        if self._closed:
            return
        self._visual_committed = validate_gains(gains)
        self._bind()
        writer = self._ensure_writer()
        if writer is not None:
            target = writer.target(self._target)
            current_options = (
                target.intent.options
                if target.intent is not None
                else target.applied.options
                if target.applied is not None
                else None
            )
            requested = ApoWriteOptions.snapshot(self.apo_options, native_profile=self._native_profile)
            if current_options is not None and (current_options.processor, current_options.native) != (
                requested.processor,
                requested.native,
            ):
                self.status_changed.emit(
                    "Conflicting audio processor",
                    "This canonical configuration target already has a different processor/profile owner.",
                )
                return
        if writer is not None and writer.target(self._target).intent is not None:
            self._on_owner_changed(self._target, force=True)
        elif writer is not None and (applied := writer.target(self._target).applied) is not None:
            self._editing_gains = applied.gains
            writer.queue(self._target, applied.gains, self._output, self._manager, applied.options)
            self._on_owner_changed(self._target, force=True)
        else:
            if writer is not None and (
                self._native_profile is not None
                or self._target.startswith("unresolved:")
                or Path(self._target).exists()
            ):
                self._editing_gains = validate_gains(gains)
                self._queue_write(restore=True)
            else:
                self.apply_preset(gains)
            if writer is not None:
                self._on_owner_changed(self._target, force=True)

    def apply_preset(self, gains: Sequence[float]) -> bool:
        if self._closed or not self._authorize_destination():
            return False
        values = validate_gains(gains)
        if self.enabled:
            if self.draft_needs_review or not self._admit_draft() or not self._queue_write(gains=values):
                return False
        else:
            self._editing_gains = self._visual_committed = values
            self._dirty = False
            self.committed_changed.emit(values)
        self.draft_changed.emit()
        return True

    def update_custom(
        self, gains: Sequence[float], *, final: bool = False, expected_draft: object | None = None
    ) -> bool:
        """Edit only a draft, including slider release; final no longer writes."""
        accepted, _identity = self.edit_custom(gains, expected_draft=expected_draft)
        return accepted

    def edit_custom(
        self, gains: Sequence[float], *, expected_draft: object | None = None
    ) -> tuple[bool, object | None]:
        """Return the lease of this edit even if a synchronous observer replaces it."""
        if self._closed or not self._authorize_destination():
            return False, None
        writer = self._ensure_writer()
        if expected_draft is not None and (
            self.draft_identity is not expected_draft
            or self.enabled
            and (
                writer is None
                or self._draft_writer is not writer
                or self._draft_target != self._target
                or writer.target(self._target).draft_owner is not expected_draft
            )
        ):
            return False, None
        if self._draft_target is not None and self._draft_target != self._target:
            self.discard_custom()
            return False, None
        if not self._admit_draft(notify=True):
            return False, None
        values = validate_gains(gains)
        target = writer.target(self._target) if writer is not None else None
        baseline = self._committed_gains(target)
        if values == baseline:
            self.discard_custom()
            return True, None
        if not self._dirty:
            self._draft_token = object()
        self._editing_gains = values
        self._dirty = True
        identity = self._draft_token
        if writer is not None:
            if self._draft_target is None:
                self._draft_base = self._settled_base(writer.target(self._target))
                self._draft_target = self._target
                self._draft_writer = writer
                writer.claim_draft(self._target, identity)
        self.draft_changed.emit()
        return True, identity

    def flush(self) -> None:
        """Explicit commit alias; no timer or release event calls this method."""
        self.apply_custom()

    def apply_custom(self) -> bool:
        if self._closed:
            return False
        self._ensure_output_service()
        writer = self._ensure_writer()
        if self.enabled and writer is None:
            self.status_changed.emit("Equalizer APO writer unavailable", "Reconnect before applying this curve.")
            return False
        if writer is not None and not self._dirty:
            key = self._manager.target_key()
            target = writer.target(key)
            if target.intent is not None and target.intent.restore:
                requested = ApoWriteOptions.snapshot(self.apo_options, native_profile=self._native_profile)
                owner = target.intent.options
                if target.intent.generation > target.completed or (owner.processor, owner.native) != (
                    requested.processor,
                    requested.native,
                ):
                    return False
                return writer.queue(
                    target.intent.target,
                    target.intent.gains,
                    self._output,
                    self._manager,
                    target.intent.options,
                    restore=True,
                )
            if self._requires_restore(target):
                self._target = key
                return self._queue_write(gains=self._visual_committed, restore=True)
        if writer is not None and self._draft_target is not None:
            if self._manager.target_key() != self._draft_target:
                self.discard_custom()
                self._bind()
                self._on_owner_changed(self._target, force=True)
                self.status_changed.emit("Output configuration changed", "Review the curve before applying again.")
                return False
        if not self._authorize_destination():
            return False
        if writer is not None:
            if self._dirty:
                if not self._admit_draft() or not self._queue_write():
                    self.draft_changed.emit()
                    return False
            else:
                target = writer.target(self._target)
                if not target.failed or target.intent is None or not self._queue_write(gains=target.intent.gains):
                    return False
        else:
            self._dirty = False
            self._visual_committed = self._editing_gains
            self.committed_changed.emit(self._editing_gains)
        self.draft_changed.emit()
        return True

    def _admit_draft(self, *, notify: bool = False) -> bool:
        key = self._draft_target
        if key is None:
            return not self._dirty or not self.enabled
        writer = self._ensure_writer()
        if writer is None or key != self._target:
            return False
        if writer is self._draft_writer and writer.target(key).draft_owner is self._draft_token:
            return True
        if self.draft_needs_review or writer.target(key).draft_owner is not None:
            return False
        self._draft_writer = writer
        token = self._draft_token = object()
        return (
            writer.claim_draft(key, token, notify=notify) and self._draft_token is token and self._draft_target == key
        )

    def _release_draft(self) -> None:
        writer, self._draft_writer = self._draft_writer, None
        self._draft_base = None
        if self._draft_target is not None:
            key, self._draft_target = self._draft_target, None
            if writer is not None and is_valid_qobject(writer) and not writer.closed:
                writer.release_draft(key, self._draft_token)

    def discard_custom(self) -> None:
        self._dirty = False
        writer = self._ensure_writer()
        self._release_draft()
        target = writer.target(self._target) if writer is not None else None
        if target is not None and (target.intent is not None or target.applied is not None):
            self._on_owner_changed(self._target, force=True)
        else:
            self._editing_gains = self._applied.gains if self._applied is not None else self._visual_committed
            self.committed_changed.emit(self._editing_gains)
        self.draft_changed.emit()

    def _queue_write(self, *, gains: tuple[float, ...] | None = None, restore: bool = False) -> bool:
        writer = self._ensure_writer()
        if writer is None or (self._draft_target is not None and self._draft_writer is not writer):
            return False
        self._ensure_output_service()
        old_gains, old_dirty = self._editing_gains, self._dirty
        old_writer, self._draft_writer = self._draft_writer, None
        old_base, self._draft_base = self._draft_base, None
        old_target, self._draft_target = self._draft_target, None
        self._editing_gains = gains if gains is not None else old_gains
        self._dirty = False
        accepted = writer.queue(
            self._target,
            self._editing_gains,
            self._output,
            self._manager,
            ApoWriteOptions.snapshot(self.apo_options, native_profile=self._native_profile),
            draft_target=old_target,
            draft_token=self._draft_token if old_target is not None else None,
            restore=restore,
        )
        if not accepted:
            self._editing_gains, self._dirty = old_gains, old_dirty
            self._draft_writer, self._draft_base = old_writer, old_base
            self._draft_target = old_target
        return accepted

    @property
    def restore_required(self) -> bool:
        writer = self._ensure_writer()
        return writer is not None and self._requires_restore(writer.target(self._manager.target_key()))

    def _requires_restore(self, target: ApoTarget) -> bool:
        return self._native_profile is not None and target.intent is None and target.applied is None

    @property
    def restoring(self) -> bool:
        writer = self._ensure_writer()
        if writer is None:
            return False
        intent = writer.target(self._target).intent
        return bool(intent is not None and intent.restore)

    @property
    def persistence_pending(self) -> bool:
        writer = self._ensure_writer()
        if writer is None:
            return False
        target = writer.target(self._target)
        return bool(target.intent is not None and target.intent.generation > target.completed)

    @property
    def audio_available(self) -> bool:
        writer = self._ensure_writer()
        if writer is None or self._closed or self.restoring:
            return False
        target = writer.target(self._target)
        options = ApoWriteOptions.snapshot(self.apo_options, native_profile=self._native_profile)
        return bool(
            target.intent is not None
            and options.processor == "native"
            and (options.processor, options.native) == (target.intent.options.processor, target.intent.options.native)
        )

    @property
    def audio_state(self) -> NativeAudioState:
        writer = self._ensure_writer()
        if writer is not None:
            target = writer.target(self._target)
            if target.intent is not None:
                return target.intent.audio
            if target.applied is not None:
                return target.applied.audio
        return NativeAudioState()

    @property
    def native_observation(self) -> NativeObservation:
        writer = self._ensure_writer()
        return writer.observe_native(self._target) if writer is not None else NativeObservation()

    def update_audio(self, **changes: Any) -> bool:
        writer = self._ensure_writer()
        if self._closed or writer is None:
            return False
        self._ensure_output_service()
        key = self._manager.target_key()
        options = ApoWriteOptions.snapshot(self.apo_options, native_profile=self._native_profile)
        if options.processor != "native":
            return False
        if key != self._target:
            self.discard_custom()
            self._target = key
            self._on_owner_changed(key, force=True)
        target = writer.target(key)
        if target.intent is not None:
            gains, baseline = target.intent.gains, target.intent.audio
        elif target.applied is not None:
            gains, baseline = target.applied.gains, target.applied.audio
        else:
            return False
        audio = replace(baseline, **changes)
        return writer.queue(key, gains, self._output, self._manager, options, audio=audio)

    def _redirected(self, old: str, new: str) -> None:
        if self._target == old:
            self._target = new
            if self._draft_target == old:
                self._dirty = False
                self._release_draft()
            self._on_owner_changed(new, force=True)

    def _on_owner_changed(self, key: str, *, force: bool = False) -> None:
        writer = self._ensure_writer()
        if self._closed or key != self._target:
            return
        if writer is None:
            self.draft_changed.emit()
            return
        target = writer.target(key)
        if target.intent is not None and target.intent.audio.adaptive and self._dirty:
            self._dirty = False
            self._release_draft()
        if target.applied != self._applied:
            self._applied = target.applied
            self.applied_changed.emit(self._applied)
        if not self._dirty and (target.intent is not None or target.applied is not None):
            gains = self._committed_gains(target)
            if force or gains != self._editing_gains:
                self._editing_gains = gains
                self.committed_changed.emit(gains)
        self._write_failed = target.failed
        self.status_changed.emit(target.status, target.detail)
        self.draft_changed.emit()

    def _committed_gains(self, target: ApoTarget | None) -> tuple[float, ...]:
        if target is not None:
            if target.intent is not None:
                return target.intent.gains
            if target.applied is not None:
                return target.applied.gains
        return self._visual_committed

    def open_configurator(self) -> bool:
        try:
            return self._manager.open_configurator()
        except Exception:
            logger.debug("Unable to open Equalizer APO Configurator", exc_info=True)
            return False

    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        writer = self._writer
        self._release_draft()
        if writer is not None and is_valid_qobject(writer):
            try:
                writer.changed.disconnect(self._on_owner_changed)
                writer.redirected.disconnect(self._redirected)
            except RuntimeError, TypeError:
                pass
