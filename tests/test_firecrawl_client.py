from __future__ import annotations

import pytest

from app.firecrawl_client import build_news_url


@pytest.mark.parametrize(
    "kwargs,expected_engine,expected_path",
    [
        ({"q": "openai", "gl": "us", "hl": "en"}, "search", "/search?q=openai"),
        ({"gl": "us", "hl": "en"}, "headlines", "/home"),
        ({"topic_token": "CAAq...", "gl": "us"}, "topic", "/topics/CAAq..."),
        (
            {"topic_token": "CAAq...", "section_token": "S1", "gl": "us"},
            "topic",
            "/topics/CAAq.../sections/S1",
        ),
        ({"publication_token": "PUB", "gl": "us"}, "publication", "/publications/PUB"),
        ({"story_token": "STO", "gl": "us"}, "story", "/stories/STO"),
    ],
)
def test_build_news_url_engine_routing(kwargs, expected_engine, expected_path):
    url, engine = build_news_url(**kwargs)
    assert engine == expected_engine
    assert expected_path in url
    assert "ceid=US" in url


def test_build_news_url_story_takes_precedence_over_query():
    url, engine = build_news_url(q="ignored", story_token="ST", gl="us")
    assert engine == "story"
    assert "/stories/ST" in url
    assert "q=ignored" not in url
