from pathlib import Path

import pytest
from PyQt6.QtGui import QGuiApplication

from core.services.media_v2.lyrics import LyricsQuery, MediaLyrics, MediaLyricsLine
from core.services.media_v2.lyrics import offsets as offsets_module
from core.services.media_v2.lyrics.offsets import LyricsOffsets
from tests.services.media_v2.test_lyrics_rows import Owner, Player


def test_offsets_round_clamp_persist_and_forget_zero(tmp_path: Path) -> None:
    file = tmp_path / "offsets.json"
    offsets = LyricsOffsets(file)
    song = LyricsQuery("Song", "Artist", "", 200000)
    offsets.set(song, 249)
    assert offsets.get(LyricsQuery("SONG", "artist")) == 200
    offsets.set(song, 99999)
    assert LyricsOffsets(file).get(song) == offsets_module.LIMIT_MS
    offsets.set(song, 0)
    assert LyricsOffsets(file).get(song) == 0 and file.read_text(encoding="utf-8") == "{}"
    offsets.set(None, 500)
    file.write_text("not json", encoding="utf-8")
    assert LyricsOffsets(file).get(song) == 0


def test_offsets_keep_the_latest_tracks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(offsets_module, "MAX_TRACKS", 2)
    offsets = LyricsOffsets(tmp_path / "offsets.json")
    for name in ("one", "two", "three"):
        offsets.set(LyricsQuery(name, "Artist"), 300)
    assert [offsets.get(LyricsQuery(name, "Artist")) for name in ("one", "two", "three")] == [0, 300, 300]


def test_panel_nudges_the_playing_track_and_the_bar_line_follows(qapp: QGuiApplication) -> None:
    player = Player()
    panel, line = MediaLyrics(), MediaLyricsLine()
    setattr(panel, "_service", Owner())
    setattr(line, "_service", Owner())
    panel.setProperty("player", player)
    line.setProperty("player", player)
    moves: list[int] = []
    line.offsetChanged.connect(lambda: moves.append(int(line.property("offsetMs"))))
    player.values.update(available=True, sessionId="one", seekRevision=1, title="Song", artist="Artist", duration=200.0)
    player.playerChanged.emit()
    panel.nudgeOffset(100)
    panel.nudgeOffset(100)
    assert panel.property("offsetMs") == 200 and line.property("offsetMs") == 200
    player.values.update(title="Other")
    player.playerChanged.emit()
    assert panel.property("offsetMs") == 0 and line.property("offsetMs") == 0
    player.values.update(title="Song")
    player.playerChanged.emit()
    panel.resetOffset()
    assert panel.property("offsetMs") == 0 and [move for move in moves if move][:2] == [100, 200]
    panel.shutdown()
    line.shutdown()


def test_loading_offsets_enforces_limits_and_keeps_other_valid_tracks(tmp_path: Path) -> None:
    import json

    file = tmp_path / "offsets.json"
    query = LyricsQuery("Song", "Artist")
    file.write_text(json.dumps({offsets_module.offset_key(query): 123456, "invalid": "bad", "infinite": float("inf")}))
    assert LyricsOffsets(file).get(query) == offsets_module.LIMIT_MS
