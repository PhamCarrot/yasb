from pathlib import Path

import pytest

from core.services.media_v2 import popup_state
from core.services.media_v2.lyrics.offsets import LyricsOffsets


@pytest.fixture(autouse=True)
def lyric_offsets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> LyricsOffsets:
    offsets = LyricsOffsets(tmp_path / "lyric_offsets.json")
    monkeypatch.setattr(LyricsOffsets, "_shared", offsets)
    return offsets


@pytest.fixture(autouse=True)
def popup_state_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    file = tmp_path / "popup.json"
    monkeypatch.setattr(popup_state, "state_file", lambda: file)
    return file
