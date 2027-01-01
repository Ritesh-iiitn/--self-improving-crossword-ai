from __future__ import annotations

from app.agents.llm_provider import BaseLLMProvider
from app.schemas.player_schema import (
    GuessDecision,
    PersonaNewsItem,
    PlayerClueView,
)


class PlayerAgent:
    """Isolated LLM/heuristic wrapper representing a single player persona.

    Receives ONLY a sanitized clue view and persona-filtered news items.
    It never holds references to the solution grid, hidden answers, or other personas.
    """

    def __init__(self, llm_provider: BaseLLMProvider) -> None:
        self.llm = llm_provider

    def guess_word(
        self,
        persona_name: str,
        persona_description: str,
        clue: PlayerClueView,
        accessible_news: list[PersonaNewsItem],
        miss_streak: int,
        miss_limit: int,
    ) -> GuessDecision:
        return self.llm.generate_player_guess(
            persona_name=persona_name,
            persona_description=persona_description,
            clue=clue,
            accessible_news=accessible_news,
            miss_streak=miss_streak,
            miss_limit=miss_limit,
        )
