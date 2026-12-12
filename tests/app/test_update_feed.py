import json
import ssl
import tomllib
import urllib.error
import urllib.request
from email.message import Message
from types import TracebackType

import pytest

from core.app.update import service as update_service
from core.utils.markdown import strip_commit_links
from settings import GITHUB_LATEST_RELEASE_URL, GITHUB_RELEASES_URL, GITHUB_URL
from tests.support.source import REPO_ROOT

FORK_API = "https://api.github.com/repos/PhamCarrot/yasb/releases"
FORK_ATOM = "https://github.com/PhamCarrot/yasb/releases.atom"
CHANNEL_API = {"stable": f"{FORK_API}/latest", "preview": f"{FORK_API}/tags/preview", "dev": f"{FORK_API}/tags/dev"}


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
    assert update_service.RELEASE_URLS == CHANNEL_API
    assert update_service.GITHUB_FALLBACK_URL == FORK_ATOM


@pytest.mark.parametrize(
    ("channel", "tag_name", "release_name", "asset_name", "expected_version"),
    [
        ("stable", "v3.1.0", "v3.1.0", "yasb-3.1.0-x64.msi", "3.1.0"),
        ("preview", "preview", "YASB 3.1.0 Preview (abc1234)", "yasb-preview-x64.msi", "preview-abc1234"),
        ("dev", "dev", "YASB 3.1.0 Dev (def5678)", "yasb-dev-x64.msi", "dev-def5678"),
    ],
)
def test_primary_release_feed_uses_fork(
    monkeypatch: pytest.MonkeyPatch,
    channel: str,
    tag_name: str,
    release_name: str,
    asset_name: str,
    expected_version: str,
) -> None:
    requested_urls: list[str] = []
    download_url = f"{GITHUB_URL}/releases/download/{tag_name}/{asset_name}"

    def fake_urlopen(request: urllib.request.Request, *, context: ssl.SSLContext, timeout: int) -> _Response:
        requested_urls.append(request.full_url)
        return _Response(_release_payload(tag_name, release_name, asset_name, download_url))

    monkeypatch.setattr(update_service, "ARCHITECTURE", "x64")
    monkeypatch.setattr(update_service.urllib.request, "urlopen", fake_urlopen)

    result = update_service.UpdateService().check_for_updates(channel=channel, skip_version_check=True)

    assert requested_urls == [CHANNEL_API[channel]]
    assert result is not None
    assert result.version == expected_version
    assert result.download_url == download_url
    assert result.asset_name == asset_name


@pytest.mark.parametrize(
    ("channel", "skipped_tag", "tag_name", "release_name", "expected_version", "asset_name"),
    [
        ("stable", "preview", "v3.1.0", "v3.1.0", "3.1.0", "yasb-3.1.0-x64.msi"),
        ("preview", "v3.1.0", "preview", "YASB 3.1.0 Preview (abc1234)", "preview-abc1234", "yasb-preview-x64.msi"),
        ("dev", "preview", "dev", "YASB 3.1.0 Dev (def5678)", "dev-def5678", "yasb-dev-x64.msi"),
    ],
)
def test_atom_fallback_uses_fork(
    monkeypatch: pytest.MonkeyPatch,
    channel: str,
    skipped_tag: str,
    tag_name: str,
    release_name: str,
    expected_version: str,
    asset_name: str,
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

    assert requested_urls == [CHANNEL_API[channel], FORK_ATOM]
    assert result is not None
    assert result.version == expected_version
    assert result.download_url == f"{GITHUB_URL}/releases/download/{tag_name}/{asset_name}"
    assert result.asset_size is None
    assert result.changelog == "<p>Fork notes</p>"


@pytest.mark.parametrize("channel", ["stable", "preview", "dev"])
def test_empty_atom_fallback_is_not_an_error(monkeypatch: pytest.MonkeyPatch, channel: str) -> None:
    requested_urls: list[str] = []

    def fake_urlopen(request: urllib.request.Request, *, context: ssl.SSLContext, timeout: int) -> _Response:
        requested_urls.append(request.full_url)
        if len(requested_urls) == 1:
            raise _forbidden(request.full_url)
        return _Response(_atom_feed())

    monkeypatch.setattr(update_service, "ARCHITECTURE", "x64")
    monkeypatch.setattr(update_service.urllib.request, "urlopen", fake_urlopen)

    assert update_service.UpdateService().check_for_updates(channel=channel, skip_version_check=True) is None
    assert requested_urls == [CHANNEL_API[channel], FORK_ATOM]


@pytest.mark.parametrize("channel", ["stable", "preview", "dev"])
def test_missing_fork_release_is_not_an_error(monkeypatch: pytest.MonkeyPatch, channel: str) -> None:
    requested_urls: list[str] = []

    def fake_urlopen(request: urllib.request.Request, *, context: ssl.SSLContext, timeout: int) -> _Response:
        requested_urls.append(request.full_url)
        raise urllib.error.HTTPError(request.full_url, 404, "Not Found", Message(), None)

    monkeypatch.setattr(update_service, "ARCHITECTURE", "x64")
    monkeypatch.setattr(update_service.urllib.request, "urlopen", fake_urlopen)

    assert update_service.UpdateService().check_for_updates(channel=channel, skip_version_check=True) is None
    assert requested_urls == [CHANNEL_API[channel]]


def test_package_changelog_metadata_uses_fork() -> None:
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["urls"]["Changelog"] == "https://github.com/PhamCarrot/yasb/releases/latest"


def test_update_sources_do_not_reference_upstream_releases() -> None:
    for relative_path in ("src/settings.py", "src/cli.py", "src/core/app/update/service.py", "pyproject.toml"):
        text = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "https://github.com/amnweb/yasb/releases" not in text
        assert "https://api.github.com/repos/amnweb/yasb/releases" not in text
        assert "https://api.yasb.dev/github-meta.json" not in text


def test_strip_commit_links_preserves_html_link_attributes() -> None:
    examples = [
        f'<a href="{GITHUB_URL}/commit/abcdef123456">abcdef1</a>',
        f'<a data-hovercard-url="{GITHUB_URL}/commit/abcdef123456" href="{GITHUB_URL}/commit/abcdef123456">x</a>',
        f'<a href="{GITHUB_URL}/pull/123">#123</a>',
        f'<a href="{GITHUB_URL}/compare/v3.0.0...v3.1.0">compare</a>',
    ]
    for html in examples:
        assert strip_commit_links(html, repo_url=GITHUB_URL) == html


def test_strip_commit_links_rewrites_bare_github_urls() -> None:
    assert (
        strip_commit_links(f"fix {GITHUB_URL}/commit/abcdef123456", repo_url=GITHUB_URL)
        == f"fix [abcdef1]({GITHUB_URL}/commit/abcdef123456)"
    )
    assert strip_commit_links(f"fix {GITHUB_URL}/pull/123", repo_url=GITHUB_URL) == f"fix [#123]({GITHUB_URL}/pull/123)"
    assert (
        strip_commit_links(f"changes {GITHUB_URL}/compare/v3.0.0...v3.1.0", repo_url=GITHUB_URL)
        == f"changes <{GITHUB_URL}/compare/v3.0.0...v3.1.0>"
    )
