from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional

import requests
import trafilatura
from bs4 import BeautifulSoup

from app.schemas.news_schema import NewsArticle

logger = logging.getLogger("newscrossword.news.extractor")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; NewsCrosswordAI/1.0; Educational Project)",
    "Accept-Language": "en-US,en;q=0.9",
}


def _clean_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text


def _strip_html(raw: str) -> str:
    if not raw or "<" not in raw:
        return _clean_text(raw)
    soup = BeautifulSoup(raw, "html.parser")
    return _clean_text(soup.get_text(" ", strip=True))


class ArticleExtractor:
    """Extracts full article text using Trafilatura with BeautifulSoup fallback and graceful degradation."""

    def __init__(self, timeout_seconds: int = 12, max_chars: int = 3500, max_workers: int = 6) -> None:
        self.timeout_seconds = timeout_seconds
        self.max_chars = max_chars
        self.max_workers = max_workers

    def extract_single(self, article: NewsArticle) -> NewsArticle:
        # Skip network fetch if article already carries rich text (e.g., cache or offline fixture).
        if len(article.full_text.strip()) >= 120:
            return article

        # Google News redirect URLs frequently block scrapers; still attempt once with timeout.
        extracted: Optional[str] = None
        method = article.extraction_method

        try:
            response = requests.get(
                article.url,
                headers=HEADERS,
                timeout=self.timeout_seconds,
                allow_redirects=True,
            )
            if response.status_code == 200 and "text/html" in response.headers.get("content-type", "text/html"):
                html = response.text
                text = trafilatura.extract(
                    html,
                    include_comments=False,
                    include_tables=False,
                    no_fallback=False,
                )
                if text and len(text.strip()) >= 120:
                    extracted = _clean_text(text)
                    method = "trafilatura"
                else:
                    bs_text = self._bs4_extract(html)
                    if bs_text and len(bs_text) >= 120:
                        extracted = bs_text
                        method = "beautifulsoup"
        except requests.RequestException as exc:
            logger.debug("Article fetch failed for %s: %s", article.url, exc)
        except Exception as exc:  # Defensive against unexpected HTML parser issues
            logger.debug("Article extraction error for %s: %s", article.url, exc)

        if extracted:
            return article.model_copy(
                update={
                    "full_text": extracted[: self.max_chars],
                    "summary": _strip_html(article.summary) or extracted[:280],
                    "extraction_method": method,
                }
            )

        fallback_summary = _strip_html(article.summary)
        return article.model_copy(
            update={
                "summary": fallback_summary,
                "full_text": fallback_summary if len(fallback_summary) >= 80 else "",
                "extraction_method": f"{article.extraction_method}_headline_only",
            }
        )

    def extract_batch(self, articles: list[NewsArticle], skip_network: bool = False) -> list[NewsArticle]:
        if skip_network or not articles:
            return [
                a.model_copy(update={"summary": _strip_html(a.summary)})
                for a in articles
            ]

        results: dict[str, NewsArticle] = {}
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {executor.submit(self.extract_single, art): art.article_id for art in articles}
            for future in as_completed(futures):
                art_id = futures[future]
                try:
                    results[art_id] = future.result()
                except Exception as exc:
                    logger.warning("Extraction worker failed for %s: %s", art_id, exc)
        return [results.get(art.article_id, art) for art in articles]

    @staticmethod
    def _bs4_extract(html: str) -> str:
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "nav", "header", "footer", "aside", "noscript"]):
            tag.decompose()
        container = soup.find("article") or soup.find("main") or soup
        paragraphs = [
            _clean_text(p.get_text(" ", strip=True))
            for p in container.find_all("p")
        ]
        good = [p for p in paragraphs if len(p) >= 40]
        return _clean_text(" ".join(good))
