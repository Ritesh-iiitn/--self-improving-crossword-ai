from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.agents.llm_provider import build_llm_provider
from app.core.config import get_settings
from app.core.logging_config import setup_logging
from app.core.orchestrator import NewsCrosswordOrchestrator


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="NewsCrossword AI — Persona-Aware Self-Improving Multi-Agent Crossword Engine"
    )
    parser.add_argument(
        "--mode",
        choices=["train", "evaluate"],
        required=True,
        help="Run automatic training rounds or unseen-date final evaluation.",
    )
    parser.add_argument(
        "--rounds",
        type=int,
        default=5,
        help="Number of automatic training rounds (default: 5).",
    )
    parser.add_argument(
        "--dates",
        type=str,
        default="",
        help="Comma-separated ISO dates (YYYY-MM-DD). Defaults to env TRAINING_DATES / EVALUATION_DATES.",
    )
    parser.add_argument(
        "--llm",
        choices=["gemini", "groq", "heuristic"],
        default="",
        help="Override LLM provider ('gemini', 'groq', or offline 'heuristic').",
    )
    parser.add_argument(
        "--offline-fixture",
        type=str,
        default="",
        help="Optional path to a JSON fixture file for offline testing without live news requests.",
    )
    parser.add_argument(
        "--db-path",
        type=str,
        default="",
        help="Optional override path for SQLite database.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    settings = get_settings()
    logger = setup_logging(settings.log_dir, settings.log_level)

    provider_name = args.llm or settings.llm_provider
    llm = build_llm_provider(
        provider_name=provider_name,
        gemini_api_key=settings.gemini_api_key,
        gemini_model=settings.gemini_model,
        groq_api_key=settings.groq_api_key,
        groq_model=settings.groq_model,
        temperature=settings.llm_temperature,
        max_retries=settings.llm_max_retries,
        timeout_seconds=settings.llm_timeout_seconds,
    )
    db_path = Path(args.db_path) if args.db_path else settings.database_path
    orchestrator = NewsCrosswordOrchestrator(settings=settings, llm_provider=llm, db_path=db_path)

    explicit_dates = [d.strip() for d in args.dates.split(",") if d.strip()]
    fixture = args.offline_fixture or None

    if args.mode == "train":
        dates = explicit_dates or settings.training_dates
        summaries = orchestrator.run_training(dates=dates, rounds=args.rounds, fixture_path=fixture)
        print("\n=== TRAINING SUMMARY ===")
        for s in summaries:
            print(
                f"Round {s['round']} ({s['news_date']}) | cfg v{s['config_version_used']}->v{s['config_version_next']} "
                f"| loss={s['combined_loss']:.3f} | scores={s['persona_scores']} | in_band={s['all_in_target_band']}"
            )
        logger.info("Training complete. Summary written to outputs/reports/training-summary.json")
        return 0

    dates = explicit_dates or settings.evaluation_dates
    summaries = orchestrator.run_evaluation(dates=dates, fixture_path=fixture)
    print("\n=== FINAL EVALUATION SUMMARY ===")
    for s in summaries:
        print(
            f"{s['puzzle_id']} ({s['news_date']}) | frozen cfg v{s['frozen_config_version']} "
            f"| loss={s['combined_loss']:.3f} | scores={s['persona_scores']} | {s['output_path']} [{s['validation_status']}]"
        )
    logger.info("Evaluation complete. Final JSON files generated in %s", settings.output_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
