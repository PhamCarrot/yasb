from __future__ import annotations

import math
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, cast

from PyQt6 import sip
from PyQt6.QtCore import QAbstractListModel, QModelIndex, QObject, Qt, pyqtProperty, pyqtSignal, pyqtSlot

from core.services.media_v2.lyrics.model import LyricsDocument
from core.services.media_v2.lyrics.provider import LyricsQuery, Provider


def _utf16_len(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def _rtl(text: str) -> bool:
    return any(unicodedata.bidirectional(character) in ("R", "AL") for character in text)


def resolve_providers(
    provider_order: Sequence[str],
    better_lyrics_enabled: bool,
    musixmatch_enabled: bool,
    musixmatch_api_key: str,
) -> tuple[Provider, ...]:
    has_key = bool(musixmatch_api_key.strip())
    private = {
        "better_lyrics": better_lyrics_enabled,
        "musixmatch": musixmatch_enabled and has_key,
    }
    valid = {"lrclib", "netease", "better_lyrics", "musixmatch"}
    active = [name for name in provider_order if name in valid and (name not in private or private[name])]
    if not active:
        active = ["lrclib", "netease"]
        if better_lyrics_enabled:
            active.append("better_lyrics")
        if musixmatch_enabled and has_key:
            active.append("musixmatch")
    return tuple(cast(list[Provider], active))


def resolve_credentials(musixmatch_api_key: str) -> dict[str, str]:
    return {"musixmatch": musixmatch_api_key.strip()}


def read_player_query(player: QObject | None) -> tuple[tuple[str, int] | None, LyricsQuery | None, bool]:
    if player is None or sip.isdeleted(player):
        return None, None, False
    available = bool(player.property("available"))
    revision = player.property("seekRevision")
    association = (
        (str(player.property("sessionId")), int(revision))
        if available and isinstance(revision, int) and revision >= 0
        else None
    )
    query = None
    if association is not None:
        duration = float(player.property("duration") or 0)
        duration_ms = round(duration * 1000) if duration and math.isfinite(duration) and duration > 0 else None
        try:
            query = LyricsQuery(
                str(player.property("title") or ""),
                str(player.property("artist") or ""),
                str(player.property("albumTitle") or ""),
                duration_ms,
            ).normalized()
        except ValueError:
            pass
    return association, query, available


@dataclass(frozen=True)
class _Row:
    text: str
    start_ms: int
    end_ms: int
    words: list[dict[str, Any]]
    plain: bool


class MediaLyricsRows(QAbstractListModel):
    TextRole = Qt.ItemDataRole.UserRole + 1
    StartMsRole = Qt.ItemDataRole.UserRole + 2
    EndMsRole = Qt.ItemDataRole.UserRole + 3
    WordsRole = Qt.ItemDataRole.UserRole + 4
    PlainRole = Qt.ItemDataRole.UserRole + 5

    changed = pyqtSignal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._document: LyricsDocument | None = None
        self._rows: list[_Row] = []
        self._starts: list[int] = []
        self._ends: list[int] = []
        self._document_id = 0
        self._timed = False
        self._word_timed = False
        self._instrumental = False
        self._source = ""
        self._warnings: list[str] = []

    def roleNames(self) -> dict[int, Any]:
        return {
            self.TextRole: b"text",
            self.StartMsRole: b"startMs",
            self.EndMsRole: b"endMs",
            self.WordsRole: b"words",
            self.PlainRole: b"plain",
        }

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._rows)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        row_index = index.row()
        if not 0 <= row_index < len(self._rows):
            return None
        row = self._rows[row_index]
        if role in (Qt.ItemDataRole.DisplayRole, self.TextRole):
            return row.text
        if role == self.StartMsRole:
            return row.start_ms
        if role == self.EndMsRole:
            return row.end_ms
        if role == self.WordsRole:
            return row.words
        if role == self.PlainRole:
            return row.plain
        return None

    @pyqtProperty(int, notify=changed)
    def count(self) -> int:
        return len(self._rows)

    @pyqtProperty(bool, notify=changed)
    def timed(self) -> bool:
        return self._timed

    @pyqtProperty(bool, notify=changed)
    def wordTimed(self) -> bool:
        return self._word_timed

    @pyqtProperty(bool, notify=changed)
    def instrumental(self) -> bool:
        return self._instrumental

    @pyqtProperty(str, notify=changed)
    def source(self) -> str:
        return self._source

    @pyqtProperty("QStringList", notify=changed)
    def warnings(self) -> list[str]:
        return list(self._warnings)

    @pyqtProperty(int, notify=changed)
    def documentId(self) -> int:
        return self._document_id

    @pyqtProperty("QVariantList", notify=changed)
    def starts(self) -> list[int]:
        return list(self._starts)

    @pyqtProperty("QVariantList", notify=changed)
    def ends(self) -> list[int]:
        return list(self._ends)

    @pyqtSlot(int, result="QString")
    def lineText(self, row: int) -> str:
        if 0 <= row < len(self._rows):
            return self._rows[row].text
        return ""

    @property
    def document(self) -> LyricsDocument | None:
        return self._document

    def set_document(self, document: LyricsDocument | None) -> bool:
        if document is self._document:
            return False
        rows: list[_Row] = []
        starts: list[int] = []
        ends: list[int] = []
        if document is not None and document.lines:
            for line in document.lines:
                words: list[dict[str, Any]] = []
                if line.words:
                    word_starts = sorted({word.start_ms for word in line.words})
                    following = dict(zip(word_starts, word_starts[1:]))
                    offset = 0
                    for word in line.words:
                        length = _utf16_len(word.text)
                        if length:
                            end_ms = (
                                word.end_ms if word.end_ms is not None else following.get(word.start_ms, line.end_ms)
                            )
                            words.append(
                                {
                                    "startMs": word.start_ms,
                                    "endMs": -1 if end_ms is None else end_ms,
                                    "start": offset,
                                    "length": length,
                                    "rtl": _rtl(word.text),
                                }
                            )
                            offset += length
                end_ms = -1 if line.end_ms is None else line.end_ms
                rows.append(_Row(line.text, line.start_ms, end_ms, words, False))
                starts.append(line.start_ms)
                ends.append(end_ms)
        elif document is not None and document.plain:
            for text in document.plain.splitlines():
                rows.append(_Row(text, -1, -1, [], True))

        self.beginResetModel()
        self._document = document
        self._rows = rows
        self._starts = starts
        self._ends = ends
        self._document_id += 1
        self._timed = bool(document and document.lines)
        self._word_timed = bool(document and document.word_synced)
        self._instrumental = bool(document and document.instrumental)
        self._source = document.source if document else ""
        self._warnings = list(document.warnings) if document else []
        self.endResetModel()
        self.changed.emit()
        return True
