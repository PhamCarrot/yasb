import pytest

from core.services.media_v2.lyrics.provider import LyricsQuery, LyricsRequest
from core.services.media_v2.lyrics.titles import search_query


@pytest.mark.parametrize(
    ("title", "artist", "expected_title", "expected_artist"),
    [
        ("Taylor Swift - Anti-Hero (Official Music Video)", "TaylorSwiftVEVO", "anti-hero", "taylor swift"),
        ("Anti-Hero", "Taylor Swift - Topic", "anti-hero", "taylor swift"),
        (
            "Đừng Làm Trái Tim Anh Đau | Official Music Video",
            "Sơn Tùng M-TP Official",
            "đừng làm trái tim anh đau",
            "sơn tùng m-tp",
        ),
        (
            "HIEUTHUHAI - Không Thể Say (prod. by Kewtiie) [Official Lyric Video]",
            "HIEUTHUHAI",
            "không thể say",
            "hieuthuhai",
        ),
        ("Blinding Lights (Live)", "The Weeknd", "blinding lights (live)", "the weeknd"),
        ("Stay (feat. Justin Bieber)", "The Kid LAROI", "stay", "the kid laroi"),
        ("Song Title [MV]", "Some Artist", "song title", "some artist"),
        ("Plain Title", "Artist", "plain title", "artist"),
    ],
)
def test_youtube_titles_are_cleaned_for_search(
    title: str, artist: str, expected_title: str, expected_artist: str
) -> None:
    cleaned = search_query(LyricsQuery(title, artist).normalized())
    assert (cleaned.title, cleaned.artist) == (expected_title, expected_artist)


def test_the_original_title_is_tried_after_every_provider_misses() -> None:
    query = LyricsQuery("Taylor Swift - Anti-Hero (Official Music Video)", "TaylorSwiftVEVO").normalized()
    request = LyricsRequest(query, providers=("lrclib", "netease"))
    assert "anti-hero" in request.url and "official" not in request.url
    request = request.fallback()
    assert request is not None and request.provider == "netease" and not request.raw
    request = request.fallback()
    assert request is not None and request.stage == "netease-search"
    request = request.fallback()
    assert request is not None and request.raw and request.provider == "lrclib" and "official" in request.url
    request = request.fallback()
    assert request is not None and request.provider == "netease"
    request = request.fallback()
    assert request is not None and request.fallback() is None


def test_a_clean_title_has_no_second_round() -> None:
    request = LyricsRequest(LyricsQuery("Plain Title", "Artist").normalized(), providers=("lrclib",))
    assert request.fallback() is None
