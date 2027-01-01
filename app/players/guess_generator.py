from __future__ import annotations

import re

from app.agents.player_agent import PlayerAgent
from app.players.persona import PersonaSpec
from app.schemas.player_schema import GuessDecision, PersonaNewsItem, PlayerClueView


class IsolatedGuessGenerator:
    """Generates sanitized guesses for a single persona using an isolated PlayerAgent context."""

    def __init__(self, player_agent: PlayerAgent) -> None:
        self.player_agent = player_agent

    def generate_guess(
        self,
        persona: PersonaSpec,
        clue: PlayerClueView,
        accessible_news: list[PersonaNewsItem],
        miss_streak: int,
    ) -> GuessDecision:
        decision = self.player_agent.guess_word(
            persona_name=persona.display_name,
            persona_description=persona.description,
            clue=clue,
            accessible_news=accessible_news,
            miss_streak=miss_streak,
            miss_limit=persona.miss_limit,
        )
        cleaned = re.sub(r"[^A-Z]", "", (decision.guess or "").upper())
        # Enforce exact length contract or treat invalid-length output as empty attempt.
        if cleaned and len(cleaned) != clue.length:
            cleaned = ""
        return decision.model_copy(update={"guess": cleaned, "word_id": clue.id})
