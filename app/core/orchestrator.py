from __future__ import annotations

import logging
from pathlib import Path
from typing import Literal, Optional

from langgraph.graph import END, StateGraph

from app.agents.creator_agent import CrosswordCreatorAgent
from app.agents.llm_provider import BaseLLMProvider, build_llm_provider
from app.agents.player_agent import PlayerAgent
from app.core.config import AppSettings
from app.core.logging_config import log_event
from app.core.state import RoundWorkflowState
from app.crossword.grid_validator import validate_puzzle_export
from app.evaluation.performance_analyzer import PerformanceAnalyzer
from app.learning.config_manager import ConfigManager
from app.learning.improvement_logger import append_improvement_log_entry
from app.learning.strategy_optimizer import StrategyOptimizer
from app.news.article_extractor import ArticleExtractor
from app.news.news_classifier import NewsClassifier
from app.news.news_fetcher import HistoricalNewsFetcher, load_fixture_articles
from app.players.play_manager import PlayManager
from app.schemas.player_schema import CreatorConfig, OptimizationRecord, RoundEvaluationReport
from app.schemas.puzzle_schema import PuzzleExport
from app.storage.database import Database
from app.storage.json_exporter import export_json_artifact, export_puzzle_json, run_authoritative_check
from app.storage.repository import ExperimentRepository

logger = logging.getLogger("newscrossword.orchestrator")


class NewsCrosswordOrchestrator:
    """LangGraph-powered multi-agent orchestrator for training and unseen-date evaluation."""

    def __init__(
        self,
        settings: AppSettings,
        llm_provider: Optional[BaseLLMProvider] = None,
        db_path: Optional[Path] = None,
    ) -> None:
        self.settings = settings
        self.settings.ensure_directories()

        self.db = Database(db_path or settings.database_path)
        self.repository = ExperimentRepository(self.db)
        self.config_manager = ConfigManager(self.repository)

        self.llm = llm_provider or build_llm_provider(
            provider_name=settings.llm_provider,
            gemini_api_key=settings.gemini_api_key,
            gemini_model=settings.gemini_model,
            groq_api_key=settings.groq_api_key,
            groq_model=settings.groq_model,
            temperature=settings.llm_temperature,
            max_retries=settings.llm_max_retries,
            timeout_seconds=settings.llm_timeout_seconds,
        )
        self.news_fetcher = HistoricalNewsFetcher(
            cache_dir=settings.news_cache_dir,
            gdelt_base_url=settings.gdelt_base_url,
            timeout_seconds=settings.news_timeout_seconds,
            max_articles_per_date=settings.news_max_articles_per_date,
        )
        self.article_extractor = ArticleExtractor(timeout_seconds=min(12, settings.news_timeout_seconds))
        self.news_classifier = NewsClassifier()
        self.creator_agent = CrosswordCreatorAgent(
            llm_provider=self.llm,
            max_candidate_grids=settings.crossword_max_candidate_grids,
            max_backtrack_steps=settings.crossword_max_backtrack_steps,
            crossword_timeout_seconds=settings.crossword_timeout_seconds,
        )
        self.player_agent = PlayerAgent(llm_provider=self.llm)
        self.play_manager = PlayManager(self.player_agent)
        self.performance_analyzer = PerformanceAnalyzer()
        self.optimizer = StrategyOptimizer()

        self.graph = self._build_graph()

    def _build_graph(self):
        builder = StateGraph(RoundWorkflowState)
        builder.add_node("fetch_news", self._node_fetch_news)
        builder.add_node("extract_and_classify", self._node_extract_and_classify)
        builder.add_node("create_puzzle", self._node_create_puzzle)
        builder.add_node("simulate_players", self._node_simulate_players)
        builder.add_node("evaluate_round", self._node_evaluate_round)
        builder.add_node("update_config", self._node_update_config)
        builder.add_node("export_artifacts", self._node_export_artifacts)

        builder.set_entry_point("fetch_news")
        builder.add_edge("fetch_news", "extract_and_classify")
        builder.add_edge("extract_and_classify", "create_puzzle")
        builder.add_edge("create_puzzle", "simulate_players")
        builder.add_edge("simulate_players", "evaluate_round")
        builder.add_conditional_edges(
            "evaluate_round",
            self._should_optimize,
            {"optimize": "update_config", "skip": "export_artifacts"},
        )
        builder.add_edge("update_config", "export_artifacts")
        builder.add_edge("export_artifacts", END)
        return builder.compile()

    @staticmethod
    def _should_optimize(state: RoundWorkflowState) -> str:
        # Strict anti-leakage guard: never update creator config in evaluation mode.
        return "optimize" if state["mode"] == "train" else "skip"

    def _node_fetch_news(self, state: RoundWorkflowState) -> dict:
        news_date = state["news_date"]
        fixture_path = state.get("fixture_path")
        if fixture_path:
            articles = load_fixture_articles(Path(fixture_path), target_date=news_date)
            log_event(logger, "Loaded fixture articles for date", news_date=news_date, count=len(articles))
        else:
            articles = self.news_fetcher.fetch_for_date(news_date, use_cache=True)

        if len(articles) < 4:
            raise RuntimeError(
                f"Insufficient historical news articles found for {news_date} (got {len(articles)}). "
                "Verify network access or pass --offline-fixture for offline testing."
            )
        return {"raw_articles": articles}

    def _node_extract_and_classify(self, state: RoundWorkflowState) -> dict:
        skip_net = bool(state.get("skip_article_extraction") or state.get("fixture_path"))
        extracted = self.article_extractor.extract_batch(state["raw_articles"], skip_network=skip_net)
        classified = self.news_classifier.classify_batch(
            extracted,
            llm_provider=(self.llm if self.llm.provider_name in {"gemini", "groq"} else None),
        )
        return {"processed_articles": classified}

    def _node_create_puzzle(self, state: RoundWorkflowState) -> dict:
        drafted = self.creator_agent.create_puzzle(
            puzzle_id=state["puzzle_id"],
            news_date=state["news_date"],
            articles=state["processed_articles"],
            config=state["creator_config"],
            seed=state.get("seed", self.settings.random_seed),
        )
        return {"drafted_puzzle": drafted}

    def _node_simulate_players(self, state: RoundWorkflowState) -> dict:
        drafted = state["drafted_puzzle"]
        # Pass the exact same puzzle to three fresh, isolated personas.
        plays, results = self.play_manager.simulate_all_personas(
            puzzle_id=drafted.puzzle_id,
            news_date=drafted.news_date,
            words=drafted.words,
            articles=state["processed_articles"],
        )
        puzzle_export = PuzzleExport(
            puzzle_id=drafted.puzzle_id,
            news_date=drafted.news_date,
            grid=drafted.evaluated_grid.grid,
            words=drafted.words,
            plays=plays,
        )
        internal_errors = validate_puzzle_export(puzzle_export)
        auth_errors = run_authoritative_check(puzzle_export.model_dump(mode="json"))
        all_errors = list(dict.fromkeys(internal_errors + auth_errors))
        if all_errors:
            raise ValueError(f"Generated puzzle {drafted.puzzle_id} failed validation: {all_errors}")

        return {
            "plays": plays,
            "persona_results": results,
            "puzzle_export": puzzle_export,
            "validation_errors": all_errors,
        }

    def _node_evaluate_round(self, state: RoundWorkflowState) -> dict:
        drafted = state["drafted_puzzle"]
        report = self.performance_analyzer.analyze_round(
            round_number=state["round_number"],
            puzzle_id=drafted.puzzle_id,
            news_date=drafted.news_date,
            config_version=state["creator_config"].version,
            persona_results=state["persona_results"],
            grid_quality_score=drafted.evaluated_grid.quality_score,
            intersection_count=drafted.evaluated_grid.intersection_count,
            avg_clue_quality=drafted.avg_clue_quality,
            avg_clue_difficulty=drafted.avg_clue_difficulty,
        )
        log_event(
            logger,
            "Evaluated round",
            mode=state["mode"],
            round_number=report.round_number,
            puzzle_id=report.puzzle_id,
            news_date=report.news_date,
            combined_loss=report.combined_loss,
            mean_words_solved=report.mean_words_solved,
            all_in_target_band=report.all_in_target_band,
            scores={k: v.words_solved for k, v in report.persona_results.items()},
        )
        return {"evaluation_report": report}

    def _node_update_config(self, state: RoundWorkflowState) -> dict:
        current = state["creator_config"]
        report = state["evaluation_report"]
        proposed, record = self.optimizer.optimize(current, report)
        saved = self.config_manager.persist_updated(
            proposed,
            source_round=report.round_number,
            notes=record.notes,
        )
        persisted_record = record.model_copy(update={"new_config": saved})
        self.repository.save_optimization_record(persisted_record)
        # Persist immediately after each training round (never called in evaluate mode).
        append_improvement_log_entry(
            report=report,
            record=persisted_record,
            log_path=self.settings.log_dir / "improvement_log.json",
        )
        return {"updated_config": saved, "optimization_record": persisted_record}

    def _node_export_artifacts(self, state: RoundWorkflowState) -> dict:
        puzzle = state["puzzle_export"]
        report = state["evaluation_report"]
        mode = state["mode"]
        out_dir = self.settings.output_dir
        reports_dir = out_dir / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)

        if mode == "evaluate":
            puzzle_path = out_dir / f"{puzzle.puzzle_id}.json"
            export_puzzle_json(puzzle, puzzle_path, validate=True)
            export_json_artifact(report, reports_dir / f"{puzzle.puzzle_id}-report.json")
            self.repository.save_evaluation_run(report, puzzle, str(puzzle_path))
        else:
            puzzle_path = out_dir / f"{puzzle.puzzle_id}.json"
            export_puzzle_json(puzzle, puzzle_path, validate=True)
            export_json_artifact(report, reports_dir / f"{puzzle.puzzle_id}-report.json")
            if state.get("optimization_record") is not None:
                export_json_artifact(
                    state["optimization_record"],
                    reports_dir / f"{puzzle.puzzle_id}-optimization.json",
                )
            self.repository.save_training_round(report, puzzle)

        return {"output_path": str(puzzle_path)}

    def run_single_round(
        self,
        mode: Literal["train", "evaluate"],
        round_number: int,
        puzzle_id: str,
        news_date: str,
        creator_config: CreatorConfig,
        seed: int,
        fixture_path: Optional[str] = None,
    ) -> RoundWorkflowState:
        initial_state: RoundWorkflowState = {
            "mode": mode,
            "round_number": round_number,
            "puzzle_id": puzzle_id,
            "news_date": news_date,
            "seed": seed,
            "fixture_path": fixture_path,
            "skip_article_extraction": bool(fixture_path),
            "creator_config": creator_config,
        }
        return self.graph.invoke(initial_state)

    def run_training(
        self,
        dates: list[str],
        rounds: int = 5,
        fixture_path: Optional[str] = None,
    ) -> list[dict]:
        """Run `rounds` automatic training rounds with NO manual intervention between rounds."""
        if len(dates) < rounds:
            raise ValueError(f"Requested {rounds} training rounds but only {len(dates)} dates were provided")
        if len(set(dates[:rounds])) != rounds:
            raise ValueError("All training dates must be distinct")

        selected_dates = dates[:rounds]
        current_config = self.config_manager.load_current()
        summaries: list[dict] = []

        for idx, news_date in enumerate(selected_dates, start=1):
            puzzle_id = f"train-{idx}"
            log_event(
                logger,
                "Starting training round",
                round_number=idx,
                news_date=news_date,
                config_version=current_config.version,
                overall_difficulty=current_config.overall_difficulty,
            )
            final_state = self.run_single_round(
                mode="train",
                round_number=idx,
                puzzle_id=puzzle_id,
                news_date=news_date,
                creator_config=current_config,
                seed=self.settings.random_seed + idx * 17,
                fixture_path=fixture_path,
            )
            report: RoundEvaluationReport = final_state["evaluation_report"]
            record: OptimizationRecord = final_state["optimization_record"]
            current_config = final_state["updated_config"]

            summaries.append(
                {
                    "round": idx,
                    "puzzle_id": puzzle_id,
                    "news_date": news_date,
                    "config_version_used": report.config_version,
                    "config_version_next": current_config.version,
                    "combined_loss": report.combined_loss,
                    "mean_words_solved": report.mean_words_solved,
                    "all_in_target_band": report.all_in_target_band,
                    "persona_scores": {k: v.words_solved for k, v in report.persona_results.items()},
                    "persona_gave_up": {k: v.gave_up for k, v in report.persona_results.items()},
                    "grid_quality_score": report.grid_quality_score,
                    "intersection_count": report.intersection_count,
                    "avg_clue_quality": report.avg_clue_quality,
                    "parameters_changed": record.parameters_changed,
                    "identified_problems": record.identified_problems,
                }
            )

        improvement_summary = {
            "rounds_completed": len(summaries),
            "llm_provider": self.llm.provider_name,
            "data_source": f"fixture:{fixture_path}" if fixture_path else "live_gdelt_rss",
            "initial_loss": summaries[0]["combined_loss"] if summaries else None,
            "final_loss": summaries[-1]["combined_loss"] if summaries else None,
            "loss_delta": round(summaries[-1]["combined_loss"] - summaries[0]["combined_loss"], 4) if len(summaries) >= 2 else 0.0,
            "rounds": summaries,
            "final_config": current_config.model_dump(mode="json"),
        }
        export_json_artifact(improvement_summary, self.settings.output_dir / "reports" / "training-summary.json")
        return summaries

    def run_evaluation(
        self,
        dates: list[str],
        fixture_path: Optional[str] = None,
        allow_overlap_with_training: bool = False,
    ) -> list[dict]:
        """Run final evaluation on 3 unseen dates WITHOUT updating learned creator configuration."""
        if len(dates) != 3:
            raise ValueError(f"Final evaluation requires exactly 3 unseen dates, got {len(dates)}")
        if len(set(dates)) != 3:
            raise ValueError("All 3 final evaluation dates must be distinct")

        if not allow_overlap_with_training:
            trained_dates = {r.news_date for r in self.repository.list_training_rounds()}
            overlap = trained_dates & set(dates)
            if overlap:
                raise ValueError(
                    f"Evaluation data leakage blocked: date(s) {sorted(overlap)} already appeared in training!"
                )

        # Load the latest learned configuration — frozen for all 3 evaluation puzzles.
        frozen_config = self.config_manager.load_current()
        eval_summaries: list[dict] = []

        for idx, news_date in enumerate(dates, start=1):
            puzzle_id = f"final-{idx}"
            log_event(
                logger,
                "Starting final evaluation puzzle",
                puzzle_id=puzzle_id,
                news_date=news_date,
                frozen_config_version=frozen_config.version,
            )
            final_state = self.run_single_round(
                mode="evaluate",
                round_number=idx,
                puzzle_id=puzzle_id,
                news_date=news_date,
                creator_config=frozen_config,
                seed=self.settings.random_seed + 1000 + idx * 31,
                fixture_path=fixture_path,
            )
            report: RoundEvaluationReport = final_state["evaluation_report"]
            eval_summaries.append(
                {
                    "puzzle_id": puzzle_id,
                    "news_date": news_date,
                    "output_path": final_state["output_path"],
                    "frozen_config_version": frozen_config.version,
                    "combined_loss": report.combined_loss,
                    "mean_words_solved": report.mean_words_solved,
                    "all_in_target_band": report.all_in_target_band,
                    "persona_scores": {k: v.words_solved for k, v in report.persona_results.items()},
                    "persona_gave_up": {k: v.gave_up for k, v in report.persona_results.items()},
                    "grid_quality_score": report.grid_quality_score,
                    "intersection_count": report.intersection_count,
                    "avg_clue_quality": report.avg_clue_quality,
                    "validation_status": "PASS",
                }
            )

        export_json_artifact(
            {
                "llm_provider": self.llm.provider_name,
                "data_source": f"fixture:{fixture_path}" if fixture_path else "live_gdelt_rss",
                "frozen_config": frozen_config.model_dump(mode="json"),
                "evaluations": eval_summaries,
            },
            self.settings.output_dir / "reports" / "evaluation-summary.json",
        )
        return eval_summaries
