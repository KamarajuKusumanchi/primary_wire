"""
tests/test_detect_ir_platform.py

Tests for Investis detection in detect_ir_platform.py.

_check_investis() recognizes an Investis-powered IR site via either of two
independent signals, each sufficient on its own:

  1. The "Investis Sitecore common GTM" HTML comment in <head>.
  2. The visible footer branding credit/link: "Delivered by Investis"
     (plain branding) or "Delivered by Investis Digital" (Digital branding),
     linking to investis.com or investisdigital.com respectively.

This must be detected before Notified's broad link-pattern heuristic
(_check_notified_links / NOTIFIED_DETAIL_RE) runs, because Investis's own
press-release detail URLs -- /news-releases/<year>/<mm-dd-yyyy>-<serial>,
e.g. https://ir.homedepot.com/news-releases/2026/07-15-2026-130113180 --
also match that heuristic's shape.

The tests below cover each signal in isolation, both together, and neither,
plus the end-to-end priority against Notified.

Run with:
    uv run pytest
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pytest  # noqa: E402

from reporting import detect_ir_platform  # noqa: E402
from reporting.detect_ir_platform import (  # noqa: E402
    PLATFORM_INVESTIS,
    PLATFORM_NOTIFIED,
    _check_investis,
    detect_platform_from_html,
)

# ---------------------------------------------------------------------------
# Fixtures below are trimmed-down versions of real `--debug-dump-html`
# captures, e.g.:
#   python src/scrape_investis.py --dry-run --year 2026 --slug sysco \
#       --debug-dump-html sysco.html
#   python src/scrape_investis.py --dry-run --year 2026 --slug home-depot \
#       --debug-dump-html home-depot.html
# Keeping only the structural details that matter: the <head> Sitecore GTM
# comment, the footer branding credit/link, and one news-releases link with
# Investis's <year>/<mm-dd-yyyy>-<serial> shape (which also happens to
# satisfy Notified's broad link-pattern heuristic -- see NOTIFIED_DETAIL_RE).
# ---------------------------------------------------------------------------

SITECORE_GTM_COMMENT = "<!-- Investis Sitecore common GTM -->"
SYSCO_FOOTER = (
    '<div class="inv-branding"><p><a href="http://www.investis.com" '
    'title="Delivered by Investis \u2013 link to website (opens in a new '
    'window)" target="_blank" rel="nofollow"><span>Delivered by Investis'
    '</span></a></p></div>'
)
HOME_DEPOT_FOOTER = (
    '<p><a href="https://www.investisdigital.com" '
    'title="Delivered by Investis Digital">Delivered by Investis Digital</a></p>'
)
SYSCO_NEWS_LINK = (
    '<a href="https://investors.sysco.com/annual-reports-and-sec-filings/'
    'news-releases/2026/07-14-2026-130519584">'
    "Sysco to Announce Fourth Quarter and Fiscal Year 2026 Financial Results "
    "on August 4</a>"
)
HOME_DEPOT_NEWS_LINK = (
    '<a href="https://ir.homedepot.com/news-releases/2026/07-15-2026-130113180">'
    "Some Home Depot release</a>"
)

# Sitecore comment present, no footer markup.
SYSCO_PAGE_COMMENT_ONLY = f"""
<html><head>
{SITECORE_GTM_COMMENT}
</head><body>
{SYSCO_NEWS_LINK}
</body></html>
"""

# Footer branding credit/link present, no Sitecore comment in <head>.
SYSCO_PAGE_FOOTER_ONLY = f"""
<html><head>
</head><body>
{SYSCO_NEWS_LINK}
<footer>
{SYSCO_FOOTER}
</footer>
</body></html>
"""

# Both signals present together.
HOME_DEPOT_PAGE = f"""
<html><head>
{SITECORE_GTM_COMMENT}
</head><body>
{HOME_DEPOT_NEWS_LINK}
<footer>
{HOME_DEPOT_FOOTER}
</footer>
</body></html>
"""

# Neither Investis signal present -- a genuine Notified site's page, for
# contrast.
PAGE_WITH_NEITHER_SIGNAL = """
<html><head></head><body>
<a href="https://example.com/news-releases/news-release-details/some-slug">
Some unrelated release</a>
</body></html>
"""


def test_sysco_comment_only_page_is_recognized_as_investis():
    """Sitecore comment alone is sufficient."""
    assert _check_investis(SYSCO_PAGE_COMMENT_ONLY)


def test_sysco_footer_only_page_is_recognized_as_investis():
    """Footer credit/link alone, with no Sitecore comment in <head>, is
    sufficient."""
    assert _check_investis(SYSCO_PAGE_FOOTER_ONLY)


def test_home_depot_page_is_recognized_as_investis():
    """Both signals present together is also recognized."""
    assert _check_investis(HOME_DEPOT_PAGE)


def test_page_with_neither_signal_is_not_recognized_as_investis():
    """A page with neither fingerprint is not classified as Investis."""
    assert not _check_investis(PAGE_WITH_NEITHER_SIGNAL)


def test_sysco_comment_only_page_is_not_misclassified_as_notified():
    """End-to-end: Sysco's news-releases link shape
    (/news-releases/<year>/<mm-dd-yyyy>-<serial>) also satisfies Notified's
    broad link-pattern heuristic, so Investis must be detected before that
    heuristic gets a chance to fire."""
    assert detect_platform_from_html(SYSCO_PAGE_COMMENT_ONLY) == PLATFORM_INVESTIS
    assert detect_platform_from_html(SYSCO_PAGE_COMMENT_ONLY) != PLATFORM_NOTIFIED


def test_sysco_footer_only_page_is_not_misclassified_as_notified():
    """Same as above, but with only the footer signal present (no Sitecore
    comment)."""
    assert detect_platform_from_html(SYSCO_PAGE_FOOTER_ONLY) == PLATFORM_INVESTIS
    assert detect_platform_from_html(SYSCO_PAGE_FOOTER_ONLY) != PLATFORM_NOTIFIED


def test_home_depot_page_is_not_misclassified_as_notified():
    assert detect_platform_from_html(HOME_DEPOT_PAGE) == PLATFORM_INVESTIS

# ---------------------------------------------------------------------------
# news_releases_path: the listing page it names is the one page fetched, and
# it appears in scrape_url. Modeled on Bio-Techne.
# ---------------------------------------------------------------------------

ROOT_URL = "https://investors.bio-techne.com/"
LISTING_URL = "https://investors.bio-techne.com/press-releases"

PLAIN_PAGE = "<html><body>No fingerprint here</body></html>"
LISTING_PAGE = (
    '<html><body><a href="/press-releases/detail/544/bio-techne-declares-dividend">'
    "Bio-Techne Declares Dividend</a></body></html>"
)


class _FakeResponse:
    def __init__(self, url, text):
        self.url, self.text = url, text

    def raise_for_status(self):
        if self.text is None:
            raise RuntimeError("HTTP 403")


class _FakeSession:
    """Serves canned pages; a URL not in *pages* fails like an HTTP error."""

    def __init__(self, pages):
        self.pages, self.requested = pages, []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get(self, url, **kwargs):
        self.requested.append(url)
        return _FakeResponse(url, self.pages.get(url))


@pytest.mark.parametrize(
    "pages, expected_platform, expected_requests",
    [
        ({LISTING_URL: LISTING_PAGE}, "notified", [LISTING_URL]),
        ({LISTING_URL: PLAIN_PAGE}, "unknown", [LISTING_URL, ROOT_URL]),
        # Fetch fails: scrape_url must still use the path
        ({}, "unknown", [LISTING_URL, ROOT_URL]),
    ],
)
def test_news_releases_path_is_fetched_directly(
    tmp_path, monkeypatch, capsys, pages, expected_platform, expected_requests
):
    sources = tmp_path / "sources.yaml"
    sources.write_text(
        "sources:\n"
        "  - slug: bio-techne\n"
        "    ticker: TECH\n"
        f"    ir_url: {ROOT_URL}\n"
        "    news_releases_path: press-releases\n",
        encoding="utf-8",
    )
    session = _FakeSession(pages)
    monkeypatch.setattr(detect_ir_platform, "new_session", lambda: session)

    assert detect_ir_platform.main(["--slug", "bio-techne", "--sources", str(sources)]) == 0

    assert capsys.readouterr().out.splitlines()[1] == (
        f"bio-techne,TECH,{expected_platform},{expected_platform},{LISTING_URL}"
    )
    assert session.requested == expected_requests


# Deckers: the listing page's releases are filled in by JavaScript, so its HTML
# has no release links, but the IR home page links to them directly.
DECKERS_ROOT_URL = "https://ir.deckers.com/"
DECKERS_LISTING_URL = "https://ir.deckers.com/news-events/press-releases"
DECKERS_HOME_PAGE = (
    '<html><body><a href="/news-events/press-releases/detail/666/'
    'deckers-brands-reports-second-quarter-fiscal-year-2027-financial-results">'
    "Q2 2027 Earnings Release</a></body></html>"
)


@pytest.mark.parametrize(
    "listing_page",
    [PLAIN_PAGE, None],
    ids=["listing-has-no-fingerprint", "listing-fetch-fails"],
)
def test_home_page_is_tried_when_listing_page_is_not_enough(listing_page):
    session = _FakeSession({
        DECKERS_LISTING_URL: listing_page,
        DECKERS_ROOT_URL: DECKERS_HOME_PAGE,
    })

    result = detect_ir_platform.detect_platform(
        DECKERS_ROOT_URL, session, timeout=1, slug="deckers",
        news_releases_path="news-events/press-releases",
    )

    assert result == (PLATFORM_NOTIFIED, PLATFORM_NOTIFIED, DECKERS_ROOT_URL)
    assert session.requested == [DECKERS_LISTING_URL, DECKERS_ROOT_URL]


@pytest.mark.parametrize("target", [["--slug", "deckers"], ["--all"]])
def test_scrape_url_is_the_page_the_platform_was_detected_from(
    tmp_path, monkeypatch, capsys, target
):
    sources = tmp_path / "sources.yaml"
    sources.write_text(
        "sources:\n"
        "  - slug: deckers\n"
        "    ticker: DECK\n"
        f"    ir_url: {DECKERS_ROOT_URL}\n"
        "    news_releases_path: news-events/press-releases\n",
        encoding="utf-8",
    )
    session = _FakeSession({
        DECKERS_LISTING_URL: PLAIN_PAGE,
        DECKERS_ROOT_URL: DECKERS_HOME_PAGE,
    })
    monkeypatch.setattr(detect_ir_platform, "new_session", lambda: session)
    config = tmp_path / "scraper_config.yaml"
    config.write_text("{}\n", encoding="utf-8")

    args = target + ["--sources", str(sources), "--scraper-config", str(config)]
    assert detect_ir_platform.main(args) == 0

    assert capsys.readouterr().out.splitlines()[1] == (
        f"deckers,DECK,notified,notified,{DECKERS_ROOT_URL}"
    )


def test_scrape_url_is_not_a_guessed_listing_path(tmp_path, monkeypatch, capsys):
    """With no configured listing path only the root is fetched, so the root
    must be reported, not the platform's default path (news-releases)."""
    sources = tmp_path / "sources.yaml"
    sources.write_text(
        "sources:\n"
        "  - slug: deckers\n"
        "    ticker: DECK\n"
        f"    ir_url: {DECKERS_ROOT_URL}\n",
        encoding="utf-8",
    )
    session = _FakeSession({DECKERS_ROOT_URL: DECKERS_HOME_PAGE})
    monkeypatch.setattr(detect_ir_platform, "new_session", lambda: session)

    assert detect_ir_platform.main(["--slug", "deckers", "--sources", str(sources)]) == 0

    assert capsys.readouterr().out.splitlines()[1] == (
        f"deckers,DECK,notified,notified,{DECKERS_ROOT_URL}"
    )
    assert session.requested == [DECKERS_ROOT_URL]