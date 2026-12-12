from typing import Any, cast

import pytest
from PyQt6.QtCore import QModelIndex, QObject, pyqtSignal
from PyQt6.QtGui import QGuiApplication

from core.services.media_v2.lyrics import LyricsQuery, LyricsState, MediaLyrics, MediaLyricsLine, MediaLyricsRows
from core.services.media_v2.lyrics import line as line_module
from core.services.media_v2.lyrics.model import LyricLine, LyricsDocument, LyricWord, parse_lyrics


class Player(QObject):
    playerChanged = pyqtSignal()
    positionChanged = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.values: dict[str, object] = {"available": False}

    def property(self, name: str | None) -> object:
        return self.values.get(name or "")


class Owner(QObject):
    changed = pyqtSignal(object)

    def __init__(self) -> None:
        super().__init__()
        self.closed = False
        self.states: dict[LyricsQuery, LyricsState] = {}
        self.watched: dict[object, LyricsQuery] = {}
        self.retried: list[LyricsQuery] = []

    def configure(self, **_: object) -> None:
        pass

    def state(self, query: LyricsQuery) -> LyricsState:
        return self.states.get(query, LyricsState("loading"))

    def watch(self, token: object, query: LyricsQuery) -> None:
        self.watched[token] = query

    def unwatch(self, token: object) -> None:
        self.watched.pop(token, None)

    def retry(self, query: LyricsQuery) -> None:
        self.retried.append(query)


def test_lyrics_rows_roles_utf16_offsets_rtl_and_plain_fallback() -> None:
    words = (
        LyricWord(1000, None, "alpha "),
        LyricWord(2000, 3000, "😀 "),
        LyricWord(4000, None, "שלום"),
    )
    doc = LyricsDocument(
        (
            LyricLine(1000, 5000, "alpha 😀 שלום", words),
            LyricLine(6000, None, "next line"),
        ),
        source="lrclib",
        warnings=("warn1",),
    )
    rows = MediaLyricsRows()
    assert rows.documentId == 0
    assert rows.rowCount() == 0

    assert rows.set_document(doc) is True
    assert rows.set_document(doc) is False
    assert rows.documentId == 1
    assert rows.count == 2
    assert rows.timed is True
    assert rows.wordTimed is True
    assert rows.source == "lrclib"
    assert rows.property("warnings") == ["warn1"]
    assert rows.property("starts") == [1000, 6000]
    assert rows.property("ends") == [5000, -1]
    assert rows.lineText(0) == "alpha 😀 שלום"
    assert rows.lineText(5) == ""

    idx0 = rows.index(0, 0, QModelIndex())
    assert rows.data(idx0, MediaLyricsRows.TextRole) == "alpha 😀 שלום"
    assert rows.data(idx0, MediaLyricsRows.StartMsRole) == 1000
    assert rows.data(idx0, MediaLyricsRows.EndMsRole) == 5000
    assert rows.data(idx0, MediaLyricsRows.PlainRole) is False

    word_list: list[dict[str, Any]] = rows.data(idx0, MediaLyricsRows.WordsRole)
    assert word_list == [
        {"startMs": 1000, "endMs": 2000, "start": 0, "length": 6, "rtl": False},
        {"startMs": 2000, "endMs": 3000, "start": 6, "length": 3, "rtl": False},
        {"startMs": 4000, "endMs": 5000, "start": 9, "length": 4, "rtl": True},
    ]

    plain_doc = LyricsDocument(plain="first plain\nsecond plain", source="netease")
    assert rows.set_document(plain_doc) is True
    assert rows.documentId == 2
    assert rows.timed is False
    assert rows.wordTimed is False
    assert rows.property("starts") == []
    assert rows.property("ends") == []
    assert rows.count == 2
    idx1 = rows.index(1, 0, QModelIndex())
    assert rows.data(idx1, MediaLyricsRows.TextRole) == "second plain"
    assert rows.data(idx1, MediaLyricsRows.StartMsRole) == -1
    assert rows.data(idx1, MediaLyricsRows.PlainRole) is True


def test_lyrics_panel_states_follow_player_and_owner(qapp: QGuiApplication) -> None:
    player, owner = Player(), Owner()
    panel = MediaLyrics()
    setattr(panel, "_service", owner)
    panel.setProperty("player", player)
    assert panel.property("message") == "Nothing playing"

    player.values.update(
        available=True,
        sessionId="one",
        seekRevision=1,
        title="Song",
        artist="Artist",
        albumTitle="",
        duration=200.0,
        canSeek=True,
    )
    player.playerChanged.emit()
    assert panel.property("message") == "Select Lyrics to look up this track"
    assert panel.property("seekIdentity") == ["one", 1]

    panel.setProperty("shown", True)
    panel.setProperty("active", True)
    assert panel.property("message") == "Searching lyrics…"
    expected = LyricsQuery("Song", "Artist", "", 200000).normalized()
    assert list(owner.watched.values()) == [expected]

    owner.states[expected] = LyricsState("missing", detail="No match")
    owner.changed.emit(expected)
    assert panel.property("message") == "No lyrics found\nNo match"
    assert panel.property("retryVisible") and panel.property("retryEnabled")

    owner.states[expected] = LyricsState("ready", parse_lyrics("[00:01]one\n[00:02]two"))
    owner.changed.emit(expected)
    assert panel.property("hasText") is True
    assert cast(MediaLyricsRows, panel.rows).count == 2
    panel.shutdown()
    assert not owner.watched


def test_manual_lyrics_lookup_when_auto_lookup_disabled(qapp: QGuiApplication) -> None:
    player, owner = Player(), Owner()
    expected_query = LyricsQuery("Song", "Artist", "", 200000).normalized()
    owner.states[expected_query] = LyricsState("idle")
    panel = MediaLyrics()
    setattr(panel, "_service", owner)
    panel.setProperty("autoLookup", False)
    panel.setProperty("player", player)
    panel.setProperty("shown", True)
    panel.setProperty("active", True)

    assert panel.property("message") == "Nothing playing"
    assert panel.property("retryVisible") is False

    player.values.update(
        available=True, sessionId="one", seekRevision=1, title="Song", artist="Artist", albumTitle="", duration=200.0
    )
    player.playerChanged.emit()

    assert panel.property("message") == "Automatic lyrics lookup is off"
    assert panel.property("retryVisible") is True
    assert panel.property("retryEnabled") is True
    assert panel.property("retryText") == "Search"
    assert not owner.watched

    panel.retry()
    assert list(owner.watched.values()) == [expected_query]
    assert not owner.retried

    player.playerChanged.emit()
    assert list(owner.watched.values()) == [expected_query]

    owner.states[expected_query] = LyricsState("ready", parse_lyrics("[00:01]Found manually"))
    owner.changed.emit(expected_query)
    assert panel.property("hasText") is True
    assert panel.property("retryVisible") is False
    assert panel.property("retryText") == "Retry"
    panel.shutdown()


def test_lyrics_line_lazy_lifecycle_and_plain_fallback(qapp: QGuiApplication, monkeypatch: pytest.MonkeyPatch) -> None:
    owner = Owner()
    shared_calls = 0

    def get_shared() -> Owner:
        nonlocal shared_calls
        shared_calls += 1
        return owner

    monkeypatch.setattr(line_module.LyricsService, "shared", staticmethod(get_shared))

    player = Player()
    player.values.update(
        available=True,
        sessionId="one",
        seekRevision=1,
        title="Song",
        artist="Artist",
        albumTitle="",
        duration=200.0,
    )
    line = MediaLyricsLine()
    try:
        line.setProperty("player", player)
        assert shared_calls == 0
        assert not line.property("ready")

        line.setProperty("active", True)
        assert shared_calls == 1
        assert len(owner.watched) == 1
        query = next(iter(owner.watched.values()))

        owner.states[query] = LyricsState("ready", parse_lyrics("[00:01.00]first\n[00:02.00]second"))
        owner.changed.emit(query)
        assert line.property("ready") is True
        assert cast(MediaLyricsRows, line.rows).count == 2

        owner.states[query] = LyricsState("ready", LyricsDocument(plain="Unsynced lyrics"))
        owner.changed.emit(query)
        assert line.property("ready") is False
        assert cast(MediaLyricsRows, line.rows).count == 0

        line.setProperty("active", False)
        assert not owner.watched
        assert line.property("ready") is False
    finally:
        line.shutdown()
