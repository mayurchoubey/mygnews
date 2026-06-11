"""Zero-cost Google News RSS fallback.

When Firecrawl fails (rate limit, credit ceiling, transient 5xx), or when the
caller asks for `provider=rss` directly, we serve results from
``news.google.com/rss``. The feed is public, requires no key, and the response
shape is reduced (no thumbnails, no story_token, no menu) but real article
links and ISO dates come through cleanly.

Only surfaces supported by the RSS feed are eligible:

* keyword search (``q``)
* top headlines (no token / no q)
* a canonical topic name (WORLD, BUSINESS, TECHNOLOGY, …)

A ``publication_token``/``story_token``/``section_token`` has no RSS
equivalent — the caller falls back to surfacing the Firecrawl error instead.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlencode

import feedparser
import httpx

from .models import ParsedItem

_RSS_HOST = "https://news.google.com/rss"
_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
_RSS_TOPICS = {
    "WORLD", "NATION", "BUSINESS", "TECHNOLOGY",
    "ENTERTAINMENT", "SPORTS", "SCIENCE", "HEALTH",
}


class RssNotApplicable(RuntimeError):
    """Raised when the requested surface (e.g. story_token) has no RSS path."""


class RssError(RuntimeError):
    pass


def _locale(gl: Optional[str], hl: Optional[str]) -> dict[str, str]:
    country = (gl or "US").upper()
    lang = (hl or "en").split("-")[0]
    return {"hl": lang, "gl": country, "ceid": f"{country}:{lang}"}


def build_rss_url(
    *,
    q: Optional[str] = None,
    gl: Optional[str] = None,
    hl: Optional[str] = None,
    topic_token: Optional[str] = None,
    publication_token: Optional[str] = None,
    story_token: Optional[str] = None,
    section_token: Optional[str] = None,
) -> str:
    if story_token or publication_token or section_token:
        raise RssNotApplicable(
            "RSS feed does not expose stories/publications/sections",
        )
    locale = _locale(gl, hl)
    if q:
        return f"{_RSS_HOST}/search?{urlencode({'q': q, **locale})}"
    if topic_token:
        token = topic_token.upper()
        if token in _RSS_TOPICS:
            return f"{_RSS_HOST}/headlines/section/topic/{token}?{urlencode(locale)}"
        # Raw section token from a topics URL — best effort.
        return f"{_RSS_HOST}/topics/{topic_token}?{urlencode(locale)}"
    return f"{_RSS_HOST}?{urlencode(locale)}"


def _strip_source_suffix(title: str, source: Optional[str]) -> str:
    """Google News RSS appends ' - Source Name' to every title."""
    if not source:
        return title
    suffix = f" - {source}"
    return title[: -len(suffix)] if title.endswith(suffix) else title


def _human_age(now: datetime, then: datetime) -> str:
    seconds = max(0, int((now - then).total_seconds()))
    if seconds < 60:
        return f"{seconds} seconds ago"
    minutes, seconds = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
    hours, minutes = divmod(minutes, 60)
    if hours < 24:
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    days, hours = divmod(hours, 24)
    if days < 30:
        return f"{days} day{'s' if days != 1 else ''} ago"
    months = days // 30
    if months < 12:
        return f"{months} month{'s' if months != 1 else ''} ago"
    years = days // 365
    return f"{years} year{'s' if years != 1 else ''} ago"


_TAG_RE = re.compile(r"<[^>]+>")


def _source_name(entry) -> Optional[str]:
    src = entry.get("source") if isinstance(entry, dict) else getattr(entry, "source", None)
    if isinstance(src, dict):
        return src.get("title") or None
    if isinstance(src, str) and src:
        return src
    return None


def _published(entry) -> Optional[datetime]:
    pp = getattr(entry, "published_parsed", None) or (
        entry.get("published_parsed") if isinstance(entry, dict) else None
    )
    if not pp:
        return None
    try:
        return datetime(*pp[:6], tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _parse_feed(xml_text: str, *, now: Optional[datetime] = None) -> list[ParsedItem]:
    feed = feedparser.parse(xml_text)
    if feed.bozo and not feed.entries:
        raise RssError(f"failed to parse RSS: {feed.bozo_exception!r}")
    now = now or datetime.now(timezone.utc)
    items: list[ParsedItem] = []
    for entry in feed.entries:
        title = getattr(entry, "title", "") or ""
        link = getattr(entry, "link", "") or ""
        if not title or not link:
            continue
        source = _source_name(entry)
        published = _published(entry)
        items.append(
            ParsedItem(
                title=_strip_source_suffix(title, source).strip(),
                link=link,
                source=source,
                date=_human_age(now, published) if published else None,
                iso_date=published.isoformat().replace("+00:00", "Z") if published else None,
                snippet=_TAG_RE.sub(" ", getattr(entry, "summary", "") or "").strip() or None,
            ),
        )
    return items


def fetch_rss(
    *,
    q: Optional[str] = None,
    gl: Optional[str] = None,
    hl: Optional[str] = None,
    topic_token: Optional[str] = None,
    publication_token: Optional[str] = None,
    story_token: Optional[str] = None,
    section_token: Optional[str] = None,
    timeout: float = 15.0,
    client: Optional[httpx.Client] = None,
) -> tuple[list[ParsedItem], str]:
    """Fetch and parse the Google News RSS feed. Returns ``(items, url)``."""
    url = build_rss_url(
        q=q, gl=gl, hl=hl,
        topic_token=topic_token,
        publication_token=publication_token,
        story_token=story_token,
        section_token=section_token,
    )
    headers = {
        "User-Agent": _UA,
        "Accept": "application/rss+xml, application/xml;q=0.9, */*;q=0.8",
    }
    try:
        if client is not None:
            resp = client.get(url, headers=headers)
        else:
            with httpx.Client(timeout=timeout, headers=headers, follow_redirects=True) as c:
                resp = c.get(url)
    except httpx.HTTPError as exc:
        raise RssError(f"RSS fetch failed: {exc}") from exc
    if resp.status_code >= 400:
        raise RssError(f"RSS fetch returned HTTP {resp.status_code}")
    return _parse_feed(resp.text), url
