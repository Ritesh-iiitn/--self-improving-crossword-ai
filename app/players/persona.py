from __future__ import annotations

from dataclasses import dataclass

from app.schemas.news_schema import DetailedTopic
from app.schemas.player_schema import PersonaName


@dataclass(frozen=True)
class PersonaSpec:
    name: PersonaName
    display_name: str
    description: str
    full_article_topics: frozenset[DetailedTopic]
    miss_limit: int


PERSONAS: dict[PersonaName, PersonaSpec] = {
    "sports_fan": PersonaSpec(
        name="sports_fan",
        display_name="Sports Fan",
        description=(
            "Avid sports follower who reads full sports articles thoroughly, "
            "skims only headlines for other sections, and loses patience after 3 consecutive misses."
        ),
        full_article_topics=frozenset({DetailedTopic.SPORTS}),
        miss_limit=3,
    ),
    "entertainment_fan": PersonaSpec(
        name="entertainment_fan",
        display_name="Entertainment Fan",
        description=(
            "Pop-culture enthusiast who reads full entertainment articles, "
            "skims only headlines for other sections, and gives up after 4 consecutive misses."
        ),
        full_article_topics=frozenset({DetailedTopic.ENTERTAINMENT}),
        miss_limit=4,
    ),
    "current_affairs_fan": PersonaSpec(
        name="current_affairs_fan",
        display_name="Current Affairs Fan",
        description=(
            "News-savvy reader following full politics, business, and technology reporting, "
            "skimming only headlines for other sections, with patience up to 6 consecutive misses."
        ),
        full_article_topics=frozenset(
            {DetailedTopic.POLITICS, DetailedTopic.BUSINESS, DetailedTopic.TECHNOLOGY}
        ),
        miss_limit=6,
    ),
}

PERSONA_ORDER: tuple[PersonaName, ...] = (
    "sports_fan",
    "entertainment_fan",
    "current_affairs_fan",
)


def get_persona_spec(name: PersonaName) -> PersonaSpec:
    return PERSONAS[name]
