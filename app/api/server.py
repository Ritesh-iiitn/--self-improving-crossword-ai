from __future__ import annotations

import json
import uuid
from typing import Any, Literal, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.agents.player_agent import PlayerAgent
from app.api.runtime import DashboardRuntime
from app.news.news_fetcher import load_fixture_articles
from app.players.play_manager import PlayManager
from app.schemas.puzzle_schema import WordEntry

app = FastAPI(
    title="Crossword AI Management API",
    description="FastAPI + SSE backend exposing NewsCrossword AI agents, training, analytics, and evaluation.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

runtime = DashboardRuntime()


class WorkflowStartRequest(BaseModel):
    mode: Literal["train", "evaluate", "single"] = "train"
    rounds: int = Field(default=5, ge=1, le=5)
    dates: list[str] = Field(default_factory=list)
    source_mode: Literal["live", "fixture"] = "fixture"
    llm_provider: Optional[Literal["groq", "gemini", "heuristic"]] = None


class GeneratePuzzleRequest(BaseModel):
    news_date: str
    source_mode: Literal["live", "fixture"] = "fixture"
    article_count: int = Field(default=40, ge=8, le=120)
    llm_provider: Optional[Literal["groq", "gemini", "heuristic"]] = None


class SimulationStartRequest(BaseModel):
    puzzle_id: str
    source_mode: Literal["live", "fixture"] = "fixture"
    llm_provider: Optional[Literal["groq", "gemini", "heuristic"]] = None


class EvaluationStartRequest(BaseModel):
    dates: list[str] = Field(..., min_length=3, max_length=3)
    source_mode: Literal["live", "fixture"] = "fixture"
    llm_provider: Optional[Literal["groq", "gemini", "heuristic"]] = None


class SettingsUpdateRequest(BaseModel):
    llm_provider: Optional[Literal["groq", "gemini", "heuristic"]] = None
    groq_model: Optional[str] = None
    gemini_model: Optional[str] = None
    groq_api_key: Optional[str] = None
    gemini_api_key: Optional[str] = None
    news_max_articles_per_date: Optional[int] = Field(default=None, ge=10, le=150)
    log_level: Optional[Literal["DEBUG", "INFO", "WARNING", "ERROR"]] = None


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    s = runtime.refresh_settings()
    return {
        "status": "ok",
        "backend": "fastapi",
        "llm_provider": s.llm_provider,
        "active_model": runtime._active_model_name(s),
        "workflow_status": runtime.workflow_state["status"],
    }


@app.get("/api/events")
async def stream_events() -> StreamingResponse:
    return StreamingResponse(
        runtime.event_bus.subscribe(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/dashboard")
def get_dashboard() -> dict[str, Any]:
    rounds = runtime.repository.list_training_rounds()
    puzzles = runtime.list_all_puzzles()
    current_cfg = runtime.config_manager.load_current()
    s = runtime.refresh_settings()

    solved_values: list[int] = []
    success_rates: list[float] = []
    for r in rounds:
        for res in r.persona_results.values():
            solved_values.append(res.words_solved)
            success_rates.append(res.success_rate)

    if not solved_values and puzzles:
        for p in puzzles:
            for val in p["persona_scores"].values():
                solved_values.append(int(val))
                success_rates.append(int(val) / 8.0)

    avg_solved = round(sum(solved_values) / len(solved_values), 2) if solved_values else 0.0
    avg_rate = round((sum(success_rates) / len(success_rates)) * 100, 1) if success_rates else 0.0

    # Use training-summary.json as supplemental source of truth when SQLite was freshly reset.
    summary_path = s.output_dir / "reports" / "training-summary.json"
    summary_data = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else None
    total_rounds = len(rounds) if rounds else (summary_data.get("rounds_completed", 0) if summary_data else 0)
    effective_cfg = (
        summary_data["final_config"]
        if (not rounds and summary_data and summary_data.get("final_config"))
        else current_cfg.model_dump(mode="json")
    )
    effective_executions = (
        runtime._total_agent_executions
        if runtime._total_agent_executions > 0
        else (len(puzzles) * len(runtime.agents))
    )

    return {
        "kpis": {
            "total_training_rounds": total_rounds,
            "puzzles_generated": len(puzzles),
            "avg_words_solved": avg_solved,
            "avg_success_rate_pct": avg_rate,
            "current_config_version": effective_cfg.get("version", current_cfg.version),
            "llm_provider": s.llm_provider,
            "active_model": runtime._active_model_name(s),
            "total_agent_executions": effective_executions,
        },
        "workflow": dict(runtime.workflow_state),
        "current_config": effective_cfg,
        "timeline": runtime.activity_timeline[:20],
        "recent_events": runtime.event_bus.recent_events(25),
    }


@app.get("/api/agents")
def list_agents() -> dict[str, Any]:
    return {
        "agents": [a.to_dict(include_logs=False) for a in runtime.agents.values()],
        "workflow": dict(runtime.workflow_state),
    }


@app.get("/api/agents/{agent_id}")
def get_agent(agent_id: str) -> dict[str, Any]:
    if agent_id not in runtime.agents:
        raise HTTPException(status_code=404, detail=f"Unknown agent_id: {agent_id}")
    return runtime.agents[agent_id].to_dict(include_logs=True)


@app.get("/api/agents/{agent_id}/logs")
def get_agent_logs(agent_id: str) -> dict[str, Any]:
    if agent_id not in runtime.agents:
        raise HTTPException(status_code=404, detail=f"Unknown agent_id: {agent_id}")
    return {"agent_id": agent_id, "logs": runtime.agents[agent_id].logs[-150:]}


@app.get("/api/workflow/status")
def get_workflow_status() -> dict[str, Any]:
    return {
        "workflow": dict(runtime.workflow_state),
        "agents": [a.to_dict(include_logs=False) for a in runtime.agents.values()],
    }


@app.post("/api/workflow/start")
def start_workflow(req: WorkflowStartRequest) -> dict[str, Any]:
    s = runtime.refresh_settings()
    dates = req.dates
    if not dates:
        dates = s.training_dates[: req.rounds] if req.mode == "train" else (s.evaluation_dates[:3] if req.mode == "evaluate" else [s.training_dates[0]])
    try:
        return runtime.start_background_workflow(
            mode=req.mode,
            dates=dates,
            rounds=req.rounds,
            source_mode=req.source_mode,
            llm_provider=req.llm_provider,
        )
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/workflow/stop")
def stop_workflow() -> dict[str, Any]:
    return runtime.request_stop()


@app.get("/api/puzzles")
def list_puzzles() -> dict[str, Any]:
    return {"puzzles": runtime.list_all_puzzles()}


@app.post("/api/puzzles/generate")
def generate_puzzle(req: GeneratePuzzleRequest) -> dict[str, Any]:
    try:
        return runtime.run_single_puzzle_generation_sync(
            news_date=req.news_date,
            source_mode=req.source_mode,
            article_count=req.article_count,
            llm_provider=req.llm_provider,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/puzzles/{puzzle_id}")
def get_puzzle(puzzle_id: str, include_solution: bool = Query(default=True)) -> dict[str, Any]:
    try:
        return runtime.get_puzzle_detail(puzzle_id, include_solution=include_solution)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.get("/api/puzzles/{puzzle_id}/download")
def download_puzzle(puzzle_id: str) -> FileResponse:
    path = runtime.settings.output_dir / f"{puzzle_id}.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Puzzle '{puzzle_id}' not found")
    return FileResponse(path, media_type="application/json", filename=f"{puzzle_id}.json")


@app.get("/api/simulations")
def list_simulations() -> dict[str, Any]:
    items = list(runtime.simulations.values())
    # Also surface recorded plays from existing puzzle JSONs.
    for p in runtime.list_all_puzzles():
        sim_id = p["puzzle_id"]
        if sim_id in runtime.simulations:
            continue
        items.append(
            {
                "simulation_id": sim_id,
                "puzzle_id": p["puzzle_id"],
                "news_date": p["news_date"],
                "persona_scores": p["persona_scores"],
                "status": "completed",
            }
        )
    return {"simulations": items}


@app.post("/api/simulation/start")
def start_simulation(req: SimulationStartRequest) -> dict[str, Any]:
    try:
        detail = runtime.get_puzzle_detail(req.puzzle_id, include_solution=True)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    raw = detail["puzzle"]
    news_date = raw["news_date"]
    llm, model_label = runtime._resolve_provider(req.llm_provider)

    try:
        articles = runtime._fetch_articles(news_date, req.source_mode, max_articles=40)
    except Exception as exc:
        # Fallback cleanly to fixture articles if explicitly same date exists.
        if req.source_mode == "fixture":
            raise HTTPException(status_code=400, detail=str(exc))
        articles = load_fixture_articles(runtime.settings.output_dir.parent / "tests" / "fixtures" / "sample_news_8days.json", target_date=news_date)
        if not articles:
            raise HTTPException(status_code=400, detail=str(exc))

    entries = [WordEntry.model_validate(w) for w in raw["words"]]
    runtime.event_bus.publish("simulation.started", {"puzzle_id": req.puzzle_id, "model": model_label})
    plays, results = PlayManager(PlayerAgent(llm_provider=llm)).simulate_all_personas(
        req.puzzle_id, news_date, entries, articles
    )
    sim_id = f"sim-{req.puzzle_id}-{uuid.uuid4().hex[:6]}"
    payload = {
        "simulation_id": sim_id,
        "puzzle_id": req.puzzle_id,
        "news_date": news_date,
        "model_used": model_label,
        "source_mode": req.source_mode,
        "status": "completed",
        "personas": {k: v.model_dump(mode="json") for k, v in results.items()},
        "plays": [p.model_dump(mode="json") for p in plays],
    }
    runtime.simulations[sim_id] = payload
    runtime.event_bus.publish("simulation.completed", {"simulation_id": sim_id, "puzzle_id": req.puzzle_id})
    return payload


@app.get("/api/simulation/{simulation_id}")
def get_simulation(simulation_id: str) -> dict[str, Any]:
    if simulation_id in runtime.simulations:
        return runtime.simulations[simulation_id]
    # Build detailed chronological playback from saved puzzle JSON (strictly no leaked answers before each attempt!).
    try:
        detail = runtime.get_puzzle_detail(simulation_id, include_solution=True)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    raw = detail["puzzle"]
    word_map = {w["id"]: w for w in raw["words"]}
    limits = {"sports_fan": 3, "entertainment_fan": 4, "current_affairs_fan": 6}
    personas_out: dict[str, Any] = {}
    for play in raw.get("plays", []):
        who = play["persona"]
        streak = 0
        max_streak = 0
        correct_count = 0
        incorrect_count = 0
        attempts = []
        for att in play.get("attempts", []):
            w = word_map.get(att["word"], {})
            is_ok = bool(att["guess"]) and att["guess"] == w.get("answer")
            if is_ok:
                correct_count += 1
                streak = 0
            else:
                incorrect_count += 1
                streak += 1
                max_streak = max(max_streak, streak)
            attempts.append(
                {
                    "word_id": att["word"],
                    "guess": att["guess"],
                    "correct": is_ok,
                    "consecutive_misses_after": streak,
                    "topic": w.get("topic", "other"),
                    "clue": w.get("clue", ""),
                    "word_length": len(w.get("answer", "")),
                }
            )
        personas_out[who] = {
            "persona": who,
            "miss_limit": limits.get(who, 3),
            "words_solved": play["words_solved"],
            "incorrect_attempts": incorrect_count,
            "total_attempts": len(attempts),
            "max_consecutive_misses": max_streak,
            "final_consecutive_misses": streak,
            "gave_up": play["gave_up"],
            "success_rate": round(play["words_solved"] / 8.0, 4),
            "attempts": attempts,
        }
    return {
        "simulation_id": simulation_id,
        "puzzle_id": raw["puzzle_id"],
        "news_date": raw["news_date"],
        "status": "completed",
        "personas": personas_out,
    }


@app.get("/api/training/rounds")
def get_training_rounds() -> dict[str, Any]:
    summary_path = runtime.settings.output_dir / "reports" / "training-summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else None
    db_rounds = [r.model_dump(mode="json") for r in runtime.repository.list_training_rounds()]
    current_cfg = runtime.config_manager.load_current().model_dump(mode="json")
    return {
        "summary": summary,
        "rounds": db_rounds,
        "current_config": current_cfg,
        "target_band": [5, 6],
    }


@app.get("/api/optimization/history")
def get_optimization_history() -> dict[str, Any]:
    records = [r.model_dump(mode="json") for r in runtime.repository.list_optimization_history()]
    if not records:
        reports_dir = runtime.settings.output_dir / "reports"
        if reports_dir.exists():
            for path in sorted(reports_dir.glob("train-*-optimization.json")):
                records.append(json.loads(path.read_text(encoding="utf-8")))
    return {
        "history": records,
        "current_config": runtime.config_manager.load_current().model_dump(mode="json"),
        "config_versions": [c.model_dump(mode="json") for c in runtime.repository.list_config_versions()],
    }


@app.get("/api/analytics")
def get_analytics(
    round_num: Optional[int] = Query(default=None, alias="round"),
    persona: Optional[str] = Query(default=None),
    news_date: Optional[str] = Query(default=None),
    topic: Optional[str] = Query(default=None),
) -> dict[str, Any]:
    summary_path = runtime.settings.output_dir / "reports" / "training-summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {"rounds": []}
    rounds_list = summary.get("rounds", [])
    if round_num is not None:
        rounds_list = [r for r in rounds_list if r.get("round") == round_num]
    if news_date and news_date != "all":
        rounds_list = [r for r in rounds_list if r.get("news_date") == news_date]

    eval_summary_path = runtime.settings.output_dir / "reports" / "evaluation-summary.json"
    eval_summary = json.loads(eval_summary_path.read_text(encoding="utf-8")) if eval_summary_path.exists() else {"evaluations": []}

    by_round = []
    for r in rounds_list:
        ps = r.get("persona_scores", {})
        by_round.append(
            {
                "label": f"R{r['round']}",
                "round": r["round"],
                "news_date": r["news_date"],
                "avg_solved": r.get("mean_words_solved", 0),
                "loss": r.get("combined_loss", 0),
                "sports_fan": ps.get("sports_fan", 0),
                "entertainment_fan": ps.get("entertainment_fan", 0),
                "current_affairs_fan": ps.get("current_affairs_fan", 0),
                "grid_quality": r.get("grid_quality_score", 0),
                "avg_clue_quality": r.get("avg_clue_quality", 0),
            }
        )

    # Aggregate correct vs incorrect & topic performance from actual puzzle JSONs.
    persona_totals: dict[str, dict[str, int]] = {
        "sports_fan": {"correct": 0, "incorrect": 0, "solved": 0, "puzzles": 0},
        "entertainment_fan": {"correct": 0, "incorrect": 0, "solved": 0, "puzzles": 0},
        "current_affairs_fan": {"correct": 0, "incorrect": 0, "solved": 0, "puzzles": 0},
    }
    topic_totals: dict[str, dict[str, int]] = {}
    clue_diff_bins = {"Easy (<0.4)": 0, "Medium (0.4-0.7)": 0, "Hard (>0.7)": 0}
    valid_count = 0
    total_puzzles = 0

    for p_info in runtime.list_all_puzzles():
        if news_date and news_date != "all" and p_info["news_date"] != news_date:
            continue
        total_puzzles += 1
        if p_info["valid"]:
            valid_count += 1
        sim = get_simulation(p_info["puzzle_id"])
        for pname, pdata in sim["personas"].items():
            if persona and persona != "all" and pname != persona:
                continue
            persona_totals[pname]["puzzles"] += 1
            persona_totals[pname]["solved"] += pdata["words_solved"]
            for att in pdata["attempts"]:
                tkey = att.get("topic", "other")
                if topic and topic != "all" and tkey != topic:
                    continue
                topic_totals.setdefault(tkey, {"correct": 0, "incorrect": 0})
                if att["correct"]:
                    persona_totals[pname]["correct"] += 1
                    topic_totals[tkey]["correct"] += 1
                else:
                    persona_totals[pname]["incorrect"] += 1
                    topic_totals[tkey]["incorrect"] += 1

        rep_path = runtime.settings.output_dir / "reports" / f"{p_info['puzzle_id']}-report.json"
        if rep_path.exists():
            rep = json.loads(rep_path.read_text(encoding="utf-8"))
            d = rep.get("clue_difficulty_summary", {}).get("avg_target_clue_difficulty", 0.5)
            if d < 0.4:
                clue_diff_bins["Easy (<0.4)"] += 1
            elif d <= 0.7:
                clue_diff_bins["Medium (0.4-0.7)"] += 1
            else:
                clue_diff_bins["Hard (>0.7)"] += 1

    persona_bars = [
        {
            "persona": k.replace("_fan", "").replace("_", " ").title(),
            "key": k,
            "avg_solved": round(v["solved"] / max(1, v["puzzles"]), 2),
            "correct": v["correct"],
            "incorrect": v["incorrect"],
        }
        for k, v in persona_totals.items()
        if not persona or persona == "all" or k == persona
    ]
    topic_bars = [
        {
            "topic": k.replace("_", " ").title(),
            "key": k,
            "correct": v["correct"],
            "incorrect": v["incorrect"],
            "accuracy_pct": round((v["correct"] / max(1, v["correct"] + v["incorrect"])) * 100, 1),
        }
        for k, v in topic_totals.items()
    ]
    diff_chart = [{"bucket": k, "count": v} for k, v in clue_diff_bins.items()]

    return {
        "by_round": by_round,
        "evaluations": eval_summary.get("evaluations", []),
        "persona_performance": persona_bars,
        "topic_performance": topic_bars,
        "clue_difficulty_distribution": diff_chart,
        "validation_success_rate_pct": round((valid_count / max(1, total_puzzles)) * 100, 1),
        "total_puzzles": total_puzzles,
        "initial_loss": summary.get("initial_loss"),
        "final_loss": summary.get("final_loss"),
        "available_dates": sorted({p["news_date"] for p in runtime.list_all_puzzles()}),
    }


@app.post("/api/evaluation/start")
def start_evaluation(req: EvaluationStartRequest) -> dict[str, Any]:
    try:
        return runtime.start_background_workflow(
            mode="evaluate",
            dates=req.dates,
            rounds=3,
            source_mode=req.source_mode,
            llm_provider=req.llm_provider,
        )
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/evaluations")
def list_evaluations() -> dict[str, Any]:
    eval_path = runtime.settings.output_dir / "reports" / "evaluation-summary.json"
    summary = json.loads(eval_path.read_text(encoding="utf-8")) if eval_path.exists() else None
    train_path = runtime.settings.output_dir / "reports" / "training-summary.json"
    train_summary = json.loads(train_path.read_text(encoding="utf-8")) if train_path.exists() else None
    items = []
    for p in runtime.list_all_puzzles():
        if p["kind"] == "evaluation":
            items.append(p)
    return {
        "summary": summary,
        "training_baseline": {
            "initial_loss": train_summary.get("initial_loss") if train_summary else None,
            "final_loss": train_summary.get("final_loss") if train_summary else None,
        },
        "evaluations": items,
        "frozen_config": runtime.config_manager.load_current().model_dump(mode="json"),
    }


@app.get("/api/evaluation/{evaluation_id}")
def get_evaluation(evaluation_id: str) -> dict[str, Any]:
    if evaluation_id in runtime.evaluations:
        return runtime.evaluations[evaluation_id]
    try:
        return runtime.get_puzzle_detail(evaluation_id, include_solution=True)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.get("/api/news")
def get_news(
    topic: Optional[str] = Query(default=None),
    news_date: Optional[str] = Query(default=None),
    source_mode: str = Query(default="all"),
) -> dict[str, Any]:
    return runtime.list_news_articles(topic=topic, news_date=news_date, source_mode=source_mode)


@app.get("/api/settings")
def get_settings_api() -> dict[str, Any]:
    return runtime.public_settings()


@app.put("/api/settings")
def update_settings_api(req: SettingsUpdateRequest) -> dict[str, Any]:
    return runtime.update_env_settings(req.model_dump(exclude_none=True))
