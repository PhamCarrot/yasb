# pyright: reportPrivateUsage=false

from collections.abc import Callable
from pathlib import Path

import pytest
from PyQt6.QtGui import QGuiApplication

from core.services.media_v2.lyrics import cache as cache_module
from core.services.media_v2.lyrics.cache import LyricsDiskCache
from core.services.media_v2.lyrics.model import LyricLine, LyricsDocument, LyricWord
from core.services.media_v2.lyrics.provider import LyricsQuery


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


DOCUMENT = LyricsDocument(
    lines=(LyricLine(1000, 2000, "hello world", (LyricWord(1000, 1500, "hello "), LyricWord(1500, None, "world"))),),
    format="lrc",
    source="LRCLIB",
    warnings=("note",),
)
QUERY = LyricsQuery("Song", "Artist", "", 200000)


def test_found_documents_round_trip_and_expire_after_thirty_days(tmp_path: Path) -> None:
    clock = Clock()
    disk = LyricsDiskCache(tmp_path, clock=clock)
    disk.save(QUERY, "ready", DOCUMENT, "")
    assert disk.load(LyricsQuery("song", "ARTIST", "", 200900)) == ("ready", DOCUMENT, "")
    clock.now += cache_module.FOUND_TTL + 1
    assert disk.load(QUERY) is None and not list(tmp_path.glob("*.json"))


def test_misses_last_one_day_and_errors_are_not_saved(tmp_path: Path) -> None:
    clock = Clock()
    disk = LyricsDiskCache(tmp_path, clock=clock)
    disk.save(QUERY, "missing", None, "No match")
    disk.save(LyricsQuery("Other", "Artist"), "error", None, "boom")
    assert disk.load(QUERY) == ("missing", None, "No match")
    assert disk.load(LyricsQuery("Other", "Artist")) is None
    clock.now += cache_module.MISSING_TTL + 1
    assert disk.load(QUERY) is None


def test_unreadable_entries_are_dropped_and_size_is_capped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    disk = LyricsDiskCache(tmp_path)
    disk.save(QUERY, "ready", DOCUMENT, "")
    next(tmp_path.glob("*.json")).write_text("{broken", encoding="utf-8")
    assert disk.load(QUERY) is None and not list(tmp_path.glob("*.json"))
    monkeypatch.setattr(cache_module, "MAX_BYTES", 1)
    disk.save(QUERY, "ready", DOCUMENT, "")
    disk.save(LyricsQuery("Two", "Artist"), "ready", DOCUMENT, "")
    assert len(list(tmp_path.glob("*.json"))) <= 1


def test_service_answers_from_disk_and_saves_what_it_finds(
    tmp_path: Path, qapp: QGuiApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    from core.services.media_v2.lyrics import service as service_module
    from core.services.media_v2.lyrics.service import LyricsService, LyricsState

    def run_now(work: Callable[[], object], done: Callable[[object, str], None], _failure: str) -> None:
        done(work(), "")

    def no_pump(_self: LyricsService) -> None:
        return None

    monkeypatch.setattr(service_module, "run_in_worker", run_now)
    monkeypatch.setattr(LyricsService, "_pump", no_pump)
    disk = LyricsDiskCache(tmp_path)
    disk.save(QUERY, "ready", DOCUMENT, "")
    service = LyricsService(disk=disk)
    try:
        service.watch("view", QUERY)
        assert service.state(QUERY).status == "ready" and service._reply is None and not service._queue
        other = LyricsQuery("Other", "Artist")
        service.watch("second", other)
        job = service._queue[other.normalized()]
        service._publish(job, LyricsState("ready", DOCUMENT))
        assert disk.load(other) == ("ready", DOCUMENT, "")
    finally:
        service.shutdown()


@pytest.mark.parametrize("raw", ["[]", "null", "42", '"text"'])
def test_invalid_json_shape_is_a_cache_miss(tmp_path: Path, raw: str) -> None:
    disk = LyricsDiskCache(tmp_path)
    disk._file(QUERY).write_text(raw)
    assert disk.load(QUERY) is None


def test_slow_plain_save_cannot_replace_word_upgrade(
    tmp_path: Path, qapp: QGuiApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    from concurrent.futures import ThreadPoolExecutor

    from core.services.media_v2.lyrics import service as service_module
    from core.services.media_v2.lyrics.service import LyricsService, LyricsState

    pending: list[tuple[Callable[[], object], Callable[[object, str], None]]] = []

    def delay(work: Callable[[], object], done: Callable[[object, str], None], _failure: str) -> None:
        pending.append((work, done))

    monkeypatch.setattr(service_module, "run_in_worker", delay)

    def no_pump(_service: LyricsService) -> None:
        pass

    monkeypatch.setattr(LyricsService, "_pump", no_pump)
    service = LyricsService(disk=LyricsDiskCache(tmp_path))
    try:
        service.watch("test", QUERY)
        job = service._queue[QUERY.normalized()]
        service._publish(job, LyricsState("ready", LyricsDocument(plain="first")))
        service._publish(job, LyricsState("ready", DOCUMENT))
        with ThreadPoolExecutor(max_workers=2) as pool:
            while pending:
                work, done = pending.pop()
                done(pool.submit(work).result(timeout=3), "")
        assert LyricsDiskCache(tmp_path).load(QUERY) == ("ready", DOCUMENT, "")
    finally:
        service.shutdown()
