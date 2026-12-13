import hashlib
import json
import logging
import tempfile
import time
from contextlib import suppress
from pathlib import Path
from typing import Any, Literal, cast

from core.services.media_v2.lyrics.model import LyricLine, LyricsDocument, LyricWord
from core.services.media_v2.lyrics.provider import LyricsQuery

VERSION = 1
FOUND_TTL = 30 * 24 * 3600
MISSING_TTL = 24 * 3600
MAX_BYTES = 20 * 1024 * 1024


def _key(query: LyricsQuery) -> str:
    query = query.normalized()
    bucket = None if query.duration_ms is None else round(query.duration_ms / 2000)
    text = json.dumps([query.title, query.artist, query.album, bucket], ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


def _document(data: dict[str, Any]) -> LyricsDocument:
    lines = tuple(
        LyricLine(
            int(line[0]),
            None if line[1] is None else int(line[1]),
            str(line[2]),
            tuple(LyricWord(int(word[0]), None if word[1] is None else int(word[1]), str(word[2])) for word in line[3]),
        )
        for line in cast(list[list[Any]], data["lines"])
    )
    return LyricsDocument(
        lines=lines,
        plain=str(data["plain"]),
        instrumental=bool(data["instrumental"]),
        format=str(data["format"]),
        source=str(data["source"]),
        offset_ms=int(data["offset_ms"]),
        warnings=tuple(str(item) for item in cast(list[Any], data["warnings"])),
    )


def _payload(document: LyricsDocument) -> dict[str, Any]:
    return {
        "lines": [
            [line.start_ms, line.end_ms, line.text, [[word.start_ms, word.end_ms, word.text] for word in line.words]]
            for line in document.lines
        ],
        "plain": document.plain,
        "instrumental": document.instrumental,
        "format": document.format,
        "source": document.source,
        "offset_ms": document.offset_ms,
        "warnings": list(document.warnings),
    }


class LyricsDiskCache:
    def __init__(self, folder: Path, *, clock: Any = time.time) -> None:
        self.folder = folder
        self.clock = clock

    def _file(self, query: LyricsQuery) -> Path:
        return self.folder / f"{_key(query)}.json"

    def load(self, query: LyricsQuery) -> tuple[Literal["ready", "missing"], LyricsDocument | None, str] | None:
        file = self._file(query)
        try:
            raw: object = json.loads(file.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("Expected a JSON object")
            data = cast(dict[str, Any], raw)
            if data.get("version") != VERSION or float(data["expires"]) <= self.clock():
                file.unlink(missing_ok=True)
                return None
            status = str(data["status"])
            document = _document(cast(dict[str, Any], data["document"])) if data.get("document") else None
            if status not in ("ready", "missing") or (status == "ready") != (document is not None):
                return None
            return status, document, str(data.get("detail", ""))
        except OSError:
            return None
        except (ValueError, KeyError, TypeError, IndexError, OverflowError, RecursionError) as error:
            logging.warning("Ignoring an unreadable lyrics cache entry %s: %s", file.name, error)
            with suppress(OSError):
                file.unlink(missing_ok=True)
            return None

    def save(self, query: LyricsQuery, status: str, document: LyricsDocument | None, detail: str) -> None:
        if status not in ("ready", "missing") or (status == "ready") != (document is not None):
            return
        now = self.clock()
        data = {
            "version": VERSION,
            "status": status,
            "expires": now + (FOUND_TTL if status == "ready" else MISSING_TTL),
            "detail": detail[:256],
            "document": _payload(document) if document is not None else None,
        }
        file = self._file(query)
        temp: Path | None = None
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.folder, delete=False) as handle:
                temp = Path(handle.name)
                json.dump(data, handle, ensure_ascii=False, separators=(",", ":"))
            temp.replace(file)
            self.trim()
        except OSError as error:
            logging.warning("Could not save lyrics to the cache: %s", error)
            if temp is not None:
                with suppress(OSError):
                    temp.unlink(missing_ok=True)

    def trim(self) -> None:
        entries = sorted(
            ((entry.stat().st_mtime, entry.stat().st_size, entry) for entry in self.folder.glob("*.json")),
            key=lambda item: item[0],
        )
        total = sum(size for _, size, _ in entries)
        for _, size, entry in entries:
            if total <= MAX_BYTES:
                break
            entry.unlink(missing_ok=True)
            total -= size
