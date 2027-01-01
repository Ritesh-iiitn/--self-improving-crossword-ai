from __future__ import annotations

from pathlib import Path

from app.evaluation.difficulty_analyzer import compute_combined_objective, compute_persona_difficulty_loss
from app.evaluation.performance_analyzer import PerformanceAnalyzer
from app.learning.config_manager import ConfigManager
from app.learning.strategy_optimizer import StrategyOptimizer
from app.schemas.player_schema import CreatorConfig, PersonaSimulationResult
from app.storage.database import Database
from app.storage.repository import ExperimentRepository


def test_asymmetric_difficulty_loss_is_zero_in_target_band() -> None:
    assert compute_persona_difficulty_loss(5, gave_up=False) == 0.0
    assert compute_persona_difficulty_loss(6, gave_up=False) == 0.0
    # Below 5 penalized more heavily than equally distant above 6.
    low_loss = compute_persona_difficulty_loss(3, gave_up=False)
    high_loss = compute_persona_difficulty_loss(8, gave_up=False)
    assert low_loss > high_loss > 0.0


def test_optimizer_reduces_difficulty_when_players_struggle_and_stays_bounded() -> None:
    config = CreatorConfig(overall_difficulty=0.65, clue_hint_directness=0.45, answer_familiarity=0.50)
    results = {
        "sports_fan": PersonaSimulationResult(persona="sports_fan", miss_limit=3, words_solved=2, gave_up=True),
        "entertainment_fan": PersonaSimulationResult(persona="entertainment_fan", miss_limit=4, words_solved=3, gave_up=True),
        "current_affairs_fan": PersonaSimulationResult(persona="current_affairs_fan", miss_limit=6, words_solved=4, gave_up=False),
    }
    report = PerformanceAnalyzer().analyze_round(1, "train-1", "2026-12-20", 1, results, 0.55, 8, 0.8, 0.65)
    updated, record = StrategyOptimizer().optimize(config, report)

    assert updated.overall_difficulty < config.overall_difficulty
    assert updated.clue_hint_directness > config.clue_hint_directness
    assert updated.answer_familiarity > config.answer_familiarity
    assert 0.12 <= updated.overall_difficulty <= 0.92
    assert len(record.parameters_changed) > 0
    assert record.objective_before == report.combined_loss


def test_optimizer_increases_difficulty_when_puzzle_too_easy() -> None:
    config = CreatorConfig(overall_difficulty=0.35, clue_hint_directness=0.75)
    results = {
        "sports_fan": PersonaSimulationResult(persona="sports_fan", miss_limit=3, words_solved=8, gave_up=False),
        "entertainment_fan": PersonaSimulationResult(persona="entertainment_fan", miss_limit=4, words_solved=8, gave_up=False),
        "current_affairs_fan": PersonaSimulationResult(persona="current_affairs_fan", miss_limit=6, words_solved=7, gave_up=False),
    }
    report = PerformanceAnalyzer().analyze_round(2, "train-2", "2026-12-21", 2, results, 0.55, 8, 0.8, 0.35)
    updated, record = StrategyOptimizer().optimize(config, report)

    assert updated.overall_difficulty > config.overall_difficulty
    assert updated.clue_hint_directness < config.clue_hint_directness
    assert "increase_difficulty" in record.expected_objective_direction


def test_sqlite_config_persistence_and_reload(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.db")
    repo = ExperimentRepository(db)
    mgr = ConfigManager(repo)

    c1 = mgr.load_current()
    assert c1.version == 1

    c2_in = c1.model_copy(update={"overall_difficulty": 0.42, "clue_hint_directness": 0.68})
    c2 = mgr.persist_updated(c2_in, source_round=1, notes="round 1 update")
    assert c2.version == 2

    # Reload via a fresh repository instance pointing to the same SQLite DB.
    reloaded = ConfigManager(ExperimentRepository(Database(tmp_path / "test.db"))).load_current()
    assert reloaded.version == 2
    assert reloaded.overall_difficulty == 0.42
    assert reloaded.clue_hint_directness == 0.68


def test_combined_objective_rewards_balance_over_skewed_scores() -> None:
    balanced = {
        "sports_fan": PersonaSimulationResult(persona="sports_fan", miss_limit=3, words_solved=5),
        "entertainment_fan": PersonaSimulationResult(persona="entertainment_fan", miss_limit=4, words_solved=6),
        "current_affairs_fan": PersonaSimulationResult(persona="current_affairs_fan", miss_limit=6, words_solved=5),
    }
    skewed = {
        "sports_fan": PersonaSimulationResult(persona="sports_fan", miss_limit=3, words_solved=3, gave_up=True),
        "entertainment_fan": PersonaSimulationResult(persona="entertainment_fan", miss_limit=4, words_solved=8),
        "current_affairs_fan": PersonaSimulationResult(persona="current_affairs_fan", miss_limit=6, words_solved=5),
    }
    loss_bal, _ = compute_combined_objective(balanced)
    loss_skew, _ = compute_combined_objective(skewed)
    assert loss_bal < loss_skew
