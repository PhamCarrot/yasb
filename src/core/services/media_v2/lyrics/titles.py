from __future__ import annotations

import re
import unicodedata
from dataclasses import replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.services.media_v2.lyrics.provider import LyricsQuery

_SEPARATORS = re.compile(r"\s+[|｜]\s+|\s+//\s+")
_GROUP = re.compile(r"\s*[\(\[【（「]([^\)\]】）」]*)[\)\]】）」]")
_NOISE = re.compile(
    r"(?i)\b(official|video|audio|lyrics?|visuali[sz]er|m/?v|hd|hq|4k|8k|vietsub|engsub|kara|prod\.?|"
    r"performance|teaser|trailer|color\s+coded|full\s+album)\b"
)
_FEATURE = re.compile(r"(?i)\s*[\(\[]?\s*\b(feat\.?|ft\.?|featuring)\s+[^\)\]]*[\)\]]?")
_CHANNEL = re.compile(r"(?i)\s*(-\s*topic|vevo|official)\s*$")
_DASH = re.compile(r"\s+[-–—]\s+")


def _clean(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


def _fold(text: str) -> str:
    return re.sub(r"\W+", "", text.casefold())


def search_query(query: LyricsQuery) -> LyricsQuery:
    title = _SEPARATORS.split(_clean(query.title))[0]
    title = _GROUP.sub(lambda match: "" if _NOISE.search(match[1]) else match[0], title)
    artist = _CHANNEL.sub("", _clean(query.artist)).strip()
    parts = _DASH.split(title, maxsplit=1)
    if len(parts) == 2:
        left, right = parts[0].strip(), parts[1].strip()
        channel = _fold(artist)
        if left and right and (not channel or channel in _fold(left) or _fold(left) in channel):
            artist, title = left, right
    title = _FEATURE.sub("", title)
    artist = _FEATURE.sub("", artist)
    title = re.sub(r"(?i)\s*\b(official\s+)?(music\s+)?video\b\s*$", "", title)
    title, artist = _clean(title).strip(" -–—"), _clean(artist).strip(" -–—")
    if not title or (title == _clean(query.title) and (artist or query.artist) == _clean(query.artist)):
        return query
    return replace(query, title=title, artist=artist or query.artist).normalized()
