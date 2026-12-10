import json
import ssl
import tomllib
import urllib.error
import urllib.request
from email.message import Message
from types import TracebackType

import pytest

from core.utils import update_service
from settings import GITHUB_LATEST_RELEASE_URL, GITHUB_PREVIEW_RELEASE_URL, GITHUB_RELEASES_URL, GITHUB_URL
from tests.support.source import REPO_ROOT


class _Response:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def __enter__(self) -> _Response:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None

    def read(self) -> bytes:
        return self._payload


def _release_payload(tag_name: str, name: str, asset_name: str, download_url: str) -> bytes:
    return json.dumps(
        {
            "tag_name": tag_name,
            "name": name,
            "body": "Fork release notes",
            "assets": [{"name": asset_name, "browser_download_url": download_url, "size": 123}],
        }
    ).encode()


def _atom_entry(tag: str, title: str) -> str:
    return (
        "<entry>"
        f'<link rel="alternate" type="text/html" href="{GITHUB_URL}/releases/tag/{tag}"/>'
        f"<title>{title}</title>"
        '<content type="html">&lt;p&gt;Fork notes&lt;/p&gt;</content>'
        "</entry>"
    )


def _atom_feed(*entries: str) -> bytes:
    return ('<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="en-US">' + "".join(entries) + "</feed>").encode()


def _forbidden(url: str) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(url, 403, "Forbidden", Message(), None)


def test_update_urls_use_the_fork() -> None:
    assert GITHUB_URL == "https://github.com/PhamCarrot/yasb"
    assert GITHUB_RELEASES_URL == "https://github.com/PhamCarrot/yasb/releases"
    assert GITHUB_LATEST_RELEASE_URL == "https://github.com/PhamCarrot/yasb/releases/latest"
    assert GITHUB_PREVIEW_RELEASE_URL == "https://github.com/PhamCarrot/yasb/releases/tag/preview"
    assert update_service.GITHUB_API_URL == "https://api.github.com/repos/PhamCarrot/yasb/releases/latest"
    assert update_service.GITHUB_API_PREVIEW_URL == "https://api.github.com/repos/PhamCarrot/yasb/releases/tags/preview"
    assert update_service.GITHUB_FALLBACK_URL == "https://github.com/PhamCarrot/yasb/releases.atom"


@pytest.mark.parametrize(
    ("channel", "api_url", "tag_name", "release_name", "asset_name", "expected_version", "download_url"),
    [
        (
            "stable",
            "https://api.github.com/repos/PhamCarrot/yasb/releases/latest",
            "v2.2.0",
            "v2.2.0",
            "yasb-2.2.0-x64.msi",
            "2.2.0",
            "https://github.com/PhamCarrot/yasb/releases/download/v2.2.0/yasb-2.2.0-x64.msi",
        ),
        (
            "preview",
            "https://api.github.com/repos/PhamCarrot/yasb/releases/tags/preview",
            "preview",
            "YASB 2.2.0 Preview (abc1234)",
            "yasb-preview-x64.msi",
            "preview-abc1234",
            "https://github.com/PhamCarrot/yasb/releases/download/preview/yasb-preview-x64.msi",
        ),
    ],
)
def test_primary_release_feed_uses_fork(
    monkeypatch: pytest.MonkeyPatch,
    channel: str,
    api_url: str,
    tag_name: str,
    release_name: str,
    asset_name: str,
    expected_version: str,
    download_url: str,
) -> None:
    requested_urls: list[str] = []

    def fake_urlopen(request: urllib.request.Request, *, context: ssl.SSLContext, timeout: int) -> _Response:
        requested_urls.append(request.full_url)
        return _Response(_release_payload(tag_name, release_name, asset_name, download_url))

    monkeypatch.setattr(update_service, "ARCHITECTURE", "x64")
    monkeypatch.setattr(update_service.urllib.request, "urlopen", fake_urlopen)

    result = update_service.UpdateService().check_for_updates(channel=channel, skip_version_check=True)

    assert requested_urls == [api_url]
    assert result is not None
    assert result.version == expected_version
    assert result.download_url == download_url
    assert result.asset_name == asset_name


@pytest.mark.parametrize(
    ("channel", "api_url", "skipped_tag", "tag_name", "release_name", "expected_version", "download_url"),
    [
        (
            "stable",
            "https://api.github.com/repos/PhamCarrot/yasb/releases/latest",
            "preview",
            "v2.2.0",
            "v2.2.0",
            "2.2.0",
            "https://github.com/PhamCarrot/yasb/releases/download/v2.2.0/yasb-2.2.0-x64.msi",
        ),
        (
            "preview",
            "https://api.github.com/repos/PhamCarrot/yasb/releases/tags/preview",
            "v2.2.0",
            "preview",
            "YASB 2.2.0 Preview (abc1234)",
            "preview-abc1234",
            "https://github.com/PhamCarrot/yasb/releases/download/preview/yasb-preview-x64.msi",
        ),
    ],
)
def test_atom_fallback_uses_fork(
    monkeypatch: pytest.MonkeyPatch,
    channel: str,
    api_url: str,
    skipped_tag: str,
    tag_name: str,
    release_name: str,
    expected_version: str,
    download_url: str,
) -> None:
    requested_urls: list[str] = []
    feed = _atom_feed(_atom_entry(skipped_tag, "Skipped release"), _atom_entry(tag_name, release_name))

    def fake_urlopen(request: urllib.request.Request, *, context: ssl.SSLContext, timeout: int) -> _Response:
        requested_urls.append(request.full_url)
        if len(requested_urls) == 1:
            raise _forbidden(request.full_url)
        return _Response(feed)

    monkeypatch.setattr(update_service, "ARCHITECTURE", "x64")
    monkeypatch.setattr(update_service.urllib.request, "urlopen", fake_urlopen)

    result = update_service.UpdateService().check_for_updates(channel=channel, skip_version_check=True)

    assert requested_urls == [api_url, "https://github.com/PhamCarrot/yasb/releases.atom"]
    assert result is not None
    assert result.version == expected_version
    assert result.download_url == download_url
    assert result.asset_size is None
    assert result.changelog == "<p>Fork notes</p>"


@pytest.mark.parametrize(
    ("channel", "api_url"),
    [
        ("stable", "https://api.github.com/repos/PhamCarrot/yasb/releases/latest"),
        ("preview", "https://api.github.com/repos/PhamCarrot/yasb/releases/tags/preview"),
    ],
)
def test_empty_atom_fallback_is_not_an_error(monkeypatch: pytest.MonkeyPatch, channel: str, api_url: str) -> None:
    requested_urls: list[str] = []

    def fake_urlopen(request: urllib.request.Request, *, context: ssl.SSLContext, timeout: int) -> _Response:
        requested_urls.append(request.full_url)
        if len(requested_urls) == 1:
            raise _forbidden(request.full_url)
        return _Response(_atom_feed())

    monkeypatch.setattr(update_service, "ARCHITECTURE", "x64")
    monkeypatch.setattr(update_service.urllib.request, "urlopen", fake_urlopen)

    result = update_service.UpdateService().check_for_updates(channel=channel, skip_version_check=True)

    assert result is None
    assert requested_urls == [api_url, "https://github.com/PhamCarrot/yasb/releases.atom"]


@pytest.mark.parametrize(
    ("channel", "api_url"),
    [
        ("stable", "https://api.github.com/repos/PhamCarrot/yasb/releases/latest"),
        ("preview", "https://api.github.com/repos/PhamCarrot/yasb/releases/tags/preview"),
    ],
)
def test_missing_fork_release_is_not_an_error(monkeypatch: pytest.MonkeyPatch, channel: str, api_url: str) -> None:
    requested_urls: list[str] = []

    def fake_urlopen(request: urllib.request.Request, *, context: ssl.SSLContext, timeout: int) -> _Response:
        requested_urls.append(request.full_url)
        raise urllib.error.HTTPError(request.full_url, 404, "Not Found", Message(), None)

    monkeypatch.setattr(update_service, "ARCHITECTURE", "x64")
    monkeypatch.setattr(update_service.urllib.request, "urlopen", fake_urlopen)

    result = update_service.UpdateService().check_for_updates(channel=channel, skip_version_check=True)

    assert result is None
    assert requested_urls == [api_url]


def test_package_changelog_metadata_uses_fork() -> None:
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    urls = project["project"]["urls"]
    assert urls["Changelog"] == "https://github.com/PhamCarrot/yasb/releases/latest"


def test_update_sources_do_not_reference_upstream_releases() -> None:
    for relative_path in (
        "src/settings.py",
        "src/cli.py",
        "src/core/ui/views/updater.py",
        "src/core/utils/update_service.py",
        "pyproject.toml",
    ):
        text = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "https://github.com/amnweb/yasb/releases" not in text
        assert "https://api.github.com/repos/amnweb/yasb/releases" not in text
        assert "https://api.yasb.dev/github-meta.json" not in text
