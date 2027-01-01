from __future__ import annotations

import re
from typing import Optional

from app.schemas.news_schema import DetailedTopic, NewsArticle, to_canonical_topic

TOPIC_KEYWORDS: dict[DetailedTopic, set[str]] = {
    DetailedTopic.SPORTS: {
        "match", "goal", "goals", "wicket", "cricket", "football", "soccer", "tennis",
        "stadium", "coach", "player", "team", "league", "cup", "medal", "olympic",
        "olympics", "championship", "tournament", "athlete", "marathon", "sprinter",
        "derby", "striker", "bowler", "pitch", "trophy", "finals", "semi", "playoff",
        "baseball", "basketball", "golf", "rugby", "boxing", "swimming", "racing",
        "grand", "slam", "innings", "captain", "victory", "defeat", "draw", "fifa", "nba",
    },
    DetailedTopic.ENTERTAINMENT: {
        "movie", "film", "cinema", "actor", "actress", "director", "singer", "album",
        "song", "music", "concert", "tour", "trailer", "streaming", "netflix", "series",
        "show", "drama", "comedy", "theatre", "festival", "awards", "oscar", "grammy",
        "premiere", "release", "box", "office", "studio", "soundtrack", "band", "novel",
        "celebrity", "episode", "season", "sequel", "broadway", "disney", "hollywood",
        "artist", "ballad", "stage", "vinyl", "cast",
    },
    DetailedTopic.POLITICS: {
        "president", "minister", "parliament", "senate", "congress", "election", "vote",
        "voter", "ballot", "campaign", "policy", "bill", "law", "legislation", "treaty",
        "diplomat", "diplomacy", "summit", "sanction", "sanctions", "coalition", "cabinet",
        "governor", "mayor", "court", "supreme", "justice", "referendum", "border",
        "defense", "foreign", "embassy", "protest", "government", "opposition", "chancellor",
        "delegate", "charter", "mandate", "council", "mayor", "tariff",
    },
    DetailedTopic.BUSINESS: {
        "market", "markets", "stock", "stocks", "bond", "bank", "banking", "inflation",
        "interest", "rate", "rates", "earnings", "profit", "revenue", "merger", "deal",
        "acquisition", "investor", "investors", "economy", "economic", "gdp", "trade",
        "export", "import", "tariff", "currency", "dollar", "euro", "retail", "airline",
        "supply", "chain", "startup", "venture", "valuation", "budget", "tax", "taxes",
        "debt", "deficit", "dividend", "forecast", "layoff", "hiring", "recession",
    },
    DetailedTopic.TECHNOLOGY: {
        "ai", "artificial", "intelligence", "model", "chip", "chips", "semiconductor",
        "processor", "software", "hardware", "cloud", "cyber", "cybersecurity", "hacker",
        "quantum", "robot", "robotics", "drone", "satellite", "orbit", "launch", "rocket",
        "algorithm", "data", "privacy", "browser", "iphone", "android", "battery", "solar",
        "electric", "vehicle", "sensor", "network", "fiber", "silicon", "app", "coding",
        "server", "servers", "digital", "research", "lab", "patent", "encryption",
    },
}

WORD_RE = re.compile(r"[a-z]{2,}")


class NewsClassifier:
    """Classifies news articles into 6 categories and maps to canonical puzzle topics."""

    def classify(self, article: NewsArticle, llm_provider: Optional[object] = None) -> NewsArticle:
        title_tokens = WORD_RE.findall(article.title.lower())
        body_tokens = WORD_RE.findall(f"{article.summary} {article.full_text[:1500]}".lower())
        url_tokens = WORD_RE.findall(article.url.lower())

        scores: dict[DetailedTopic, float] = {t: 0.0 for t in TOPIC_KEYWORDS}
        for topic, keywords in TOPIC_KEYWORDS.items():
            title_hits = sum(1 for tok in title_tokens if tok in keywords)
            body_hits = sum(1 for tok in body_tokens if tok in keywords)
            url_hits = sum(1 for tok in url_tokens if tok in keywords)
            # Headlines and URL slugs are strong topic signals.
            scores[topic] = title_hits * 3.0 + url_hits * 2.0 + min(body_hits, 12) * 0.7

        ranked = sorted(scores.items(), key=lambda item: -item[1])
        best_topic, best_score = ranked[0]
        second_score = ranked[1][1] if len(ranked) > 1 else 0.0

        if best_score < 2.0:
            # Keep upstream hint only if it was moderately informative, otherwise mark Other.
            chosen = DetailedTopic.OTHER
            confidence = 0.35
        else:
            chosen = best_topic
            total = sum(scores.values()) or 1.0
            margin = (best_score - second_score) / max(best_score, 1.0)
            confidence = max(0.45, min(0.98, 0.50 * (best_score / total) + 0.50 * margin + 0.15))

        # Optional LLM tie-breaker strictly for ambiguous articles (minimizes API calls).
        if confidence < 0.52 and llm_provider is not None and hasattr(llm_provider, "classify_topic"):
            try:
                llm_topic = llm_provider.classify_topic(article.title, article.summary[:400])
                if isinstance(llm_topic, DetailedTopic):
                    chosen = llm_topic
                    confidence = 0.72
            except Exception:
                pass

        return article.model_copy(
            update={
                "detailed_topic": chosen,
                "canonical_topic": to_canonical_topic(chosen),
                "topic_confidence": round(confidence, 3),
            }
        )

    def classify_batch(self, articles: list[NewsArticle], llm_provider: Optional[object] = None) -> list[NewsArticle]:
        return [self.classify(art, llm_provider=llm_provider) for art in articles]
