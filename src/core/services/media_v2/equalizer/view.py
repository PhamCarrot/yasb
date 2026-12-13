from collections.abc import Sequence
from types import SimpleNamespace
from typing import Any, cast

from PyQt6.QtCore import QObject, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtQml import QJSValue

from core.services.media_v2.equalizer.audio_device import DefaultAudioOutputService
from core.services.media_v2.equalizer.config import validate_gains
from core.services.media_v2.equalizer.controller import EqualizerApoController
from core.services.media_v2.qobjects import is_valid_qobject, option_property
from core.services.media_v2.stereo_test import StereoTestService

PRESETS: dict[str, tuple[int, ...]] = {
    "Flat": (0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
    "Bass": (5, 7, 5, 2, 1, 0, 0, 0, 1, 2),
    "Treble": (-2, -1, 0, 1, 2, 3, 4, 5, 6, 6),
    "Vocal": (-2, -1, 1, 3, 5, 5, 4, 2, 1, 0),
    "Pop": (2, 4, 2, 0, 1, 2, 4, 2, 1, 2),
    "Rock": (5, 4, 2, -1, -2, -1, 2, 4, 5, 6),
    "Jazz": (3, 3, 1, 1, 1, 1, 2, 1, 2, 3),
    "Classic": (0, 1, 2, 2, 2, 2, 1, 2, 3, 4),
}
QUIET_STATUS = {"", "Saved", "Visual only", "Applying…", "Saving…", "Loading…"}
VISIBLE_ACTIONS = {"Apply", "Retry", "Reconnect", "Review", "Restore"}


def balance_description(balance: float) -> str:
    amount = abs(balance)
    side = "right" if balance > 0 else "left"
    if amount < 0.005:
        return "Centered"
    if amount >= 0.995:
        return f"{side.title()} only"
    return f"Slightly {side} favored" if amount < 0.25 else f"{side.title()} favored"


def _values(value: object) -> list[Any]:
    if isinstance(value, QJSValue):
        value = value.toVariant()
    return list(cast(Sequence[Any], value)) if isinstance(value, Sequence) and not isinstance(value, str) else []


class MediaEqualizer(QObject):
    changed = pyqtSignal()
    audioChanged = pyqtSignal()
    present = pyqtSignal("QVariantList", bool)
    effect = pyqtSignal()
    cancelInteractions = pyqtSignal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.options: dict[str, Any] = {
            "backend": "visual",
            "preset": "Flat",
            "custom_bands": [0] * 10,
            "enabled": False,
            "processor": "graphic_eq",
            "native_library": "",
            "native_sha256": "",
            "auto_preamp": True,
            "preamp_db": 0.0,
            "manage_include": False,
        }
        self._apo: EqualizerApoController | None = None
        self._preset = "Flat"
        self._caption = "Flat"
        self._held = [False] * 10
        self._edited: tuple[int, object] | None = None
        self._drag_has_edited = False
        self._page_active = False
        self._visible = False
        self._status_detail = ""
        self._status = ""
        self._apply_text = ""
        self._apply_enabled = False
        self._apply_visible = False
        self._editable = False
        self._adaptive = False
        self._audio_text = ""
        self._audio_detail = ""
        self._stereo: StereoTestService | None = None
        self._stereo_token = object()
        self._stereo_status = ""
        self._apo_ref: list[EqualizerApoController | None] = [None]
        self._stereo_ref: list[StereoTestService | None] = [None]
        apo_ref = self._apo_ref
        stereo_ref = self._stereo_ref
        stereo_token = self._stereo_token

        def release() -> None:
            if apo_ref[0] is not None:
                apo_ref[0].shutdown()
            if stereo_ref[0] is not None and is_valid_qobject(stereo_ref[0]):
                stereo_ref[0].cancel(stereo_token)

        self.destroyed.connect(release)

    backend = option_property("backend", str, store="options", on_change=None)
    initialPreset = option_property("preset", str, store="options", on_change=None)
    customBands = option_property(
        "custom_bands",
        "QVariantList",
        store="options",
        transform=_values,
        on_change=None,
    )
    apoEnabled = option_property("enabled", bool, store="options", on_change=None)
    processor = option_property("processor", str, store="options", on_change=None)
    nativeLibrary = option_property("native_library", str, store="options", on_change=None)
    nativeSha256 = option_property("native_sha256", str, store="options", on_change=None)
    autoPreamp = option_property("auto_preamp", bool, store="options", on_change=None)
    preampDb = option_property("preamp_db", float, store="options", on_change=None)
    manageInclude = option_property("manage_include", bool, store="options", on_change=None)

    def _controller_options(self) -> SimpleNamespace:
        options = self.options
        apo = SimpleNamespace(
            enabled=options["enabled"],
            target_device="default",
            processor=options["processor"],
            native_library=options["native_library"],
            native_sha256=options["native_sha256"],
            auto_preamp=options["auto_preamp"],
            preamp_db=options["preamp_db"],
            write_debounce_ms=100,
            manage_include=options["manage_include"],
        )
        return SimpleNamespace(
            backend=options["backend"], preset=options["preset"], custom_bands=options["custom_bands"], apo=apo
        )

    def _make_controller(self, options: SimpleNamespace) -> EqualizerApoController:
        return EqualizerApoController(options, self)

    @pyqtSlot()
    def start(self) -> None:
        if self._apo is not None:
            return
        preset = self.options["preset"]
        try:
            bands = self._bands(preset)
        except KeyError, TypeError, ValueError, OverflowError:
            self._status = self._apply_text = "Invalid equalizer preset"
            self._status_detail = "Choose a known preset or supply ten Custom gains between -12 and +12 dB."
            self._apply_visible = True
            self.changed.emit()
            return
        self._apply_visible = False
        self._status_detail = ""
        self._apo = apo = self._make_controller(self._controller_options())
        self._apo_ref[0] = apo
        self._preset = self._caption = self.options["preset"]
        apo.status_changed.connect(self._on_status)
        apo.committed_changed.connect(self._on_committed)
        apo.draft_changed.connect(self._sync)
        apo.draft_changed.connect(self.syncAudio)
        self._status = "" if apo.enabled else "Visual only — Equalizer APO disabled"
        apo.start(bands)
        self._sync()
        self.syncAudio()

    @pyqtSlot()
    def shutdown(self) -> None:
        self.stopStereoTest()
        if self._apo is not None:
            self._apo.shutdown()

    def _bands(self, name: str) -> tuple[float, ...]:
        values = self.options["custom_bands"] if name == "Custom" else PRESETS[name]
        return validate_gains(values)

    @property
    def controller(self) -> EqualizerApoController | None:
        return self._apo

    @pyqtProperty(bool, notify=changed)
    def enabled(self) -> bool:
        return bool(self._apo and self._apo.enabled)

    @pyqtProperty(str, notify=changed)
    def preset(self) -> str:
        return self._preset

    @pyqtProperty(str, notify=changed)
    def caption(self) -> str:
        return self._caption

    @pyqtProperty("QVariantList", notify=changed)
    def gains(self) -> list[float]:
        return list(self._apo.editing_gains) if self._apo else [0.0] * 10

    @pyqtProperty(bool, notify=changed)
    def editable(self) -> bool:
        return self._editable

    @pyqtProperty(bool, notify=changed)
    def adaptive(self) -> bool:
        return self._adaptive

    @pyqtProperty(str, notify=changed)
    def applyText(self) -> str:
        return self._apply_text

    @pyqtProperty(bool, notify=changed)
    def applyEnabled(self) -> bool:
        return self._apply_enabled

    @pyqtProperty(bool, notify=changed)
    def applyVisible(self) -> bool:
        return self._apply_visible

    @pyqtProperty(str, notify=changed)
    def applyName(self) -> str:
        return "Apply equalizer changes" if self._apply_text == "Apply" else self._apply_text

    @pyqtProperty(str, notify=changed)
    def status(self) -> str:
        return self._status

    @pyqtProperty(str, notify=changed)
    def statusDetail(self) -> str:
        return self._status_detail

    @pyqtSlot(bool)
    def setPageActive(self, active: bool) -> None:
        self._page_active = active
        if not active:
            self.discardDraft()

    @pyqtSlot(bool)
    def setVisible(self, visible: bool) -> None:
        self._visible = visible
        if not visible:
            self.discardDraft()
            self.stopStereoTest()

    @pyqtSlot(bool)
    def setAudioActive(self, active: bool) -> None:
        if not active:
            self.stopStereoTest()

    @pyqtSlot(int, bool)
    def setHeld(self, index: int, held: bool) -> None:
        if 0 <= index < len(self._held) and self._held[index] != held:
            self._held[index] = held
            self._sync()

    @pyqtSlot(str, result="bool")
    def selectPreset(self, name: str) -> bool:
        apo = self._apo
        if apo is None or (name != "Custom" and name not in PRESETS):
            return False
        try:
            values = self._bands(name)
        except TypeError, ValueError, OverflowError:
            self._on_status("Invalid custom bands", "Supply ten gains between -12 and +12 dB.")
            return False
        self._edited = None
        self._preset = name
        accepted = apo.apply_preset(values)
        if not accepted or values != apo.editing_gains:
            self._present_gains(apo.editing_gains, motion=accepted)
            return False
        self.present.emit(list(values), True)
        self._sync_selection()
        if self._page_active and self._visible:
            self.effect.emit()
        return True

    def _present_gains(self, values: tuple[float, ...], *, motion: bool = True) -> None:
        self._edited = None
        self._preset = next((name for name, gains in PRESETS.items() if tuple(map(float, gains)) == values), "Custom")
        self.present.emit(list(values), motion and self._preset != "Custom")
        if not (self._drag_has_edited and self._held_any()):
            self._sync_selection()

    def _sync_selection(self) -> None:
        self._caption = self._preset
        self.changed.emit()

    def _on_committed(self, values: object) -> None:
        self._present_gains(tuple(float(value) for value in _values(values)))

    @pyqtSlot(int, float, bool, result="bool")
    def editBand(self, index: int, value: float, down: bool) -> bool:
        return self._edit(index, value, down, None)

    def _edit(self, index: int, value: float, down: bool, expected: object | None) -> bool:
        apo = self._apo
        if apo is None or not self._page_active or not 0 <= index < len(self._held) or not -12 <= value <= 12:
            return False
        curve = list(apo.editing_gains)
        curve[index] = value
        accepted, draft = apo.edit_custom(curve, expected_draft=expected)
        if not accepted or draft is not None and apo.draft_identity is not draft:
            self.cancelInteractions.emit()
            self._present_gains(apo.editing_gains, motion=False)
            return False
        if draft is not None:
            if down:
                self._edited = (index, draft)
                self._drag_has_edited = True
            self._preset = "Custom"
            self._sync_selection()
        return True

    @pyqtSlot(int, float, result="double")
    def releaseBand(self, index: int, value: float) -> float:
        edited, self._edited = self._edited, None
        self._drag_has_edited = False
        apo = self._apo
        if apo is None or not 0 <= index < len(self._held):
            return value
        if self._page_active and edited is not None and edited[0] == index and -12 <= value <= 12:
            self._edit(index, float(round(value)), False, edited[1])
        self._sync_selection()
        self._sync()
        return apo.editing_gains[index]

    @pyqtSlot()
    def discardDraft(self) -> None:
        self._edited = None
        self._drag_has_edited = False
        if self._apo is not None:
            self._apo.discard_custom()

    @pyqtSlot()
    def applyAction(self) -> None:
        apo = self._apo
        if apo is None:
            return
        self._edited = None
        if self._apply_text == "Reconnect":
            apo.reconnect_writer()
        elif self._apply_text == "Review":
            apo.review_custom()
        else:
            apo.apply_custom()
        self._sync()

    def _held_any(self) -> bool:
        return any(self._held)

    def _sync(self) -> None:
        apo = self._apo
        if apo is None:
            return
        previous_text, previous_visible = self._apply_text, self._apply_visible
        adaptive = apo.audio_state.adaptive
        restoring, restore_required = apo.restoring, apo.restore_required
        review, editable = apo.draft_needs_review, apo.draft_available
        available = editable and not adaptive and not restoring and not restore_required and not review
        if not available and self._held_any():
            self.cancelInteractions.emit()
        if not apo.writer_available:
            text, enabled = "Reconnect", True
        elif review:
            text, enabled = "Review", True
        elif restore_required:
            text, enabled = "Restore", True
        elif restoring:
            if not editable:
                text, enabled = "Editing elsewhere", False
            else:
                text, enabled = ("Retry", True) if apo.write_failed else ("Loading…", False)
        elif adaptive:
            text, enabled = ("Saving…" if apo.pending else "Saved"), False
        elif not available:
            text, enabled = "Editing elsewhere", False
        elif apo.has_draft:
            text, enabled = "Apply", available
        elif apo.write_failed:
            text, enabled = "Retry", available
        elif apo.pending:
            text, enabled = "Saving…", False
        else:
            text, enabled = ("Saved" if apo.enabled else "Visual only"), False
        status = self._status_detail.partition("\n")[0]
        show_status = status not in QUIET_STATUS
        if text in {"Apply", "Saved", "Visual only", "Saving…"} and self._held_any():
            if previous_visible and previous_text == "Apply":
                text = "Apply"
            elif text == "Apply":
                text, enabled = ("Saved" if apo.enabled else "Visual only"), False
        visible = show_status or text in VISIBLE_ACTIONS
        if not visible and previous_text == "Apply":
            text = previous_text
        self._apply_text, self._apply_enabled, self._apply_visible = text, enabled, visible
        self._editable, self._adaptive = available, adaptive
        self.changed.emit()

    def _on_status(self, status: str, detail: str) -> None:
        self._status_detail = "\n".join(filter(None, (status, detail)))
        self._status = status
        self._sync()

    @pyqtProperty(float, notify=audioChanged)
    def balance(self) -> float:
        return self._apo.audio_state.balance if self._apo else 0.0

    @pyqtProperty(bool, notify=audioChanged)
    def mono(self) -> bool:
        return bool(self._apo and self._apo.audio_state.mono)

    @pyqtProperty(bool, notify=audioChanged)
    def swap(self) -> bool:
        return bool(self._apo and self._apo.audio_state.swap)

    @pyqtProperty(int, notify=audioChanged)
    def dynamics(self) -> int:
        return self._apo.audio_state.dynamics if self._apo else 0

    @pyqtProperty(bool, notify=audioChanged)
    def audioAvailable(self) -> bool:
        return bool(self._apo and self._apo.audio_available)

    @pyqtProperty(str, notify=audioChanged)
    def balanceText(self) -> str:
        return balance_description(self.balance)

    @pyqtProperty(str, notify=audioChanged)
    def audioText(self) -> str:
        return self._audio_text

    @pyqtProperty(str, notify=audioChanged)
    def audioDetail(self) -> str:
        return self._audio_detail

    @pyqtProperty(bool, notify=audioChanged)
    def stereoTesting(self) -> bool:
        return bool(
            self._stereo is not None and is_valid_qobject(self._stereo) and self._stereo.active(self._stereo_token)
        )

    @pyqtProperty(str, notify=audioChanged)
    def stereoTestStatus(self) -> str:
        return self._stereo_status

    def _ensure_stereo(self) -> StereoTestService:
        service = self._stereo
        if service is None or not is_valid_qobject(service) or service.closed:
            service = StereoTestService.shared()
            service.changed.connect(self._on_stereo_changed)
            self._stereo = service
            self._stereo_ref[0] = service
        return service

    def _on_stereo_changed(self) -> None:
        service = self._stereo
        if service is not None and is_valid_qobject(service):
            self._stereo_status = service.state_for(self._stereo_token).detail
        self.audioChanged.emit()

    @pyqtSlot()
    def toggleStereoTest(self) -> None:
        if self.stereoTesting:
            self.stopStereoTest()
            return
        service = self._ensure_stereo()
        output = self._apo.output_state if self._apo is not None else DefaultAudioOutputService.instance().state
        if not service.start(self._stereo_token, output):
            self._stereo_status = "No audio output device."
            self.audioChanged.emit()

    @pyqtSlot()
    def stopStereoTest(self) -> None:
        service = self._stereo
        if service is not None and is_valid_qobject(service) and service.active(self._stereo_token):
            service.cancel(self._stereo_token)
            if not self._stereo_status:
                return
        if self._stereo_status:
            self._stereo_status = ""
            self.audioChanged.emit()

    @pyqtProperty(str, notify=audioChanged)
    def dynamicHelp(self) -> str:
        if self.audioAvailable:
            return "Learns a bounded correction from audio and retains the manual curve."
        return "Dynamic equalizer requires ready native audio processing. Graphic EQ does not support it."

    @pyqtSlot()
    def syncAudio(self, visible: bool | None = None) -> None:
        apo = self._apo
        if apo is None:
            return
        shown = self._visible if visible is None else visible
        detail = ""
        if apo.restoring:
            text = "Saved settings unavailable. Use Retry." if apo.write_failed else "Loading saved audio settings…"
        elif not apo.audio_available:
            text = "Audio processing requires the native processor."
        elif apo.write_failed:
            text = "Settings could not be saved."
        elif apo.persistence_pending:
            text = "Saving settings…"
        elif shown:
            observation = apo.native_observation
            detail = observation.detail
            text = observation.playback_status(apo.audio_state.bypass)
        else:
            text = "Saved"
        self._audio_text, self._audio_detail = text, detail
        self.audioChanged.emit()

    @pyqtSlot(str, "QVariant")
    def updateAudio(self, name: str, value: object) -> None:
        apo = self._apo
        if apo is None or name not in {"balance", "mono", "swap", "dynamics", "adaptive"}:
            return
        if isinstance(value, QJSValue):
            value = value.toVariant()
        raw = cast(Any, value)
        converted: object = float(raw) if name == "balance" else int(raw) if name == "dynamics" else bool(raw)
        if not apo.update_audio(**{name: converted}):
            self.syncAudio()
        self._sync()

    @pyqtSlot()
    def resetAudio(self) -> None:
        apo = self._apo
        if apo is not None and not apo.update_audio(balance=0.0, mono=False, swap=False, dynamics=0):
            self.syncAudio()
