from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.news_schema import CanonicalTopic, DetailedTopic

PersonaName = Literal["sports_fan", "entertainment_fan", "current_affairs_fan"]


class PersonaNewsItem(BaseModel):
    """Sanitized news item exposed to a player persona (no puzzle answer fields)."""

    title: str
    published_date: str
    detailed_topic: DetailedTopic
    canonical_topic: CanonicalTopic
    access_level: Literal["full", "headline_only"]
    body_excerpt: Optional[str] = None


class PlayerClueView(BaseModel):
    """Crossword clue visible to a player — strictly excludes the answer and source."""

    id: str
    direction: Literal["across", "down"]
    row: int
    col: int
    length: int
    clue: str
    topic_hint: Optional[str] = None
    known_pattern: str = Field(..., description="e.g. 'A_B_M' from already solved intersections")


class PlayerPuzzleView(BaseModel):
    """Isolated puzzle representation delivered to a Player Simulation Agent."""

    puzzle_id: str
    news_date: str
    grid_size: int = 9
    clues: list[PlayerClueView]
    accessible_news: list[PersonaNewsItem]


class GuessDecision(BaseModel):
    word_id: str
    guess: str = ""
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    reasoning: str = ""
    used_full_article: bool = False


class AttemptDetail(BaseModel):
    word_id: str
    guess: str
    correct: bool
    consecutive_misses_after: int
    topic: CanonicalTopic
    word_length: int
    confidence: float = 0.0
    used_full_article: bool = False


class PersonaSimulationResult(BaseModel):
    persona: PersonaName
    miss_limit: int
    attempts: list[AttemptDetail] = Field(default_factory=list)
    words_solved: int = 0
    incorrect_attempts: int = 0
    total_attempts: int = 0
    max_consecutive_misses: int = 0
    final_consecutive_misses: int = 0
    gave_up: bool = False
    success_rate: float = 0.0
    topic_performance: dict[str, dict[str, int]] = Field(default_factory=dict)
    difficulty_loss: float = 0.0


class CreatorConfig(BaseModel):
    """Persistent adaptive parameters controlled by the optimization engine."""

    version: int = 1
    overall_difficulty: float = Field(default=0.52, ge=0.10, le=0.95)
    clue_complexity: float = Field(default=0.50, ge=0.10, le=0.95)
    answer_familiarity: float = Field(default=0.60, ge=0.15, le=0.95)
    news_relevance_threshold: float = Field(default=0.35, ge=0.05, le=0.90)
    topic_weights: dict[str, float] = Field(
        default_factory=lambda: {
            "sports": 1.0,
            "entertainment": 1.0,
            "current_affairs": 1.1,
            "other": 0.4,
        }
    )
    preferred_word_length_min: int = Field(default=4, ge=3, le=6)
    preferred_word_length_max: int = Field(default=7, ge=5, le=9)
    clue_hint_directness: float = Field(default=0.55, ge=0.10, le=0.95)
    cross_persona_balance_weight: float = Field(default=0.65, ge=0.20, le=0.95)
    max_words_per_topic: int = Field(default=3, ge=2, le=4)
    learning_rate: float = Field(default=0.18, ge=0.05, le=0.40)


class RoundEvaluationReport(BaseModel):
    round_number: int
    puzzle_id: str
    news_date: str
    config_version: int
    persona_results: dict[str, PersonaSimulationResult]
    combined_loss: float
    mean_words_solved: float
    target_band: tuple[int, int] = (5, 6)
    all_in_target_band: bool = False
    topic_summary: dict[str, dict[str, int]] = Field(default_factory=dict)
    clue_difficulty_summary: dict[str, float] = Field(default_factory=dict)
    grid_quality_score: float = 0.0
    intersection_count: int = 0
    avg_clue_quality: float = 0.0


class OptimizationRecord(BaseModel):
    round_number: int
    puzzle_id: str
    news_date: str
    previous_config: CreatorConfig
    new_config: CreatorConfig
    persona_scores: dict[str, int]
    identified_problems: list[str]
    parameters_changed: dict[str, dict[str, float | int | dict[str, float]]]
    objective_before: float
    expected_objective_direction: str
    notes: str = ""
