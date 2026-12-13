# pyright: reportPrivateUsage=false

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtGui import QGuiApplication

from core.services.media_v2.equalizer import (
    PRESETS,
    EqualizerApoConfigManager,
    EqualizerApoController,
    EqualizerApoWriter,
    MediaEqualizer,
    balance_description,
)
from core.services.media_v2.equalizer import view as eq_view_module
from core.services.media_v2.equalizer.audio_device import AudioOutputState, DefaultAudioOutputService
from core.services.media_v2.stereo_test import StereoTestState
from tests.services.media_v2.test_equalizer_apo_ownership import Output, manager_at, settled


class OwnedEqualizer(MediaEqualizer):
    def __init__(self, manager: EqualizerApoConfigManager, output: Output, **options: Any) -> None:
        super().__init__()
        self.manager, self.output = manager, output
        self.presented: list[tuple[list[float], bool]] = []
        self.effects = 0
        self.present.connect(self._record)
        self.effect.connect(self._count_effect)
        self.setProperty("backend", "equalizer_apo")
        self.setProperty("apoEnabled", True)
        for name, value in options.items():
            self.setProperty(name, value)

    def _record(self, values: list[float], motion: bool) -> None:
        self.presented.append((list(values), motion))

    def _count_effect(self) -> None:
        self.effects += 1

    def _make_controller(self, options: SimpleNamespace) -> EqualizerApoController:
        return EqualizerApoController(
            options, self, manager=self.manager, output_service=cast(DefaultAudioOutputService, self.output)
        )


def writer_of(view: MediaEqualizer) -> EqualizerApoWriter:
    controller = view.controller
    assert controller is not None and controller._writer is not None
    return controller._writer


def test_apply_saves_and_leaving_the_page_discards_the_draft(tmp_path: Path, qapp: QGuiApplication) -> None:
    async def run() -> None:
        view = OwnedEqualizer(manager_at(tmp_path), Output())
        view.start()
        view.setVisible(True)
        view.setPageActive(True)
        writer = writer_of(view)
        try:
            await settled(qapp, writer)
            assert view.editBand(0, 4.0, False)
            assert view.controller is not None and view.controller.has_draft
            assert view.applyText == "Apply" and view.applyEnabled and view.applyVisible
            assert view.caption == "Custom"
            view.applyAction()
            await settled(qapp, writer)
            assert not view.applyVisible and not view.applyEnabled
            generation = writer._generation
            assert view.editBand(0, 7.0, False)
            assert view.controller.has_draft
            view.setPageActive(False)
            qapp.processEvents()
            assert not view.controller.has_draft
            assert writer._generation == generation
            assert view.controller.gains == view.controller.applied_gains
        finally:
            view.shutdown()
            EqualizerApoWriter.close_shared()

    asyncio.run(run())


def test_presets_present_with_motion_and_effect_only_while_shown(tmp_path: Path, qapp: QGuiApplication) -> None:
    async def run() -> None:
        view = OwnedEqualizer(manager_at(tmp_path), Output())
        view.start()
        writer = writer_of(view)
        try:
            await settled(qapp, writer)
            assert view.selectPreset("Bass")
            assert view.presented[-1] == ([float(value) for value in PRESETS["Bass"]], True)
            assert view.effects == 0 and view.caption == "Bass"
            view.setVisible(True)
            view.setPageActive(True)
            assert view.selectPreset("Rock")
            assert view.effects == 1 and view.caption == "Rock"
            assert view.controller is not None and not view.controller.has_draft
            await settled(qapp, writer)
            assert not view.applyVisible
        finally:
            view.shutdown()
            EqualizerApoWriter.close_shared()

    asyncio.run(run())


def test_a_second_view_follows_the_first_without_writing(tmp_path: Path, qapp: QGuiApplication) -> None:
    async def run() -> None:
        manager, output = manager_at(tmp_path), Output()
        first = OwnedEqualizer(manager, output, initialPreset="Bass")
        first.start()
        writer = writer_of(first)
        second = OwnedEqualizer(manager, output, initialPreset="Rock")
        try:
            await settled(qapp, writer)
            generation = writer._generation
            second.start()
            await settled(qapp, writer)
            assert writer._generation == generation
            assert second.caption == "Bass"
            assert tuple(cast(list[float], second.property("gains"))) == tuple(
                float(value) for value in PRESETS["Bass"]
            )
        finally:
            first.shutdown()
            second.shutdown()
            EqualizerApoWriter.close_shared()

    asyncio.run(run())


def test_a_held_band_keeps_the_apply_caption_and_released_band_rounds(tmp_path: Path, qapp: QGuiApplication) -> None:
    async def run() -> None:
        view = OwnedEqualizer(manager_at(tmp_path), Output())
        view.start()
        view.setVisible(True)
        view.setPageActive(True)
        writer = writer_of(view)
        try:
            await settled(qapp, writer)
            view.setHeld(2, True)
            assert view.editBand(2, 3.4, True)
            assert view.releaseBand(2, 3.4) == 3.0
            view.setHeld(2, False)
            assert view.applyText == "Apply"
        finally:
            view.shutdown()
            EqualizerApoWriter.close_shared()

    asyncio.run(run())


def test_visual_backend_is_visual_only(qapp: QGuiApplication) -> None:
    view = MediaEqualizer()
    view.start()
    try:
        assert not view.enabled
        assert view.status == "Visual only — Equalizer APO disabled"
        assert view.applyText == "Visual only" and not view.applyVisible
        assert view.editable
        assert view.audioText == "Audio processing requires the native processor."
        assert not view.audioAvailable
    finally:
        view.shutdown()


@pytest.mark.parametrize(
    ("balance", "expected"),
    [
        (0.0, "Centered"),
        (0.004, "Centered"),
        (0.1, "Slightly right favored"),
        (-0.5, "Left favored"),
        (1.0, "Right only"),
        (-0.995, "Left only"),
    ],
)
def test_balance_descriptions_match_v2(balance: float, expected: str) -> None:
    assert balance_description(balance) == expected


class FakeStereoTestService(QObject):
    changed = pyqtSignal()
    closed = False

    def __init__(self) -> None:
        super().__init__()
        self.start_calls: list[AudioOutputState] = []
        self.cancel_count = 0
        self._states: dict[int, StereoTestState] = {}

    def active(self, token: object) -> bool:
        return self.state_for(token).status in ("preparing", "playing")

    def state_for(self, token: object) -> StereoTestState:
        return self._states.get(id(token), StereoTestState())

    def start(self, token: object, output: AudioOutputState) -> bool:
        self.start_calls.append(output)
        if not output.available:
            self._states[id(token)] = StereoTestState("error", "No audio output device.")
            self.changed.emit()
            return False
        self._states[id(token)] = StereoTestState("playing", f"Testing {output.friendly_name}.")
        self.changed.emit()
        return True

    def cancel(self, token: object) -> None:
        self.cancel_count += 1
        key = id(token)
        state = self._states.get(key)
        if state is None or state.status == "idle":
            return
        self._states.pop(key, None)
        self.changed.emit()


def test_stereo_test_lazy_lifecycle_and_unavailable_device(
    tmp_path: Path, qapp: QGuiApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeStereoTestService()
    shared_calls = 0

    def get_shared() -> FakeStereoTestService:
        nonlocal shared_calls
        shared_calls += 1
        return fake

    monkeypatch.setattr(eq_view_module.StereoTestService, "shared", staticmethod(get_shared))

    async def run() -> None:
        view = OwnedEqualizer(manager_at(tmp_path), Output())
        view.start()
        view.setVisible(True)
        view.setAudioActive(True)
        writer = writer_of(view)
        try:
            await settled(qapp, writer)
            assert shared_calls == 0
            assert not view.stereoTesting
            assert view.stereoTestStatus == ""

            view.toggleStereoTest()
            assert shared_calls == 1
            assert view.stereoTesting
            assert view.stereoTestStatus == f"Testing {Output.state.friendly_name}."

            view.toggleStereoTest()
            assert not view.stereoTesting
            assert view.stereoTestStatus == ""

            view.toggleStereoTest()
            assert view.stereoTesting
            view.setAudioActive(False)
            assert not view.stereoTesting

            view.setAudioActive(True)
            view.toggleStereoTest()
            assert view.stereoTesting
            view.setVisible(False)
            assert not view.stereoTesting

            view.setVisible(True)
            view.toggleStereoTest()
            assert view.stereoTesting
            view.shutdown()
            assert not view.stereoTesting
        finally:
            view.shutdown()
            EqualizerApoWriter.close_shared()

    asyncio.run(run())

    async def run_unavailable() -> None:
        unavailable_output = Output()
        unavailable_output.state = AudioOutputState()
        view = OwnedEqualizer(manager_at(tmp_path / "none"), unavailable_output)
        view.start()
        view.setVisible(True)
        view.setAudioActive(True)
        writer = writer_of(view)
        try:
            await settled(qapp, writer)
            view.toggleStereoTest()
            assert not view.stereoTesting
            assert view.stereoTestStatus == "No audio output device."
        finally:
            view.shutdown()
            EqualizerApoWriter.close_shared()

    asyncio.run(run_unavailable())


@pytest.mark.parametrize("valid", [True, False])
def test_cold_start_preserves_saved_graphic_curve(tmp_path: Path, qapp: QGuiApplication, valid: bool) -> None:
    from core.services.media_v2.equalizer import render_managed_config

    async def run() -> None:
        manager, output = manager_at(tmp_path), Output()
        target = Path(manager.target_key())
        saved = (4.0, -2.5) + (0.0,) * 8
        payload = render_managed_config(saved, output.state.endpoint_guid).encode()
        target.write_bytes(payload if valid else payload + b"Filter: custom\n")
        before = target.read_bytes()
        view = OwnedEqualizer(manager, output)
        view.start()
        try:
            await settled(qapp, writer_of(view))
            assert target.read_bytes() == before
            assert view.controller is not None
            if not valid:
                assert view.controller.write_failed and view.applyText == "Retry"
                target.write_bytes(payload)
                view.applyAction()
                await settled(qapp, writer_of(view))
            assert view.controller.applied_gains == view.controller.gains == saved
            assert view.caption == "Custom"
        finally:
            view.shutdown()
            EqualizerApoWriter.close_shared()

    asyncio.run(run())


@pytest.mark.parametrize("preset,bands", [("Unknown", [0] * 10), ("Custom", [1, 2]), ("Custom", [13] * 10)])
def test_bad_startup_preset_reports_error_without_writing(
    tmp_path: Path, qapp: QGuiApplication, preset: str, bands: list[int]
) -> None:
    manager = manager_at(tmp_path)
    view = OwnedEqualizer(manager, Output(), initialPreset=preset, customBands=bands)
    try:
        view.start()
        assert "Invalid" in view.status and view.applyVisible and not view.applyEnabled
        assert not Path(manager.target_key()).exists()
    finally:
        view.shutdown()
        EqualizerApoWriter.close_shared()


def test_invalid_band_events_do_not_edit_or_throw(tmp_path: Path, qapp: QGuiApplication) -> None:
    async def run() -> None:
        view = OwnedEqualizer(manager_at(tmp_path), Output())
        try:
            view.start()
            view.setPageActive(True)
            await settled(qapp, writer_of(view))
            for index, value in [(-1, 5.0), (10, 1.0), (0, float("nan")), (1, 15.0)]:
                assert not view.editBand(index, value, True)
                view.releaseBand(index, value)
            assert view.controller is not None and not view.controller.has_draft
        finally:
            view.shutdown()
            EqualizerApoWriter.close_shared()

    asyncio.run(run())
