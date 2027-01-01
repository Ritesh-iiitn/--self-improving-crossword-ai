from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Optional

from app.agents.creator_agent import CrosswordCreatorAgent
from app.agents.llm_provider import build_llm_provider
from app.agents.player_agent import PlayerAgent
from app.api.event_bus import EventBus, utc_now_iso
from app.core.config import AppSettings, get_settings
from app.crossword.grid_validator import validate_puzzle_export
from app.evaluation.performance_analyzer import PerformanceAnalyzer
from app.learning.config_manager import ConfigManager
from app.learning.improvement_logger import append_improvement_log_entry
from app.learning.strategy_optimizer import StrategyOptimizer
from app.news.answer_extractor import CandidateAnswerExtractor
from app.news.article_extractor import ArticleExtractor
from app.news.news_classifier import NewsClassifier
from app.news.news_fetcher import HistoricalNewsFetcher, load_fixture_articles
from app.players.play_manager import PlayManager
from app.schemas.news_schema import NewsArticle
from app.schemas.puzzle_schema import PuzzleExport
from app.storage.database import Database
from app.storage.json_exporter import export_json_artifact, export_puzzle_json, run_authoritative_check
from app.storage.repository import ExperimentRepository

logger = logging.getLogger("newscrossword.api.runtime")

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_DEFAULT = PROJECT_ROOT / "tests" / "fixtures" / "sample_news_8days.json"


AGENT_DEFINITIONS: list[dict[str, str]] = [
    {
        "id": "news_collector",
        "name": "News Collector",
        "short_name": "News Collector",
        "description": "Discovers historical news articles strictly matching the target ISO date via GDELT Doc API and date-bounded RSS feeds.",
        "group": "news",
        "icon": "newspaper",
    },
    {
        "id": "article_extractor",
        "name": "Article Extractor",
        "short_name": "Extractor",
        "description": "Extracts clean full article text using Trafilatura with BeautifulSoup fallback and graceful timeout handling.",
        "group": "news",
        "icon": "file-text",
    },
    {
        "id": "news_classifier",
        "name": "News Classifier",
        "short_name": "Classifier",
        "description": "Classifies articles into Sports, Entertainment, Politics, Business, Technology, and Other, mapping canonical puzzle topics.",
        "group": "news",
        "icon": "tags",
    },
    {
        "id": "answer_extractor",
        "name": "Answer Extractor",
        "short_name": "Answer Ranker",
        "description": "Extracts, deduplicates, filters, and ranks crossword-suitable 3-9 letter answers with full source provenance.",
        "group": "news",
        "icon": "filter",
    },
    {
        "id": "crossword_creator",
        "name": "Crossword Creator",
        "short_name": "Creator Agent",
        "description": "Selects 8 balanced unique answers across topics according to the persistent creator configuration.",
        "group": "creator",
        "icon": "sparkles",
    },
    {
        "id": "clue_generator",
        "name": "Clue Generator",
        "short_name": "Clue Generator",
        "description": "Drafts multiple candidate clues per answer, filters answer leakage, and ranks readability, grounding, and difficulty.",
        "group": "creator",
        "icon": "pen-tool",
    },
    {
        "id": "grid_generator",
        "name": "Grid Generator",
        "short_name": "Grid Engine",
        "description": "Constructs valid connected 9x9 crossword layouts using deterministic spanning-tree backtracking CSP search.",
        "group": "creator",
        "icon": "grid-3x3",
    },
    {
        "id": "grid_validator",
        "name": "Grid Validator",
        "short_name": "Validator",
        "description": "Verifies 9x9 shape, 8 unique words, NetworkX single-component connectivity, numbering, clues, and authoritative check_puzzle.py.",
        "group": "creator",
        "icon": "shield-check",
    },
    {
        "id": "player_agent",
        "name": "Player Agent",
        "short_name": "Player Agent",
        "description": "Simulates Sports, Entertainment, and Current Affairs personas with strict news isolation and zero answer leakage.",
        "group": "player",
        "icon": "users",
    },
    {
        "id": "performance_evaluator",
        "name": "Performance Evaluator",
        "short_name": "Evaluator",
        "description": "Computes solved counts, streaks, give-ups, topic accuracy, and asymmetric target-band loss (target 5-6 solved/persona).",
        "group": "learning",
        "icon": "bar-chart-3",
    },
    {
        "id": "optimizer",
        "name": "Self-Improvement Optimizer",
        "short_name": "Optimizer",
        "description": "Applies bounded multi-objective updates to persistent creator configuration parameters after each training round.",
        "group": "learning",
        "icon": "trending-up",
    },
]


@dataclass
class AgentRuntimeState:
    id: str
    name: str
    short_name: str
    description: str
    group: str
    icon: str
    status: str = "idle"  # idle | queued | running | completed | failed
    progress: int = 0
    current_task: str = "Waiting for workflow start"
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    duration_ms: Optional[int] = None
    model_used: Optional[str] = None
    token_usage: Optional[dict[str, int]] = None
    input_summary: Any = None
    output_summary: Any = None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    logs: list[dict[str, Any]] = field(default_factory=list)
    executions_count: int = 0

    def to_dict(self, include_logs: bool = False) -> dict[str, Any]:
        payload = {
            "id": self.id,
            "name": self.name,
            "short_name": self.short_name,
            "description": self.description,
            "group": self.group,
            "icon": self.icon,
            "status": self.status,
            "progress": self.progress,
            "current_task": self.current_task,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "duration_ms": self.duration_ms,
            "model_used": self.model_used,
            "token_usage": self.token_usage,
            "input_summary": self.input_summary,
            "output_summary": self.output_summary,
            "errors": self.errors[-10:],
            "warnings": self.warnings[-10:],
            "executions_count": self.executions_count,
        }
        if include_logs:
            payload["logs"] = self.logs[-100:]
        return payload


class DashboardRuntime:
    """Manages backend agent states, real workflow threads, SSE events, and persisted data access."""

    def __init__(self) -> None:
        self.event_bus = EventBus()
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._worker: Optional[threading.Thread] = None

        self.settings: AppSettings = get_settings()
        self.db = Database(self.settings.database_path)
        self.repository = ExperimentRepository(self.db)
        self.config_manager = ConfigManager(self.repository)

        self.agents: dict[str, AgentRuntimeState] = {
            d["id"]: AgentRuntimeState(**d) for d in AGENT_DEFINITIONS
        }
        self.workflow_state: dict[str, Any] = {
            "workflow_id": None,
            "mode": None,
            "status": "idle",  # idle | running | completed | stopped | failed
            "started_at": None,
            "completed_at": None,
            "current_stage": None,
            "current_round": 0,
            "total_rounds": 0,
            "message": "Ready",
            "error": None,
            "source_mode": "fixture" if FIXTURE_DEFAULT.exists() else "live",
            "active_provider": self.settings.llm_provider,
            "active_model": self._active_model_name(self.settings),
        }
        self.simulations: dict[str, dict[str, Any]] = {}
        self.evaluations: dict[str, dict[str, Any]] = {}
        self.activity_timeline: list[dict[str, Any]] = []
        self._total_agent_executions: int = 0
        self._bootstrap_from_persisted_data()

    def _active_model_name(self, s: AppSettings) -> str:
        if s.llm_provider == "groq":
            return s.groq_model if s.has_groq_key else "heuristic-fallback"
        if s.llm_provider == "gemini":
            if s.has_gemini_key:
                return s.gemini_model
            if s.has_groq_key:
                return s.groq_model
            return "heuristic-fallback"
        return "deterministic-heuristic"

    def refresh_settings(self) -> AppSettings:
        from dotenv import load_dotenv

        load_dotenv(override=True)
        self.settings = get_settings()
        with self._lock:
            self.workflow_state["active_provider"] = self.settings.llm_provider
            self.workflow_state["active_model"] = self._active_model_name(self.settings)
        return self.settings

    def _bootstrap_from_persisted_data(self) -> None:
        """Populate initial timeline/agent execution history strictly from real SQLite/output records."""
        rounds = self.repository.list_training_rounds()
        opt_records = self.repository.list_optimization_history()
        eval_rows = self._list_eval_rows()
        if rounds:
            last = rounds[-1]
            self._total_agent_executions = (len(rounds) + len(eval_rows)) * len(self.agents)
            self.workflow_state["message"] = (
                f"Loaded {len(rounds)} persisted training round(s) and {len(eval_rows)} evaluation(s)"
            )
            self.activity_timeline.append(
                {
                    "id": str(uuid.uuid4())[:8],
                    "agent_id": "optimizer",
                    "agent_name": "Self-Improvement Optimizer",
                    "status": "completed",
                    "progress": 100,
                    "details": f"Persisted config v{self.config_manager.load_current().version} from {len(opt_records)} optimization record(s)",
                    "start_time": utc_now_iso(),
                    "duration_ms": 0,
                }
            )
            self.agents["performance_evaluator"].output_summary = {
                "last_puzzle_id": last.puzzle_id,
                "combined_loss": last.combined_loss,
                "mean_words_solved": last.mean_words_solved,
            }
            self.agents["performance_evaluator"].status = "completed"
            self.agents["performance_evaluator"].progress = 100

        # Load existing final evaluations into self.evaluations index.
        for row in eval_rows:
            ev_id = row["puzzle_id"]
            self.evaluations[ev_id] = {
                "evaluation_id": ev_id,
                "puzzle_id": row["puzzle_id"],
                "news_date": row["news_date"],
                "config_version": row["config_version"],
                "combined_loss": row["combined_loss"],
                "mean_words_solved": row["mean_words_solved"],
                "all_in_target_band": bool(row["all_in_target_band"]),
                "output_path": row["output_path"],
                "report": json.loads(row["evaluation_json"]),
                "status": "completed",
            }

    def _list_eval_rows(self) -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM evaluation_runs ORDER BY id ASC"
            ).fetchall()
        return [dict(r) for r in rows]

    def _append_log(self, agent_id: str, level: str, message: str, meta: dict[str, Any] | None = None) -> None:
        entry = {
            "timestamp": utc_now_iso(),
            "level": level,
            "message": message,
            "meta": meta or {},
        }
        with self._lock:
            self.agents[agent_id].logs.append(entry)
            if len(self.agents[agent_id].logs) > 200:
                self.agents[agent_id].logs = self.agents[agent_id].logs[-200:]

    def _stage_start(
        self,
        agent_id: str,
        task: str,
        input_summary: Any = None,
        model_used: Optional[str] = None,
    ) -> float:
        now = utc_now_iso()
        with self._lock:
            st = self.agents[agent_id]
            st.status = "running"
            st.progress = 15
            st.current_task = task
            st.started_at = now
            st.completed_at = None
            st.duration_ms = None
            st.input_summary = input_summary
            st.model_used = model_used
            self.workflow_state["current_stage"] = agent_id
            self.workflow_state["message"] = f"{st.name}: {task}"
            timeline_item = {
                "id": str(uuid.uuid4())[:8],
                "agent_id": agent_id,
                "agent_name": st.name,
                "status": "running",
                "progress": 15,
                "details": task,
                "start_time": now,
                "duration_ms": None,
            }
            self.activity_timeline.insert(0, timeline_item)
            self.activity_timeline = self.activity_timeline[:60]

        self._append_log(agent_id, "INFO", task, {"input": input_summary} if input_summary else None)
        self.event_bus.publish(
            "agent.started",
            {"agent_id": agent_id, "name": self.agents[agent_id].name, "task": task, "progress": 15, "input_summary": input_summary},
        )
        return time.monotonic()

    def _stage_progress(self, agent_id: str, progress: int, message: str) -> None:
        with self._lock:
            st = self.agents[agent_id]
            st.progress = max(0, min(99, progress))
            st.current_task = message
            for item in self.activity_timeline:
                if item["agent_id"] == agent_id and item["status"] == "running":
                    item["progress"] = st.progress
                    item["details"] = message
                    break
        self._append_log(agent_id, "INFO", message)
        self.event_bus.publish("agent.progress", {"agent_id": agent_id, "progress": progress, "message": message})

    def _stage_complete(self, agent_id: str, start_mono: float, output_summary: Any = None, details: str = "Completed") -> None:
        dur_ms = int((time.monotonic() - start_mono) * 1000)
        now = utc_now_iso()
        with self._lock:
            st = self.agents[agent_id]
            st.status = "completed"
            st.progress = 100
            st.completed_at = now
            st.duration_ms = dur_ms
            st.current_task = details
            st.output_summary = output_summary
            st.executions_count += 1
            self._total_agent_executions += 1
            for item in self.activity_timeline:
                if item["agent_id"] == agent_id and item["status"] == "running":
                    item["status"] = "completed"
                    item["progress"] = 100
                    item["duration_ms"] = dur_ms
                    item["details"] = details
                    break
        self._append_log(agent_id, "INFO", details, {"duration_ms": dur_ms})
        self.event_bus.publish(
            "agent.completed",
            {
                "agent_id": agent_id,
                "name": self.agents[agent_id].name,
                "duration_ms": dur_ms,
                "progress": 100,
                "details": details,
                "output_summary": output_summary,
            },
        )

    def _stage_fail(self, agent_id: str, start_mono: float, error_msg: str) -> None:
        dur_ms = int((time.monotonic() - start_mono) * 1000)
        now = utc_now_iso()
        with self._lock:
            st = self.agents[agent_id]
            st.status = "failed"
            st.completed_at = now
            st.duration_ms = dur_ms
            st.current_task = f"Failed: {error_msg[:120]}"
            st.errors.append(error_msg)
            for item in self.activity_timeline:
                if item["agent_id"] == agent_id and item["status"] == "running":
                    item["status"] = "failed"
                    item["duration_ms"] = dur_ms
                    item["details"] = error_msg[:160]
                    break
        self._append_log(agent_id, "ERROR", error_msg)
        self.event_bus.publish("agent.failed", {"agent_id": agent_id, "error": error_msg, "duration_ms": dur_ms})

    def _reset_agents_queued(self, include_optimizer: bool = True) -> None:
        with self._lock:
            for aid, st in self.agents.items():
                if aid == "optimizer" and not include_optimizer:
                    st.status = "idle"
                    st.progress = 0
                    st.current_task = "Skipped (frozen during evaluation)"
                else:
                    st.status = "queued"
                    st.progress = 0
                    st.current_task = "Queued"

    def is_running(self) -> bool:
        with self._lock:
            return self.workflow_state["status"] == "running"

    def request_stop(self) -> dict[str, Any]:
        if not self.is_running():
            return {"accepted": False, "message": "No workflow is currently running"}
        self._stop_event.set()
        with self._lock:
            self.workflow_state["message"] = "Stop requested — halting after current stage"
        self.event_bus.publish("workflow.stopping", {"message": "Stop requested by user"})
        return {"accepted": True, "message": "Stop signal sent"}

    def _check_stop(self) -> None:
        if self._stop_event.is_set():
            raise InterruptedError("Workflow stopped by user")

    def _resolve_provider(self, provider_override: Optional[str] = None):
        s = self.refresh_settings()
        choice = (provider_override or s.llm_provider).strip().lower()
        llm = build_llm_provider(
            provider_name=choice,
            gemini_api_key=s.gemini_api_key,
            gemini_model=s.gemini_model,
            groq_api_key=s.groq_api_key,
            groq_model=s.groq_model,
            temperature=s.llm_temperature,
            max_retries=s.llm_max_retries,
            timeout_seconds=s.llm_timeout_seconds,
        )
        model_label = (
            s.groq_model if llm.provider_name == "groq"
            else s.gemini_model if llm.provider_name == "gemini"
            else "deterministic-heuristic"
        )
        return llm, model_label

    def _fetch_articles(self, news_date: str, source_mode: str, max_articles: int = 40) -> list[NewsArticle]:
        if source_mode == "fixture":
            if not FIXTURE_DEFAULT.exists():
                raise RuntimeError("Offline fixture file not found at tests/fixtures/sample_news_8days.json")
            articles = load_fixture_articles(FIXTURE_DEFAULT, target_date=news_date)
            if not articles:
                raise RuntimeError(
                    f"No fixture articles exist for {news_date}. Available fixture dates include "
                    "2026-12-20..2026-12-24 and 2026-12-27, 2026-12-29, 2026-12-31."
                )
            return articles[:max_articles]

        fetcher = HistoricalNewsFetcher(
            cache_dir=self.settings.news_cache_dir,
            gdelt_base_url=self.settings.gdelt_base_url,
            timeout_seconds=self.settings.news_timeout_seconds,
            max_articles_per_date=max_articles,
        )
        articles = fetcher.fetch_for_date(news_date, use_cache=True)
        if not articles:
            raise RuntimeError(f"No live news articles returned for {news_date} from GDELT/RSS")
        return articles

    def run_single_puzzle_generation_sync(
        self,
        news_date: str,
        source_mode: str = "fixture",
        article_count: int = 40,
        llm_provider: Optional[str] = None,
        puzzle_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Synchronously generate a validated puzzle (emits real SSE events along the way)."""
        llm, model_label = self._resolve_provider(llm_provider)
        pid = puzzle_id or f"studio-{news_date}-{uuid.uuid4().hex[:6]}"
        config = self.config_manager.load_current()
        self._reset_agents_queued(include_optimizer=False)

        # 1) News Collector
        t0 = self._stage_start("news_collector", f"Fetching {source_mode} articles for {news_date}", {"news_date": news_date, "source_mode": source_mode})
        try:
            raw_articles = self._fetch_articles(news_date, source_mode, max_articles=article_count)
            self._stage_complete("news_collector", t0, {"article_count": len(raw_articles), "source_mode": source_mode}, f"Collected {len(raw_articles)} articles")
        except Exception as exc:
            self._stage_fail("news_collector", t0, str(exc))
            raise

        # 2) Article Extractor
        t0 = self._stage_start("article_extractor", "Extracting full article bodies", {"articles": len(raw_articles)})
        extractor = ArticleExtractor(timeout_seconds=min(12, self.settings.news_timeout_seconds))
        extracted = extractor.extract_batch(raw_articles, skip_network=(source_mode == "fixture"))
        self._stage_complete("article_extractor", t0, {"extracted": len(extracted)}, f"Extracted {len(extracted)} article bodies")

        # 3) News Classifier
        t0 = self._stage_start("news_classifier", "Classifying articles into 6 categories", {"articles": len(extracted)}, model_used=model_label)
        classifier = NewsClassifier()
        classified = classifier.classify_batch(extracted, llm_provider=(llm if llm.provider_name in {"gemini", "groq"} else None))
        topic_counts: dict[str, int] = {}
        for a in classified:
            topic_counts[a.detailed_topic.value] = topic_counts.get(a.detailed_topic.value, 0) + 1
        self._stage_complete("news_classifier", t0, {"topic_distribution": topic_counts}, f"Classified {len(classified)} articles")

        # 4) Answer Extractor
        t0 = self._stage_start("answer_extractor", "Extracting and ranking candidate answers", {"config_version": config.version})
        answer_ext = CandidateAnswerExtractor()
        candidates = answer_ext.extract_candidates(classified, config, max_candidates=90)
        self._stage_complete("answer_extractor", t0, {"candidate_count": len(candidates), "top_words": [c.answer for c in candidates[:10]]}, f"Ranked {len(candidates)} candidate answers")

        # 5) Crossword Creator selection
        creator = CrosswordCreatorAgent(
            llm_provider=llm,
            answer_extractor=answer_ext,
            max_candidate_grids=self.settings.crossword_max_candidate_grids,
            max_backtrack_steps=self.settings.crossword_max_backtrack_steps,
            crossword_timeout_seconds=self.settings.crossword_timeout_seconds,
        )
        t0 = self._stage_start("crossword_creator", "Selecting 8 balanced unique words", {"candidates": len(candidates)}, model_used=model_label)
        preferred = creator.select_eight_balanced(candidates, config)
        self._stage_complete("crossword_creator", t0, {"selected_words": [c.answer for c in preferred]}, "Selected 8 balanced words")

        # 6) Grid Generator
        from app.crossword.grid_generator import find_grid_with_pool_fallback
        t0 = self._stage_start("grid_generator", "Constructing connected 9x9 layout", {"words": [c.answer for c in preferred]})
        pref_words = [c.answer for c in preferred]
        backup_pool = [c.answer for c in candidates if c.answer not in set(pref_words)]
        eval_grid, chosen_words = find_grid_with_pool_fallback(
            pref_words,
            backup_pool,
            max_candidates=self.settings.crossword_max_candidate_grids,
            max_steps=self.settings.crossword_max_backtrack_steps,
            timeout_seconds=self.settings.crossword_timeout_seconds,
            seed=self.settings.random_seed,
        )
        self._stage_complete(
            "grid_generator",
            t0,
            {"quality_score": eval_grid.quality_score, "intersections": eval_grid.intersection_count, "words": chosen_words},
            f"Built 9x9 grid (score {eval_grid.quality_score:.3f}, {eval_grid.intersection_count} crossings)",
        )

        # 7) Clue Generator
        t0 = self._stage_start("clue_generator", "Generating and scoring grounded clues", {"words": chosen_words}, model_used=model_label)
        cand_map = {c.answer: c for c in candidates}
        word_entries = []
        from app.schemas.puzzle_schema import WordEntry
        clue_qualities = []
        for idx, placed in enumerate(eval_grid.placed_words, start=1):
            cand = cand_map[placed.answer]
            best_clue, _ = creator.optimize_clue(cand, config)
            clue_qualities.append(best_clue.total_score)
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
            self._stage_progress("clue_generator", int((idx / 8) * 90), f"Crafted clue {idx}/8 ({placed.id})")
        avg_clue_q = round(sum(clue_qualities) / max(1, len(clue_qualities)), 4)
        self._stage_complete("clue_generator", t0, {"avg_clue_quality": avg_clue_q}, f"Generated 8 clues (avg quality {avg_clue_q:.3f})")

        # 8) Player Agent (run simulation so export matches authoritative check_puzzle.py schema)
        t0 = self._stage_start("player_agent", "Simulating 3 isolated player personas", {"puzzle_id": pid}, model_used=model_label)
        play_mgr = PlayManager(PlayerAgent(llm_provider=llm))
        plays, p_results = play_mgr.simulate_all_personas(pid, news_date, word_entries, classified)
        puzzle_export = PuzzleExport(puzzle_id=pid, news_date=news_date, grid=eval_grid.grid, words=word_entries, plays=plays)
        self._stage_complete(
            "player_agent",
            t0,
            {k: {"solved": v.words_solved, "gave_up": v.gave_up} for k, v in p_results.items()},
            "Completed 3 persona simulations",
        )
        self.event_bus.publish("simulation.completed", {"puzzle_id": pid, "scores": {k: v.words_solved for k, v in p_results.items()}})

        # 9) Grid Validator
        t0 = self._stage_start("grid_validator", "Running internal + authoritative check_puzzle.py", {"puzzle_id": pid})
        internal_errs = validate_puzzle_export(puzzle_export)
        auth_errs = run_authoritative_check(puzzle_export.model_dump(mode="json"))
        all_errs = list(dict.fromkeys(internal_errs + auth_errs))
        if all_errs:
            self._stage_fail("grid_validator", t0, "; ".join(all_errs))
            raise ValueError(f"Puzzle validation failed: {all_errs}")

        out_path = self.settings.output_dir / f"{pid}.json"
        export_puzzle_json(puzzle_export, out_path, validate=True)
        self._stage_complete("grid_validator", t0, {"valid": True, "errors": []}, "Passed check_puzzle.py")
        self.event_bus.publish("puzzle.generated", {"puzzle_id": pid, "news_date": news_date, "grid_quality": eval_grid.quality_score})
        self.event_bus.publish("puzzle.validated", {"puzzle_id": pid, "valid": True, "errors": []})

        return {
            "puzzle": puzzle_export.model_dump(mode="json"),
            "validation": self._build_validation_breakdown(puzzle_export, all_errs),
            "grid_quality": eval_grid.quality_score,
            "intersections": eval_grid.intersection_count,
            "topic_distribution": topic_counts,
            "article_count": len(classified),
            "output_path": str(out_path),
            "source_mode": source_mode,
        }

    def start_background_workflow(
        self,
        mode: Literal["train", "evaluate", "single"],
        dates: list[str],
        rounds: int = 5,
        source_mode: str = "fixture",
        llm_provider: Optional[str] = None,
    ) -> dict[str, Any]:
        if self.is_running():
            raise RuntimeError("A workflow is already running. Stop it or wait for completion.")

        self._stop_event.clear()
        wf_id = f"wf-{uuid.uuid4().hex[:8]}"
        llm, model_label = self._resolve_provider(llm_provider)

        with self._lock:
            self.workflow_state.update(
                {
                    "workflow_id": wf_id,
                    "mode": mode,
                    "status": "running",
                    "started_at": utc_now_iso(),
                    "completed_at": None,
                    "current_stage": None,
                    "current_round": 0,
                    "total_rounds": rounds if mode == "train" else len(dates),
                    "message": f"Starting {mode} workflow ({source_mode})",
                    "error": None,
                    "source_mode": source_mode,
                    "active_provider": llm.provider_name,
                    "active_model": model_label,
                }
            )
        self._reset_agents_queued(include_optimizer=(mode == "train"))
        self.event_bus.publish("workflow.started", dict(self.workflow_state))

        def runner() -> None:
            try:
                if mode == "single":
                    self.run_single_puzzle_generation_sync(
                        news_date=dates[0],
                        source_mode=source_mode,
                        llm_provider=llm.provider_name,
                    )
                elif mode == "train":
                    self._execute_training_loop(dates=dates[:rounds], rounds=rounds, source_mode=source_mode, llm=llm, model_label=model_label)
                else:
                    self._execute_evaluation_loop(dates=dates, source_mode=source_mode, llm=llm, model_label=model_label)

                with self._lock:
                    self.workflow_state["status"] = "completed"
                    self.workflow_state["completed_at"] = utc_now_iso()
                    self.workflow_state["message"] = f"{mode.capitalize()} workflow completed"
                self.event_bus.publish("workflow.completed", dict(self.workflow_state))
            except InterruptedError as exc:
                with self._lock:
                    self.workflow_state["status"] = "stopped"
                    self.workflow_state["completed_at"] = utc_now_iso()
                    self.workflow_state["message"] = str(exc)
                self.event_bus.publish("workflow.stopped", dict(self.workflow_state))
            except Exception as exc:
                logger.exception("Workflow %s failed", wf_id)
                with self._lock:
                    self.workflow_state["status"] = "failed"
                    self.workflow_state["completed_at"] = utc_now_iso()
                    self.workflow_state["error"] = str(exc)
                    self.workflow_state["message"] = f"Failed: {exc}"
                self.event_bus.publish("workflow.failed", dict(self.workflow_state))

        self._worker = threading.Thread(target=runner, daemon=True, name=f"workflow-{wf_id}")
        self._worker.start()
        return dict(self.workflow_state)

    def _run_instrumented_round(
        self,
        mode: Literal["train", "evaluate"],
        round_number: int,
        puzzle_id: str,
        news_date: str,
        config,
        seed: int,
        source_mode: str,
        llm,
        model_label: str,
    ):
        from app.crossword.grid_generator import find_grid_with_pool_fallback
        from app.schemas.puzzle_schema import WordEntry

        self._check_stop()
        with self._lock:
            self.workflow_state["current_round"] = round_number

        # 1) Fetch
        t0 = self._stage_start("news_collector", f"Round {round_number}: fetching {source_mode} news for {news_date}", {"news_date": news_date, "source_mode": source_mode})
        raw_articles = self._fetch_articles(news_date, source_mode, max_articles=self.settings.news_max_articles_per_date)
        self._stage_complete("news_collector", t0, {"count": len(raw_articles)}, f"Fetched {len(raw_articles)} articles ({news_date})")
        self._check_stop()

        # 2) Extract
        t0 = self._stage_start("article_extractor", f"Extracting bodies ({len(raw_articles)} articles)")
        extracted = ArticleExtractor(timeout_seconds=min(12, self.settings.news_timeout_seconds)).extract_batch(
            raw_articles, skip_network=(source_mode == "fixture")
        )
        self._stage_complete("article_extractor", t0, {"count": len(extracted)}, f"Extracted {len(extracted)} articles")
        self._check_stop()

        # 3) Classify
        t0 = self._stage_start("news_classifier", "Classifying articles", model_used=model_label)
        classified = NewsClassifier().classify_batch(extracted, llm_provider=(llm if llm.provider_name in {"gemini", "groq"} else None))
        dist: dict[str, int] = {}
        for a in classified:
            dist[a.detailed_topic.value] = dist.get(a.detailed_topic.value, 0) + 1
        self._stage_complete("news_classifier", t0, {"topic_distribution": dist}, f"Classified {len(classified)} articles")
        self._check_stop()

        # 4) Answer Extractor
        t0 = self._stage_start("answer_extractor", "Ranking crossword candidate answers")
        answer_ext = CandidateAnswerExtractor()
        candidates = answer_ext.extract_candidates(classified, config, max_candidates=90)
        self._stage_complete("answer_extractor", t0, {"candidates": len(candidates)}, f"Extracted {len(candidates)} candidates")
        self._check_stop()

        # 5) Creator
        creator = CrosswordCreatorAgent(
            llm_provider=llm,
            answer_extractor=answer_ext,
            max_candidate_grids=self.settings.crossword_max_candidate_grids,
            max_backtrack_steps=self.settings.crossword_max_backtrack_steps,
            crossword_timeout_seconds=self.settings.crossword_timeout_seconds,
        )
        t0 = self._stage_start("crossword_creator", f"Selecting 8 balanced answers (cfg v{config.version})", model_used=model_label)
        preferred = creator.select_eight_balanced(candidates, config)
        self._stage_complete("crossword_creator", t0, {"words": [c.answer for c in preferred]}, "Selected 8 words")
        self._check_stop()

        # 6) Grid
        t0 = self._stage_start("grid_generator", "Running backtracking CSP search")
        pref_words = [c.answer for c in preferred]
        backup = [c.answer for c in candidates if c.answer not in set(pref_words)]
        ev_grid, chosen = find_grid_with_pool_fallback(
            pref_words,
            backup,
            max_candidates=self.settings.crossword_max_candidate_grids,
            max_steps=self.settings.crossword_max_backtrack_steps,
            timeout_seconds=self.settings.crossword_timeout_seconds,
            seed=seed,
        )
        self._stage_complete("grid_generator", t0, {"quality": ev_grid.quality_score, "intersections": ev_grid.intersection_count}, f"Grid quality {ev_grid.quality_score:.3f}")
        self._check_stop()

        # 7) Clues
        t0 = self._stage_start("clue_generator", "Generating & scoring clues", model_used=model_label)
        cmap = {c.answer: c for c in candidates}
        entries = []
        clue_qs, clue_ds = [], []
        for idx, pw in enumerate(ev_grid.placed_words, start=1):
            c = cmap[pw.answer]
            best, _ = creator.optimize_clue(c, config)
            clue_qs.append(best.total_score)
            clue_ds.append(best.difficulty)
            entries.append(
                WordEntry(
                    id=pw.id,
                    direction=pw.direction,
                    row=pw.row,
                    col=pw.col,
                    answer=pw.answer,
                    clue=best.text,
                    topic=c.canonical_topic,
                    source=c.source,
                )
            )
            self._stage_progress("clue_generator", int((idx / 8) * 90), f"Clue {idx}/8 ({pw.id})")
        avg_q = round(sum(clue_qs) / len(clue_qs), 4)
        avg_d = round(sum(clue_ds) / len(clue_ds), 4)
        self._stage_complete("clue_generator", t0, {"avg_clue_quality": avg_q, "avg_difficulty": avg_d}, "Generated 8 clues")
        self._check_stop()

        # 8) Player simulation
        self.event_bus.publish("simulation.started", {"puzzle_id": puzzle_id, "round": round_number})
        t0 = self._stage_start("player_agent", f"Simulating 3 personas on {puzzle_id}", model_used=model_label)
        plays, p_results = PlayManager(PlayerAgent(llm_provider=llm)).simulate_all_personas(
            puzzle_id, news_date, entries, classified
        )
        puzzle_export = PuzzleExport(puzzle_id=puzzle_id, news_date=news_date, grid=ev_grid.grid, words=entries, plays=plays)
        self._stage_complete(
            "player_agent",
            t0,
            {k: v.words_solved for k, v in p_results.items()},
            f"Scores: " + ", ".join(f"{k}={v.words_solved}/8" for k, v in p_results.items()),
        )
        self.event_bus.publish("simulation.completed", {"puzzle_id": puzzle_id, "scores": {k: v.words_solved for k, v in p_results.items()}})

        # 9) Validate
        t0 = self._stage_start("grid_validator", f"Validating {puzzle_id} via check_puzzle.py")
        errs = list(dict.fromkeys(validate_puzzle_export(puzzle_export) + run_authoritative_check(puzzle_export.model_dump(mode="json"))))
        if errs:
            self._stage_fail("grid_validator", t0, "; ".join(errs))
            raise ValueError(f"{puzzle_id} failed validation: {errs}")
        out_path = self.settings.output_dir / f"{puzzle_id}.json"
        export_puzzle_json(puzzle_export, out_path, validate=True)
        self._stage_complete("grid_validator", t0, {"valid": True}, "Passed check_puzzle.py")
        self.event_bus.publish("puzzle.generated", {"puzzle_id": puzzle_id, "news_date": news_date})
        self.event_bus.publish("puzzle.validated", {"puzzle_id": puzzle_id, "valid": True})

        # 10) Evaluate
        t0 = self._stage_start("performance_evaluator", f"Evaluating round {round_number}")
        report = PerformanceAnalyzer().analyze_round(
            round_number=round_number,
            puzzle_id=puzzle_id,
            news_date=news_date,
            config_version=config.version,
            persona_results=p_results,
            grid_quality_score=ev_grid.quality_score,
            intersection_count=ev_grid.intersection_count,
            avg_clue_quality=avg_q,
            avg_clue_difficulty=avg_d,
        )
        reports_dir = self.settings.output_dir / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        export_json_artifact(report, reports_dir / f"{puzzle_id}-report.json")
        self._stage_complete(
            "performance_evaluator",
            t0,
            {"combined_loss": report.combined_loss, "mean_solved": report.mean_words_solved},
            f"Loss {report.combined_loss:.3f} | Mean {report.mean_words_solved:.2f}/8",
        )

        updated_cfg = config
        opt_record = None
        if mode == "train":
            t0 = self._stage_start("optimizer", "Updating creator config parameters")
            proposed, rec = StrategyOptimizer().optimize(config, report)
            updated_cfg = self.config_manager.persist_updated(proposed, source_round=round_number, notes=rec.notes)
            opt_record = rec.model_copy(update={"new_config": updated_cfg})
            self.repository.save_optimization_record(opt_record)
            self.repository.save_training_round(report, puzzle_export)
            export_json_artifact(opt_record, reports_dir / f"{puzzle_id}-optimization.json")
            append_improvement_log_entry(
                report=report,
                record=opt_record,
                log_path=self.settings.log_dir / "improvement_log.json",
            )
            self._stage_complete(
                "optimizer",
                t0,
                {"new_version": updated_cfg.version, "changed": list(opt_record.parameters_changed.keys())},
                f"Persisted config v{updated_cfg.version}",
            )
            self.event_bus.publish(
                "optimizer.updated",
                {"round": round_number, "new_version": updated_cfg.version, "changes": opt_record.parameters_changed},
            )
            self.event_bus.publish(
                "training.round.completed",
                {"round": round_number, "puzzle_id": puzzle_id, "loss": report.combined_loss, "scores": {k: v.words_solved for k, v in report.persona_results.items()}},
            )
        else:
            self.repository.save_evaluation_run(report, puzzle_export, str(out_path))
            self.evaluations[puzzle_id] = {
                "evaluation_id": puzzle_id,
                "puzzle_id": puzzle_id,
                "news_date": news_date,
                "config_version": config.version,
                "combined_loss": report.combined_loss,
                "mean_words_solved": report.mean_words_solved,
                "all_in_target_band": report.all_in_target_band,
                "output_path": str(out_path),
                "report": report.model_dump(mode="json"),
                "status": "completed",
            }
            with self._lock:
                self.agents["optimizer"].status = "idle"
                self.agents["optimizer"].current_task = "Frozen (evaluation mode)"

        return puzzle_export, report, updated_cfg, opt_record

    def _execute_training_loop(self, dates: list[str], rounds: int, source_mode: str, llm, model_label: str) -> None:
        current_cfg = self.config_manager.load_current()
        summaries = []
        for idx, news_date in enumerate(dates[:rounds], start=1):
            _, report, current_cfg, opt_rec = self._run_instrumented_round(
                mode="train",
                round_number=idx,
                puzzle_id=f"train-{idx}",
                news_date=news_date,
                config=current_cfg,
                seed=self.settings.random_seed + idx * 17,
                source_mode=source_mode,
                llm=llm,
                model_label=model_label,
            )
            summaries.append(
                {
                    "round": idx,
                    "puzzle_id": report.puzzle_id,
                    "news_date": news_date,
                    "config_version_used": report.config_version,
                    "config_version_next": current_cfg.version,
                    "combined_loss": report.combined_loss,
                    "mean_words_solved": report.mean_words_solved,
                    "all_in_target_band": report.all_in_target_band,
                    "persona_scores": {k: v.words_solved for k, v in report.persona_results.items()},
                    "persona_gave_up": {k: v.gave_up for k, v in report.persona_results.items()},
                    "grid_quality_score": report.grid_quality_score,
                    "intersection_count": report.intersection_count,
                    "avg_clue_quality": report.avg_clue_quality,
                    "parameters_changed": opt_rec.parameters_changed if opt_rec else {},
                    "identified_problems": opt_rec.identified_problems if opt_rec else [],
                }
            )
        export_json_artifact(
            {
                "rounds_completed": len(summaries),
                "llm_provider": llm.provider_name,
                "data_source": source_mode,
                "initial_loss": summaries[0]["combined_loss"] if summaries else None,
                "final_loss": summaries[-1]["combined_loss"] if summaries else None,
                "loss_delta": round(summaries[-1]["combined_loss"] - summaries[0]["combined_loss"], 4) if len(summaries) >= 2 else 0.0,
                "rounds": summaries,
                "final_config": current_cfg.model_dump(mode="json"),
            },
            self.settings.output_dir / "reports" / "training-summary.json",
        )

    def _execute_evaluation_loop(self, dates: list[str], source_mode: str, llm, model_label: str) -> None:
        if len(dates) != 3:
            raise ValueError("Evaluation requires exactly 3 distinct unseen dates")
        trained = {r.news_date for r in self.repository.list_training_rounds()}
        overlap = trained & set(dates)
        if overlap:
            raise ValueError(f"Evaluation leakage blocked for training dates: {sorted(overlap)}")

        frozen_cfg = self.config_manager.load_current()
        summaries = []
        for idx, news_date in enumerate(dates, start=1):
            _, report, _, _ = self._run_instrumented_round(
                mode="evaluate",
                round_number=idx,
                puzzle_id=f"final-{idx}",
                news_date=news_date,
                config=frozen_cfg,
                seed=self.settings.random_seed + 1000 + idx * 31,
                source_mode=source_mode,
                llm=llm,
                model_label=model_label,
            )
            summaries.append(
                {
                    "puzzle_id": report.puzzle_id,
                    "news_date": news_date,
                    "output_path": str(self.settings.output_dir / f"{report.puzzle_id}.json"),
                    "frozen_config_version": frozen_cfg.version,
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
                "llm_provider": llm.provider_name,
                "data_source": source_mode,
                "frozen_config": frozen_cfg.model_dump(mode="json"),
                "evaluations": summaries,
            },
            self.settings.output_dir / "reports" / "evaluation-summary.json",
        )

    def _build_validation_breakdown(self, puzzle: PuzzleExport, errors: list[str]) -> dict[str, Any]:
        err_text = " | ".join(errors).lower()
        return {
            "passed": len(errors) == 0,
            "errors": errors,
            "checks": [
                {"name": "Grid dimensions (9x9)", "passed": len(puzzle.grid) == 9 and all(len(r) == 9 for r in puzzle.grid)},
                {"name": "Exactly 8 unique words", "passed": len(puzzle.words) == 8 and len({w.answer for w in puzzle.words}) == 8},
                {"name": "Minimum answer length (≥3)", "passed": all(len(w.answer) >= 3 for w in puzzle.words)},
                {"name": "Connected word graph", "passed": "not all connected" not in err_text},
                {"name": "Valid intersections", "passed": "conflict" not in err_text},
                {"name": "Correct word numbering", "passed": "grid has" not in err_text},
                {"name": "No clue answer leakage", "passed": "contains the answer" not in err_text},
                {"name": "JSON schema & check_puzzle.py", "passed": len(errors) == 0},
            ],
        }

    def list_all_puzzles(self) -> list[dict[str, Any]]:
        """Aggregate all real puzzles stored on disk (`outputs/*.json`) and SQLite."""
        seen: dict[str, dict[str, Any]] = {}
        out_dir = self.settings.output_dir
        if out_dir.exists():
            for path in sorted(out_dir.glob("*.json")):
                try:
                    raw = json.loads(path.read_text(encoding="utf-8"))
                    if "grid" not in raw or "words" not in raw:
                        continue
                    pid = raw["puzzle_id"]
                    errs = run_authoritative_check(raw)
                    scores = {p["persona"]: p["words_solved"] for p in raw.get("plays", [])}
                    mean_s = round(sum(scores.values()) / max(1, len(scores)), 2) if scores else 0.0
                    kind = "evaluation" if pid.startswith("final-") else ("training" if pid.startswith("train-") else "studio")
                    seen[pid] = {
                        "puzzle_id": pid,
                        "news_date": raw["news_date"],
                        "kind": kind,
                        "word_count": len(raw["words"]),
                        "persona_scores": scores,
                        "mean_words_solved": mean_s,
                        "valid": len(errs) == 0,
                        "file_path": str(path),
                        "source_domains": list({w["source"]["url"].split("/")[2] for w in raw["words"] if "://" in w["source"]["url"]}),
                    }
                except Exception:
                    continue

        def sort_key(item: dict[str, Any]) -> tuple[int, str]:
            rank = {"evaluation": 0, "training": 1, "studio": 2}.get(item["kind"], 3)
            return (rank, item["puzzle_id"])

        return sorted(seen.values(), key=sort_key)

    def get_puzzle_detail(self, puzzle_id: str, include_solution: bool = True) -> dict[str, Any]:
        path = self.settings.output_dir / f"{puzzle_id}.json"
        if not path.exists():
            raise FileNotFoundError(f"Puzzle '{puzzle_id}' not found")
        raw = json.loads(path.read_text(encoding="utf-8"))
        puzzle = PuzzleExport.model_validate(raw)
        errs = run_authoritative_check(raw)
        report_path = self.settings.output_dir / "reports" / f"{puzzle_id}-report.json"
        report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else None

        if include_solution:
            return {
                "puzzle": raw,
                "validation": self._build_validation_breakdown(puzzle, errs),
                "report": report,
                "solution_included": True,
            }

        # Player-safe view: strip answers & grid letters!
        safe_grid = ["".join("#" if ch == "#" else " " for ch in row) for row in raw["grid"]]
        safe_words = [
            {
                "id": w["id"],
                "direction": w["direction"],
                "row": w["row"],
                "col": w["col"],
                "length": len(w["answer"]),
                "clue": w["clue"],
                "topic": w["topic"],
            }
            for w in raw["words"]
        ]
        return {
            "puzzle": {
                "puzzle_id": raw["puzzle_id"],
                "news_date": raw["news_date"],
                "grid": safe_grid,
                "words": safe_words,
                "plays": [],
            },
            "validation": self._build_validation_breakdown(puzzle, errs),
            "report": None,
            "solution_included": False,
        }

    def list_news_articles(
        self,
        topic: Optional[str] = None,
        news_date: Optional[str] = None,
        source_mode: str = "all",
    ) -> dict[str, Any]:
        articles: list[dict[str, Any]] = []
        # 1) Real cached GDELT/RSS articles.
        if source_mode in {"all", "live"} and self.settings.news_cache_dir.exists():
            for cache_file in sorted(self.settings.news_cache_dir.glob("*.json")):
                try:
                    raw = json.loads(cache_file.read_text(encoding="utf-8"))
                    for item in raw:
                        item["data_origin"] = "live_cache"
                        articles.append(item)
                except Exception:
                    continue

        # 2) Transparently tagged offline fixture articles when requested or when no live cache exists.
        if (source_mode in {"all", "fixture"}) and FIXTURE_DEFAULT.exists():
            try:
                raw_fix = json.loads(FIXTURE_DEFAULT.read_text(encoding="utf-8"))
                for d, day_items in raw_fix.items():
                    for item in day_items:
                        entry = dict(item)
                        entry["data_origin"] = "offline_fixture"
                        articles.append(entry)
            except Exception:
                pass

        if topic and topic.lower() != "all":
            tlow = topic.lower()
            articles = [
                a for a in articles
                if a.get("detailed_topic", "").lower() == tlow or a.get("canonical_topic", "").lower() == tlow
            ]
        if news_date and news_date.lower() != "all":
            articles = [a for a in articles if a.get("published_date") == news_date]

        live_count = sum(1 for a in articles if a.get("data_origin") == "live_cache")
        fixture_count = sum(1 for a in articles if a.get("data_origin") == "offline_fixture")
        return {
            "articles": articles,
            "total": len(articles),
            "live_cached_count": live_count,
            "offline_fixture_count": fixture_count,
            "available_dates": sorted({a.get("published_date", "") for a in articles if a.get("published_date")}),
        }

    def update_env_settings(self, updates: dict[str, Any]) -> dict[str, Any]:
        env_path = PROJECT_ROOT / ".env"
        existing: dict[str, str] = {}
        lines: list[str] = []
        if env_path.exists():
            lines = env_path.read_text(encoding="utf-8").splitlines()
            for line in lines:
                stripped = line.strip()
                if stripped and not stripped.startswith("#") and "=" in stripped:
                    k, v = stripped.split("=", 1)
                    existing[k.strip()] = v.strip()

        allowed_map = {
            "llm_provider": "LLM_PROVIDER",
            "groq_model": "GROQ_MODEL",
            "gemini_model": "GEMINI_MODEL",
            "log_level": "LOG_LEVEL",
            "groq_api_key": "GROQ_API_KEY",
            "gemini_api_key": "GEMINI_API_KEY",
            "news_max_articles_per_date": "NEWS_MAX_ARTICLES_PER_DATE",
        }
        for field_key, env_key in allowed_map.items():
            val = updates.get(field_key)
            if val is None or str(val).strip() == "":
                continue
            # Never overwrite an existing key with masked placeholder.
            if env_key.endswith("_API_KEY") and ("•" in str(val) or "***" in str(val)):
                continue
            existing[env_key] = str(val).strip()
            os.environ[env_key] = str(val).strip()

        new_lines = [f"{k}={v}" for k, v in existing.items()]
        env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        s = self.refresh_settings()
        return self.public_settings(s)

    def public_settings(self, s: Optional[AppSettings] = None) -> dict[str, Any]:
        cur = s or self.refresh_settings()
        return {
            "llm_provider": cur.llm_provider,
            "active_model": self._active_model_name(cur),
            "groq_configured": cur.has_groq_key,
            "groq_model": cur.groq_model,
            "gemini_configured": cur.has_gemini_key,
            "gemini_model": cur.gemini_model,
            "available_groq_models": [
                "openai/gpt-oss-120b",
                "openai/gpt-oss-20b",
                "qwen/qwen3.8-27b",
            ],
            "available_gemini_models": [
                "gemini-2.5-flash",
                "gemini-2.5-pro",
            ],
            "news_provider": "GDELT Doc API 2.0 + Google News RSS",
            "news_max_articles_per_date": cur.news_max_articles_per_date,
            "gdelt_base_url": cur.gdelt_base_url,
            "log_level": cur.log_level,
            "training_dates": cur.training_dates,
            "evaluation_dates": cur.evaluation_dates,
            "fixture_available": FIXTURE_DEFAULT.exists(),
        }
