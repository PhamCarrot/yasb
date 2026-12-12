# pyright: reportPrivateUsage=false

import asyncio
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest
from PyQt6.QtCore import QObject
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtTest import QTest

from core.services.media_v2 import equalizer as apo
from core.services.media_v2.equalizer import EqualizerApoController, EqualizerApoWriter
from core.services.media_v2.equalizer import config as apo_config
from core.services.media_v2.equalizer.audio_device import AudioOutputState, DefaultAudioOutputService
from tests.services.media_v2.test_equalizer_apo_ownership import Output, controller, manager_at, settled
from tests.services.media_v2.test_equalizer_apo_recovery import OUTPUT, MediaEqualizerConfig, Registry

qt_test = cast(Any, QTest)


def test_controller_rebinds_a_closed_default_output_service(
    qapp: QGuiApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    def init(service: DefaultAudioOutputService) -> None:
        QObject.__init__(service)
        service._state = AudioOutputState("owned-endpoint", "", "Owned output")
        service._closed = True

    monkeypatch.setattr(DefaultAudioOutputService, "__init__", init)
    closed = DefaultAudioOutputService()
    replacement = DefaultAudioOutputService()
    replacement._closed = False
    monkeypatch.setattr(DefaultAudioOutputService, "instance", staticmethod(lambda: replacement))
    client = EqualizerApoController(MediaEqualizerConfig(), output_service=closed)
    try:
        assert client.output_state is replacement.state
        assert client._output is replacement
    finally:
        client.shutdown()


@pytest.mark.parametrize("debounce_ms", [50, 500])
def test_manual_release_is_draft_only(tmp_path: Path, qapp: QGuiApplication, debounce_ms: int) -> None:
    async def run() -> None:
        client = controller(manager_at(tmp_path), Output(), write_debounce_ms=debounce_ms)
        managed = tmp_path / "config" / apo.MANAGED_FILENAME
        writer = client._writer
        assert writer is not None
        try:
            client.start((0.0,) * 10)
            await settled(qapp, writer)
            generation = writer._generation
            before = managed.read_bytes()
            client.update_custom((3.0,) * 10, final=True)
            deadline = asyncio.get_running_loop().time() + 0.6
            while asyncio.get_running_loop().time() < deadline:
                qapp.processEvents()
                await asyncio.sleep(0.01)
            await settled(qapp, writer)
            assert writer._generation == generation
            assert managed.read_bytes() == before
            assert client.editing_gains == (3.0,) * 10
            assert client.applied_gains == (0.0,) * 10
            assert client.apply_custom()
            await settled(qapp, writer)
            assert writer._generation == generation + 1
            assert managed.read_bytes() == apo.render_managed_config((3.0,) * 10, OUTPUT.endpoint_guid).encode()
        finally:
            client.shutdown()
            EqualizerApoWriter.close_shared()

    asyncio.run(run())


def test_enabled_apply_rejects_missing_writer_without_consuming_draft(tmp_path: Path) -> None:
    async def run() -> None:
        client = controller(manager_at(tmp_path), Output())
        try:
            assert client.update_custom((3.0,) * 10)
            EqualizerApoWriter.close_shared()
            assert EqualizerApoWriter.shared_instance() is None
            assert not client.apply_custom()
            assert not client.apply_preset((7.0,) * 10)
            assert client.has_draft and client.gains == (3.0,) * 10
            assert client.applied_state is None
            assert EqualizerApoWriter.shared_instance() is None
            assert not (tmp_path / "config" / apo.MANAGED_FILENAME).exists()
            client.reconnect_writer()
            assert client.draft_needs_review
            assert not client.apply_custom()
            client.review_custom()
            assert not client.has_draft and client.gains == (0.0,) * 10
            assert not (tmp_path / "config" / apo.MANAGED_FILENAME).exists()
        finally:
            client.shutdown()
            EqualizerApoWriter.close_shared()

    asyncio.run(run())


def test_replacement_writer_rejects_stale_draft_after_newer_commit(tmp_path: Path, qapp: QGuiApplication) -> None:
    async def run() -> None:
        old = controller(manager_at(tmp_path), output := Output())
        writer = old._writer
        assert writer is not None
        new = None
        try:
            old.start((0.0,) * 10)
            await settled(qapp, writer)
            assert old.update_custom((3.0,) * 10)
            EqualizerApoWriter.close_shared()
            new = controller(apo.EqualizerApoConfigManager(Registry(tmp_path)), output)
            replacement = new._writer
            assert replacement is not None and replacement is not writer
            new.start((0.0,) * 10)
            assert new.update_custom((6.0,) * 10)
            assert new.apply_custom()
            await settled(qapp, replacement)
            managed = tmp_path / "config" / apo.MANAGED_FILENAME
            before = managed.read_bytes()
            assert new.applied_gains == (6.0,) * 10
            assert replacement.target(new._target).draft_owner is None
            accepted = old.apply_custom()
            await settled(qapp, replacement)
            assert (accepted, managed.read_bytes()) == (False, before)
            assert old.has_draft and old.gains == (3.0,) * 10
            assert old.applied_gains == (0.0,) * 10
            assert not old.update_custom((4.0,) * 10)
            assert not old.apply_preset((4.0,) * 10)
            assert old.draft_needs_review
            old.review_custom()
            assert old.gains == (6.0,) * 10 and not old.has_draft
            assert managed.read_bytes() == before
            assert old.update_custom((4.0,) * 10)
            assert replacement.target(old._target).draft_owner is old._draft_token
            assert old.apply_custom()
            await settled(qapp, replacement)
            assert old.applied_gains == (4.0,) * 10
        finally:
            old.shutdown()
            if new is not None:
                new.shutdown()
            EqualizerApoWriter.close_shared()

    asyncio.run(run())


def test_fresh_destination_lease_blocks_stale_view_preset_and_retry(tmp_path: Path, qapp: QGuiApplication) -> None:
    async def run() -> None:
        registry = Registry(tmp_path / "a")
        manager_at(tmp_path / "a")
        first = controller(apo.EqualizerApoConfigManager(registry), Output())
        second = controller(manager_at(tmp_path / "c"), Output())
        writer = first._writer
        assert writer is not None
        try:
            first.start((1.0,) * 10)
            second.start((2.0,) * 10)
            await settled(qapp, writer)
            assert second.update_custom((8.0,) * 10)
            generation = writer._generation
            registry.values["ConfigPath"] = str(tmp_path / "c/config")
            assert not first.apply_preset((3.0,) * 10)
            assert not first.apply_custom()
            assert not first.update_custom((4.0,) * 10)
            assert writer._generation == generation
            assert second.has_draft and second.gains == (8.0,) * 10
            assert writer.target(second._target).draft_owner is second._draft_token
        finally:
            first.shutdown()
            second.shutdown()
            EqualizerApoWriter.close_shared()

    asyncio.run(run())


@pytest.mark.parametrize("rebind", [False, True])
def test_commit_notification_cannot_release_a_newer_same_view_draft(
    tmp_path: Path, qapp: QGuiApplication, rebind: bool
) -> None:
    async def run() -> None:
        client = controller(manager_at(tmp_path), Output())
        writer = client._writer
        assert writer is not None
        try:
            client.start((1.0,) * 10)
            await settled(qapp, writer)
            client.update_custom((3.0,) * 10)
            old_token = client._draft_token
            if rebind:
                EqualizerApoWriter.close_shared()
                client.reconnect_writer()
                writer = client._writer
                assert writer is not None
            began = False
            premature_reclaim = False

            def edit_during_commit(key: str) -> None:
                nonlocal began, premature_reclaim
                assert writer is not None
                target = writer.target(key)
                if not began and (target.intent is None or target.intent.gains == (3.0,) * 10):
                    premature_reclaim = target.intent is None
                    began = True
                    if premature_reclaim:
                        client.discard_custom()
                    assert client.update_custom((4.0,) * 10)

            writer.changed.connect(edit_during_commit)
            assert client.apply_custom()
            await settled(qapp, writer)
            assert began and not premature_reclaim and client.has_draft and client.gains == (4.0,) * 10
            assert client.applied_gains == (3.0,) * 10
            assert client._draft_target == client._target
            assert client._draft_token is not old_token
            assert writer.target(client._target).draft_owner is client._draft_token
        finally:
            client.shutdown()
            EqualizerApoWriter.close_shared()

    asyncio.run(run())


def test_visual_only_apply_and_discard_never_create_writer(qapp: QGuiApplication) -> None:
    client = EqualizerApoController(MediaEqualizerConfig(), output_service=cast(DefaultAudioOutputService, Output()))
    try:
        client.start((1.0,) * 10)
        assert client.update_custom((3.0,) * 10, final=True)
        assert client.has_draft and client.pending
        client.discard_custom()
        assert client.gains == (1.0,) * 10 and not client.has_draft
        client.update_custom((2.0,) * 10)
        assert client.apply_custom()
        assert client.gains == (2.0,) * 10 and not client.has_draft
        assert client.applied_state is None and client._writer is None
    finally:
        client.shutdown()


def test_apply_commits_one_complete_curve_and_discard_never_writes(tmp_path: Path, qapp: QGuiApplication) -> None:
    async def run() -> None:
        client = controller(manager_at(tmp_path), Output())
        writer = client._writer
        assert writer is not None
        try:
            client.start((0.0,) * 10)
            await settled(qapp, writer)
            generation = writer._generation
            client.update_custom(tuple(float(x) for x in range(10)))
            client.update_custom((4.0,) * 10, final=True)
            assert client.has_draft
            assert client.apply_custom()
            await settled(qapp, writer)
            assert writer._generation == generation + 1
            assert client.applied_gains == (4.0,) * 10
            assert not client.has_draft and not client.pending
            generation = writer._generation
            client.update_custom((-3.0,) * 10, final=True)
            client.discard_custom()
            assert not client.has_draft
            assert client.gains == client.applied_gains == (4.0,) * 10
            assert writer._generation == generation
        finally:
            client.shutdown()
            EqualizerApoWriter.close_shared()

    asyncio.run(run())


def test_foreign_view_cannot_overwrite_or_discard_active_draft(tmp_path: Path, qapp: QGuiApplication) -> None:
    async def run() -> None:
        first = controller(manager_at(tmp_path), output := Output())
        second = controller(apo.EqualizerApoConfigManager(Registry(tmp_path)), output)
        writer = first._writer
        assert writer is not None
        try:
            first.start((1.0,) * 10)
            await settled(qapp, writer)
            second.start((0.0,) * 10)
            assert first.update_custom((5.0,) * 10)
            assert not second.draft_available
            assert not second.update_custom((9.0,) * 10, final=True)
            assert not second.apply_preset((-2.0,) * 10)
            second.discard_custom()
            assert first.has_draft and first.gains == (5.0,) * 10
            assert writer.target(first._target).draft_owner is first._draft_token
            first.shutdown()
            assert second.draft_available
            assert second.update_custom((2.0,) * 10)
            assert second.apply_custom()
            await settled(qapp, writer)
            assert second.applied_gains == (2.0,) * 10
        finally:
            first.shutdown()
            second.shutdown()
            EqualizerApoWriter.close_shared()

    asyncio.run(run())


def test_output_retarget_uses_committed_curve_while_draft_is_local(tmp_path: Path, qapp: QGuiApplication) -> None:
    async def run() -> None:
        client = controller(manager_at(tmp_path), output := Output())
        writer = client._writer
        assert writer is not None
        try:
            client.start((1.0,) * 10)
            await settled(qapp, writer)
            client.update_custom((9.0,) * 10)
            output.state = replace(OUTPUT, endpoint_guid="{11111111-1111-1111-1111-111111111111}")
            output.default_output_changed.emit(output.state)
            await settled(qapp, writer)
            assert client.has_draft and client.gains == (9.0,) * 10
            assert client.applied_gains == (1.0,) * 10
            assert client.applied_state is not None and client.applied_state.output == output.state
            client.discard_custom()
            assert client.gains == (1.0,) * 10
        finally:
            client.shutdown()
            EqualizerApoWriter.close_shared()

    asyncio.run(run())


def test_failed_apply_preserves_curve_and_retry_requires_explicit_action(
    tmp_path: Path, qapp: QGuiApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        client = controller(manager_at(tmp_path), Output())
        writer = client._writer
        assert writer is not None
        try:
            client.start((0.0,) * 10)
            await settled(qapp, writer)
            write = apo.atomic_write_text
            failed = False

            def fail_once(path: Path, text: str, encoding: str = "utf-8") -> None:
                nonlocal failed
                if not failed:
                    failed = True
                    raise PermissionError("Owned test failure")
                write(path, text, encoding)

            monkeypatch.setattr(apo_config, "atomic_write_text", fail_once)
            client.update_custom((4.0,) * 10)
            client.apply_custom()
            await settled(qapp, writer)
            assert client.write_failed and client.pending
            assert client.gains == (4.0,) * 10 and client.applied_gains == (0.0,) * 10
            generation = writer._generation
            await asyncio.sleep(0.15)
            qapp.processEvents()
            assert writer._generation == generation
            client.apply_custom()
            await settled(qapp, writer)
            assert client.applied_gains == (4.0,) * 10
            assert not client.write_failed and not client.pending
        finally:
            client.shutdown()
            EqualizerApoWriter.close_shared()

    asyncio.run(run())


def test_same_curve_edit_has_no_draft_and_preset_is_immediate(tmp_path: Path, qapp: QGuiApplication) -> None:
    async def run() -> None:
        client = controller(manager_at(tmp_path), Output())
        writer = client._writer
        assert writer is not None
        try:
            client.start((0.0,) * 10)
            await settled(qapp, writer)
            generation = writer._generation
            client.update_custom((3.0,) * 10)
            client.update_custom((0.0,) * 10)
            assert not client.has_draft
            assert writer.target(client._target).draft_owner is None
            assert writer._generation == generation
            client.update_custom((8.0,) * 10)
            client.apply_preset((2.0,) * 10)
            await settled(qapp, writer)
            assert client.gains == client.applied_gains == (2.0,) * 10
            assert not client.has_draft
        finally:
            client.shutdown()
            EqualizerApoWriter.close_shared()

    asyncio.run(run())


def test_target_change_discards_old_draft_without_implicit_write(tmp_path: Path, qapp: QGuiApplication) -> None:
    async def run() -> None:
        registry = Registry(tmp_path / "a")
        manager_at(tmp_path / "a")
        manager_at(tmp_path / "b")
        client = controller(apo.EqualizerApoConfigManager(registry), Output())
        writer = client._writer
        assert writer is not None
        try:
            client.start((1.0,) * 10)
            await settled(qapp, writer)
            client.update_custom((5.0,) * 10)
            generation = writer._generation
            registry.values["ConfigPath"] = str(tmp_path / "b/config")
            assert not client.apply_custom()
            assert not client.has_draft and client.gains == (1.0,) * 10
            assert writer._generation == generation
            assert not (tmp_path / "b/config" / apo.MANAGED_FILENAME).exists()
            client.update_custom((2.0,) * 10)
            assert client.apply_custom()
            await settled(qapp, writer)
            assert client.applied_gains == (2.0,) * 10
        finally:
            client.shutdown()
            EqualizerApoWriter.close_shared()

    asyncio.run(run())
