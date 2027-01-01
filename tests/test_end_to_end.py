from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.agents.llm_provider import HeuristicLLMProvider
from app.core.config import AppSettings
from app.core.orchestrator import NewsCrosswordOrchestrator
from app.storage.json_exporter import run_authoritative_check

FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "sample_news_8days.json"


def test_full_five_round_training_and_three_unseen_evaluations(tmp_path: Path) -> None:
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

    train_summaries = orch.run_training(dates=train_dates, rounds=5, fixture_path=str(FIXTURE_PATH))
    assert len(train_summaries) == 5
    cfg_after_train = orch.config_manager.load_current()
    assert cfg_after_train.version == 6  # initial v1 + 5 automatic round updates

    # Ensure overlapping date raises anti-leakage ValueError.
    with pytest.raises(ValueError, match="leakage"):
        orch.run_evaluation(dates=["2026-12-24", "2026-12-29", "2026-12-31"], fixture_path=str(FIXTURE_PATH))

    # Run unseen evaluation and verify config version stays FROZEN.
    eval_summaries = orch.run_evaluation(dates=eval_dates, fixture_path=str(FIXTURE_PATH))
    assert len(eval_summaries) == 3
    cfg_after_eval = orch.config_manager.load_current()
    assert cfg_after_eval.version == cfg_after_train.version

    # Validate every final JSON with authoritative check_puzzle.py!
    for idx in (1, 2, 3):
        out_file = settings.output_dir / f"final-{idx}.json"
        assert out_file.exists()
        payload = json.loads(out_file.read_text(encoding="utf-8"))
        assert run_authoritative_check(payload) == []
