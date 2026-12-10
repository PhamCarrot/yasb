from core.utils.markdown import strip_commit_links

REPO_URL = "https://github.com/PhamCarrot/yasb"


def test_strip_commit_links_preserves_html_link_attributes() -> None:
    examples = [
        f'<a href="{REPO_URL}/commit/abcdef123456">abcdef1</a>',
        f'<a data-hovercard-url="{REPO_URL}/commit/abcdef123456" href="{REPO_URL}/commit/abcdef123456">abcdef1</a>',
        f'<a href="{REPO_URL}/pull/123">#123</a>',
        f'<a href="{REPO_URL}/compare/v2.1.0...v2.2.0">compare</a>',
    ]
    for html in examples:
        assert strip_commit_links(html, repo_url=REPO_URL) == html


def test_strip_commit_links_rewrites_bare_github_urls() -> None:
    assert (
        strip_commit_links(f"fix {REPO_URL}/commit/abcdef123456", repo_url=REPO_URL)
        == f"fix [abcdef1]({REPO_URL}/commit/abcdef123456)"
    )
    assert strip_commit_links(f"fix {REPO_URL}/pull/123", repo_url=REPO_URL) == f"fix [#123]({REPO_URL}/pull/123)"
    assert (
        strip_commit_links(f"changes {REPO_URL}/compare/v2.1.0...v2.2.0", repo_url=REPO_URL)
        == f"changes <{REPO_URL}/compare/v2.1.0...v2.2.0>"
    )
