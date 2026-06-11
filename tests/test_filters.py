from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app import filters
from app.models import ParsedItem


def _item(iso: str | None = None, title: str = "x") -> ParsedItem:
    return ParsedItem(title=title, link="https://example.com/" + title, iso_date=iso)


def test_build_query_adds_time_operator():
    q = filters.build_query("ai", "last_week", None, None)
    assert q == "ai when:7d"


def test_build_query_with_date_range():
    q = filters.build_query("ai", None, "06/01/2026", "06/10/2026")
    assert q == "ai after:2026-06-01 before:2026-06-10"


def test_build_query_ignores_unknown_period():
    assert filters.build_query("ai", "last_decade", None, None) == "ai"


def test_filter_by_time_no_filter_returns_input():
    items = [_item("2024-01-01T00:00:00Z"), _item("2026-01-01T00:00:00Z")]
    assert filters.filter_by_time(items, None, None, None) == items


def test_filter_by_time_drops_items_outside_window():
    now = datetime.now(timezone.utc)
    recent = (now - timedelta(hours=2)).isoformat().replace("+00:00", "Z")
    old = (now - timedelta(days=30)).isoformat().replace("+00:00", "Z")
    items = [_item(recent, "recent"), _item(old, "old")]
    out = filters.filter_by_time(items, "last_day", None, None)
    assert [it.title for it in out] == ["recent"]


def test_sort_items_most_recent():
    items = [
        _item("2024-01-01T00:00:00Z", "old"),
        _item("2026-06-01T00:00:00Z", "newer"),
        _item("2025-03-01T00:00:00Z", "mid"),
    ]
    out = filters.sort_items(items, "most_recent")
    assert [it.title for it in out] == ["newer", "mid", "old"]


def test_sort_items_default_is_passthrough():
    items = [_item("2024-01-01T00:00:00Z", "a"), _item("2026-01-01T00:00:00Z", "b")]
    assert filters.sort_items(items, None) == items
