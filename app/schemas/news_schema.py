from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class DetailedTopic(str, Enum):
    SPORTS = "Sports"
    ENTERTAINMENT = "Entertainment"
    POLITICS = "Politics"
    BUSINESS = "Business"
    TECHNOLOGY = "Technology"
    OTHER = "Other"


class CanonicalTopic(str, Enum):
    SPORTS = "sports"
    ENTERTAINMENT = "entertainment"
    CURRENT_AFFAIRS = "current_affairs"
    OTHER = "other"


DETAILED_TO_CANONICAL_TOPIC: dict[DetailedTopic, CanonicalTopic] = {
    DetailedTopic.SPORTS: CanonicalTopic.SPORTS,
    DetailedTopic.ENTERTAINMENT: CanonicalTopic.ENTERTAINMENT,
    DetailedTopic.POLITICS: CanonicalTopic.CURRENT_AFFAIRS,
    DetailedTopic.BUSINESS: CanonicalTopic.CURRENT_AFFAIRS,
    DetailedTopic.TECHNOLOGY: CanonicalTopic.CURRENT_AFFAIRS,
    DetailedTopic.OTHER: CanonicalTopic.OTHER,
}


def to_canonical_topic(topic: DetailedTopic | str) -> CanonicalTopic:
    if isinstance(topic, DetailedTopic):
        return DETAILED_TO_CANONICAL_TOPIC[topic]
    low = str(topic).strip().lower()
    if low == "sports":
        return CanonicalTopic.SPORTS
    if low == "entertainment":
        return CanonicalTopic.ENTERTAINMENT
    if low in {"politics", "business", "technology", "current_affairs"}:
        return CanonicalTopic.CURRENT_AFFAIRS
    return CanonicalTopic.OTHER


class NewsSourceMeta(BaseModel):
    title: str = Field(..., min_length=1)
    url: str = Field(..., min_length=8)
    published_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")

    @field_validator("url")
    @classmethod
    def validate_http_url(cls, value: str) -> str:
        if not value.startswith(("http://", "https://")):
            raise ValueError("Source URL must start with http:// or https://")
        return value

    @field_validator("published_date")
    @classmethod
    def validate_iso_date(cls, value: str) -> str:
        date.fromisoformat(value)
        return value


class NewsArticle(BaseModel):
    article_id: str
    title: str
    url: str
    published_date: str
    summary: str = ""
    full_text: str = ""
    source_name: str = ""
    detailed_topic: DetailedTopic = DetailedTopic.OTHER
    canonical_topic: CanonicalTopic = CanonicalTopic.OTHER
    topic_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    extraction_method: str = "feed"

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        if not value.startswith(("http://", "https://")):
            raise ValueError("Article URL must start with http:// or https://")
        return value

    @field_validator("published_date")
    @classmethod
    def validate_date(cls, value: str) -> str:
        date.fromisoformat(value)
        return value

    def to_source_meta(self) -> NewsSourceMeta:
        return NewsSourceMeta(
            title=self.title.strip(),
            url=self.url.strip(),
            published_date=self.published_date,
        )


class CandidateAnswer(BaseModel):
    answer: str = Field(..., min_length=3, max_length=9)
    context_sentence: str = ""
    source_article_id: str
    source: NewsSourceMeta
    detailed_topic: DetailedTopic
    canonical_topic: CanonicalTopic
    in_headline: bool = False
    news_relevance: float = Field(default=0.5, ge=0.0, le=1.0)
    familiarity: float = Field(default=0.5, ge=0.0, le=1.0)
    length_score: float = Field(default=0.5, ge=0.0, le=1.0)
    placement_feasibility: float = Field(default=0.5, ge=0.0, le=1.0)
    overall_score: float = Field(default=0.5, ge=0.0, le=1.0)
    persona_accessibility: dict[str, float] = Field(default_factory=dict)
    supporting_text: Optional[str] = None

    @field_validator("answer")
    @classmethod
    def normalize_answer(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not cleaned.isalpha() or not cleaned.isascii():
            raise ValueError("Answer must contain only ASCII letters A-Z")
        return cleaned
