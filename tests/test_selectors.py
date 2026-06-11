from __future__ import annotations

from app.parser.selectors import parse, parse_menu


def test_selectors_extracts_articles(gnews_serp_html):
    items = parse(gnews_serp_html)
    assert len(items) == 4

    titles = [it.title for it in items]
    assert "Anthropic ships Claude Opus 4.8 with longer context" in titles
    assert "OpenAI rolls back agent mode after misbehavior" in titles

    verge = next(it for it in items if "Anthropic" in it.title)
    assert verge.source == "The Verge"
    assert verge.link.startswith("https://news.google.com/articles/")
    assert verge.favicon and "faviconV2" in verge.favicon
    assert verge.thumbnail and "thumb-verge" in verge.thumbnail
    assert verge.iso_date == "2026-06-10T14:21:00Z"
    assert verge.date == "17 hours ago"
    # The fixture includes a /stories/ link inside the first card.
    assert verge.story_token and verge.story_token.startswith("CAAq")


def test_parse_menu(gnews_serp_html):
    menu = parse_menu(gnews_serp_html)
    titles = [t for t, _ in menu]
    assert "World" in titles
    assert "Technology" in titles
    assert all(tok.startswith("CAAq") for _, tok in menu)


def test_selectors_handles_empty():
    assert parse("<html><body></body></html>") == []
