from __future__ import annotations

import hashlib
import json
import logging
import time
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote_plus

import feedparser
import requests

from app.core.logging_config import log_event
from app.schemas.news_schema import DetailedTopic, NewsArticle, to_canonical_topic

logger = logging.getLogger("newscrossword.news.fetcher")

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; NewsCrosswordAI/1.0; +https://github.com)",
    "Accept": "application/json, application/xml, text/xml, */*",
}

# Single combined GDELT query avoids firing 5 rapid requests (GDELT aggressively 429-throttles bursts).
COMBINED_GDELT_QUERY = (
    "(cricket OR football OR soccer OR tennis OR tournament OR olympics "
    "OR movie OR film OR concert OR album OR streaming OR actor OR awards "
    "OR parliament OR senate OR election OR minister OR summit OR policy "
    "OR merger OR inflation OR bank OR earnings OR tariff OR economy OR market "
    "OR software OR semiconductor OR robotics OR cybersecurity OR satellite OR chip) "
    "sourcelang:english"
)

RSS_TOPIC_QUERIES: list[tuple[DetailedTopic, str]] = [
    (DetailedTopic.SPORTS, "sports championship OR tournament OR cricket OR football"),
    (DetailedTopic.ENTERTAINMENT, "movie OR album OR film OR concert OR actor awards"),
    (DetailedTopic.POLITICS, "government OR election OR parliament OR summit policy"),
    (DetailedTopic.BUSINESS, "business OR market OR bank OR merger economy"),
    (DetailedTopic.TECHNOLOGY, "technology OR software OR chip OR robotics startup"),
]


def _make_article_id(url: str, title: str) -> str:
    digest = hashlib.sha256(f"{url}|{title}".encode("utf-8")).hexdigest()
    return digest[:16]


def _parse_gdelt_date(raw: str) -> Optional[str]:
    if not raw:
        return None
    for fmt in ("%Y%m%dT%H%M%SZ", "%Y%m%d%H%M%S", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return datetime.strptime(raw.strip(), fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _parse_rss_date(entry: Any) -> Optional[str]:
    for field_name in ("published", "updated"):
        raw = entry.get(field_name)
        if raw:
            try:
                return parsedate_to_datetime(raw).astimezone(timezone.utc).date().isoformat()
            except (TypeError, ValueError):
                pass
    for parsed_field in ("published_parsed", "updated_parsed"):
        parsed = entry.get(parsed_field)
        if parsed:
            try:
                return date(parsed.tm_year, parsed.tm_mon, parsed.tm_mday).isoformat()
            except (TypeError, ValueError, AttributeError):
                pass
    return None


class HistoricalNewsFetcher:
    """Fetches historical news strictly matching `target_date` via GDELT & RSS with disk caching."""

    def __init__(
        self,
        cache_dir: Path,
        gdelt_base_url: str = "https://api.gdeltproject.org/api/v2/doc/doc",
        timeout_seconds: int = 15,
        max_retries: int = 1,
        max_articles_per_date: int = 60,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.gdelt_base_url = gdelt_base_url
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.max_articles_per_date = max_articles_per_date
        self._gdelt_cooldown_until: float = 0.0
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)

    def _cache_path(self, target_date: str) -> Path:
        return self.cache_dir / f"{target_date}.json"

    def load_cached(self, target_date: str) -> Optional[list[NewsArticle]]:
        path = self._cache_path(target_date)
        if not path.exists():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            articles = [NewsArticle.model_validate(item) for item in raw]
            filtered = [a for a in articles if a.published_date == target_date]
            if filtered:
                log_event(logger, "Loaded cached news articles", news_date=target_date, count=len(filtered))
                return filtered
        except (ValueError, OSError) as exc:
            logger.warning("Ignoring corrupt news cache for %s: %s", target_date, exc)
        return None

    def save_cache(self, target_date: str, articles: list[NewsArticle]) -> Path:
        path = self._cache_path(target_date)
        payload = [a.model_dump(mode="json") for a in articles]
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return path

    def fetch_for_date(self, target_date: str, use_cache: bool = True) -> list[NewsArticle]:
        """Collect deduplicated articles strictly published on `target_date` (YYYY-MM-DD)."""
        date.fromisoformat(target_date)

        if use_cache:
            cached = self.load_cached(target_date)
            if cached:
                return cached[: self.max_articles_per_date]

        collected: dict[str, NewsArticle] = {}
        per_topic_rss_cap = max(8, self.max_articles_per_date // 4)

        # Primary source: ONE combined GDELT query (much lower rate-limit pressure than 5 parallel bursts).
        if time.monotonic() >= self._gdelt_cooldown_until:
            gdelt_items = self._fetch_gdelt_query(
                target_date,
                COMBINED_GDELT_QUERY,
                DetailedTopic.OTHER,
                max_records=min(50, self.max_articles_per_date),
            )
            for article in gdelt_items:
                if article.url not in collected:
                    collected[article.url] = article

        # Fast, reliable secondary source: date-bounded Google News RSS feeds across all 5 topics.
        if len(collected) < max(18, self.max_articles_per_date // 2):
            for idx, (topic_hint, query) in enumerate(RSS_TOPIC_QUERIES):
                if len(collected) >= self.max_articles_per_date:
                    break
                if idx > 0:
                    time.sleep(0.35)
                rss_items = self._fetch_google_news_rss(
                    target_date, query, topic_hint, max_records=per_topic_rss_cap
                )
                for article in rss_items:
                    if article.url not in collected:
                        collected[article.url] = article

        articles = list(collected.values())[: self.max_articles_per_date]
        if articles:
            self.save_cache(target_date, articles)
            log_event(
                logger,
                "Fetched and cached live news articles",
                news_date=target_date,
                count=len(articles),
            )
        else:
            log_event(
                logger,
                "No live news articles retrieved for date",
                level=logging.WARNING,
                news_date=target_date,
            )
        return articles

    def _fetch_gdelt_query(
        self,
        target_date: str,
        query: str,
        topic_hint: DetailedTopic,
        max_records: int = 40,
    ) -> list[NewsArticle]:
        compact = target_date.replace("-", "")
        params = {
            "query": query,
            "mode": "ArtList",
            "format": "json",
            "sort": "HybridRel",
            "maxrecords": str(max_records),
            "startdatetime": f"{compact}000000",
            "enddatetime": f"{compact}235959",
        }
        for attempt in range(self.max_retries + 1):
            try:
                resp = self.session.get(
                    self.gdelt_base_url, params=params, timeout=self.timeout_seconds
                )
                if resp.status_code == 429:
                    # Immediately fall back to Google News RSS and cool down GDELT for 60s
                    # instead of stalling the user workflow with repeated 429 backoffs.
                    self._gdelt_cooldown_until = time.monotonic() + 60.0
                    logger.warning(
                        "GDELT rate-limited (429) for %s; switching to RSS fallback for 60s.",
                        target_date,
                    )
                    return []
                if resp.status_code >= 400:
                    logger.warning("GDELT HTTP %s for %s; falling back to RSS.", resp.status_code, target_date)
                    return []
                data = resp.json()
                raw_articles = data.get("articles") or []
                results: list[NewsArticle] = []
                for item in raw_articles:
                    url = str(item.get("url") or "").strip()
                    title = str(item.get("title") or "").strip()
                    pub_date = _parse_gdelt_date(str(item.get("seendate") or ""))
                    if not url.startswith(("http://", "https://")) or not title:
                        continue
                    if pub_date != target_date:
                        continue
                    results.append(
                        NewsArticle(
                            article_id=_make_article_id(url, title),
                            title=title,
                            url=url,
                            published_date=pub_date,
                            summary="",
                            full_text="",
                            source_name=str(item.get("domain") or "").strip(),
                            detailed_topic=topic_hint,
                            canonical_topic=to_canonical_topic(topic_hint),
                            topic_confidence=0.45,
                            extraction_method="gdelt",
                        )
                    )
                return results
            except (requests.RequestException, ValueError) as exc:
                logger.warning(
                    "GDELT request failed (attempt %d/%d) for %s: %s",
                    attempt + 1,
                    self.max_retries + 1,
                    target_date,
                    exc,
                )
                if attempt < self.max_retries:
                    time.sleep(1.0)
                else:
                    self._gdelt_cooldown_until = time.monotonic() + 30.0
                    logger.info("Switching to date-bounded RSS feeds for %s.", target_date)
        return []

    def _fetch_google_news_rss(
        self,
        target_date: str,
        query: str,
        topic_hint: DetailedTopic,
        max_records: int = 12,
    ) -> list[NewsArticle]:
        next_day = (date.fromisoformat(target_date) + timedelta(days=1)).isoformat()
        full_query = f"({query}) after:{target_date} before:{next_day}"
        rss_url = f"https://news.google.com/rss/search?q={quote_plus(full_query)}&hl=en-US&gl=US&ceid=US:en"

        for attempt in range(self.max_retries + 1):
            try:
                resp = self.session.get(rss_url, timeout=self.timeout_seconds)
                if resp.status_code >= 400:
                    logger.warning("RSS HTTP %s for %s (%s)", resp.status_code, target_date, topic_hint.value)
                    return []
                feed = feedparser.parse(resp.content)
                results: list[NewsArticle] = []
                for entry in feed.entries[: max_records * 2]:
                    url = str(entry.get("link") or "").strip()
                    title = str(entry.get("title") or "").strip()
                    pub_date = _parse_rss_date(entry)
                    if not url.startswith(("http://", "https://")) or not title:
                        continue
                    if pub_date != target_date:
                        continue
                    source_name = ""
                    src = entry.get("source")
                    if isinstance(src, dict):
                        source_name = str(src.get("title") or "").strip()
                    summary = str(entry.get("summary") or "").strip()
                    if source_name and title.endswith(f" - {source_name}"):
                        title = title[: -(len(source_name) + 3)].strip()
                    results.append(
                        NewsArticle(
                            article_id=_make_article_id(url, title),
                            title=title,
                            url=url,
                            published_date=pub_date,
                            summary=summary,
                            full_text="",
                            source_name=source_name,
                            detailed_topic=topic_hint,
                            canonical_topic=to_canonical_topic(topic_hint),
                            topic_confidence=0.45,
                            extraction_method="rss",
                        )
                    )
                    if len(results) >= max_records:
                        break
                return results
            except requests.RequestException as exc:
                logger.warning("RSS request failed (attempt %d) for %s: %s", attempt + 1, target_date, exc)
                if attempt < self.max_retries:
                    time.sleep(0.8)
        return []


def load_fixture_articles(fixture_path: Path, target_date: str | None = None) -> list[NewsArticle]:
    """Load transparently labeled offline fixture articles for testing or dry runs."""
    raw = json.loads(Path(fixture_path).read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        items = raw.get(target_date, []) if target_date else raw.get("articles", [])
    else:
        items = raw
    articles = [NewsArticle.model_validate(item) for item in items]
    if target_date:
        articles = [a for a in articles if a.published_date == target_date]
    return articles
