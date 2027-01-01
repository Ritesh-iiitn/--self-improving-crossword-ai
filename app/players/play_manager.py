from __future__ import annotations

import logging
import re
from collections import defaultdict

from app.agents.player_agent import PlayerAgent
from app.players.guess_generator import IsolatedGuessGenerator
from app.players.knowledge_filter import build_player_puzzle_view, filter_news_for_persona
from app.players.persona import PERSONA_ORDER, PersonaSpec, get_persona_spec
from app.schemas.news_schema import NewsArticle
from app.schemas.player_schema import (
    AttemptDetail,
    PersonaNewsItem,
    PersonaSimulationResult,
    PlayerClueView,
)
from app.schemas.puzzle_schema import AttemptEntry, PersonaPlay, WordEntry

logger = logging.getLogger("newscrossword.players.manager")


def _order_clues_by_persona_familiarity(
    clues: list[PlayerClueView],
    accessible_news: list[PersonaNewsItem],
) -> list[PlayerClueView]:
    """Order clues purely from the persona's *own* accessible news (never reads word.topic!)."""
    full_tokens: set[str] = set()
    headline_tokens: set[str] = set()
    for item in accessible_news:
        if item.access_level == "full":
            full_tokens.update(re.findall(r"[a-z]{4,}", f"{item.title} {item.body_excerpt or ''}".lower()))
        else:
            headline_tokens.update(re.findall(r"[a-z]{4,}", item.title.lower()))

    def clue_affinity(clue: PlayerClueView) -> tuple[float, int, str]:
        toks = set(re.findall(r"[a-z]{4,}", clue.clue.lower()))
        full_hits = len(toks & full_tokens)
        head_hits = len(toks & headline_tokens)
        return (-(full_hits * 2.0 + head_hits * 0.6), int(clue.id[:-1]), clue.id)

    return sorted(clues, key=clue_affinity)


class PlayManager:
    """Runs all three independent personas on the exact same puzzle with strict isolation."""

    def __init__(self, player_agent: PlayerAgent) -> None:
        self.guess_generator = IsolatedGuessGenerator(player_agent)

    def simulate_persona(
        self,
        persona: PersonaSpec,
        puzzle_id: str,
        news_date: str,
        words: list[WordEntry],
        articles: list[NewsArticle],
    ) -> tuple[PersonaPlay, PersonaSimulationResult]:
        # Create a completely fresh news filter and private partial grid for this persona.
        persona_news = filter_news_for_persona(articles, persona)
        private_known_cells: dict[tuple[int, int], str] = {}

        # Ground-truth lookup stays strictly inside PlayManager (the referee), NEVER passed to player!
        referee_answers = {w.id: w.answer for w in words}
        referee_topics = {w.id: w.topic for w in words}
        referee_coords: dict[str, list[tuple[int, int, str]]] = {}
        for w in words:
            dr, dc = (0, 1) if w.direction == "across" else (1, 0)
            referee_coords[w.id] = [(w.row - 1 + i * dr, w.col - 1 + i * dc, ch) for i, ch in enumerate(w.answer)]

        initial_view = build_player_puzzle_view(puzzle_id, news_date, words, persona_news, private_known_cells)
        ordered_clues = _order_clues_by_persona_familiarity(initial_view.clues, persona_news)
        ordered_ids = [c.id for c in ordered_clues]

        consecutive_misses = 0
        max_streak = 0
        solved: set[str] = set()
        incorrect_count = 0
        attempts_export: list[AttemptEntry] = []
        attempt_details: list[AttemptDetail] = []
        topic_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"solved": 0, "missed": 0})

        for word_id in ordered_ids:
            # Stop immediately once consecutive miss limit is reached.
            if consecutive_misses >= persona.miss_limit:
                break

            # Rebuild ONLY the player-safe clue view reflecting this persona's own solved crossings.
            view = build_player_puzzle_view(puzzle_id, news_date, words, persona_news, private_known_cells)
            clue_view = next(c for c in view.clues if c.id == word_id)

            decision = self.guess_generator.generate_guess(
                persona=persona,
                clue=clue_view,
                accessible_news=persona_news,
                miss_streak=consecutive_misses,
            )
            guess = decision.guess
            is_correct = bool(guess) and guess == referee_answers[word_id]
            topic = referee_topics[word_id]

            if is_correct:
                solved.add(word_id)
                consecutive_misses = 0
                topic_stats[topic.value]["solved"] += 1
                # Reveal this persona's own correctly solved letters for future crossings.
                for r, c, ch in referee_coords[word_id]:
                    private_known_cells[(r, c)] = ch
            else:
                incorrect_count += 1
                consecutive_misses += 1
                max_streak = max(max_streak, consecutive_misses)
                topic_stats[topic.value]["missed"] += 1

            attempts_export.append(AttemptEntry(word=word_id, guess=guess))
            attempt_details.append(
                AttemptDetail(
                    word_id=word_id,
                    guess=guess,
                    correct=is_correct,
                    consecutive_misses_after=consecutive_misses,
                    topic=topic,
                    word_length=clue_view.length,
                    confidence=decision.confidence,
                    used_full_article=decision.used_full_article,
                )
            )

        gave_up = consecutive_misses >= persona.miss_limit
        words_solved = len(solved)
        success_rate = round(words_solved / max(1, len(words)), 4)

        play = PersonaPlay(
            persona=persona.name,
            attempts=attempts_export,
            gave_up=gave_up,
            words_solved=words_solved,
        )
        result = PersonaSimulationResult(
            persona=persona.name,
            miss_limit=persona.miss_limit,
            attempts=attempt_details,
            words_solved=words_solved,
            incorrect_attempts=incorrect_count,
            total_attempts=len(attempt_details),
            max_consecutive_misses=max_streak,
            final_consecutive_misses=consecutive_misses,
            gave_up=gave_up,
            success_rate=success_rate,
            topic_performance={k: dict(v) for k, v in topic_stats.items()},
        )
        logger.info(
            "Simulated %s on %s: solved=%d/8, attempts=%d, max_streak=%d/%d, gave_up=%s",
            persona.name,
            puzzle_id,
            words_solved,
            result.total_attempts,
            max_streak,
            persona.miss_limit,
            gave_up,
        )
        return play, result

    def simulate_all_personas(
        self,
        puzzle_id: str,
        news_date: str,
        words: list[WordEntry],
        articles: list[NewsArticle],
    ) -> tuple[list[PersonaPlay], dict[str, PersonaSimulationResult]]:
        plays: list[PersonaPlay] = []
        results: dict[str, PersonaSimulationResult] = {}
        for persona_name in PERSONA_ORDER:
            spec = get_persona_spec(persona_name)
            play, res = self.simulate_persona(spec, puzzle_id, news_date, words, articles)
            plays.append(play)
            results[persona_name] = res
        return plays, results
