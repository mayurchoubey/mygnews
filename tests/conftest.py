from __future__ import annotations

import os
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"

# Tests do not talk to Firecrawl; an empty key is fine since the dispatcher
# treats it as "Firecrawl unavailable" and the tests that need Firecrawl
# monkeypatch scrape_html directly.
os.environ.setdefault("FIRECRAWL_API_KEY", "")


@pytest.fixture
def rss_search_xml() -> str:
    return (FIXTURES / "rss_search.xml").read_text(encoding="utf-8")


@pytest.fixture
def gnews_serp_html() -> str:
    return (FIXTURES / "gnews_serp.html").read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def _reset_caches():
    """Stop response-cache reuse from leaking across tests."""
    from app.cache import _cache, _cache_lock  # noqa: WPS437  intentional

    with _cache_lock:
        _cache.clear()
    yield
