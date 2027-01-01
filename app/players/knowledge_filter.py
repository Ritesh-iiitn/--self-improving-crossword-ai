from __future__ import annotations

from app.players.persona import PersonaSpec
from app.schemas.news_schema import NewsArticle
from app.schemas.player_schema import PersonaNewsItem, PlayerClueView, PlayerPuzzleView
from app.schemas.puzzle_schema import WordEntry


def filter_news_for_persona(articles: list[NewsArticle], persona: PersonaSpec) -> list[PersonaNewsItem]:
    """Return strictly isolated news items obeying the persona's full vs headline-only rule.

    For headline-only categories, `body_excerpt` is always `None` so full article text
    cannot leak to unauthorized personas.
    """
    filtered: list[PersonaNewsItem] = []
    for article in articles:
        if article.detailed_topic in persona.full_article_topics:
            excerpt = (article.full_text or article.summary or "").strip() or None
            filtered.append(
                PersonaNewsItem(
                    title=article.title,
                    published_date=article.published_date,
                    detailed_topic=article.detailed_topic,
                    canonical_topic=article.canonical_topic,
                    access_level="full",
                    body_excerpt=excerpt,
                )
            )
        else:
            filtered.append(
                PersonaNewsItem(
                    title=article.title,
                    published_date=article.published_date,
                    detailed_topic=article.detailed_topic,
                    canonical_topic=article.canonical_topic,
                    access_level="headline_only",
                    body_excerpt=None,
                )
            )
    return filtered


def build_player_puzzle_view(
    puzzle_id: str,
    news_date: str,
    words: list[WordEntry],
    persona_news: list[PersonaNewsItem],
    known_grid: dict[tuple[int, int], str] | None = None,
) -> PlayerPuzzleView:
    """Create a sanitized crossword view containing ZERO answers, ZERO solution grids, and ZERO source URLs."""
    known = known_grid or {}
    clues: list[PlayerClueView] = []
    for w in words:
        dr, dc = (0, 1) if w.direction == "across" else (1, 0)
        pattern_chars: list[str] = []
        for i in range(len(w.answer)):
            coord = (w.row - 1 + i * dr, w.col - 1 + i * dc)
            pattern_chars.append(known.get(coord, "_"))
        clues.append(
            PlayerClueView(
                id=w.id,
                direction=w.direction,
                row=w.row,
                col=w.col,
                length=len(w.answer),
                clue=w.clue,
                # Do NOT attach answer, source URL, or hidden metadata.
                topic_hint=None,
                known_pattern="".join(pattern_chars),
            )
        )
    return PlayerPuzzleView(
        puzzle_id=puzzle_id,
        news_date=news_date,
        grid_size=9,
        clues=clues,
        accessible_news=persona_news,
    )
