from __future__ import annotations

from typing import Literal, Optional, TypedDict

from app.agents.creator_agent import DraftedPuzzle
from app.schemas.news_schema import NewsArticle
from app.schemas.player_schema import (
    CreatorConfig,
    OptimizationRecord,
    PersonaSimulationResult,
    RoundEvaluationReport,
)
from app.schemas.puzzle_schema import PersonaPlay, PuzzleExport


class RoundWorkflowState(TypedDict, total=False):
    """Stateful payload passed through the LangGraph multi-agent crossword workflow."""

    mode: Literal["train", "evaluate"]
    round_number: int
    puzzle_id: str
    news_date: str
    seed: int
    fixture_path: Optional[str]
    skip_article_extraction: bool

    creator_config: CreatorConfig
    raw_articles: list[NewsArticle]
    processed_articles: list[NewsArticle]
    drafted_puzzle: DraftedPuzzle
    plays: list[PersonaPlay]
    persona_results: dict[str, PersonaSimulationResult]
    puzzle_export: PuzzleExport
    validation_errors: list[str]
    evaluation_report: RoundEvaluationReport
    updated_config: Optional[CreatorConfig]
    optimization_record: Optional[OptimizationRecord]
    output_path: Optional[str]
