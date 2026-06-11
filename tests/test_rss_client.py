from __future__ import annotations

from datetime import datetime, timezone

import httpx
import pytest
import respx

from app import rss_client


def test_build_rss_url_keyword_search():
    url = rss_client.build_rss_url(q="ai", gl="us", hl="en")
    assert url.startswith("https://news.google.com/rss/search?")
    assert "q=ai" in url
    assert "ceid=US%3Aen" in url


def test_build_rss_url_topic_canonical():
    url = rss_client.build_rss_url(topic_token="technology", gl="us", hl="en")
    assert url.startswith("https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?")


def test_build_rss_url_top_headlines():
    url = rss_client.build_rss_url(gl="gb", hl="en")
    assert url.startswith("https://news.google.com/rss?")
    assert "ceid=GB%3Aen" in url


@pytest.mark.parametrize(
    "kwargs",
    [
        {"story_token": "abc"},
        {"publication_token": "abc"},
        {"section_token": "abc"},
    ],
)
def test_build_rss_url_rejects_unsupported_surfaces(kwargs):
    with pytest.raises(rss_client.RssNotApplicable):
        rss_client.build_rss_url(**kwargs)


def test_parse_feed_extracts_items(rss_search_xml):
    items = rss_client._parse_feed(
        rss_search_xml,
        now=datetime(2026, 6, 11, 9, 30, tzinfo=timezone.utc),
    )
    assert len(items) == 3

    first = items[0]
    assert first.title == "Anthropic ships Claude Opus 4.8 with longer context"
    assert first.source == "The Verge"
    assert first.link.startswith("https://news.google.com/rss/articles/")
    # iso_date is ISO 8601 with Z suffix so filters.filter_by_time can parse it.
    assert first.iso_date == "2026-06-10T14:21:00Z"
    # 19h gap → reported as hours-ago.
    assert "hour" in first.date


@respx.mock
def test_fetch_rss_round_trip(rss_search_xml):
    route = respx.get("https://news.google.com/rss/search").mock(
        return_value=httpx.Response(200, text=rss_search_xml),
    )
    with httpx.Client() as client:
        items, url = rss_client.fetch_rss(q="ai", gl="us", hl="en", client=client)
    assert route.called
    assert "rss/search" in url
    assert len(items) == 3


@respx.mock
def test_fetch_rss_propagates_error():
    respx.get("https://news.google.com/rss/search").mock(
        return_value=httpx.Response(503, text="busy"),
    )
    with httpx.Client() as client:
        with pytest.raises(rss_client.RssError):
            rss_client.fetch_rss(q="ai", client=client)
