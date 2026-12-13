import json
import logging
from contextlib import suppress
from pathlib import Path
from typing import Any, ClassVar, cast

from PyQt6.QtCore import QObject, pyqtSignal

from core.services.media_v2.lyrics.provider import LyricsQuery
from core.utils.system import app_data_path

LIMIT_MS = 10000
MAX_TRACKS = 500


def _rounded_offset(value: int) -> int:
    return round(max(-LIMIT_MS, min(LIMIT_MS, value)) / 100) * 100


def offset_key(query: LyricsQuery | None) -> str:
    if query is None:
        return ""
    query = query.normalized()
    return f"{query.artist}\x1f{query.title}"


class LyricsOffsets(QObject):
    changed = pyqtSignal(str)
    _shared: ClassVar[LyricsOffsets | None] = None

    @classmethod
    def shared(cls) -> LyricsOffsets:
        if cls._shared is None:
            cls._shared = cls(app_data_path() / "services" / "media_v2" / "lyric_offsets.json")
        return cls._shared

    def __init__(self, file: Path, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.file = file
        self._offsets: dict[str, int] = {}
        try:
            data = cast(dict[str, Any], json.loads(file.read_text(encoding="utf-8")))
            for key, raw in data.items():
                try:
                    value = _rounded_offset(int(raw))
                except ValueError, TypeError, OverflowError:
                    continue
                if value:
                    self._offsets[key] = value
                    if len(self._offsets) > MAX_TRACKS:
                        del self._offsets[next(iter(self._offsets))]
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, AttributeError) as error:
            logging.warning("Ignoring unreadable lyric offsets: %s", error)

    def get(self, query: LyricsQuery | None) -> int:
        return self._offsets.get(offset_key(query), 0)

    def set(self, query: LyricsQuery | None, value: int) -> None:
        key = offset_key(query)
        if not key:
            return
        value = _rounded_offset(value)
        if self._offsets.get(key, 0) == value:
            return
        self._offsets.pop(key, None)
        if value:
            self._offsets[key] = value
            while len(self._offsets) > MAX_TRACKS:
                del self._offsets[next(iter(self._offsets))]
        self._save()
        self.changed.emit(key)

    def _save(self) -> None:
        temp = self.file.with_name(f"{self.file.name}.tmp")
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            temp.write_text(json.dumps(self._offsets, ensure_ascii=False), encoding="utf-8")
            temp.replace(self.file)
        except OSError as error:
            logging.warning("Could not save lyric offsets: %s", error)
            with suppress(OSError):
                temp.unlink(missing_ok=True)
