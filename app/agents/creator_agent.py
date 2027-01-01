from __future__ import annotations

import logging
import re
from collections import Counter
from dataclasses import dataclass

from app.agents.llm_provider import BaseLLMProvider
from app.crossword.grid_generator import EvaluatedGrid, find_grid_with_pool_fallback
from app.crossword.grid_validator import clue_leaks_answer
from app.news.answer_extractor import CandidateAnswerExtractor
from app.schemas.news_schema import CandidateAnswer, CanonicalTopic, NewsArticle
from app.schemas.player_schema import CreatorConfig
from app.schemas.puzzle_schema import WORD_COUNT, CandidateClue, WordEntry

logger = logging.getLogger("newscrossword.agents.creator")


@dataclass
class DraftedPuzzle:
    puzzle_id: str
    news_date: str
    evaluated_grid: EvaluatedGrid
    words: list[WordEntry]
    clue_candidates_log: dict[str, list[CandidateClue]]
    avg_clue_quality: float
    avg_clue_difficulty: float
    selected_candidates: list[CandidateAnswer]


def score_clue_candidate(
    clue: CandidateClue,
    candidate: CandidateAnswer,
    config: CreatorConfig,
) -> CandidateClue:
    """Deterministically evaluate a clue on leakage, readability, relevance, and difficulty alignment."""
    text = clue.text.strip()
    leaks = clue_leaks_answer(text, candidate.answer)
    if not leaks:
        # Also block trivial substring match of long root stems (>=5 chars).
        norm = re.sub(r"[^a-z]", "", text.lower())
        if len(candidate.answer) >= 6 and candidate.answer[:5].lower() in norm:
            leaks = True

    word_count = len(text.split())
    if 5 <= word_count <= 14:
        readability = 0.92
    elif 3 <= word_count <= 18:
        readability = 0.72
    else:
        readability = 0.42

    # Lexical grounding check against source headline/context (factual grounding proxy).
    src_tokens = set(re.findall(r"[a-z]{4,}", f"{candidate.source.title} {candidate.context_sentence}".lower()))
    clue_tokens = set(re.findall(r"[a-z]{4,}", text.lower()))
    overlap = len(src_tokens & clue_tokens)
    factual_base = clue.factual_score if clue.factual_score > 0 else min(0.95, 0.45 + 0.16 * overlap)
    relevance_base = clue.news_relevance_score if clue.news_relevance_score > 0 else min(
        0.95, 0.50 + 0.14 * overlap + (0.12 if candidate.in_headline else 0.0)
    )
    ambiguity_base = clue.ambiguity_score if clue.ambiguity_score > 0 else (
        0.85 if word_count >= 6 else 0.60
    )

    # Alignment with CreatorConfig.overall_difficulty.
    diff_alignment = max(0.0, 1.0 - abs(clue.difficulty - config.overall_difficulty) * 1.65)

    rejection = ""
    if leaks:
        total = 0.0
        rejection = "Answer leakage detected"
    else:
        total = (
            0.24 * factual_base
            + 0.16 * ambiguity_base
            + 0.16 * readability
            + 0.24 * diff_alignment
            + 0.20 * relevance_base
        )

    return clue.model_copy(
        update={
            "factual_score": round(factual_base, 3),
            "ambiguity_score": round(ambiguity_base, 3),
            "leakage_free": not leaks,
            "readability_score": round(readability, 3),
            "difficulty_alignment": round(diff_alignment, 3),
            "news_relevance_score": round(relevance_base, 3),
            "total_score": round(max(0.0, min(1.0, total)), 4),
            "rejection_reason": rejection,
        }
    )


class CrosswordCreatorAgent:
    """Selects 8 balanced news answers, builds optimal 9x9 grids, and crafts calibrated clues."""

    def __init__(
        self,
        llm_provider: BaseLLMProvider,
        answer_extractor: CandidateAnswerExtractor | None = None,
        max_candidate_grids: int = 12,
        max_backtrack_steps: int = 50000,
        crossword_timeout_seconds: float = 15.0,
    ) -> None:
        self.llm = llm_provider
        self.answer_extractor = answer_extractor or CandidateAnswerExtractor()
        self.max_candidate_grids = max_candidate_grids
        self.max_backtrack_steps = max_backtrack_steps
        self.crossword_timeout_seconds = crossword_timeout_seconds

    def select_eight_balanced(
        self,
        candidates: list[CandidateAnswer],
        config: CreatorConfig,
    ) -> list[CandidateAnswer]:
        """Select 8 unique answers balancing all 3 canonical topics and creator preferences."""
        if len(candidates) < WORD_COUNT:
            raise ValueError(f"Need at least {WORD_COUNT} candidate answers, got {len(candidates)}")

        selected: list[CandidateAnswer] = []
        topic_counts: Counter[CanonicalTopic] = Counter()
        used_answers: set[str] = set()
        used_articles: Counter[str] = Counter()

        # Pass 1: Guarantee representation from sports, entertainment, and current_affairs if available.
        core_topics = [
            CanonicalTopic.SPORTS,
            CanonicalTopic.ENTERTAINMENT,
            CanonicalTopic.CURRENT_AFFAIRS,
        ]
        target_min_per_topic = {
            CanonicalTopic.SPORTS: 2,
            CanonicalTopic.ENTERTAINMENT: 2,
            CanonicalTopic.CURRENT_AFFAIRS: 2,
        }
        for topic in core_topics:
            bucket = [c for c in candidates if c.canonical_topic == topic and c.answer not in used_answers]
            for cand in bucket[: target_min_per_topic[topic]]:
                if len(selected) < WORD_COUNT:
                    selected.append(cand)
                    topic_counts[topic] += 1
                    used_answers.add(cand.answer)
                    used_articles[cand.source_article_id] += 1

        # Pass 2: Fill remaining slots respecting max_words_per_topic and article diversity.
        remaining = [c for c in candidates if c.answer not in used_answers]
        while len(selected) < WORD_COUNT and remaining:
            def selection_score(c: CandidateAnswer) -> float:
                topic_pen = -0.35 if topic_counts[c.canonical_topic] >= config.max_words_per_topic else 0.0
                if c.canonical_topic == CanonicalTopic.OTHER:
                    topic_pen -= 0.15
                dup_article_pen = -0.18 * used_articles[c.source_article_id]
                return c.overall_score + topic_pen + dup_article_pen

            remaining.sort(key=lambda c: (-selection_score(c), c.answer))
            chosen = remaining.pop(0)
            selected.append(chosen)
            topic_counts[chosen.canonical_topic] += 1
            used_answers.add(chosen.answer)
            used_articles[chosen.source_article_id] += 1

        return selected[:WORD_COUNT]

    def optimize_clue(self, candidate: CandidateAnswer, config: CreatorConfig) -> tuple[CandidateClue, list[CandidateClue]]:
        """Generate multiple candidate clues, run deterministic + semantic scoring, pick strongest."""
        drafts = self.llm.generate_candidate_clues(candidate, config)
        drafts = self.llm.evaluate_clues_semantic(
            answer=candidate.answer,
            headline=candidate.source.title,
            context=candidate.context_sentence,
            clues=drafts,
            target_difficulty=config.overall_difficulty,
        )
        scored = [score_clue_candidate(d, candidate, config) for d in drafts]
        valid = [c for c in scored if c.leakage_free and not clue_leaks_answer(c.text, candidate.answer)]

        if not valid:
            # Ultimate deterministic safe fallback (never leaks answer).
            safe_text = f"Key {candidate.detailed_topic.value.lower()} concept from {candidate.source.published_date} news"
            safe_clue = score_clue_candidate(
                CandidateClue(text=safe_text, style="safe_fallback", difficulty=config.overall_difficulty),
                candidate,
                config,
            )
            scored.append(safe_clue)
            return safe_clue, scored

        valid.sort(key=lambda c: (-c.total_score, abs(c.difficulty - config.overall_difficulty)))
        return valid[0], scored

    def create_puzzle(
        self,
        puzzle_id: str,
        news_date: str,
        articles: list[NewsArticle],
        config: CreatorConfig,
        seed: int = 42,
    ) -> DraftedPuzzle:
        """Full Creator Agent workflow: rank answers -> select 8 -> construct best grid -> craft clues."""
        candidates = self.answer_extractor.extract_candidates(articles, config, max_candidates=90)
        if len(candidates) < WORD_COUNT:
            raise ValueError(
                f"Insufficient crossword candidates extracted for {news_date}: found {len(candidates)}, need {WORD_COUNT}"
            )

        candidate_map = {c.answer: c for c in candidates}
        preferred = self.select_eight_balanced(candidates, config)
        preferred_words = [c.answer for c in preferred]
        backup_pool = [c.answer for c in candidates if c.answer not in set(preferred_words)]

        evaluated_grid, chosen_words = find_grid_with_pool_fallback(
            preferred_words=preferred_words,
            backup_pool=backup_pool,
            max_candidates=self.max_candidate_grids,
            max_steps=self.max_backtrack_steps,
            timeout_seconds=self.crossword_timeout_seconds,
            seed=seed,
        )

        # Build clues for each canonically numbered placed word.
        word_entries: list[WordEntry] = []
        clue_logs: dict[str, list[CandidateClue]] = {}
        selected_cands: list[CandidateAnswer] = []
        total_quality = 0.0
        total_diff = 0.0

        for placed in evaluated_grid.placed_words:
            cand = candidate_map[placed.answer]
            selected_cands.append(cand)
            best_clue, all_clues = self.optimize_clue(cand, config)
            clue_logs[placed.id] = all_clues
            total_quality += best_clue.total_score
            total_diff += best_clue.difficulty

            word_entries.append(
                WordEntry(
                    id=placed.id,
                    direction=placed.direction,
                    row=placed.row,
                    col=placed.col,
                    answer=placed.answer,
                    clue=best_clue.text,
                    topic=cand.canonical_topic,
                    source=cand.source,
                )
            )

        avg_q = round(total_quality / len(word_entries), 4)
        avg_d = round(total_diff / len(word_entries), 4)
        logger.info(
            "Creator built %s (%s): grid_quality=%.3f, intersections=%d, avg_clue_q=%.3f, avg_diff=%.3f",
            puzzle_id,
            news_date,
            evaluated_grid.quality_score,
            evaluated_grid.intersection_count,
            avg_q,
            avg_d,
        )

        return DraftedPuzzle(
            puzzle_id=puzzle_id,
            news_date=news_date,
            evaluated_grid=evaluated_grid,
            words=word_entries,
            clue_candidates_log=clue_logs,
            avg_clue_quality=avg_q,
            avg_clue_difficulty=avg_d,
            selected_candidates=selected_cands,
        )
