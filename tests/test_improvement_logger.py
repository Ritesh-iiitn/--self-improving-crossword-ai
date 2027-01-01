from __future__ import annotations

import json
from pathlib import Path

from app.agents.llm_provider import HeuristicLLMProvider
from app.core.config import AppSettings
from app.core.orchestrator import NewsCrosswordOrchestrator
from app.evaluation.performance_analyzer import PerformanceAnalyzer
from app.learning.improvement_logger import append_improvement_log_entry
from app.learning.strategy_optimizer import StrategyOptimizer
from app.schemas.player_schema import CreatorConfig, PersonaSimulationResult

FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "sample_news_8days.json"

REQUIRED_KEYS = {
    "round_number",
    "news_date",
    "puzzle_id",
    "words_solved_by_persona",
    "average_player_performance",
    "performance_observations",
    "parameters_before",
    "parameters_after",
    "exact_changes",
    "change_reasons",
}


def test_append_improvement_log_persists_immediately_and_atomically(tmp_path: Path) -> None:
    log_path = tmp_path / "logs" / "improvement_log.json"
    cfg = CreatorConfig(overall_difficulty=0.55)
    results = {
        "sports_fan": PersonaSimulationResult(persona="sports_fan", miss_limit=3, words_solved=3, success_rate=0.375, gave_up=True),
        "entertainment_fan": PersonaSimulationResult(persona="entertainment_fan", miss_limit=4, words_solved=5, success_rate=0.625, gave_up=False),
        "current_affairs_fan": PersonaSimulationResult(persona="current_affairs_fan", miss_limit=6, words_solved=6, success_rate=0.75, gave_up=False),
    }
    report = PerformanceAnalyzer().analyze_round(1, "train-1", "2026-12-20", 1, results, 0.55, 8, 0.85, 0.55)
    updated, record = StrategyOptimizer().optimize(cfg, report)
    record = record.model_copy(update={"new_config": updated.model_copy(update={"version": 2})})

    append_improvement_log_entry(report, record, log_path=log_path)
    assert log_path.exists()

    entries = json.loads(log_path.read_text(encoding="utf-8"))
    assert len(entries) == 1
    entry = entries[0]
    assert REQUIRED_KEYS.issubset(entry.keys())
    assert entry["round_number"] == 1
    assert entry["news_date"] == "2026-12-20"
    assert entry["puzzle_id"] == "train-1"
    assert entry["words_solved_by_persona"] == {
        "sports_fan": 3,
        "entertainment_fan": 5,
        "current_affairs_fan": 6,
    }
    assert entry["parameters_before"]["version"] == 1
    assert entry["parameters_after"]["version"] == 2
    assert set(entry["exact_changes"].keys()) == set(entry["change_reasons"].keys())
    assert entry["parameters_before"]["overall_difficulty"] != entry["parameters_after"]["overall_difficulty"]


def test_five_rounds_produce_exactly_five_entries_and_evaluation_never_modifies_log(tmp_path: Path) -> None:
    settings = AppSettings(
        llm_provider="heuristic",
        database_path=tmp_path / "exp.db",
        output_dir=tmp_path / "outputs",
        log_dir=tmp_path / "logs",
        news_cache_dir=tmp_path / "cache",
    )
    orch = NewsCrosswordOrchestrator(settings=settings, llm_provider=HeuristicLLMProvider())
    train_dates = ["2026-12-20", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24"]
    eval_dates = ["2026-12-27", "2026-12-29", "2026-12-31"]

    orch.run_training(dates=train_dates, rounds=5, fixture_path=str(FIXTURE_PATH))
    log_path = settings.log_dir / "improvement_log.json"
    assert log_path.exists()

    before_eval_bytes = log_path.read_text(encoding="utf-8")
    entries = json.loads(before_eval_bytes)
    assert len(entries) == 5
    assert [e["round_number"] for e in entries] == [1, 2, 3, 4, 5]
    assert [e["puzzle_id"] for e in entries] == ["train-1", "train-2", "train-3", "train-4", "train-5"]
    assert all(REQUIRED_KEYS.issubset(e.keys()) for e in entries)

    # Run unseen-date evaluation and confirm improvement_log.json and config are UNCHANGED.
    cfg_before_eval = orch.config_manager.load_current()
    orch.run_evaluation(dates=eval_dates, fixture_path=str(FIXTURE_PATH))
    cfg_after_eval = orch.config_manager.load_current()

    assert cfg_after_eval.version == cfg_before_eval.version
    assert log_path.read_text(encoding="utf-8") == before_eval_bytes
