from __future__ import annotations

from app.models import ParsedItem
from app.serpapi import (
    MenuLink,
    SerpMetadata,
    SerpParameters,
    build_response,
)


def _item(**over):
    base = dict(
        title="Sample",
        link="https://example.com/a",
        source="Example",
        date="5 hours ago",
        iso_date="2026-06-10T05:00:00Z",
        thumbnail="https://example.com/t.jpg",
    )
    base.update(over)
    return ParsedItem(**base)


def _meta() -> SerpMetadata:
    return SerpMetadata(id="abc123", status="Success", created_at="2026-06-11 09:30:00 UTC")


def test_build_response_pages_and_positions():
    items = [_item(title=f"Title {i}", link=f"https://example.com/{i}") for i in range(15)]
    params = SerpParameters(engine="google_news", q="x", gl="us", hl="en")

    resp = build_response(
        page_items=items[10:15], menu_links=[], params=params,
        metadata=_meta(), page=3, page_size=5, total=15,
    )

    assert len(resp.news_results) == 5
    # page 3, page_size 5 -> positions 11..15
    assert [r.position for r in resp.news_results] == [11, 12, 13, 14, 15]
    assert resp.serpapi_pagination is not None
    assert resp.serpapi_pagination.current == 3
    # last page so next is None
    assert resp.serpapi_pagination.next is None


def test_build_response_favicon_fallback():
    item = _item()
    item.favicon = None  # force the s2/favicons fallback
    resp = build_response(
        page_items=[item], menu_links=[], params=SerpParameters(),
        metadata=_meta(), page=1, page_size=1, total=1,
    )
    src = resp.news_results[0].source
    assert src.name == "Example"
    assert src.icon and "favicons" in src.icon


def test_build_response_emits_menu_links():
    menu = [MenuLink(title="World", topic_token="CAAq...", serpapi_link="/search?topic_token=CAAq...")]
    resp = build_response(
        page_items=[_item()], menu_links=menu, params=SerpParameters(),
        metadata=_meta(), page=1, page_size=1, total=1,
    )
    assert resp.menu_links and resp.menu_links[0].title == "World"


def test_build_response_pagination_other_pages():
    items = [_item(title=f"t{i}", link=f"https://example.com/{i}") for i in range(50)]
    resp = build_response(
        page_items=items[0:10], menu_links=[], params=SerpParameters(),
        metadata=_meta(), page=2, page_size=10, total=50,
    )
    pag = resp.serpapi_pagination
    assert pag.current == 2
    assert pag.next.endswith("page=3")
    assert pag.other_pages and "5" in pag.other_pages
