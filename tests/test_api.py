from __future__ import annotations

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app import main as main_module
from app.firecrawl_client import FirecrawlError
from app.main import app


@pytest.fixture
def client(monkeypatch):
    # Don't make real Firecrawl calls or wait for URL resolution.
    monkeypatch.setattr(main_module.resolve, "resolve_many", lambda urls, max_workers=5: {u: u for u in urls})
    return TestClient(app)


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"


def test_search_rejects_unknown_provider(client):
    body = client.get("/search?provider=xxx&q=ai").json()
    assert "unknown provider" in body["search_metadata"]["error"]


def test_search_firecrawl_returns_serpapi_shape(client, monkeypatch, gnews_serp_html):
    monkeypatch.setattr(main_module, "scrape_html", lambda *a, **k: gnews_serp_html)
    # Trick the dispatcher into thinking a Firecrawl key is configured.
    settings = main_module.get_settings()
    monkeypatch.setattr(settings, "firecrawl_api_key", "fc-test")

    body = client.get("/search?q=ai&gl=us&hl=en&provider=firecrawl").json()

    assert set(body) >= {"search_metadata", "search_parameters", "news_results", "menu_links"}
    assert body["search_metadata"]["status"] == "Success"
    assert body["search_metadata"]["provider"] == "firecrawl"
    assert body["search_metadata"]["google_news_url"].startswith("https://news.google.com/")

    results = body["news_results"]
    assert len(results) == 4
    assert results[0]["position"] == 1
    assert results[0]["source"]["name"]
    assert results[0]["title"]


@respx.mock
def test_search_falls_back_to_rss_when_firecrawl_errors(client, monkeypatch, rss_search_xml):
    def _boom(*_a, **_k):
        raise FirecrawlError("rate limited")

    monkeypatch.setattr(main_module, "scrape_html", _boom)
    settings = main_module.get_settings()
    monkeypatch.setattr(settings, "firecrawl_api_key", "fc-test")
    monkeypatch.setattr(settings, "rss_fallback_enabled", True)

    respx.get("https://news.google.com/rss/search").mock(
        return_value=httpx.Response(200, text=rss_search_xml),
    )

    body = client.get("/search?q=ai&gl=us&hl=en&provider=auto").json()

    assert body["search_metadata"]["status"] == "Success"
    assert body["search_metadata"]["provider"] == "rss"
    assert len(body["news_results"]) == 3
    assert body["news_results"][0]["title"].startswith("Anthropic")


@respx.mock
def test_search_provider_rss_skips_firecrawl(client, monkeypatch, rss_search_xml):
    def _should_not_be_called(*_a, **_k):
        raise AssertionError("Firecrawl must not be invoked when provider=rss")

    monkeypatch.setattr(main_module, "scrape_html", _should_not_be_called)
    respx.get("https://news.google.com/rss/search").mock(
        return_value=httpx.Response(200, text=rss_search_xml),
    )

    body = client.get("/search?q=ai&provider=rss").json()
    assert body["search_metadata"]["provider"] == "rss"
    assert len(body["news_results"]) == 3


def test_search_returns_502_when_firecrawl_errors_and_rss_inapplicable(
    client, monkeypatch,
):
    def _boom(*_a, **_k):
        raise FirecrawlError("upstream down")

    monkeypatch.setattr(main_module, "scrape_html", _boom)
    settings = main_module.get_settings()
    monkeypatch.setattr(settings, "firecrawl_api_key", "fc-test")

    # story_token cannot be served by RSS, so the fallback must be skipped
    # and the original Firecrawl error must surface.
    resp = client.get("/search?story_token=ST")
    assert resp.status_code == 502
    assert resp.json()["search_metadata"]["error"] == "upstream down"


@respx.mock
def test_search_searchapi_output_shape(client, monkeypatch, rss_search_xml):
    monkeypatch.setattr(main_module, "scrape_html", lambda *a, **k: (_ for _ in ()).throw(FirecrawlError("x")))
    settings = main_module.get_settings()
    monkeypatch.setattr(settings, "firecrawl_api_key", "fc-test")
    respx.get("https://news.google.com/rss/search").mock(
        return_value=httpx.Response(200, text=rss_search_xml),
    )

    body = client.get("/search?q=ai&output=searchapi&provider=auto").json()
    assert "organic_results" in body
    assert body["organic_results"]
    assert body["search_metadata"]["provider"] == "rss"
